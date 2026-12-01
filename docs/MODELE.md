# Modèle spatial

Les stéréotypes reprennent le cours : une `FeatureType` est une entité située, un `GeometryProperty` est sa géométrie, une `SpatialRelationship` se calcule et ne se stocke pas comme une clé étrangère.

```mermaid
classDiagram
    class City {
        <<FeatureType>>
        +name
        +code
        +geom Polygon 4326
        +geom_utm Polygon 32629
    }
    class Sensor {
        <<FeatureType>>
        +code
        +name
        +profile
        +geom Point 4326
        +geom_utm Point 32629
    }
    class Hydrography {
        <<FeatureType>>
        +name
        +geom LineString 4326
        +geom_utm LineString 32629
    }
    class RiskZone {
        <<FeatureType>>
        +name
        +risk_level
        +geom Polygon 4326
        +geom_utm Polygon 32629
    }
    class Measurement {
        <<FeatureType>>
        +rainfall_mm
        +water_level_m
        +susceptibility
        +geom Point 4326
        +recorded_at
    }
    class Alert {
        +level
        +reason
        +status
        +geom Point 4326
    }
    class FloodSusceptibility {
        <<Raster>>
        +rast 32629
        +tile_col
        +tile_row
    }

    City "1" --> "*" Sensor : contient logiquement
    City "1" --> "*" RiskZone : contient logiquement
    Sensor "1" --> "*" Measurement
    Sensor "1" --> "*" Alert
    RiskZone "1" --> "*" Alert
    Measurement "1" --> "0..1" Alert
    Sensor ..> RiskZone : ST_Within / ST_DWithin
    Hydrography ..> RiskZone : ST_Buffer 400 m
    Sensor ..> FloodSusceptibility : ST_Value
```

`Measurement` est partitionnée par mois. La clé étrangère depuis `Alert` inclut `recorded_at`, parce que la clé d'une table partitionnée contient la clé de partition.

Le couloir de l'oued n'est pas dessiné à la main : c'est `ST_Buffer(geom_utm, 400)`.
