"""Source géométrique du prototype.

Régénère le CSV des capteurs, les GeoJSON et le SQL de chargement
(ville, zones, hydrographie, raster de susceptibilité).

La commune et les arrondissements viennent d'OpenStreetMap (limite réelle
de Casablanca et de ses préfectures d'arrondissements). L'oued Bouskoura
est le tracé OSM continu, de Bouskoura jusqu'à son entrée dans la ville.
Les niveaux de risque ne sont pas une carte officielle : ils suivent les
axes de crue connus (lit de l'oued, médina et port, quartiers bas).
Les mesures des capteurs restent simulées.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
GEOJSON = DATA / "geojson"
OSM = DATA / "osm"
INIT = ROOT / "db" / "init"

# Emprise raster UTM 29N, recalculée sur la commune réelle. 4 tuiles, 250 m.
ORIGIN_X = 618500.0
ORIGIN_Y = 3728000.0
PIXEL = 250.0
TILE_W = 46
TILE_H = 42
PORT_LON = -7.612
PORT_LAT = 33.603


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


# Anneau extérieur de la commune (OSM relation 4072985). Rempli par load_reference().
CITY: list[tuple[float, float]] = []
ZONES: list[dict] = []
HYDRO: list[tuple[float, float]] = []
SENSORS: list[tuple] = []

# Fichiers Nominatim. Les niveaux suivent le lit réel de l'oued, la médina-port
# et les quartiers bas (Sidi Moumen est dans la préfecture de Sidi Bernoussi).
ZONE_FILES = [
    (
        "sidi_belyout.json",
        "Sidi Belyout",
        "critical",
        "Arrondissement réel (OpenStreetMap). Médina et port, point bas côtier : l'eau s'y accumule lors des orages, comme en novembre 2010 et en janvier 2021.",
        [("CSB-MED-01", "Médina", "exposed", "2024-03-12"), ("CSB-PORT-01", "Port de Casablanca", "exposed", "2024-03-12")],
    ),
    (
        "hay_hassani.json",
        "Hay Hassani",
        "high",
        "Préfecture d'arrondissement réelle. Le tracé OpenStreetMap de l'oued Bouskoura la traverse avant de quitter le chenal à ciel ouvert.",
        [("CSB-HHA-01", "Hay Hassani", "exposed", "2024-09-03")],
    ),
    (
        "ain_chock.json",
        "Aïn Chock",
        "high",
        "Arrondissement réel. L'oued Bouskoura y entre dans la commune, au sud de la ville.",
        [("CSB-ACH-01", "Aïn Chock", "exposed", "2024-04-18")],
    ),
    (
        "ain_sebaa_pref.json",
        "Aïn Sebaâ — Hay Mohammadi",
        "high",
        "Préfecture réelle (Aïn Sebaâ, Hay Mohammadi, Roches Noires). Zone industrielle basse et tissu ancien, inondations de rue. Le raster y reste modéré : le polygone porte un aléa que le pixel seul ne voit pas.",
        [("CSB-ASB-01", "Aïn Sebaâ", "exposed", "2024-05-02")],
    ),
    (
        "bernoussi.json",
        "Sidi Bernoussi",
        "high",
        "Préfecture réelle, qui comprend Sidi Bernoussi et Sidi Moumen. Sidi Moumen est un quartier bas, souvent cité dans les crues urbaines ; le nord industriel l'est moins.",
        [("CSB-BER-01", "Sidi Bernoussi", "moderate", "2024-07-11"), ("CSB-SMO-01", "Sidi Moumen", "exposed", "2024-05-20")],
    ),
    (
        "moulay_rachid.json",
        "Moulay Rachid",
        "high",
        "Préfecture réelle (Moulay Rachid et Sidi Othmane). Habitat dense, réseau d'eau pluviale souvent dépassé.",
        [("CSB-MLR-01", "Moulay Rachid", "moderate", "2024-11-02")],
    ),
    (
        "ben_msick.json",
        "Ben M'sick",
        "medium",
        "Préfecture réelle (Ben M'sick et Sbata). Ruissellement de voirie dans un tissu résidentiel dense, hors du lit de l'oued.",
        [("CSB-BMS-01", "Ben M'sick", "moderate", "2024-12-01")],
    ),
    (
        "alfida.json",
        "Al Fida — Mers Sultan",
        "medium",
        "Préfecture réelle. Tissu ancien dense, contre la médina : l'eau de pluie s'y accumule sans être dans le couloir de l'oued.",
        [("CSB-AFI-01", "Al Fida", "moderate", "2025-01-15")],
    ),
    (
        "anfa.json",
        "Anfa",
        "low",
        "Arrondissement réel. Plateau d'Anfa, aléa fluvial plus faible. La corniche, au bord du polygone, reste exposée au ruissellement.",
        [("CSB-ANF-01", "Anfa", "sheltered", "2024-10-15")],
    ),
    (
        "maarif.json",
        "Maârif",
        "low",
        "Arrondissement réel. Plateau urbain, hors du couloir de l'oued Bouskoura.",
        [("CSB-MAA-01", "Maârif", "sheltered", "2024-10-15")],
    ),
]


def outer_ring(path: Path) -> list[tuple[float, float]]:
    feature = json.loads(path.read_text(encoding="utf-8"))["features"][0]
    geometry = feature["geometry"]
    if geometry["type"] != "Polygon":
        raise SystemExit(f"{path.name} devrait être un polygone, pas {geometry['type']}")
    ring = [(float(lon), float(lat)) for lon, lat in geometry["coordinates"][0]]
    if ring[0] != ring[-1]:
        ring.append(ring[0])
    return ring


def load_reference() -> None:
    """Lit les géométries OSM déjà téléchargées et place les capteurs dedans."""
    global CITY, ZONES, HYDRO, SENSORS, ORIGIN_X, ORIGIN_Y, TILE_W, TILE_H, PORT_LON, PORT_LAT
    CITY = outer_ring(OSM / "city.json")
    hydro = json.loads((OSM / "oued_chains.json").read_text(encoding="utf-8"))[0]
    HYDRO = [(float(lon), float(lat)) for lon, lat in hydro]
    ZONES = []
    sensors: list[tuple] = []
    for filename, name, level, description, placements in ZONE_FILES:
        ring = outer_ring(OSM / filename)
        ZONES.append({"name": name, "level": level, "description": description, "ring": ring})
        spots = interior_points(ring, len(placements))
        for (code, label, profile, installed), (lon, lat) in zip(placements, spots):
            sensors.append((code, label, profile, lat, lon, installed))
    belyout = next(zone["ring"] for zone in ZONES if zone["name"] == "Sidi Belyout")
    ext = limit_sensor(belyout)
    sensors.append(("CSB-EXT-01", "Limite Sidi Belyout", "moderate", ext[1], ext[0], "2025-03-19"))
    upstream, downstream = oued_sensors()
    sensors.append(("CSB-OUD-02", "Oued Bouskoura amont", "exposed", upstream[1], upstream[0], "2024-04-18"))
    sensors.append(("CSB-OUD-01", "Oued Bouskoura aval", "exposed", downstream[1], downstream[0], "2024-04-18"))
    bern = next(zone["ring"] for zone in ZONES if zone["name"] == "Sidi Bernoussi")
    belyout = next(zone["ring"] for zone in ZONES if zone["name"] == "Sidi Belyout")
    hassani = next(zone["ring"] for zone in ZONES if zone["name"] == "Hay Hassani")
    chock = next(zone["ring"] for zone in ZONES if zone["name"] == "Aïn Chock")
    anchors = {
        "CSB-BER-01": extreme_latitude(bern, south=False),
        "CSB-SMO-01": nearest_inside(bern, -7.520, 33.588),
        "CSB-PORT-01": nearest_inside(belyout, -7.605, 33.608),
        "CSB-MED-01": nearest_inside(belyout, -7.618, 33.601),
        "CSB-HHA-01": nearest_on_line(hassani),
        "CSB-ACH-01": nearest_on_line(chock),
    }
    sensors = [
        (code, label, profile, anchors[code][1], anchors[code][0], installed)
        if code in anchors
        else (code, label, profile, lat, lon, installed)
        for code, label, profile, lat, lon, installed in sensors
    ]
    PORT_LON, PORT_LAT = anchors["CSB-PORT-01"]
    witness = bouskoura_witness()
    sensors.append(("CSB-BOU-01", "Bouskoura", "sheltered", witness[1], witness[0], "2025-04-07"))
    SENSORS = sensors
    fit_raster()


def _grid(ring: list[tuple[float, float]], step: int = 24):
    lons = [lon for lon, _lat in ring]
    lats = [lat for _lon, lat in ring]
    for i in range(step):
        lat = min(lats) + (max(lats) - min(lats)) * (i + 0.5) / step
        for j in range(step):
            lon = min(lons) + (max(lons) - min(lons)) * (j + 0.5) / step
            yield lon, lat


def interior_points(ring: list[tuple[float, float]], count: int) -> list[tuple[float, float]]:
    ranked = []
    for lon, lat in _grid(ring, 32):
        if point_in_ring(lon, lat, ring) and point_in_ring(lon, lat, CITY):
            ranked.append((edge_distance_m(lon, lat, ring), lon, lat))
    ranked.sort(reverse=True)
    chosen: list[tuple[float, float]] = []
    for _score, lon, lat in ranked:
        if all(math.hypot((lon - ox) * 90000, (lat - oy) * 111000) > 700 for ox, oy in chosen):
            chosen.append((lon, lat))
        if len(chosen) == count:
            return chosen
    if len(chosen) < count and ranked:
        while len(chosen) < count:
            chosen.append((ranked[0][1], ranked[0][2]))
        return chosen
    raise SystemExit("Aucun point intérieur pour un arrondissement")


def limit_sensor(belyout: list[tuple[float, float]]) -> tuple[float, float]:
    """Juste hors de Sidi Belyout, à moins de 300 m, encore dans la commune."""
    best = None
    for lon, lat in _grid(CITY, 70):
        if not point_in_ring(lon, lat, CITY) or point_in_ring(lon, lat, belyout):
            continue
        gap = edge_distance_m(lon, lat, belyout)
        if 120 <= gap <= 260 and (best is None or gap < best[0]):
            best = (gap, lon, lat)
    if best is None:
        raise SystemExit("Pas de capteur limite autour de Sidi Belyout")
    return best[1], best[2]


def oued_sensors() -> tuple[tuple[float, float], tuple[float, float]]:
    inside = [(lon, lat) for lon, lat in HYDRO if point_in_ring(lon, lat, CITY)]
    if len(inside) < 10:
        raise SystemExit("L'oued ne traverse pas assez la commune")
    # Écarte les sommets posés sur la limite communale.
    core = inside[4:-4]
    upstream = min(core, key=lambda p: p[1])
    downstream = max(core, key=lambda p: p[1])
    return upstream, downstream


def nearest_on_line(ring: list[tuple[float, float]]) -> tuple[float, float]:
    best = None
    for lon, lat in _grid(ring, 36):
        if not (point_in_ring(lon, lat, ring) and point_in_ring(lon, lat, CITY)):
            continue
        gap = distance_to_line(lon, lat, HYDRO)
        if best is None or gap < best[0]:
            best = (gap, lon, lat)
    if best is None:
        raise SystemExit("Pas de point près de l'oued")
    return best[1], best[2]


def nearest_inside(ring: list[tuple[float, float]], lon0: float, lat0: float) -> tuple[float, float]:
    best = None
    for lon, lat in _grid(ring, 40):
        if not (point_in_ring(lon, lat, ring) and point_in_ring(lon, lat, CITY)):
            continue
        gap = math.hypot((lon - lon0) * 90000, (lat - lat0) * 111000)
        if best is None or gap < best[0]:
            best = (gap, lon, lat)
    if best is None:
        raise SystemExit("Pas de point intérieur près de la cible")
    return best[1], best[2]


def extreme_latitude(ring: list[tuple[float, float]], south: bool) -> tuple[float, float]:
    ranked = [
        (lat, lon)
        for lon, lat in _grid(ring, 36)
        if point_in_ring(lon, lat, ring) and point_in_ring(lon, lat, CITY)
    ]
    if not ranked:
        raise SystemExit("Arrondissement sans point intérieur")
    lat, lon = min(ranked) if south else max(ranked)
    return lon, lat


def bouskoura_witness() -> tuple[float, float]:
    """Commune de Bouskoura, hors de Casablanca et hors du tampon de 400 m."""
    for lat in (33.448, 33.455, 33.440, 33.462):
        for lon in (-7.700, -7.690, -7.610, -7.600, -7.710):
            if point_in_ring(lon, lat, CITY):
                continue
            if any(point_in_ring(lon, lat, zone["ring"]) for zone in ZONES):
                continue
            if distance_to_line(lon, lat, HYDRO) < 900:
                continue
            return lon, lat
    raise SystemExit("Pas de témoin à Bouskoura hors du couloir")


def fit_raster() -> None:
    global ORIGIN_X, ORIGIN_Y, TILE_W, TILE_H
    points = list(CITY) + list(HYDRO) + [(lon, lat) for _c, _n, _p, lat, lon, _d in SENSORS]
    eastings, northings = zip(*(utm29n(lon, lat) for lon, lat in points))
    pad = 750.0
    min_x = math.floor((min(eastings) - pad) / PIXEL) * PIXEL
    max_x = math.ceil((max(eastings) + pad) / PIXEL) * PIXEL
    min_y = math.floor((min(northings) - pad) / PIXEL) * PIXEL
    max_y = math.ceil((max(northings) + pad) / PIXEL) * PIXEL
    TILE_W = math.ceil((max_x - min_x) / PIXEL / 2)
    TILE_H = math.ceil((max_y - min_y) / PIXEL / 2)
    ORIGIN_X = min_x
    ORIGIN_Y = min_y + TILE_H * 2 * PIXEL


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
    """Champ continu : fort le long de l'oued réel et sur le port, faible sur les plateaux."""
    corridor = [utm29n(lon, lat) for lon, lat in HYDRO]
    best = 1e18
    for (x1, y1), (x2, y2) in zip(corridor, corridor[1:]):
        dx, dy = x2 - x1, y2 - y1
        if dx == 0 and dy == 0:
            dist = math.hypot(easting - x1, northing - y1)
        else:
            t = max(0.0, min(1.0, ((easting - x1) * dx + (northing - y1) * dy) / (dx * dx + dy * dy)))
            dist = math.hypot(easting - (x1 + t * dx), northing - (y1 + t * dy))
        best = min(best, dist)
    corridor_w = math.exp(-(best * best) / (2 * 700.0**2))
    port_x, port_y = utm29n(PORT_LON, PORT_LAT)
    port = math.exp(-(((easting - port_x) ** 2 + (northing - port_y) ** 2) / (2 * 1100.0**2)))
    value = 0.05 + 0.80 * corridor_w + 0.55 * port
    return round(min(0.97, max(0.02, value)), 3)


