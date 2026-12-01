# Import GeoJSON de démonstration, comme dans le cours (ogr2ogr).
# Écrit une table de staging. Ne remplace pas les tables déjà chargées au démarrage.
# Nécessite GDAL (OSGeo4W ou QGIS).

$pg = 'PG:host=localhost port=5432 dbname=geosafe user=geosafe password=geosafe'

ogr2ogr -f PostgreSQL $pg "data/geojson/risk_zones.geojson" `
  -nln import_risk_zones_geojson `
  -overwrite `
  -lco GEOMETRY_NAME=geom `
  -t_srs EPSG:4326

ogr2ogr -f PostgreSQL $pg "data/geojson/hydrography.geojson" `
  -nln import_hydrography_geojson `
  -overwrite `
  -lco GEOMETRY_NAME=geom `
  -t_srs EPSG:32629
