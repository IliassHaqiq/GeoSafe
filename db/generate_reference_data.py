"""Source géométrique du prototype.

Régénère le CSV des capteurs, les GeoJSON et le SQL de chargement
(ville, zones, hydrographie, raster de susceptibilité).

Les polygones sont des emprises de simulation, pas des limites officielles.
"""

from __future__ import annotations

import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
GEOJSON = DATA / "geojson"
INIT = ROOT / "db" / "init"

# Emprise raster UTM 29N : 92 x 84 pixels de 250 m, découpée en 4 tuiles.
ORIGIN_X = 618500.0
ORIGIN_Y = 3728000.0
PIXEL = 250.0
TILE_W = 46
TILE_H = 42


def utm29n(lon: float, lat: float) -> tuple[float, float]:
    """Transverse Mercator WGS84 vers EPSG:32629, sans dépendance externe."""
    a = 6378137.0
    f = 1 / 298.257223563
    b = a * (1 - f)
    e2 = 1 - (b * b) / (a * a)
    ep2 = e2 / (1 - e2)
    k0 = 0.9996
    lon0 = math.radians(-9.0)
    lon_r = math.radians(lon)
    lat_r = math.radians(lat)
    n = a / math.sqrt(1 - e2 * math.sin(lat_r) ** 2)
    t = math.tan(lat_r) ** 2
    c = ep2 * math.cos(lat_r) ** 2
    aa = (lon_r - lon0) * math.cos(lat_r)
    m = a * (
        (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * lat_r
        - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * math.sin(2 * lat_r)
        + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * math.sin(4 * lat_r)
        - (35 * e2**3 / 3072) * math.sin(6 * lat_r)
    )
    easting = 500000 + k0 * n * (
        aa
        + (1 - t + c) * aa**3 / 6
        + (5 - 18 * t + t * t + 72 * c - 58 * ep2) * aa**5 / 120
    )
    northing = k0 * (
        m
        + n
        * math.tan(lat_r)
        * (
            aa * aa / 2
            + (5 - t + 9 * c + 4 * c * c) * aa**4 / 24
            + (61 - 58 * t + t * t + 600 * c - 330 * ep2) * aa**6 / 720
        )
    )
    return easting, northing


CITY = [
    (-7.735, 33.545),
    (-7.710, 33.490),
    (-7.560, 33.485),
    (-7.450, 33.520),
    (-7.455, 33.655),
    (-7.620, 33.675),
    (-7.735, 33.620),
    (-7.735, 33.545),
]

# (lon, lat) — anneau fermé, sens trigonométrique.
ZONES = [
    {
        "name": "Port et Médina",
        "level": "critical",
        "description": "Bas quartier portuaire simulé, exposé aux remontées d'eau.",
        "ring": [
            (-7.630, 33.588),
            (-7.575, 33.590),
            (-7.572, 33.612),
            (-7.628, 33.610),
            (-7.630, 33.588),
        ],
    },
    {
        "name": "Aïn Sebaâ — Sidi Moumen",
        "level": "high",
        "description": "Secteur est simulé, ruissellement urbain et points bas.",
        "ring": [
            (-7.570, 33.575),
            (-7.515, 33.578),
            (-7.510, 33.630),
            (-7.568, 33.628),
            (-7.570, 33.575),
        ],
    },
    {
        "name": "Sidi Bernoussi",
        "level": "high",
        "description": "Zone industrielle simulée au nord-est.",
        "ring": [
            (-7.515, 33.600),
            (-7.465, 33.602),
            (-7.462, 33.650),
            (-7.512, 33.648),
            (-7.515, 33.600),
        ],
    },
    {
        "name": "Aïn Diab — Corniche",
        "level": "medium",
        "description": "Façade atlantique simulée, ruissellement de la corniche.",
        "ring": [
            (-7.705, 33.568),
            (-7.655, 33.570),
            (-7.652, 33.608),
            (-7.702, 33.606),
            (-7.705, 33.568),
        ],
    },
    {
        "name": "Hay Hassani",
        "level": "medium",
        "description": "Quartier sud-ouest simulé, sensibilité moyenne.",
        "ring": [
            (-7.705, 33.535),
            (-7.655, 33.538),
            (-7.652, 33.572),
            (-7.702, 33.570),
            (-7.705, 33.535),
        ],
    },
    {
        "name": "Anfa — Maarif",
        "level": "low",
        "description": "Plateau urbain simulé, aléa plus faible dans ce prototype.",
        "ring": [
            (-7.655, 33.562),
            (-7.632, 33.564),
            (-7.630, 33.598),
            (-7.653, 33.596),
            (-7.655, 33.562),
        ],
    },
]

HYDRO = [
    (-7.640, 33.510),
    (-7.625, 33.540),
    (-7.600, 33.570),
    (-7.598, 33.600),
]

SENSORS = [
    ("CSB-MED-01", "Médina", "exposed", 33.5990, -7.6120, "2024-03-12"),
    ("CSB-PORT-01", "Port de Casablanca", "exposed", 33.6050, -7.6000, "2024-03-12"),
    ("CSB-SBE-01", "Sidi Belyout", "exposed", 33.5950, -7.6180, "2024-06-01"),
    ("CSB-OUD-01", "Oued Bouskoura aval", "exposed", 33.5700, -7.6000, "2024-04-18"),
    ("CSB-OUD-02", "Oued Bouskoura amont", "exposed", 33.5400, -7.6250, "2024-04-18"),
    ("CSB-ASB-01", "Aïn Sebaâ", "exposed", 33.6050, -7.5300, "2024-05-02"),
    ("CSB-SMO-01", "Sidi Moumen", "moderate", 33.5880, -7.5450, "2024-05-20"),
    ("CSB-BER-01", "Sidi Bernoussi", "moderate", 33.6200, -7.4950, "2024-07-11"),
    ("CSB-BER-02", "Bernoussi est", "sheltered", 33.6350, -7.4800, "2025-01-09"),
    ("CSB-ADI-01", "Aïn Diab", "moderate", 33.5820, -7.6750, "2024-08-22"),
    ("CSB-HHA-01", "Hay Hassani", "moderate", 33.5580, -7.6750, "2024-09-03"),
    ("CSB-ANF-01", "Anfa", "sheltered", 33.5820, -7.6420, "2024-10-15"),
    ("CSB-MAA-01", "Maarif", "sheltered", 33.5750, -7.6400, "2024-10-15"),
    ("CSB-CIL-01", "CIL", "moderate", 33.5880, -7.6480, "2025-02-01"),
    ("CSB-EXT-01", "Limite Médina est", "moderate", 33.6000, -7.5720, "2025-03-19"),
    ("CSB-BOU-01", "Bouskoura", "sheltered", 33.5000, -7.6600, "2025-04-07"),
]


def ring_wkt(ring: list[tuple[float, float]]) -> str:
    coords = ", ".join(f"{lon} {lat}" for lon, lat in ring)
    return f"POLYGON(({coords}))"


def line_wkt(line: list[tuple[float, float]]) -> str:
    coords = ", ".join(f"{lon} {lat}" for lon, lat in line)
    return f"LINESTRING({coords})"


def point_in_ring(lon: float, lat: float, ring: list[tuple[float, float]]) -> bool:
    pts = ring[:-1] if ring[0] == ring[-1] else ring
    inside = False
    j = len(pts) - 1
    for i, (xi, yi) in enumerate(pts):
        xj, yj = pts[j]
        if ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / (yj - yi) + xi
        ):
            inside = not inside
        j = i
    return inside


