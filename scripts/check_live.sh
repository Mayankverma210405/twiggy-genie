#!/usr/bin/env bash
# Verify the published app without placing an order unless explicitly requested.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
if (( $# > 1 )) || [[ $# == 1 && "$1" != --simulate-orders ]]; then
  echo "Usage: bash scripts/check_live.sh [--simulate-orders]" >&2
  exit 2
fi
python_path=$(python -c 'import sys; print(sys.executable)')
"$python_path" -m scripts.check_deployment --target production --wait 180 --revision "$(git rev-parse HEAD | cut -c1-12)"
"$python_path" -m scripts.smoke_followups --target production
"$python_path" -m scripts.smoke_menu --target production
"$python_path" -m scripts.smoke_meals --target production
"$python_path" -m scripts.smoke_limits --target production
"$python_path" -m scripts.smoke_history --target production "$@"

# Prefer the Linux Node runtime already cached by frontend/run.sh in WSL.
case "$(uname -m)" in
  x86_64) arch=x64 ;;
  aarch64|arm64) arch=arm64 ;;
  *) arch=unknown ;;
esac
runtime="$HOME/.cache/twiggy-genie/node24-$arch/bin"
if [[ -x "$runtime/node" && -x "$runtime/npm" ]]; then
  export PATH="$runtime:$PATH"
fi
if ! command -v npm >/dev/null || [[ "$(command -v npm)" == /mnt/* ]] ||
   ! node -e '
     const [m,n,p] = process.versions.node.split(".").map(Number)
     const ok = (m===22 && (n>23 || n===23 && p>=4)) ||
       (m===24 && (n>22 || n===22 && p>=1)) || m>26 ||
       (m===26 && (n>12 || n===12 && p>=1))
     process.exit(process.platform!=="win32" && ok ? 0 : 1)
   '; then
  echo "Web checks passed. Inspector needs Linux npm and compatible Node (e.g. Linux Node 24.24.0). Run inside Ubuntu." >&2
  exit 1
fi
npm exec --yes --package=@modelcontextprotocol/inspector@2.20.0 -- \
  "$python_path" -m scripts.verify_inspector --target production
echo "PASS production web, follow-ups, order history and MCP Inspector."