def verify() -> None:
    by_name = {zone["name"]: zone["ring"] for zone in ZONES}
    expectations = {
        "CSB-MED-01": "Sidi Belyout",
        "CSB-PORT-01": "Sidi Belyout",
        "CSB-HHA-01": "Hay Hassani",
        "CSB-ACH-01": "Aïn Chock",
        "CSB-ASB-01": "Aïn Sebaâ — Hay Mohammadi",
        "CSB-BER-01": "Sidi Bernoussi",
        "CSB-SMO-01": "Sidi Bernoussi",
        "CSB-MLR-01": "Moulay Rachid",
        "CSB-BMS-01": "Ben M'sick",
        "CSB-AFI-01": "Al Fida — Mers Sultan",
        "CSB-ANF-01": "Anfa",
        "CSB-MAA-01": "Maârif",
    }
    for code, _name, _profile, lat, lon, _date in SENSORS:
        if code == "CSB-BOU-01":
            if point_in_ring(lon, lat, CITY):
                raise SystemExit("Bouskoura devrait être hors de la commune")
            continue
        if not point_in_ring(lon, lat, CITY):
            raise SystemExit(f"{code} est hors de la commune")
        hits = [zone["name"] for zone in ZONES if point_in_ring(lon, lat, zone["ring"])]
        expected = expectations.get(code)
        if expected and hits != [expected]:
            raise SystemExit(f"{code} zones={hits}, attendu {[expected]}")
    ext = next(s for s in SENSORS if s[0] == "CSB-EXT-01")
    if point_in_ring(ext[4], ext[3], by_name["Sidi Belyout"]):
        raise SystemExit("CSB-EXT-01 ne doit pas être dans Sidi Belyout")
    gap = edge_distance_m(ext[4], ext[3], by_name["Sidi Belyout"])
    if not 80 < gap < 300:
        raise SystemExit(f"CSB-EXT-01 est à {gap:.0f} m de Sidi Belyout, attendu entre 80 et 300")
    for code in ("CSB-OUD-01", "CSB-OUD-02"):
        sensor = next(s for s in SENSORS if s[0] == code)
        dist = distance_to_line(sensor[4], sensor[3], HYDRO)
        if dist > 40:
            raise SystemExit(f"{code} est à {dist:.0f} m de l'oued")
    bou = next(s for s in SENSORS if s[0] == "CSB-BOU-01")
    if distance_to_line(bou[4], bou[3], HYDRO) < 900:
        raise SystemExit("Bouskoura est trop proche du couloir")
    if any(point_in_ring(bou[4], bou[3], zone["ring"]) for zone in ZONES):
        raise SystemExit("Bouskoura devrait être disjoint des arrondissements")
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

\copy import_sensors (code, name, profile, latitude, longitude, installed_on) FROM 'data/sensors.csv' WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')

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
    'Zone tampon de 400 m autour du tracé OpenStreetMap de l''oued Bouskoura. Construite avec ST_Buffer en UTM 29N, puis reprojetée en WGS84.',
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
        "-- Raster continu de susceptibilité. Fort le long de l'oued Bouskoura réel",
        "-- et sur le port, faible sur les plateaux. Tuiles PostGIS, SRID 32629, 250 m.",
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
    load_reference()
    verify()
    write_csv()
    write_geojson()
    write_city_sql()
    write_zones_sql()
    write_raster_sql()
    print("Données de référence écrites.")


if __name__ == "__main__":
    main()