def meters(lon: float, lat: float, lon0: float = -7.6, lat0: float = 33.57) -> tuple[float, float]:
    x = (lon - lon0) * 111320 * math.cos(math.radians(lat0))
    y = (lat - lat0) * 110540
    return x, y


def distance_to_line(lon: float, lat: float, line: list[tuple[float, float]]) -> float:
    px, py = meters(lon, lat)
    best = 1e18
    for (lon1, lat1), (lon2, lat2) in zip(line, line[1:]):
        x1, y1 = meters(lon1, lat1)
        x2, y2 = meters(lon2, lat2)
        dx, dy = x2 - x1, y2 - y1
        if dx == 0 and dy == 0:
            dist = math.hypot(px - x1, py - y1)
        else:
            t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
            dist = math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))
        best = min(best, dist)
    return best


def edge_distance_m(lon: float, lat: float, ring: list[tuple[float, float]]) -> float:
    return distance_to_line(lon, lat, ring)


def susceptibility(easting: float, northing: float) -> float:
    """Champ continu simulé : couloir de l'oued, façade ouest, pôle portuaire."""
    corridor = [
        utm29n(lon, lat) for lon, lat in HYDRO
    ]
    px, py = easting, northing
    best = 1e18
    for (x1, y1), (x2, y2) in zip(corridor, corridor[1:]):
        dx, dy = x2 - x1, y2 - y1
        if dx == 0 and dy == 0:
            dist = math.hypot(px - x1, py - y1)
        else:
            t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
            dist = math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))
        best = min(best, dist)
    corridor_w = math.exp(-(best * best) / (2 * 650.0**2))
    coast = max(0.0, min(1.0, (633000.0 - easting) / 16000.0))
    port_x, port_y = utm29n(-7.60, 33.603)
    port = math.exp(-(((easting - port_x) ** 2 + (northing - port_y) ** 2) / (2 * 900.0**2)))
    value = 0.06 + 0.78 * corridor_w + 0.28 * coast + 0.45 * port
    return round(min(0.97, max(0.02, value)), 3)


