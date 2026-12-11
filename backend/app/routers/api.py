from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect

from app.consumer import state
from app.db import connection
from app.live import hub

router = APIRouter(prefix="/api")


def _one(sql: str, params: tuple = ()):
    with connection() as conn:
        return conn.execute(sql, params).fetchone()


def _all(sql: str, params: tuple = ()):
    with connection() as conn:
        return conn.execute(sql, params).fetchall()


def _collection(sql: str, params: tuple = ()) -> dict:
    row = _one(sql, params)
    if row is None or row["collection"] is None:
        return {"type": "FeatureCollection", "features": []}
    return row["collection"]


SENSORS = """
SELECT json_build_object(
    'type', 'FeatureCollection',
    'features', COALESCE(json_agg(json_build_object(
        'type', 'Feature',
        'geometry', ST_AsGeoJSON(s.geom)::json,
        'properties', json_build_object(
            'code', s.code,
            'name', s.name,
            'profile', s.profile,
            'installed_on', s.installed_on,
            'zone_level', zl.risk_level,
            'zone_name', zl.zone_name,
            'rainfall_mm', m.rainfall_mm,
            'water_level_m', m.water_level_m,
            'susceptibility', COALESCE(m.susceptibility, r.susceptibility),
            'recorded_at', m.recorded_at
        )
    ) ORDER BY s.code), '[]'::json)
) AS collection
FROM sensors s
LEFT JOIN LATERAL (
    SELECT z.risk_level, z.name AS zone_name
    FROM risk_zones z
    WHERE ST_Within(s.geom, z.geom)
    ORDER BY CASE z.risk_level
        WHEN 'critical' THEN 1 WHEN 'high' THEN 2 WHEN 'medium' THEN 3 ELSE 4
    END, z.id
    LIMIT 1
) zl ON TRUE
LEFT JOIN LATERAL (
    SELECT rainfall_mm, water_level_m, susceptibility, recorded_at
    FROM measurements
    WHERE sensor_id = s.id
    ORDER BY recorded_at DESC
    LIMIT 1
) m ON TRUE
LEFT JOIN LATERAL (
    SELECT ROUND(ST_Value(f.rast, s.geom_utm, TRUE)::numeric, 3)::float8 AS susceptibility
    FROM flood_susceptibility f
    WHERE ST_Intersects(f.rast, s.geom_utm)
    ORDER BY f.tile_col, f.tile_row
    LIMIT 1
) r ON TRUE
"""

ZONES = """
SELECT json_build_object(
    'type', 'FeatureCollection',
    'features', COALESCE(json_agg(json_build_object(
        'type', 'Feature',
        'geometry', ST_AsGeoJSON(z.geom)::json,
        'properties', json_build_object(
            'id', z.id,
            'name', z.name,
            'risk_level', z.risk_level,
            'description', z.description,
            'area_m2', ROUND(ST_Area(z.geom_utm)::numeric, 0),
            'perimeter_m', ROUND(ST_Perimeter(z.geom_utm)::numeric, 0)
        )
    ) ORDER BY z.name), '[]'::json)
) AS collection
FROM risk_zones z
"""

CITIES = """
SELECT json_build_object(
    'type', 'FeatureCollection',
    'features', COALESCE(json_agg(json_build_object(
        'type', 'Feature',
        'geometry', ST_AsGeoJSON(c.geom)::json,
        'properties', json_build_object('name', c.name, 'code', c.code)
    )), '[]'::json)
) AS collection
FROM cities c
"""

HYDRO = """
SELECT json_build_object(
    'type', 'FeatureCollection',
    'features', COALESCE(json_agg(json_build_object(
        'type', 'Feature',
        'geometry', ST_AsGeoJSON(h.geom)::json,
        'properties', json_build_object(
            'name', h.name,
            'length_m', ROUND(ST_Length(h.geom_utm)::numeric, 0)
        )
    )), '[]'::json)
) AS collection
FROM hydrography h
"""

MBR = """
SELECT json_build_object(
    'type', 'FeatureCollection',
    'features', COALESCE(json_agg(json_build_object(
        'type', 'Feature',
        'geometry', ST_AsGeoJSON(ST_Envelope(z.geom))::json,
        'properties', json_build_object('name', z.name, 'risk_level', z.risk_level)
    )), '[]'::json)
) AS collection
FROM risk_zones z
"""

ALERTS = """
SELECT json_build_object(
    'type', 'FeatureCollection',
    'features', COALESCE(json_agg(json_build_object(
        'type', 'Feature',
        'geometry', ST_AsGeoJSON(a.geom)::json,
        'properties', json_build_object(
            'id', a.id,
            'level', a.level,
            'reason', a.reason,
            'rainfall_mm', a.rainfall_mm,
            'water_level_m', a.water_level_m,
            'susceptibility', a.susceptibility,
            'created_at', a.created_at,
            'sensor_code', s.code,
            'sensor_name', s.name,
            'zone_name', z.name,
            'zone_level', z.risk_level
        )
    ) ORDER BY a.created_at DESC), '[]'::json)
) AS collection
FROM alerts a
JOIN sensors s ON s.id = a.sensor_id
JOIN risk_zones z ON z.id = a.risk_zone_id
WHERE a.status = 'open'
"""

