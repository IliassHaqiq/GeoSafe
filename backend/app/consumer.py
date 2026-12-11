"""Consommateur Kafka. La décision spatiale est la fonction SQL ingest_measurement."""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timezone
from decimal import Decimal

from kafka import KafkaConsumer
from kafka.errors import NoBrokersAvailable
from psycopg import InterfaceError, OperationalError

from app.config import settings
from app.db import connection
from app.live import hub

log = logging.getLogger("geosafe.consumer")

INGEST = """
SELECT measurement_id, alert_id, alert_level, alert_created
FROM ingest_measurement(%s::uuid, %s, %s::timestamptz, %s, %s, %s, %s)
"""

LIVE = """
SELECT
    m.id,
    s.code AS sensor_code,
    s.name AS sensor_name,
    m.recorded_at,
    m.rainfall_mm,
    m.water_level_m,
    m.susceptibility,
    ST_AsGeoJSON(s.geom)::json AS geometry,
    a.id AS alert_id,
    a.level AS alert_level,
    a.reason AS alert_reason,
    a.created_at AS alert_created_at,
    a.rainfall_mm AS alert_rainfall_mm,
    a.water_level_m AS alert_water_level_m,
    a.susceptibility AS alert_susceptibility,
    z.name AS zone_name,
    z.risk_level AS zone_level
FROM measurements m
JOIN sensors s ON s.id = m.sensor_id
LEFT JOIN alerts a ON a.id = %s
LEFT JOIN risk_zones z ON z.id = a.risk_zone_id
WHERE m.id = %s
"""

COUNTS = """
SELECT
    (SELECT COUNT(*) FROM alerts WHERE status = 'open') AS open_alerts,
    (SELECT COUNT(*) FROM alerts WHERE status = 'open' AND level = 'watch') AS watch,
    (SELECT COUNT(*) FROM alerts WHERE status = 'open' AND level = 'warning') AS warning,
    (SELECT COUNT(*) FROM alerts WHERE status = 'open' AND level = 'severe') AS severe,
    (SELECT COUNT(*) FROM measurements WHERE recorded_at > now() - INTERVAL '15 minutes') AS measurements_15min
"""


class ConsumerState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.connected = False
        self.ingested = 0
        self.alerts_created = 0
        self.last_error: str | None = None
        self.last_event_at: str | None = None

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "connected": self.connected,
                "ingested": self.ingested,
                "alerts_created": self.alerts_created,
                "last_error": self.last_error,
                "last_event_at": self.last_event_at,
            }

    def mark_connected(self, connected: bool) -> None:
        with self._lock:
            self.connected = connected

    def mark_success(self, created: bool) -> None:
        with self._lock:
            self.ingested += 1
            if created:
                self.alerts_created += 1
            self.last_event_at = datetime.now(timezone.utc).isoformat()
            self.last_error = None

    def mark_error(self, message: str) -> None:
        with self._lock:
            self.last_error = message


state = ConsumerState()
_stop = threading.Event()
_thread: threading.Thread | None = None


def _plain(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def _live_event(measurement_id: int, alert_id: int | None) -> dict:
    with connection() as conn:
        row = conn.execute(LIVE, (alert_id, measurement_id)).fetchone()
        counts = conn.execute(COUNTS).fetchone()
    if row is None or counts is None:
        raise RuntimeError(f"mesure {measurement_id} introuvable après ingestion")
    alert = None
    if row["alert_id"] is not None:
        alert = {
            "id": row["alert_id"],
            "level": row["alert_level"],
            "reason": row["alert_reason"],
            "rainfall_mm": _plain(row["alert_rainfall_mm"]),
            "water_level_m": _plain(row["alert_water_level_m"]),
            "susceptibility": _plain(row["alert_susceptibility"]),
            "created_at": _plain(row["alert_created_at"]),
            "sensor_code": row["sensor_code"],
            "sensor_name": row["sensor_name"],
            "zone_name": row["zone_name"],
            "zone_level": row["zone_level"],
        }
    return {
        "type": "measurement",
        "measurement": {
            "id": row["id"],
            "sensor_code": row["sensor_code"],
            "sensor_name": row["sensor_name"],
            "recorded_at": _plain(row["recorded_at"]),
            "rainfall_mm": _plain(row["rainfall_mm"]),
            "water_level_m": _plain(row["water_level_m"]),
            "susceptibility": _plain(row["susceptibility"]),
            "alert_level": row["alert_level"] if alert_id is not None else None,
        },
        "geometry": row["geometry"],
        "alert": alert,
        "counts": {key: int(counts[key]) for key in (
            "open_alerts",
            "watch",
            "warning",
            "severe",
            "measurements_15min",
        )},
    }


def _ingest(payload: dict) -> None:
    required = (
        "event_id",
        "sensor_code",
        "recorded_at",
        "rainfall_mm",
        "water_level_m",
        "longitude",
        "latitude",
    )
    missing = [key for key in required if key not in payload]
    if missing:
        raise ValueError(f"champs manquants : {', '.join(missing)}")

    with connection() as conn:
        row = conn.execute(
            INGEST,
            (
                str(payload["event_id"]),
                str(payload["sensor_code"]),
                str(payload["recorded_at"]),
                float(payload["rainfall_mm"]),
                float(payload["water_level_m"]),
                float(payload["longitude"]),
                float(payload["latitude"]),
            ),
        ).fetchone()
    created = bool(row["alert_created"])
    state.mark_success(created)
    alert_id = row["alert_id"] if created else None
    try:
        event = _live_event(int(row["measurement_id"]), None if alert_id is None else int(alert_id))
        event["kafka"] = state.snapshot()
        hub.publish(event)
    except Exception:
        log.exception("Diffusion temps réel interrompue")
    if created:
        log.info(
            "Alerte %s pour %s (mesure %s)",
            row["alert_level"],
            payload["sensor_code"],
            row["measurement_id"],
        )


def _listen() -> None:
    consumer = KafkaConsumer(
        settings.kafka_topic,
        bootstrap_servers=settings.kafka_bootstrap,
        group_id=settings.kafka_group,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        max_poll_records=20,
    )
    state.mark_connected(True)
    log.info("Abonné au topic %s", settings.kafka_topic)
    try:
        while not _stop.is_set():
            batches = consumer.poll(timeout_ms=1000)
            if not batches:
                continue
            for records in batches.values():
                for record in records:
                    try:
                        payload = json.loads(record.value.decode("utf-8"))
                        _ingest(payload)
                    except (OperationalError, InterfaceError):
                        raise
                    except Exception:
                        log.exception("Message ignoré")
                        state.mark_error("message ignoré")
            consumer.commit()
    finally:
        state.mark_connected(False)
        consumer.close()


def _run() -> None:
    while not _stop.is_set():
        try:
            _listen()
        except NoBrokersAvailable as exc:
            state.mark_connected(False)
            state.mark_error(str(exc))
            log.warning("Kafka indisponible")
            time.sleep(3)
        except (OperationalError, InterfaceError) as exc:
            state.mark_connected(False)
            state.mark_error(str(exc))
            log.warning("Base indisponible pendant la consommation : %s", exc)
            time.sleep(3)
        except Exception as exc:
            state.mark_connected(False)
            state.mark_error(str(exc))
            log.exception("Consommateur interrompu")
            time.sleep(3)


def start() -> None:
    global _thread
    _stop.clear()
    _thread = threading.Thread(target=_run, name="geosafe-kafka", daemon=True)
    _thread.start()


def stop() -> None:
    _stop.set()