def verify() -> None:
    for code, _name, _profile, lat, lon, _date in SENSORS:
        if not point_in_ring(lon, lat, CITY):
            raise SystemExit(f"{code} est hors de la ville")
    expectations = {
        "CSB-MED-01": "Port et Médina",
        "CSB-PORT-01": "Port et Médina",
        "CSB-SBE-01": "Port et Médina",
        "CSB-ASB-01": "Aïn Sebaâ — Sidi Moumen",
        "CSB-SMO-01": "Aïn Sebaâ — Sidi Moumen",
        "CSB-BER-01": "Sidi Bernoussi",
        "CSB-BER-02": "Sidi Bernoussi",
        "CSB-ADI-01": "Aïn Diab — Corniche",
        "CSB-HHA-01": "Hay Hassani",
        "CSB-ANF-01": "Anfa — Maarif",
        "CSB-MAA-01": "Anfa — Maarif",
        "CSB-CIL-01": "Anfa — Maarif",
    }
    by_name = {zone["name"]: zone["ring"] for zone in ZONES}
    for code, _name, _profile, lat, lon, _date in SENSORS:
        hits = [zone["name"] for zone in ZONES if point_in_ring(lon, lat, zone["ring"])]
        expected = expectations.get(code)
        if expected and hits != [expected]:
            raise SystemExit(f"{code} zones={hits}, attendu {[expected]}")
        if code in {"CSB-EXT-01", "CSB-BOU-01", "CSB-OUD-01", "CSB-OUD-02"} and hits:
            raise SystemExit(f"{code} ne devrait pas tomber dans un polygone simple : {hits}")
    ext = next(s for s in SENSORS if s[0] == "CSB-EXT-01")
    gap = edge_distance_m(ext[4], ext[3], by_name["Port et Médina"])
    if not 40 < gap < 300:
        raise SystemExit(f"CSB-EXT-01 est à {gap:.0f} m du port, attendu entre 40 et 300")
    for code in ("CSB-OUD-01", "CSB-OUD-02"):
        sensor = next(s for s in SENSORS if s[0] == code)
        dist = distance_to_line(sensor[4], sensor[3], HYDRO)
        if dist > 30:
            raise SystemExit(f"{code} est à {dist:.0f} m de l'oued")
    bou = next(s for s in SENSORS if s[0] == "CSB-BOU-01")
    if distance_to_line(bou[4], bou[3], HYDRO) < 800:
        raise SystemExit("Bouskoura est trop proche du couloir")
    print("Géométries vectorielles cohérentes.")


