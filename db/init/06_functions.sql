-- Ingestion et règles d'alerte.
-- Toute la décision spatiale reste dans PostGIS. Python ne refait pas ST_Within.

CREATE OR REPLACE FUNCTION ensure_measurement_partition(p_ts TIMESTAMPTZ)
RETURNS VOID
LANGUAGE plpgsql
AS $$
DECLARE
    v_start DATE := date_trunc('month', p_ts)::date;
    v_end DATE := (date_trunc('month', p_ts) + INTERVAL '1 month')::date;
    v_name TEXT := 'measurements_' || to_char(p_ts AT TIME ZONE 'UTC', 'YYYY_MM');
BEGIN
    IF EXISTS (SELECT 1 FROM pg_class WHERE relname = v_name) THEN
        RETURN;
    END IF;
    EXECUTE format(
        'CREATE TABLE %I PARTITION OF measurements FOR VALUES FROM (%L) TO (%L)',
        v_name, v_start, v_end
    );
END;
$$;

CREATE OR REPLACE FUNCTION ingest_measurement(
    p_event_id UUID,
    p_sensor_code TEXT,
    p_recorded_at TIMESTAMPTZ,
    p_rainfall DOUBLE PRECISION,
    p_water DOUBLE PRECISION,
    p_longitude DOUBLE PRECISION,
    p_latitude DOUBLE PRECISION
)
RETURNS TABLE (
    measurement_id BIGINT,
    alert_id INTEGER,
    alert_level TEXT,
    alert_created BOOLEAN
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_sensor_id INTEGER;
    v_geom GEOMETRY(Point, 4326);
    v_utm GEOMETRY(Point, 32629);
    v_susc DOUBLE PRECISION;
    v_mid BIGINT;
    v_zone_id INTEGER;
    v_level TEXT;
    v_reason TEXT;
    v_aid INTEGER;
    v_existing INTEGER;
    v_created BOOLEAN := FALSE;
BEGIN
    IF p_rainfall < 0 OR p_rainfall > 500 OR p_water < 0 OR p_water > 20 THEN
        RAISE EXCEPTION 'Mesure hors plage de simulation' USING ERRCODE = '22023';
    END IF;
    IF p_latitude NOT BETWEEN 33.40 AND 33.80 OR p_longitude NOT BETWEEN -7.90 AND -7.30 THEN
        RAISE EXCEPTION 'Coordonnées hors emprise de Casablanca' USING ERRCODE = '22023';
    END IF;

    SELECT s.id INTO v_sensor_id FROM sensors s WHERE s.code = p_sensor_code;
    IF v_sensor_id IS NULL THEN
        RAISE EXCEPTION 'Capteur inconnu : %', p_sensor_code USING ERRCODE = '22023';
    END IF;

    -- Même enchaînement que le chargement CSV du cours.
    v_geom := ST_SetSRID(ST_MakePoint(p_longitude, p_latitude), 4326);
    v_utm := ST_Transform(v_geom, 32629);
    PERFORM ensure_measurement_partition(p_recorded_at);

    SELECT ST_Value(f.rast, v_utm, TRUE)
      INTO v_susc
    FROM flood_susceptibility f
    WHERE ST_Intersects(f.rast, v_utm)
    ORDER BY f.tile_col, f.tile_row
    LIMIT 1;

    IF v_susc IS NULL THEN
        v_susc := 0;
    END IF;

    INSERT INTO measurements (
        event_id, sensor_id, recorded_at, rainfall_mm, water_level_m,
        susceptibility, geom, geom_utm
    ) VALUES (
        p_event_id, v_sensor_id, p_recorded_at, p_rainfall, p_water,
        v_susc, v_geom, v_utm
    )
    RETURNING id INTO v_mid;

    -- Grave : intérieur d'une zone critique, pluie et niveau d'eau ensemble.
    SELECT z.id, 'severe',
           format(
               $f$Dans la zone critique « %s » : %s mm de pluie et %s m d'eau.$f$,
               z.name,
               to_char(p_rainfall, 'FM999990.0'),
               to_char(p_water, 'FM999990.00')
           )
      INTO v_zone_id, v_level, v_reason
    FROM risk_zones z
    WHERE z.risk_level = 'critical'
      AND ST_Within(v_geom, z.geom)
      AND p_rainfall >= 35
      AND p_water >= 1.8
    ORDER BY ST_Area(z.geom_utm)
    LIMIT 1;

    -- Alerte : intérieur d'une zone élevée ou critique, un seul seuil suffit.
    IF v_level IS NULL THEN
        SELECT z.id, 'warning',
               format(
                   $f$Dans la zone %s « %s ». Susceptibilité raster %s.$f$,
                   CASE z.risk_level
                       WHEN 'critical' THEN 'critique'
                       WHEN 'high' THEN 'élevée'
                       WHEN 'medium' THEN 'moyenne'
                       ELSE 'faible'
                   END,
                   z.name,
                   to_char(v_susc, 'FM990.00')
               )
          INTO v_zone_id, v_level, v_reason
        FROM risk_zones z
        WHERE z.risk_level IN ('high', 'critical')
          AND ST_Within(v_geom, z.geom)
          AND (
                p_rainfall >= 20
                OR p_water >= 1.2
                OR (v_susc >= 0.80 AND p_rainfall >= 8)
            )
        ORDER BY CASE z.risk_level WHEN 'critical' THEN 0 ELSE 1 END, ST_Area(z.geom_utm)
        LIMIT 1;
    END IF;

    -- Veille : proximité métrique, ou zone moyenne très arrosée.
    IF v_level IS NULL THEN
        SELECT z.id, 'watch',
               CASE
                   WHEN ST_Within(v_geom, z.geom) THEN format(
                       $f$Dans la zone %s « %s ».$f$,
                       CASE z.risk_level
                           WHEN 'medium' THEN 'moyenne'
                           WHEN 'high' THEN 'élevée'
                           WHEN 'critical' THEN 'critique'
                           ELSE 'faible'
                       END,
                       z.name
                   )
                   ELSE format(
                       $f$À %s m de la zone %s « %s ».$f$,
                       to_char(ST_Distance(v_utm, z.geom_utm), 'FM999990'),
                       CASE z.risk_level
                           WHEN 'critical' THEN 'critique'
                           WHEN 'high' THEN 'élevée'
                           ELSE z.risk_level
                       END,
                       z.name
                   )
               END
          INTO v_zone_id, v_level, v_reason
        FROM risk_zones z
        WHERE (
                z.risk_level IN ('high', 'critical')
                AND ST_DWithin(v_utm, z.geom_utm, 300)
                AND p_rainfall >= 15
            )
            OR (
                z.risk_level = 'medium'
                AND ST_Within(v_geom, z.geom)
                AND p_rainfall >= 30
            )
        ORDER BY ST_Distance(v_utm, z.geom_utm)
        LIMIT 1;
    END IF;

    IF v_level IS NOT NULL THEN
        SELECT a.id
          INTO v_existing
        FROM alerts a
        WHERE a.sensor_id = v_sensor_id
          AND a.level = v_level
          AND a.status = 'open'
          AND a.created_at > now() - INTERVAL '10 minutes'
        LIMIT 1;

        IF v_existing IS NULL THEN
            INSERT INTO alerts (
                sensor_id, measurement_id, measurement_at, risk_zone_id, level, reason,
                rainfall_mm, water_level_m, susceptibility, geom, geom_utm
            ) VALUES (
                v_sensor_id, v_mid, p_recorded_at, v_zone_id, v_level, v_reason,
                p_rainfall, p_water, v_susc, v_geom, v_utm
            )
            RETURNING id INTO v_aid;
            v_created := TRUE;
        ELSE
            v_aid := v_existing;
            v_created := FALSE;
        END IF;
    END IF;

    measurement_id := v_mid;
    alert_id := v_aid;
    alert_level := v_level;
    alert_created := v_created;
    RETURN NEXT;
END;
$$;

COMMENT ON FUNCTION ingest_measurement IS
    'Enregistre une mesure, échantillonne le raster avec ST_Value, puis applique ST_Within et ST_DWithin.';
