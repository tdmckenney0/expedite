#!/bin/sh
set -e

DB="${EXPEDITE_DB:-/data/expedite.sqlite}"

# Seed the database the first time the container starts with an empty volume.
if [ ! -s "$DB" ]; then
	echo "Initializing database at $DB from expedite.sql"
	rm -f "$DB.tmp"
	sqlite3 "$DB.tmp" < /app/expedite.sql
	mv "$DB.tmp" "$DB"
fi

exec "$@"