def write_csv() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    lines = ["code,name,profile,latitude,longitude,installed_on"]
    for code, name, profile, lat, lon, installed in SENSORS:
        lines.append(f"{code},{name},{profile},{lat:.4f},{lon:.4f},{installed}")
    (DATA / "sensors.csv").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def geojson_feature(geometry: dict, properties: dict) -> dict:
    return {"type": "Feature", "geometry": geometry, "properties": properties}


def write_geojson() -> None:
    GEOJSON.mkdir(parents=True, exist_ok=True)
    city = {
        "type": "FeatureCollection",
        "name": "casablanca",
        "features": [
            geojson_feature(
                {"type": "Polygon", "coordinates": [[[lon, lat] for lon, lat in CITY]]},
                {"name": "Casablanca", "code": "CASABLANCA"},
            )
        ],
    }
    zones = {
        "type": "FeatureCollection",
        "name": "risk_zones",
        "features": [
            geojson_feature(
                {"type": "Polygon", "coordinates": [[[lon, lat] for lon, lat in zone["ring"]]]},
                {
                    "name": zone["name"],
                    "risk_level": zone["level"],
                    "description": zone["description"],
                },
            )
            for zone in ZONES
        ],
    }
    hydro = {
        "type": "FeatureCollection",
        "name": "hydrography",
        "features": [
            geojson_feature(
                {"type": "LineString", "coordinates": [[lon, lat] for lon, lat in HYDRO]},
                {"name": "Oued Bouskoura", "watercourse_type": "oued"},
            )
        ],
    }
    import json

    (GEOJSON / "casablanca_city.geojson").write_text(json.dumps(city, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (GEOJSON / "risk_zones.geojson").write_text(json.dumps(zones, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (GEOJSON / "hydrography.geojson").write_text(json.dumps(hydro, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def sql_quote(text: str) -> str:
    return text.replace("'", "''")


def write_city_sql() -> None:
    wkt = ring_wkt(CITY)
    sql = f"""-- Généré par db/generate_reference_data.py
-- Ville en WKT (4326) puis colonne métrique 32629.
-- Capteurs : staging CSV, ST_MakePoint, ST_SetSRID, ST_Transform.

INSERT INTO cities (name, code, geom, geom_utm)
VALUES (
    'Casablanca',
    'CASABLANCA',
    ST_GeomFromText('{wkt}', 4326),
    ST_Transform(ST_GeomFromText('{wkt}', 4326), 32629)
);

COPY import_sensors (code, name, profile, latitude, longitude, installed_on)
FROM '/data/sensors.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8');

INSERT INTO sensors (code, name, city_id, profile, installed_on, geom, geom_utm)
SELECT
    i.code,
    i.name,
    c.id,
    i.profile,
    i.installed_on,
    ST_SetSRID(ST_MakePoint(i.longitude, i.latitude), 4326),
    ST_Transform(ST_SetSRID(ST_MakePoint(i.longitude, i.latitude), 4326), 32629)
FROM import_sensors i
JOIN cities c ON c.code = 'CASABLANCA';
"""
    (INIT / "03_city_and_sensors.sql").write_text(sql, encoding="utf-8", newline="\n")


def write_zones_sql() -> None:
    parts = [
        "-- Généré par db/generate_reference_data.py",
        "-- Polygones saisis en WKT. Le couloir de l'oued est une ligne",
        "-- dont la zone critique est le ST_Buffer de 400 m en EPSG:32629.",
        "",
    ]
    for zone in ZONES:
        wkt = ring_wkt(zone["ring"])
        parts.append(
            f"""INSERT INTO risk_zones (name, city_id, risk_level, description, geom, geom_utm)
SELECT
    '{sql_quote(zone["name"])}',
    c.id,
    '{zone["level"]}',
    '{sql_quote(zone["description"])}',
    ST_GeomFromText('{wkt}', 4326),
    ST_Transform(ST_GeomFromText('{wkt}', 4326), 32629)
FROM cities c
WHERE c.code = 'CASABLANCA';
"""
        )
    hydro = line_wkt(HYDRO)
    parts.append(
        f"""INSERT INTO hydrography (name, watercourse_type, geom, geom_utm)
VALUES (
    'Oued Bouskoura',
    'oued',
    ST_GeomFromText('{hydro}', 4326),
    ST_Transform(ST_GeomFromText('{hydro}', 4326), 32629)
);

INSERT INTO risk_zones (name, city_id, risk_level, description, geom, geom_utm)
SELECT
    'Couloir de l''oued Bouskoura',
    c.id,
    'critical',
    'Zone tampon de 400 m autour du tracé simulé. Construite avec ST_Buffer sur la géométrie UTM 29N, puis reprojetée en WGS84.',
    ST_Transform(ST_Buffer(h.geom_utm, 400), 4326),
    ST_Buffer(h.geom_utm, 400)
FROM hydrography h
CROSS JOIN cities c
WHERE h.name = 'Oued Bouskoura'
  AND c.code = 'CASABLANCA';
"""
    )
    (INIT / "04_zones_and_hydro.sql").write_text("\n".join(parts), encoding="utf-8", newline="\n")


def write_raster_sql() -> None:
    tiles: dict[tuple[int, int], list[list[float]]] = {}
    samples = []
    for row in range(TILE_H * 2):
        tile_row = 0 if row < TILE_H else 1
        local_row = row if row < TILE_H else row - TILE_H
        for col in range(TILE_W * 2):
            tile_col = 0 if col < TILE_W else 1
            local_col = col if col < TILE_W else col - TILE_W
            center_x = ORIGIN_X + (col + 0.5) * PIXEL
            center_y = ORIGIN_Y - (row + 0.5) * PIXEL
            value = susceptibility(center_x, center_y)
            tiles.setdefault((tile_col, tile_row), [[0.0] * TILE_W for _ in range(TILE_H)])
            tiles[(tile_col, tile_row)][local_row][local_col] = value
    for code, _name, _profile, lat, lon, _date in SENSORS:
        easting, northing = utm29n(lon, lat)
        samples.append((code, susceptibility(easting, northing)))

    lines = [
        "-- Généré par db/generate_reference_data.py",
        "-- Raster continu de susceptibilité d'inondation (simulation).",
        "-- Tuiles PostGIS Raster, SRID 32629, résolution 250 m, nodata -9999.",
        "-- Cours : ST_MakeEmptyRaster, ST_AddBand, stockage par tuiles, ST_Value.",
        "",
        "INSERT INTO flood_susceptibility (tile_col, tile_row, rast)",
        "VALUES",
    ]
    values = []
    for tile_col, tile_row in ((0, 0), (1, 0), (0, 1), (1, 1)):
        upper_x = ORIGIN_X + tile_col * TILE_W * PIXEL
        upper_y = ORIGIN_Y - tile_row * TILE_H * PIXEL
        values.append(
            f"    ({tile_col}, {tile_row}, ST_AddBand("
            f"ST_MakeEmptyRaster({TILE_W}, {TILE_H}, {upper_x}, {upper_y}, {PIXEL}, {-PIXEL}, 0, 0, 32629), "
            f"'32BF'::text, 0::double precision, -9999::double precision))"
        )
    lines.append(",\n".join(values) + ";")
    lines.append("")
    for (tile_col, tile_row), grid in tiles.items():
        rows = ",".join("{" + ",".join(f"{value:.3f}" for value in row) + "}" for row in grid)
        literal = "{" + rows + "}"
        lines.append(
            "UPDATE flood_susceptibility\n"
            f"SET rast = ST_SetValues(rast, 1, 1, 1, '{literal}'::float8[][])\n"
            f"WHERE tile_col = {tile_col} AND tile_row = {tile_row};\n"
        )
    lines.append(
        """SET search_path TO public, pg_catalog;

SELECT AddRasterConstraints('flood_susceptibility'::name, 'rast'::name);

CREATE INDEX flood_susceptibility_hull_gist
    ON flood_susceptibility
    USING GIST (ST_ConvexHull(rast));
"""
    )
    (INIT / "05_raster.sql").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print("Échantillons de susceptibilité :")
    for code, value in samples:
        print(f"  {code:12} {value:.3f}")


def main() -> None:
    verify()
    write_csv()
    write_geojson()
    write_city_sql()
    write_zones_sql()
    write_raster_sql()
    print("Données de référence écrites.")


if __name__ == "__main__":
    main()
