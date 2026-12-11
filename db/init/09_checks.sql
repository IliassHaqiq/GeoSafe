-- Contrôles d'intégrité spatiale exécutés au premier démarrage.
-- Si une assertion échoue, le conteneur s'arrête : le jeu de simulation est incohérent.

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM sensors s
        JOIN cities c ON c.code = 'CASABLANCA'
        WHERE s.code <> 'CSB-BOU-01'
          AND NOT ST_Within(s.geom, c.geom)
    ) THEN
        RAISE EXCEPTION 'Un capteur de Casablanca est hors de la commune (ST_Within).';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM sensors s
        JOIN cities c ON c.code = 'CASABLANCA'
        WHERE s.code = 'CSB-BOU-01'
          AND ST_Within(s.geom, c.geom)
    ) THEN
        RAISE EXCEPTION 'Bouskoura est une commune distincte : le témoin doit rester dehors.';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM sensors s
        JOIN risk_zones z ON ST_Within(s.geom, z.geom)
        WHERE s.code = 'CSB-MED-01' AND z.name = 'Sidi Belyout'
    ) THEN
        RAISE EXCEPTION 'CSB-MED-01 devrait être dans Sidi Belyout.';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM sensors s
        JOIN risk_zones z ON ST_Within(s.geom, z.geom)
        WHERE s.code = 'CSB-OUD-01' AND z.name = 'Couloir de l''oued Bouskoura'
    ) THEN
        RAISE EXCEPTION 'CSB-OUD-01 devrait être dans le tampon de l''oued (ST_Buffer + ST_Within).';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM sensors s
        JOIN risk_zones z ON ST_Within(s.geom, z.geom)
        WHERE s.code = 'CSB-EXT-01' AND z.name = 'Sidi Belyout'
    ) THEN
        RAISE EXCEPTION 'CSB-EXT-01 devrait être hors de Sidi Belyout.';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM sensors s
        JOIN risk_zones z ON z.name = 'Sidi Belyout'
        WHERE s.code = 'CSB-EXT-01'
          AND ST_DWithin(s.geom_utm, z.geom_utm, 300)
          AND NOT ST_Within(s.geom, z.geom)
    ) THEN
        RAISE EXCEPTION 'CSB-EXT-01 devrait illustrer ST_DWithin sans ST_Within.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM sensors s
        JOIN risk_zones z ON ST_Intersects(s.geom, z.geom)
        WHERE s.code = 'CSB-BOU-01'
    ) THEN
        RAISE EXCEPTION 'CSB-BOU-01 devrait être disjoint des zones (ST_Disjoint).';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM sensors s
        WHERE NOT EXISTS (
            SELECT 1
            FROM flood_susceptibility f
            WHERE ST_Intersects(f.rast, s.geom_utm)
              AND ST_Value(f.rast, s.geom_utm, TRUE) IS NOT NULL
        )
    ) THEN
        RAISE EXCEPTION 'Un capteur n''est pas couvert par le raster de susceptibilité.';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM hydrography WHERE ST_Length(geom_utm) > 1000
    ) THEN
        RAISE EXCEPTION 'La ligne d''oued devrait mesurer plus d''un kilomètre en UTM 29N.';
    END IF;
END $$;
