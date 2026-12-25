#!/usr/bin/env bash
set -euo pipefail

DATADIR=/var/lib/mysql
RUN_DIR=/var/run/mysqld
SOCKET="$RUN_DIR/mysqld.sock"
APP_PID=""
MYSQL_PID=""

cleanup() {
  trap - TERM INT EXIT
  if [ -n "$APP_PID" ] && kill -0 "$APP_PID" 2>/dev/null; then
    kill -TERM "$APP_PID" 2>/dev/null || true
  fi
  if [ -n "$MYSQL_PID" ] && kill -0 "$MYSQL_PID" 2>/dev/null; then
    mysqladmin --protocol=socket --socket="$SOCKET" -u root shutdown >/dev/null 2>&1 \
      || kill -TERM "$MYSQL_PID" 2>/dev/null || true
  fi
  wait 2>/dev/null || true
}
trap cleanup TERM INT EXIT

: "${DB_PASSWORD:?DB_PASSWORD is required}"
: "${PORT:=8000}"

mkdir -p "$DATADIR" "$RUN_DIR"
chown -R mysql:mysql "$DATADIR" "$RUN_DIR"

if [ ! -d "$DATADIR/mysql" ]; then
  echo "Initializing MySQL data directory"
  mysqld --no-defaults --initialize-insecure --user=mysql --datadir="$DATADIR"
fi

echo "Starting MySQL"
mysqld --no-defaults --user=mysql --datadir="$DATADIR" \
  --socket="$SOCKET" --pid-file="$RUN_DIR/mysqld.pid" \
  --bind-address=127.0.0.1 --port=3306 --mysqlx=0 \
  --innodb-buffer-pool-size=128M --performance-schema=OFF &
MYSQL_PID=$!

for _ in $(seq 1 60); do
  if mysqladmin --protocol=socket --socket="$SOCKET" -u root ping >/dev/null 2>&1; then
    break
  fi
  if ! kill -0 "$MYSQL_PID" 2>/dev/null; then
    echo "MySQL exited before becoming ready" >&2
    exit 1
  fi
  sleep 1
done
if ! mysqladmin --protocol=socket --socket="$SOCKET" -u root ping >/dev/null 2>&1; then
  echo "MySQL did not become ready" >&2
  exit 1
fi

python - <<'PY'
import os

import pymysql

password = os.environ["DB_PASSWORD"]
connection = pymysql.connect(
    unix_socket="/var/run/mysqld/mysqld.sock", user="root", autocommit=True
)
with connection.cursor() as cur:
    cur.execute(
        "CREATE DATABASE IF NOT EXISTS harbor "
        "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
    )
    for host in ("localhost", "127.0.0.1"):
        cur.execute(
            "CREATE USER IF NOT EXISTS %s@%s IDENTIFIED BY %s",
            ("desk", host, password),
        )
        cur.execute(
            "ALTER USER %s@%s IDENTIFIED BY %s", ("desk", host, password)
        )
        cur.execute("GRANT ALL PRIVILEGES ON harbor.* TO %s@%s", ("desk", host))
    cur.execute("FLUSH PRIVILEGES")
connection.close()
PY

export DB_HOST=127.0.0.1 DB_PORT=3306 DB_NAME=harbor

python -m db.init

STAYS=$(mysql --protocol=socket --socket="$SOCKET" -u root -N -B \
  -e "SELECT COUNT(*) FROM harbor.reservations;")
if [ "$STAYS" = "0" ]; then
  echo "Seeding demonstration data"
  python -m db.seed
else
  echo "Existing seed data found; skipping seed"
fi

echo "Starting Relay on port $PORT"
uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --no-access-log &
APP_PID=$!

wait -n "$APP_PID" "$MYSQL_PID"
