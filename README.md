# GeoSafe Maroc

Prototype de surveillance des risques d'inondation à Casablanca. Des mesures simulées partent de capteurs, passent par Kafka, sont enregistrées et décidées dans PostGIS, puis apparaissent en direct sur une carte.

La commune et les arrondissements suivent OpenStreetMap. Les niveaux reprennent les axes de crue connus : l'oued Bouskoura à ciel ouvert, la médina et le port, les quartiers bas. Les mesures et les seuils restent ceux du prototype.

## Lancer

Docker Desktop doit être lancé. PostgreSQL est celui du PC, port 5433.

```powershell
docker compose up --build
```

Carte : http://localhost:8080  
API : http://localhost:8000/docs
