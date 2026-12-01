-- GeoSafe Maroc — schéma.
-- Chaque entité géographique porte une géométrie de stockage (EPSG:4326)
-- et une géométrie d'analyse (EPSG:32629, mètres). Les index GiST couvrent les deux.
-- Les relations ville/capteur sont logiques (clés étrangères).
-- L'appartenance d'un capteur à une zone à risque est spatiale : elle se calcule,
-- elle n'est pas stockée.

CREATE TABLE spatial_reference_choice (
    role TEXT PRIMARY KEY,
    srid INTEGER NOT NULL,
    crs_name TEXT NOT NULL,
    rationale TEXT NOT NULL
);

INSERT INTO spatial_reference_choice (role, srid, crs_name, rationale) VALUES
    ('storage', 4326, 'WGS 84', 'Coordonnées GPS des capteurs et fond de carte web. Stockage et interopérabilité.'),
    ('metric', 32629, 'UTM zone 29N', 'Casablanca est dans la zone 29 Nord. Distances, surfaces, tampons et raster en mètres.'),
    ('display', 3857, 'Web Mercator', 'Affichage Leaflet / OSM uniquement. Ce SRID n''est pas stocké.');

CREATE TABLE cities (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL,
    code TEXT NOT NULL UNIQUE,
    geom GEOMETRY(Polygon, 4326) NOT NULL,
    geom_utm GEOMETRY(Polygon, 32629) NOT NULL,
    CONSTRAINT cities_geom_valid CHECK (ST_IsValid(geom))
);

CREATE TABLE import_sensors (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    profile TEXT NOT NULL CHECK (profile IN ('exposed', 'moderate', 'sheltered')),
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    installed_on DATE NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE import_sensors IS
    'Table de staging du CSV. Pas de géométrie : la conversion se fait ensuite avec ST_MakePoint.';

CREATE TABLE sensors (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    city_id INTEGER NOT NULL REFERENCES cities (id),
    profile TEXT NOT NULL CHECK (profile IN ('exposed', 'moderate', 'sheltered')),
    installed_on DATE NOT NULL,
    geom GEOMETRY(Point, 4326) NOT NULL,
    geom_utm GEOMETRY(Point, 32629) NOT NULL,
    CONSTRAINT sensors_geom_valid CHECK (ST_IsValid(geom))
);

CREATE TABLE hydrography (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL,
    watercourse_type TEXT NOT NULL,
    geom GEOMETRY(LineString, 4326) NOT NULL,
    geom_utm GEOMETRY(LineString, 32629) NOT NULL,
    CONSTRAINT hydrography_geom_valid CHECK (ST_IsValid(geom))
);

CREATE TABLE risk_zones (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL,
    city_id INTEGER NOT NULL REFERENCES cities (id),
    risk_level TEXT NOT NULL CHECK (risk_level IN ('low', 'medium', 'high', 'critical')),
    description TEXT NOT NULL,
    geom GEOMETRY(Polygon, 4326) NOT NULL,
    geom_utm GEOMETRY(Polygon, 32629) NOT NULL,
    CONSTRAINT risk_zones_geom_valid CHECK (ST_IsValid(geom))
);

-- Mesures partitionnées par mois : le flux IoT grossit dans le temps,
-- le planificateur peut écarter les mois hors de la requête.
CREATE TABLE measurements (
    id BIGINT GENERATED ALWAYS AS IDENTITY,
    event_id UUID NOT NULL,
    sensor_id INTEGER NOT NULL REFERENCES sensors (id),
    recorded_at TIMESTAMPTZ NOT NULL,
    rainfall_mm DOUBLE PRECISION NOT NULL CHECK (rainfall_mm >= 0 AND rainfall_mm <= 500),
    water_level_m DOUBLE PRECISION NOT NULL CHECK (water_level_m >= 0 AND water_level_m <= 20),
    susceptibility DOUBLE PRECISION,
    geom GEOMETRY(Point, 4326) NOT NULL,
    geom_utm GEOMETRY(Point, 32629) NOT NULL,
    PRIMARY KEY (id, recorded_at),
    UNIQUE (event_id, recorded_at)
) PARTITION BY RANGE (recorded_at);

CREATE TABLE measurements_2026_11 PARTITION OF measurements
    FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');
CREATE TABLE measurements_2026_12 PARTITION OF measurements
    FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');
CREATE TABLE measurements_2027_01 PARTITION OF measurements
    FOR VALUES FROM ('2027-01-01') TO ('2027-02-01');

CREATE TABLE alerts (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sensor_id INTEGER NOT NULL REFERENCES sensors (id),
    measurement_id BIGINT NOT NULL,
    measurement_at TIMESTAMPTZ NOT NULL,
    risk_zone_id INTEGER NOT NULL REFERENCES risk_zones (id),
    level TEXT NOT NULL CHECK (level IN ('watch', 'warning', 'severe')),
    reason TEXT NOT NULL,
    rainfall_mm DOUBLE PRECISION NOT NULL,
    water_level_m DOUBLE PRECISION NOT NULL,
    susceptibility DOUBLE PRECISION,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'acknowledged')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    acknowledged_at TIMESTAMPTZ,
    geom GEOMETRY(Point, 4326) NOT NULL,
    geom_utm GEOMETRY(Point, 32629) NOT NULL,
    FOREIGN KEY (measurement_id, measurement_at) REFERENCES measurements (id, recorded_at)
);

COMMENT ON TABLE alerts IS
    'La clé étrangère vers measurements inclut recorded_at, car la clé primaire d''une table partitionnée doit contenir la clé de partition.';

CREATE TABLE flood_susceptibility (
    rid INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tile_col INTEGER NOT NULL,
    tile_row INTEGER NOT NULL,
    rast RASTER NOT NULL,
    UNIQUE (tile_col, tile_row)
);

COMMENT ON TABLE flood_susceptibility IS
    'Raster continu simulé. Chaque ligne est une tuile. La valeur d''un pixel est une susceptibilité entre 0 et 1.';

CREATE INDEX cities_geom_gist ON cities USING GIST (geom);
CREATE INDEX cities_geom_utm_gist ON cities USING GIST (geom_utm);
CREATE INDEX sensors_geom_gist ON sensors USING GIST (geom);
CREATE INDEX sensors_geom_utm_gist ON sensors USING GIST (geom_utm);
CREATE INDEX sensors_code_btree ON sensors (code);
CREATE INDEX hydrography_geom_gist ON hydrography USING GIST (geom);
CREATE INDEX hydrography_geom_utm_gist ON hydrography USING GIST (geom_utm);
CREATE INDEX risk_zones_geom_gist ON risk_zones USING GIST (geom);
CREATE INDEX risk_zones_geom_utm_gist ON risk_zones USING GIST (geom_utm);
CREATE INDEX measurements_geom_gist ON measurements USING GIST (geom);
CREATE INDEX measurements_geom_utm_gist ON measurements USING GIST (geom_utm);
CREATE INDEX measurements_sensor_time ON measurements (sensor_id, recorded_at DESC);
CREATE INDEX alerts_geom_gist ON alerts USING GIST (geom);
CREATE INDEX alerts_geom_utm_gist ON alerts USING GIST (geom_utm);
CREATE INDEX alerts_open_level ON alerts (status, level, created_at DESC);
