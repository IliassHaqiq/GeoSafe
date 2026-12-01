-- Généré par db/generate_reference_data.py
-- Polygones saisis en WKT. Le couloir de l'oued est une ligne
-- dont la zone critique est le ST_Buffer de 400 m en EPSG:32629.

INSERT INTO risk_zones (name, city_id, risk_level, description, geom, geom_utm)
SELECT
    'Port et Médina',
    c.id,
    'critical',
    'Bas quartier portuaire simulé, exposé aux remontées d''eau.',
    ST_GeomFromText('POLYGON((-7.63 33.588, -7.575 33.59, -7.572 33.612, -7.628 33.61, -7.63 33.588))', 4326),
    ST_Transform(ST_GeomFromText('POLYGON((-7.63 33.588, -7.575 33.59, -7.572 33.612, -7.628 33.61, -7.63 33.588))', 4326), 32629)
FROM cities c
WHERE c.code = 'CASABLANCA';

INSERT INTO risk_zones (name, city_id, risk_level, description, geom, geom_utm)
SELECT
    'Aïn Sebaâ — Sidi Moumen',
    c.id,
    'high',
    'Secteur est simulé, ruissellement urbain et points bas.',
    ST_GeomFromText('POLYGON((-7.57 33.575, -7.515 33.578, -7.51 33.63, -7.568 33.628, -7.57 33.575))', 4326),
    ST_Transform(ST_GeomFromText('POLYGON((-7.57 33.575, -7.515 33.578, -7.51 33.63, -7.568 33.628, -7.57 33.575))', 4326), 32629)
FROM cities c
WHERE c.code = 'CASABLANCA';

INSERT INTO risk_zones (name, city_id, risk_level, description, geom, geom_utm)
SELECT
    'Sidi Bernoussi',
    c.id,
    'high',
    'Zone industrielle simulée au nord-est.',
    ST_GeomFromText('POLYGON((-7.515 33.6, -7.465 33.602, -7.462 33.65, -7.512 33.648, -7.515 33.6))', 4326),
    ST_Transform(ST_GeomFromText('POLYGON((-7.515 33.6, -7.465 33.602, -7.462 33.65, -7.512 33.648, -7.515 33.6))', 4326), 32629)
FROM cities c
WHERE c.code = 'CASABLANCA';

INSERT INTO risk_zones (name, city_id, risk_level, description, geom, geom_utm)
SELECT
    'Aïn Diab — Corniche',
    c.id,
    'medium',
    'Façade atlantique simulée, ruissellement de la corniche.',
    ST_GeomFromText('POLYGON((-7.705 33.568, -7.655 33.57, -7.652 33.608, -7.702 33.606, -7.705 33.568))', 4326),
    ST_Transform(ST_GeomFromText('POLYGON((-7.705 33.568, -7.655 33.57, -7.652 33.608, -7.702 33.606, -7.705 33.568))', 4326), 32629)
FROM cities c
WHERE c.code = 'CASABLANCA';

INSERT INTO risk_zones (name, city_id, risk_level, description, geom, geom_utm)
SELECT
    'Hay Hassani',
    c.id,
    'medium',
    'Quartier sud-ouest simulé, sensibilité moyenne.',
    ST_GeomFromText('POLYGON((-7.705 33.535, -7.655 33.538, -7.652 33.572, -7.702 33.57, -7.705 33.535))', 4326),
    ST_Transform(ST_GeomFromText('POLYGON((-7.705 33.535, -7.655 33.538, -7.652 33.572, -7.702 33.57, -7.705 33.535))', 4326), 32629)
FROM cities c
WHERE c.code = 'CASABLANCA';

INSERT INTO risk_zones (name, city_id, risk_level, description, geom, geom_utm)
SELECT
    'Anfa — Maarif',
    c.id,
    'low',
    'Plateau urbain simulé, aléa plus faible dans ce prototype.',
    ST_GeomFromText('POLYGON((-7.655 33.562, -7.632 33.564, -7.63 33.598, -7.653 33.596, -7.655 33.562))', 4326),
    ST_Transform(ST_GeomFromText('POLYGON((-7.655 33.562, -7.632 33.564, -7.63 33.598, -7.653 33.596, -7.655 33.562))', 4326), 32629)
FROM cities c
WHERE c.code = 'CASABLANCA';

INSERT INTO hydrography (name, watercourse_type, geom, geom_utm)
VALUES (
    'Oued Bouskoura',
    'oued',
    ST_GeomFromText('LINESTRING(-7.64 33.51, -7.625 33.54, -7.6 33.57, -7.598 33.6)', 4326),
    ST_Transform(ST_GeomFromText('LINESTRING(-7.64 33.51, -7.625 33.54, -7.6 33.57, -7.598 33.6)', 4326), 32629)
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
