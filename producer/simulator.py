"""Capteurs simulés de Casablanca.

Publie une mesure à la fois dans le topic Kafka sensor-measurements.
Les seuils et les positions sont un jeu de simulation, pas un réseau réel.
"""

from __future__ import annotations

import json
import logging
import os
import random
import time
import uuid
from datetime import datetime, timezone
from urllib.error import URLError
from urllib.request import urlopen

from kafka import KafkaProducer
from kafka.errors import NoBrokersAvailable

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("geosafe.producer")

API_URL = os.environ.get("API_URL", "http://backend:8000").rstrip("/")
BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP", "kafka:19092")
TOPIC = os.environ.get("KAFKA_TOPIC", "sensor-measurements")
INTERVAL = float(os.environ.get("INTERVAL_SECONDS", "2.5"))


def sample(profile: str) -> tuple[float, float]:
    #tirage aléatoire entre 0 et 1
    roll = random.random()
    #capteur est exposé valeur haute 
    if profile == "exposed":
        if roll < 0.25:
            return round(random.uniform(1, 10), 1), round(random.uniform(0.2, 0.8), 2)
        if roll < 0.65:
            return round(random.uniform(18, 34), 1), round(random.uniform(0.9, 1.7), 2)
        return round(random.uniform(36, 72), 1), round(random.uniform(1.8, 3.1), 2)
    #Capteur caché valeur haute
    if profile == "moderate":
        if roll < 0.45:
            return round(random.uniform(0, 8), 1), round(random.uniform(0.2, 0.7), 2)
        if roll < 0.80:
            return round(random.uniform(16, 32), 1), round(random.uniform(0.6, 1.3), 2)
        return round(random.uniform(33, 55), 1), round(random.uniform(1.2, 2.2), 2)
    #Capteur caché valeur basse
    if roll < 0.82:
        return round(random.uniform(0, 6), 1), round(random.uniform(0.1, 0.5), 2)
    if roll < 0.97:
        return round(random.uniform(6, 16), 1), round(random.uniform(0.4, 0.9), 2)
    return round(random.uniform(18, 28), 1), round(random.uniform(0.8, 1.3), 2)


def load_sensors() -> list[dict]:
    while True:
        try:
            with urlopen(f"{API_URL}/api/sensors", timeout=5) as response:
                payload = json.load(response)
            sensors = []
            for feature in payload.get("features", []):
                lon, lat = feature["geometry"]["coordinates"]
                props = feature["properties"]
                sensors.append(
                    {
                        "code": props["code"],
                        "profile": props["profile"],
                        "longitude": lon,
                        "latitude": lat,
                    }
                )
            if sensors:
                log.info("%s capteurs chargés depuis l'API", len(sensors))
                return sensors
        except (URLError, TimeoutError, KeyError, json.JSONDecodeError) as exc:
            log.warning("API pas prête (%s)", exc)
        time.sleep(3)


def connect_producer() -> KafkaProducer:
    while True:
        try:
            producer = KafkaProducer(
                bootstrap_servers=BOOTSTRAP,
                value_serializer=lambda value: json.dumps(value).encode("utf-8"),
                key_serializer=lambda key: key.encode("utf-8"),
                acks="all",
                retries=5,
            )
            log.info("Connecté à Kafka (%s), topic %s", BOOTSTRAP, TOPIC)
            return producer
        except NoBrokersAvailable as exc:
            log.warning("Kafka indisponible (%s)", exc)
            time.sleep(3)


def main() -> None:
    sensors = load_sensors()
    producer = connect_producer()
    while True:
        sensor = random.choice(sensors)
        rainfall, water = sample(sensor["profile"])
        message = {
            "event_id": str(uuid.uuid4()),
            "sensor_code": sensor["code"],
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "rainfall_mm": rainfall,
            "water_level_m": water,
            "longitude": sensor["longitude"],
            "latitude": sensor["latitude"],
        }
        producer.send(TOPIC, key=sensor["code"], value=message)
        producer.flush()
        log.info(
            "%s pluie=%.1f mm niveau=%.2f m",
            sensor["code"],
            rainfall,
            water,
        )
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
