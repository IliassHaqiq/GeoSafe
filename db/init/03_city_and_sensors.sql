-- Généré par db/generate_reference_data.py
-- Ville en WKT (4326) puis colonne métrique 32629.
-- Capteurs : staging CSV, ST_MakePoint, ST_SetSRID, ST_Transform.

INSERT INTO cities (name, code, geom, geom_utm)
VALUES (
    'Casablanca',
    'CASABLANCA',
    ST_GeomFromText('POLYGON((-7.735 33.545, -7.71 33.49, -7.56 33.485, -7.45 33.52, -7.455 33.655, -7.62 33.675, -7.735 33.62, -7.735 33.545))', 4326),
    ST_Transform(ST_GeomFromText('POLYGON((-7.735 33.545, -7.71 33.49, -7.56 33.485, -7.45 33.52, -7.455 33.655, -7.62 33.675, -7.735 33.62, -7.735 33.545))', 4326), 32629)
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