DASHBOARD = """
SELECT
    (SELECT COUNT(*) FROM sensors) AS sensors,
    (SELECT COUNT(*) FROM alerts WHERE status = 'open') AS open_alerts,
    (SELECT COUNT(*) FROM alerts WHERE status = 'open' AND level = 'watch') AS watch,
    (SELECT COUNT(*) FROM alerts WHERE status = 'open' AND level = 'warning') AS warning,
    (SELECT COUNT(*) FROM alerts WHERE status = 'open' AND level = 'severe') AS severe,
    (SELECT COUNT(*) FROM measurements WHERE recorded_at > now() - INTERVAL '15 minutes') AS measurements_15min,
    (SELECT COUNT(DISTINCT s.id) FROM sensors s JOIN risk_zones z ON ST_Within(s.geom, z.geom)) AS within_count,
    (SELECT COUNT(DISTINCT s.id)
       FROM sensors s
       JOIN risk_zones z ON ST_Intersects(ST_Transform(ST_Buffer(s.geom_utm, 50), 4326), z.geom)
    ) AS buffer_intersects_count,
    (SELECT COUNT(DISTINCT s.id)
       FROM sensors s
       JOIN risk_zones z
         ON z.risk_level IN ('high', 'critical')
        AND ST_DWithin(s.geom_utm, z.geom_utm, 300)
    ) AS dwithin_count,
    (SELECT MAX(recorded_at) FROM measurements) AS last_measurement_at
"""


@router.websocket("/live")
async def live(websocket: WebSocket):
    await websocket.accept()
    queue = hub.attach()
    try:
        while True:
            event = await queue.get()
            await websocket.send_json(event)
    except WebSocketDisconnect:
        return
    finally:
        hub.detach(queue)


@router.get("/health")
def health():
    try:
        row = _one("SELECT PostGIS_Version() AS postgis")
        database = "up"
        postgis = row["postgis"]
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Base indisponible") from exc
    kafka = state.snapshot()
    if not kafka["connected"]:
        raise HTTPException(status_code=503, detail="Consommateur Kafka non connecté")
    return {"status": "ok", "database": database, "postgis": postgis, "kafka": kafka}


@router.get("/meta")
def meta():
    rows = _all(
        """
        SELECT role, srid, crs_name, rationale
        FROM spatial_reference_choice
        ORDER BY CASE role WHEN 'storage' THEN 1 WHEN 'metric' THEN 2 ELSE 3 END
        """
    )
    return {"references": rows, "topic": "sensor-measurements"}


@router.get("/cities")
def cities():
    return _collection(CITIES)


@router.get("/sensors")
def sensors():
    return _collection(SENSORS)


@router.get("/risk-zones")
def risk_zones():
    return _collection(ZONES)


@router.get("/risk-zones/mbr")
def risk_zone_envelopes():
    return _collection(MBR)


@router.get("/hydrography")
def hydrography():
    return _collection(HYDRO)


