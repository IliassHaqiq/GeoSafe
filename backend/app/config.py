import os


class Settings:
    database_url = os.environ.get(
        "DATABASE_URL",
        "postgresql://postgres:admin@localhost:5433/geosafe",
    )
    kafka_bootstrap = os.environ.get("KAFKA_BOOTSTRAP", "kafka:19092")
    kafka_topic = os.environ.get("KAFKA_TOPIC", "sensor-measurements")
    kafka_group = os.environ.get("KAFKA_GROUP", "geosafe-postgis")


settings = Settings()
