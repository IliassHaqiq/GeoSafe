-- Requêtes à lancer dans psql ou dans le gestionnaire de bases de QGIS.
-- \c geosafe

-- Systèmes de référence choisis
SELECT * FROM spatial_reference_choice;

-- Topologie : capteur dans l'intérieur d'une zone
SELECT sensor_code, sensor_name, zone_name, risk_level
FROM v_sensors_within_zones
ORDER BY sensor_code;

-- Le capteur limite est proche sans être dedans
SELECT
    ST_Within(s.geom, z.geom) AS within_zone,
    ST_Intersects(s.geom, z.geom) AS intersects_zone,
    ST_DWithin(s.geom_utm, z.geom_utm, 300) AS within_300m,
    ROUND(ST_Distance(s.geom_utm, z.geom_utm)::numeric, 1) AS distance_m
FROM sensors s
JOIN risk_zones z ON z.name = 'Port et Médina'
WHERE s.code = 'CSB-EXT-01';

-- Métrique en mètres, jamais en degrés
SELECT name, risk_level,
       ROUND(ST_Area(geom_utm)::numeric, 0) AS area_m2,
       ROUND(ST_Perimeter(geom_utm)::numeric, 0) AS perimeter_m
FROM risk_zones
ORDER BY area_m2 DESC;

SELECT name, ROUND(ST_Length(geom_utm)::numeric, 0) AS length_m
FROM hydrography;

-- La zone critique du couloir est le tampon de la ligne
SELECT ST_Within(s.geom, z.geom) AS dans_le_tampon
FROM sensors s
JOIN risk_zones z ON z.name = 'Couloir de l''oued Bouskoura'
WHERE s.code = 'CSB-OUD-01';

-- Raster continu au droit de chaque capteur
SELECT code, name, susceptibility
FROM v_raster_at_sensors
ORDER BY susceptibility DESC;

-- Rectangle englobant minimal, base de l'index R-tree
SELECT id, name, ST_AsText(geom) AS mbr_wkt
FROM v_mbr_risk_zones;

-- Voisinage KNN. L'opérateur <-> s'appuie sur l'index GiST.
SELECT o.code,
       ROUND(ST_Distance(o.geom_utm, s.geom_utm)::numeric, 1) AS distance_m
FROM sensors s
JOIN sensors o ON o.id <> s.id
WHERE s.code = 'CSB-PORT-01'
ORDER BY o.geom <-> s.geom
LIMIT 3;

-- Plan d'une requête qui peut utiliser l'index
EXPLAIN
SELECT s.code
FROM sensors s
JOIN risk_zones z ON ST_Intersects(s.geom, z.geom);

-- Comparaison chiffrée, sur le jeu synthétique
SELECT query_name, with_gist, ROUND(elapsed_ms::numeric, 1) AS elapsed_ms
FROM benchmark_runs
ORDER BY id;
