-- Vues d'analyse. QGIS et l'API lisent ces relations déjà calculées.

CREATE VIEW v_zone_metrics AS
SELECT
    z.id,
    z.name,
    z.risk_level,
    c.name AS city_name,
    ROUND(ST_Area(z.geom_utm)::numeric, 0) AS area_m2,
    ROUND(ST_Perimeter(z.geom_utm)::numeric, 0) AS perimeter_m,
    z.geom
FROM risk_zones z
JOIN cities c ON c.id = z.city_id;

CREATE VIEW v_hydro_metrics AS
SELECT
    h.id,
    h.name,
    h.watercourse_type,
    ROUND(ST_Length(h.geom_utm)::numeric, 0) AS length_m,
    h.geom
FROM hydrography h;

CREATE VIEW v_sensors_within_zones AS
SELECT
    s.id * 1000 + z.id AS id,
    s.id AS sensor_id,
    s.code AS sensor_code,
    s.name AS sensor_name,
    z.id AS zone_id,
    z.name AS zone_name,
    z.risk_level,
    ST_Within(s.geom, z.geom) AS is_within,
    ST_Contains(z.geom, s.geom) AS zone_contains_sensor,
    s.geom
FROM sensors s
JOIN risk_zones z ON ST_Within(s.geom, z.geom);

CREATE VIEW v_mbr_risk_zones AS
SELECT
    z.id,
    z.name,
    z.risk_level,
    ST_Envelope(z.geom) AS geom
FROM risk_zones z;

CREATE VIEW v_raster_at_sensors AS
SELECT DISTINCT ON (s.id)
    s.id,
    s.code,
    s.name,
    ROUND(ST_Value(f.rast, s.geom_utm, TRUE)::numeric, 3) AS susceptibility,
    s.geom
FROM sensors s
JOIN flood_susceptibility f ON ST_Intersects(f.rast, s.geom_utm)
ORDER BY s.id, f.tile_col, f.tile_row;

CREATE VIEW v_alerts_open AS
SELECT
    a.id,
    a.level,
    a.reason,
    a.status,
    a.created_at,
    a.rainfall_mm,
    a.water_level_m,
    a.susceptibility,
    s.code AS sensor_code,
    s.name AS sensor_name,
    z.name AS zone_name,
    z.risk_level,
    a.geom
FROM alerts a
JOIN sensors s ON s.id = a.sensor_id
JOIN risk_zones z ON z.id = a.risk_zone_id
WHERE a.status = 'open';

CREATE VIEW v_sensors_latest AS
SELECT
    s.id,
    s.code,
    s.name,
    s.profile,
    s.installed_on,
    m.recorded_at,
    m.rainfall_mm,
    m.water_level_m,
    m.susceptibility,
    s.geom
FROM sensors s
LEFT JOIN LATERAL (
    SELECT recorded_at, rainfall_mm, water_level_m, susceptibility
    FROM measurements
    WHERE sensor_id = s.id
    ORDER BY recorded_at DESC
    LIMIT 1
) m ON TRUE;
