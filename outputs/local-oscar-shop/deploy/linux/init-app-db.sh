#!/bin/bash
set -o errexit
set -o pipefail
set -o nounset
# Official postgres entrypoint calls this ONLY for a brand-new data volume.
# The web/worker login is deliberately not the postgres bootstrap superuser.
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set=app_password="$APP_DATABASE_PASSWORD" <<'SQL'
CREATE ROLE dayform LOGIN PASSWORD :'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE DATABASE dayform OWNER dayform;
SQL
