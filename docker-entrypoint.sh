#!/bin/sh
set -eu

if [ "$(id -u)" = "0" ]; then
    mkdir -p /app/storage
    chown -R app:app /app/storage
    app_uid="$(id -u app)"
    app_gid="$(id -g app)"
    exec setpriv --reuid="$app_uid" --regid="$app_gid" --init-groups "$@"
fi

exec "$@"
