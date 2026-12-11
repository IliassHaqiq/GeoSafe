# GeoSafe Maroc

Prototype de surveillance des risques d'inondation à Casablanca. Une mesure simulée part d'un capteur, traverse Kafka, est enregistrée dans PostGIS, passe par une requête spatiale, puis apparaît comme alerte sur la carte.

Les mesures, les seuils et les zones sont des **données de simulation**. GeoSafe n'est pas un système officiel de prévention.

## Pourquoi cette stack

Le sujet impose déjà les briques. Le cours dit comment les utiliser, et surtout quels choix géographiques évitent des calculs faux.

| Brique | Rôle dans GeoSafe | Pourquoi celle-ci |
| --- | --- | --- |
| PostgreSQL + PostGIS | Stockage, raster, requêtes `ST_*`, index GiST | C'est le SGBD spatial du cours. Le type `GEOMETRY`, le WKT/WKB, les relations topologiques et les index R-tree y sont natifs. |
| PostGIS Raster | Susceptibilité d'inondation continue | Le cours distingue le vecteur (objets nets) du raster (phénomène continu). La pluie et la susceptibilité sont continues : un pixel, une valeur. |
| Apache Kafka | Topic `sensor-measurements` | Le cours décrit les flux de capteurs comme une alimentation continue, distincte du chargement par lots. Kafka découple le simulateur du traitement. |
| Python + FastAPI | Consommateur et API | Le consommateur ne recalcule pas la topologie : il appelle `ingest_measurement()`. FastAPI publie le GeoJSON et la documentation OpenAPI. |
| React + TypeScript + Leaflet | Carte et tableau de bord | Leaflet consomme du GeoJSON en WGS84, le même SRID que le GPS. TypeScript garde le contrat de l'API explicite. |
| QGIS | Vérification SIG | Le cours sépare la carte web de l'atelier SIG. QGIS ouvre les mêmes tables et les mêmes vues. |
| Docker | Un seul environnement | Kafka, l'API, le producteur et le site démarrent ensemble. PostgreSQL reste celui du PC (pgAdmin, port 5433). |

Deux outils du plan de cours ne sont pas déployés, volontairement.

- **MongoDB / GeoJSON** est l'autre SGBD cité en introduction. Le sujet et les travaux pratiques (SQL spatial, GiST, raster) sont ceux de PostGIS.
- **Apache Sedona** sert quand le volume dépasse ce qu'une machine PostGIS peut calculer, au-delà d'une dizaine de millions de lignes. Sedona ne stocke rien. Ici le stockage reste PostGIS, et le partitionnement mensuel des mesures prépare la croissance sans ajouter un cluster Spark qui cacherait la démo.

## Où le cours se retrouve dans le code

| Notion du cours | Où |
| --- | --- |
| `<<FeatureType>>`, géométrie + attributs | `docs/MODELE.md`, `db/init/02_schema.sql` |
| Point, ligne, polygone | capteurs, oued, zones et ville |
| WKT vers WKB via `ST_GeomFromText` | `db/init/04_zones_and_hydro.sql` |
| CSV, `ST_MakePoint`, `ST_SetSRID`, `ST_Transform` | `data/sensors.csv`, `db/init/03_city_and_sensors.sql` |
| Import GeoJSON `ogr2ogr -t_srs` | `scripts/import_geojson.ps1` |
| EPSG:4326 stockage, EPSG:32629 mètres, EPSG:3857 affichage seul | table `spatial_reference_choice` |
| `ST_Within`, `ST_Intersects`, `ST_Contains` | vues et `ingest_measurement` |
| `ST_DWithin`, `ST_Distance`, `ST_Area`, `ST_Length`, `ST_Buffer` | colonnes `geom_utm`, tampon de l'oued |
| Raster tuilé, `ST_MakeEmptyRaster`, `ST_Value` | `db/init/05_raster.sql` |
| Index GiST, MBR, `EXPLAIN`, opérateur `<->` | index du schéma, vue `v_mbr_risk_zones`, `run_gist_benchmark()` |
| Partitionnement | `measurements` par mois |
| Relation logique et relation spatiale | `city_id` est une clé étrangère ; l'appartenance à une zone se calcule |

Casablanca est dans le fuseau **UTM 29N (EPSG:32629)**. Le cours le prend déjà comme exemple métrique, et c'est le fuseau local : les distances en degrés n'auraient pas de sens pour un seuil de 300 m.

## Démarrage

Docker Desktop doit être lancé.

```powershell
cd C:\Users\ilias\Documents\GeoSafe
docker compose up --build
```

Le premier lancement télécharge les images. Compter plusieurs minutes. PostgreSQL n'est pas dans Docker : c'est l'instance du PC, visible dans pgAdmin.

| Service | Adresse |
| --- | --- |
| Carte | http://localhost:8080 |
| API et Swagger | http://localhost:8000/docs |
| PostgreSQL | `localhost:5433`, base `geosafe`, utilisateur `postgres`, mot de passe `admin` |
| Kafka | `localhost:9092` |

Pour rejouer le chargement initial dans cette instance :

```powershell
.\scripts\init_db.ps1
```

Les journaux Kafka restent dans le conteneur. Un volume Docker Desktop empêche le formatage KRaft. Les mesures simulées n'ont pas besoin d'être conservées après un redémarrage du broker.

## Scénario de validation

1. Ouvrir http://localhost:8080. Le producteur publie une mesure toutes les 2,5 secondes.
2. L'onglet **Mesures** se remplit. Le compteur du bandeau augmente.
3. Un capteur en zone critique ou élevée finit par ouvrir une alerte. Elle est sur la carte et dans l'onglet **Alertes**.
4. Cliquer le capteur `Limite Sidi Belyout` (`CSB-EXT-01`) : `ST_Within` de Sidi Belyout est faux, `ST_DWithin` à 300 m est vrai.
5. Cliquer `Bouskoura` : hors de la commune, aucune zone, capteur témoin.
6. L'onglet **GiST** lance la comparaison sur 25 000 points.
7. Dans Swagger, essayer `GET /api/spatial/within`, `GET /api/spatial/dwithin` et `GET /api/spatial/nearest`.

Les contrôles du fichier `db/init/09_checks.sql` échouent le démarrage si le jeu géométrique est incohérent.

## Règles d'alerte simulées

Une seule alerte par mesure, la plus haute. Une alerte déjà ouverte pour le même capteur et le même niveau n'est pas dupliquée pendant 10 minutes.

| Niveau | Condition |
| --- | --- |
| Grave | `ST_Within` d'une zone critique, pluie ≥ 35 mm et niveau d'eau ≥ 1,8 m |
| Alerte | `ST_Within` d'une zone élevée ou critique, et pluie ≥ 20 mm, ou eau ≥ 1,2 m, ou susceptibilité ≥ 0,80 avec au moins 8 mm |
| Veille | à moins de 300 m (UTM) d'une zone élevée ou critique avec pluie ≥ 15 mm, ou `ST_Within` d'une zone moyenne avec pluie ≥ 30 mm |

La susceptibilité vient de `ST_Value` sur le raster continu. Elle est forte le long de l'oued Bouskoura et autour du port, faible sur les plateaux et à l'est. Les polygones restent nécessaires : Aïn Sebaâ — Hay Mohammadi est une zone élevée dont le raster est bas.

## QGIS

Voir `qgis/README.md`.

## Régénérer les géométries

`db/generate_reference_data.py` réécrit le CSV, les GeoJSON et les scripts SQL 03 à 05. Ensuite seulement, relancer `.\scripts\init_db.ps1`.
