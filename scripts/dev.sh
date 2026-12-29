#!/bin/sh
# Start the API and the web interface. Everything runs on this computer.
set -eu
cd "$(dirname "$0")/.."

for tool in uv node npm ffmpeg; do
  command -v "$tool" >/dev/null || { echo "Missing: $tool. Run: brew install uv node ffmpeg"; exit 1; }
done
if [ -f .env ]; then set -a; . ./.env; set +a; fi
api_port="${DUB_API_PORT:-8000}"
web_port="${DUB_WEB_PORT:-3000}"
for port in "$api_port" "$web_port"; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is in use. Set DUB_API_PORT or DUB_WEB_PORT in .env."; exit 1
  fi
done

uv sync -q --all-packages --all-extras
# npm writes this file last, so an interrupted or outdated installation is repeated.
[ web/package-lock.json -nt web/node_modules/.package-lock.json ] && npm --prefix web ci
if [ ! -f data/demo/ready ]; then
  echo "First run: downloading about 13 GB of models and preparing demo voices."
  uv run --no-sync python scripts/setup_demo.py
  touch data/demo/ready
fi

export DUB_API_ORIGINS="${DUB_API_ORIGINS:-http://localhost:$web_port,http://127.0.0.1:$web_port}"
export API_URL="http://127.0.0.1:$api_port" PORT="$web_port"
trap 'kill 0' INT TERM EXIT
uv run --no-sync python -m dub_api &
npm --prefix web run dev &
echo "Open http://127.0.0.1:$web_port"
wait
