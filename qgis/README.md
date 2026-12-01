# Ouvrir GeoSafe dans QGIS

1. Lancer le projet : `docker compose up --build`.
2. Dans QGIS : **Couche → Ajouter une couche → Ajouter une couche PostGIS**.
3. Nouvelle connexion :
   - Hôte `localhost`
   - Port `5432`
   - Base `geosafe`
   - Utilisateur `geosafe`
   - Mot de passe `geosafe`
   - Cocher « Enregistrer » uniquement sur la machine de démonstration.
4. Charger les couches qui portent une colonne `geom` :
   - `cities`, `sensors`, `hydrography`, `risk_zones`
   - `v_alerts_open`, `v_sensors_within_zones`, `v_mbr_risk_zones`, `v_raster_at_sensors`
5. Le raster `flood_susceptibility` se charge depuis le **Gestionnaire de bases** (PostGIS), colonne `rast`. Le SCR de cette couche est **EPSG:32629**. Les vecteurs stockés sont en **EPSG:4326**. QGIS reprojette à la volée.
6. Les requêtes commentées de `docs/requetes-demo.sql` se collent dans le **Gestionnaire de bases → Fenêtre SQL**.

Le projet n'embarque pas de fichier `.qgs` : une connexion locale dépend du mot de passe de la machine, et les vues ci-dessus sont le contrat stable.