@router.get("/alerts")
def alerts():
    return _collection(ALERTS)


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge(alert_id: int):
    row = _one(
        """
        UPDATE alerts
        SET status = 'acknowledged', acknowledged_at = now()
        WHERE id = %s AND status = 'open'
        RETURNING id
        """,
        (alert_id,),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Alerte ouverte introuvable")
    return {"id": row["id"], "status": "acknowledged"}


@router.get("/measurements")
def measurements(limit: int = Query(20, ge=1, le=200)):
    return _all(
        """
        SELECT
            m.id,
            s.code AS sensor_code,
            s.name AS sensor_name,
            m.recorded_at,
            m.rainfall_mm,
            m.water_level_m,
            m.susceptibility,
            a.level AS alert_level
        FROM measurements m
        JOIN sensors s ON s.id = m.sensor_id
        LEFT JOIN alerts a ON a.measurement_id = m.id AND a.measurement_at = m.recorded_at
        ORDER BY m.recorded_at DESC
        LIMIT %s
        """,
        (limit,),
    )


@router.get("/dashboard")
def dashboard():
    row = _one(DASHBOARD)
    payload = dict(row)
    payload["kafka"] = state.snapshot()
    return payload


@router.get("/sensors/{code}/analysis")
def sensor_analysis(code: str):
    sensor = _one(
        """
        SELECT code, name, profile,
               ST_Y(geom) AS latitude,
               ST_X(geom) AS longitude
        FROM sensors
        WHERE code = %s
        """,
        (code,),
    )
    if sensor is None:
        raise HTTPException(status_code=404, detail="Capteur introuvable")
    zones = _all(
        """
        SELECT
            z.id,
            z.name,
            z.risk_level,
            ST_Within(s.geom, z.geom) AS within,
            ST_Intersects(s.geom, z.geom) AS intersects,
            ST_DWithin(s.geom_utm, z.geom_utm, 300) AS dwithin_300,
            ROUND(ST_Distance(s.geom_utm, z.geom_utm)::numeric, 1)::float8 AS distance_m,
            ROUND(ST_Area(z.geom_utm)::numeric, 0)::float8 AS area_m2
        FROM sensors s
        JOIN risk_zones z ON TRUE
        WHERE s.code = %s
        ORDER BY ST_Distance(s.geom_utm, z.geom_utm)
        """,
        (code,),
    )
    nearest = _all(
        """
        SELECT o.code, o.name,
               ROUND(ST_Distance(o.geom_utm, s.geom_utm)::numeric, 1)::float8 AS distance_m
        FROM sensors s
        JOIN sensors o ON o.id <> s.id
        WHERE s.code = %s
        ORDER BY o.geom <-> s.geom
        LIMIT 3
        """,
        (code,),
    )
    raster = _one(
        """
        SELECT ROUND(ST_Value(f.rast, s.geom_utm, TRUE)::numeric, 3)::float8 AS susceptibility
        FROM sensors s
        JOIN flood_susceptibility f ON ST_Intersects(f.rast, s.geom_utm)
        WHERE s.code = %s
        ORDER BY f.tile_col, f.tile_row
        LIMIT 1
        """,
        (code,),
    )
    latest = _one(
        """
        SELECT m.recorded_at, m.rainfall_mm, m.water_level_m, m.susceptibility
        FROM measurements m
        JOIN sensors s ON s.id = m.sensor_id
        WHERE s.code = %s
        ORDER BY m.recorded_at DESC
        LIMIT 1
        """,
        (code,),
    )
    buffer = _one(
        """
        SELECT ST_AsGeoJSON(ST_Transform(ST_Buffer(geom_utm, 300), 4326))::json AS geometry
        FROM sensors
        WHERE code = %s
        """,
        (code,),
    )
    return {
        "sensor": sensor,
        "zones": zones,
        "nearest": nearest,
        "raster": {"susceptibility": None if raster is None else raster["susceptibility"], "srid": 32629},
        "latest": latest,
        "buffer_300m": None if buffer is None else buffer["geometry"],
        "predicates": {
            "within": "ST_Within : le point est dans l'intérieur du polygone (DE-9IM).",
            "intersects": "ST_Intersects : les deux géométries ont au moins un point commun.",
            "dwithin": "ST_DWithin : distance euclidienne inférieure à 300 m en EPSG:32629.",
            "knn": "L'opérateur <-> ordonne les voisins avec l'index GiST.",
            "raster": "ST_Value lit la susceptibilité continue sur la tuile PostGIS Raster.",
        },
    }


@router.get("/spatial/within")
def spatial_within():
    return _all(
        """
        SELECT sensor_code, sensor_name, zone_name, risk_level
        FROM v_sensors_within_zones
        ORDER BY sensor_code, zone_name
        """
    )


@router.get("/spatial/dwithin")
def spatial_dwithin(meters: float = Query(300, ge=10, le=5000)):
    return _all(
        """
        SELECT s.code AS sensor_code, s.name AS sensor_name,
               z.name AS zone_name, z.risk_level,
               ROUND(ST_Distance(s.geom_utm, z.geom_utm)::numeric, 1)::float8 AS distance_m
        FROM sensors s
        JOIN risk_zones z ON ST_DWithin(s.geom_utm, z.geom_utm, %s)
        ORDER BY distance_m, s.code
        """,
        (meters,),
    )


@router.get("/spatial/nearest")
def spatial_nearest(
    longitude: float = Query(..., ge=-8, le=-7),
    latitude: float = Query(..., ge=33, le=34),
    k: int = Query(3, ge=1, le=10),
):
    return _all(
        """
        SELECT s.code, s.name,
               ROUND(ST_Distance(
                   s.geom_utm,
                   ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 32629)
               )::numeric, 1)::float8 AS distance_m
        FROM sensors s
        ORDER BY s.geom <-> ST_SetSRID(ST_MakePoint(%s, %s), 4326)
        LIMIT %s
        """,
        (longitude, latitude, longitude, latitude, k),
    )


@router.get("/benchmark")
def benchmark_history():
    return _all(
        """
        SELECT id, run_id, query_name, with_gist, elapsed_ms, row_count, plan, created_at
        FROM benchmark_runs
        ORDER BY id DESC
        LIMIT 12
        """
    )


@router.post("/benchmark")
def run_benchmark():
    try:
        rows = _all("SELECT * FROM run_gist_benchmark()")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return rows
