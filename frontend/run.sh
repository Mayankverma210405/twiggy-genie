#!/usr/bin/env bash
# In WSL, use Linux Node and npm together. No system or shell profile changes.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

task=${1:-dev}
case "$task" in
  dev|build|preview) ;;
  *) echo 'Usage: bash frontend/run.sh [build|dev|preview]' >&2; exit 2 ;;
esac

linux_node_ready() {
  command -v npm >/dev/null && [[ $(command -v npm) != /mnt/* ]] &&
  command -v node >/dev/null && node -e '
    const [major,minor] = process.versions.node.split(".").map(Number)
    const supported = (major === 20 && minor >= 19) || (major === 22 && minor >= 12) || major > 22
    process.exit(process.platform === "linux" && supported ? 0 : 1)
  '
}

if ! linux_node_ready; then
  case "$(uname -m)" in
    x86_64) arch=x64 ;;
    aarch64|arm64) arch=arm64 ;;
    *) echo 'Install Node 24 for your architecture first.' >&2; exit 1 ;;
  esac
  cache="$HOME/.cache/twiggy-genie"
  runtime="$cache/node24-$arch"
  if [[ ! -x "$runtime/bin/node" || ! -x "$runtime/bin/npm" ]]; then
    echo 'Downloading Linux Node 24 for this project into your user cache.'
    mkdir -p "$cache"
    tmp=$(mktemp -d "$cache/download.XXXXXXXX")
    trap 'rm -rf -- "$tmp"' EXIT
    url=https://nodejs.org/dist/latest-v24.x
    curl -fsSL --retry 3 "$url/SHASUMS256.txt" -o "$tmp/sums"
    name=$(awk -v arch="$arch" '$2 ~ /^node-v24\.[0-9]+\.[0-9]+-linux-(x64|arm64)\.tar\.xz$/ && index($2,"-linux-" arch ".tar.xz") {print $2;exit}' "$tmp/sums")
    [[ -n "$name" ]] || { echo 'Node archive missing from checksum list.' >&2; exit 1; }
    curl -fsSL --retry 3 "$url/$name" -o "$tmp/$name"
    (cd "$tmp" && awk -v f="$name" '$2==f' sums | sha256sum -c -)
    mkdir "$tmp/node"
    tar -xJf "$tmp/$name" --strip-components=1 -C "$tmp/node"
    mv -T "$tmp/node" "$runtime"
    rm -rf -- "$tmp"
    trap - EXIT
  fi
  export PATH="$runtime/bin:$PATH"
  linux_node_ready || { echo 'Linux Node setup failed.' >&2; exit 1; }
fi

echo "Linux Node $(node -v)"
if [[ ! -x node_modules/.bin/vite || package-lock.json -nt node_modules/.package-lock.json || package.json -nt node_modules/.package-lock.json ]]; then
  npm ci --include=dev --no-audit --no-fund
fi
exec npm run "$task"
