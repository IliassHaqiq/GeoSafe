# Recrée la base geosafe dans le PostgreSQL local (pgAdmin, port 5433).
$ErrorActionPreference = "Stop"
$env:PGPASSWORD = "admin"
$env:PGCLIENTENCODING = "UTF8"

$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$psql = "C:\Program Files\PostgreSQL\18\bin\psql.exe"
Set-Location $root

& $psql -h localhost -p 5433 -U postgres -d postgres -v ON_ERROR_STOP=1 -c @"
SELECT pg_terminate_backend(pid)
FROM pg_stat_activity
WHERE datname = 'geosafe' AND pid <> pg_backend_pid();
"@
& $psql -h localhost -p 5433 -U postgres -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS geosafe;"
& $psql -h localhost -p 5433 -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE geosafe;"
& $psql -h localhost -p 5433 -U postgres -d geosafe -v ON_ERROR_STOP=1 -c "ALTER DATABASE geosafe SET timezone TO 'UTC';"

Get-ChildItem (Join-Path $root "db\init\*.sql") | Sort-Object Name | ForEach-Object {
    Write-Host ">> $($_.Name)"
    & $psql -h localhost -p 5433 -U postgres -d geosafe -v ON_ERROR_STOP=1 -f $_.FullName
    if ($LASTEXITCODE -ne 0) { throw "Échec de $($_.Name)" }
}

Write-Host "Base geosafe prête sur localhost:5433 (utilisateur postgres)."
