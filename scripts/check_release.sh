#!/usr/bin/env bash
# Run from WSL with the project virtual environment active and local PostgreSQL running.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
export DATABASE_URL="${DATABASE_URL:-postgresql://$(id -un)@/twiggy_dev?host=/var/run/postgresql}"
export GROQ_API_KEY="" TWIGGY_TARGET=local
unset PGSERVICE PGHOSTADDR
python - <<'PY'
import os
import socket
from psycopg import connect
from psycopg.conninfo import conninfo_to_dict

config = conninfo_to_dict(os.environ["DATABASE_URL"])
if (config.get("host") not in {"127.0.0.1", "/var/run/postgresql"}
        or config.get("hostaddr") or config.get("service")):
    raise SystemExit("Use an explicit local test database. Remote targets are disabled.")
for port in (8000, 8001):
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1", port)) == 0:
            raise SystemExit(f"Stop the old server on port {port} before running this check.")
with connect(os.environ["DATABASE_URL"], connect_timeout=5) as conn:
    conn.execute("SELECT last_edit_id FROM carts LIMIT 0")
    conn.execute("SELECT second_id FROM order_confirmations LIMIT 0")
    conn.execute("SELECT state FROM genie_chats LIMIT 0")
    print("Local test database", conn.info.dbname)
PY
python -m scripts.validate_data
bash frontend/run.sh build
tmp=$(mktemp -d)
servers=()
cleanup() {
  for pid in "${servers[@]}"; do
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
  done
  if [[ -s "$tmp/api.log" ]]; then tail -20 "$tmp/api.log" >&2; fi
  rm -f "$tmp/api.log"
  rmdir "$tmp"
}
trap cleanup EXIT
for port in 8000 8001; do
  python -m uvicorn app:app --host 127.0.0.1 --port "$port" --log-level warning >>"$tmp/api.log" 2>&1 &
  pid=$!
  servers+=("$pid")
  ready=0
  for attempt in {1..80}; do
    kill -0 "$pid" 2>/dev/null || break
    if curl --noproxy '*' -fs --max-time 2 "http://127.0.0.1:$port/health" >/dev/null; then
      ready=1
      break
    fi
    sleep 0.25
  done
  if [[ "$ready" != 1 ]]; then echo "Failed to start port $port" >&2; exit 1; fi
done
python -m unittest discover -s tests -v
for name in smoke_mcp smoke_mcp_catalogue smoke_mcp_orders smoke_genie smoke_chat smoke_followups smoke_menu smoke_meals smoke_limits smoke_history smoke_untrusted smoke_stream; do
  python -m "scripts.$name"
done
python -m scripts.chat_genie --test
python -m scripts.eval_dialogue
echo "PASS local release checks. Production, Inspector and live model calls are separate."
