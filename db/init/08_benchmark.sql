-- Comparaison avec et sans index GiST.
-- Les 25 000 points et les 40 zones tampons ne sont créés qu'au premier appel.

CREATE TABLE benchmark_runs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id UUID NOT NULL,
    query_name TEXT NOT NULL,
    with_gist BOOLEAN NOT NULL,
    elapsed_ms DOUBLE PRECISION NOT NULL,
    row_count BIGINT,
    plan TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION benchmark_explain(p_sql TEXT)
RETURNS TEXT
LANGUAGE plpgsql
AS $$
DECLARE
    v_cur REFCURSOR;
    v_line TEXT;
    v_plan TEXT := '';
BEGIN
    OPEN v_cur FOR EXECUTE 'EXPLAIN ' || p_sql;
    LOOP
        FETCH v_cur INTO v_line;
        EXIT WHEN NOT FOUND;
        v_plan := v_plan || v_line || E'\n';
    END LOOP;
    CLOSE v_cur;
    RETURN v_plan;
END;
$$;

CREATE OR REPLACE FUNCTION run_gist_benchmark()
RETURNS SETOF benchmark_runs
LANGUAGE plpgsql
AS $$
DECLARE
    v_run UUID := gen_random_uuid();
    v_sql TEXT;
    v_name TEXT;
    v_with BOOLEAN;
    v_ms DOUBLE PRECISION;
    v_count BIGINT;
    v_plan TEXT;
    v_started TIMESTAMPTZ;
BEGIN
    IF NOT pg_try_advisory_lock(426426) THEN
        RAISE EXCEPTION 'Un benchmark est déjà en cours';
    END IF;

    PERFORM set_config('jit', 'off', TRUE);
    PERFORM set_config('max_parallel_workers_per_gather', '0', TRUE);

    CREATE TABLE IF NOT EXISTS bench_points (
        id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        geom GEOMETRY(Point, 4326) NOT NULL,
        geom_utm GEOMETRY(Point, 32629) NOT NULL
    );
    CREATE TABLE IF NOT EXISTS bench_zones (
        id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        geom GEOMETRY(Polygon, 4326) NOT NULL,
        geom_utm GEOMETRY(Polygon, 32629) NOT NULL
    );

    IF (SELECT COUNT(*) FROM bench_points) = 0 THEN
        PERFORM setseed(0.426);
        INSERT INTO bench_points (geom, geom_utm)
        SELECT p.geom, ST_Transform(p.geom, 32629)
        FROM (
            SELECT ST_SetSRID(
                ST_MakePoint(-7.72 + random() * 0.27, 33.49 + random() * 0.18),
                4326
            ) AS geom
            FROM generate_series(1, 25000)
        ) p;

        INSERT INTO bench_zones (geom, geom_utm)
        SELECT ST_Transform(u.geom_utm, 4326), u.geom_utm
        FROM (
            SELECT ST_Buffer(
                ST_Transform(
                    ST_SetSRID(ST_MakePoint(-7.72 + random() * 0.27, 33.49 + random() * 0.18), 4326),
                    32629
                ),
                350
            ) AS geom_utm
            FROM generate_series(1, 40)
        ) u;
        ANALYZE bench_points;
        ANALYZE bench_zones;
    END IF;

    DROP INDEX IF EXISTS bench_points_geom_gist;
    DROP INDEX IF EXISTS bench_points_utm_gist;
    DROP INDEX IF EXISTS bench_zones_utm_gist;

    FOREACH v_with IN ARRAY ARRAY[FALSE, TRUE]
    LOOP
        IF v_with THEN
            CREATE INDEX bench_points_utm_gist ON bench_points USING GIST (geom_utm);
            CREATE INDEX bench_zones_utm_gist ON bench_zones USING GIST (geom_utm);
            CREATE INDEX bench_points_geom_gist ON bench_points USING GIST (geom);
            ANALYZE bench_points;
            ANALYZE bench_zones;
        END IF;

        FOREACH v_name IN ARRAY ARRAY['ST_Intersects', 'KNN']
        LOOP
            IF v_name = 'ST_Intersects' THEN
                v_sql := 'SELECT COUNT(*) FROM bench_points p JOIN bench_zones z ON ST_Intersects(p.geom_utm, z.geom_utm)';
            ELSE
                v_sql := 'SELECT id FROM bench_points ORDER BY geom <-> ST_SetSRID(ST_MakePoint(-7.60, 33.59), 4326) LIMIT 5';
            END IF;

            IF v_name = 'ST_Intersects' THEN
                EXECUTE v_sql INTO v_count;
                v_started := clock_timestamp();
                EXECUTE v_sql INTO v_count;
            ELSE
                EXECUTE 'SELECT COUNT(*) FROM (' || v_sql || ') q' INTO v_count;
                v_started := clock_timestamp();
                EXECUTE 'SELECT COUNT(*) FROM (' || v_sql || ') q' INTO v_count;
            END IF;
            v_ms := EXTRACT(EPOCH FROM (clock_timestamp() - v_started)) * 1000;
            v_plan := benchmark_explain(v_sql);

            INSERT INTO benchmark_runs (run_id, query_name, with_gist, elapsed_ms, row_count, plan)
            VALUES (v_run, v_name, v_with, v_ms, v_count, v_plan);
        END LOOP;
    END LOOP;

    PERFORM pg_advisory_unlock(426426);
    RETURN QUERY
        SELECT * FROM benchmark_runs WHERE run_id = v_run ORDER BY id;
EXCEPTION
    WHEN OTHERS THEN
        PERFORM pg_advisory_unlock(426426);
        RAISE;
END;
$$;

COMMENT ON FUNCTION run_gist_benchmark IS
    'Mesure ST_Intersects et le voisinage KNN (<->) avant puis après création des index GiST.';
