#!/usr/bin/env bash
# Start / stop the local Siri TTS API.
#
#   ./scripts/tts.sh start     # build (if needed) + serve in background
#   ./scripts/tts.sh stop
#   ./scripts/tts.sh restart
#   ./scripts/tts.sh status
#
# Env: TTS_PORT (default 8790), TTS_HOST (default 127.0.0.1)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${TTS_PORT:-8790}"
HOST="${TTS_HOST:-127.0.0.1}"
LOG="$ROOT/.audio/server.log"
URL="http://$HOST:$PORT"

is_running() {
  lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1
}

wait_health() {
  for _ in $(seq 1 50); do
    if curl -sf "$URL/health" >/dev/null 2>&1; then return 0; fi
    sleep 0.2
  done
  return 1
}

start() {
  if is_running; then
    echo "already running: $URL"
    return 0
  fi
  mkdir -p "$ROOT/.audio"
  make -C "$ROOT" >/dev/null
  nohup python3 "$ROOT/server/app.py" --host "$HOST" --port "$PORT" >>"$LOG" 2>&1 &
  if wait_health; then
    echo "running: $URL"
    echo "log:     $LOG"
  else
    echo "failed to start; last log lines:" >&2
    tail -n 20 "$LOG" >&2 || true
    exit 1
  fi
}

stop() {
  local pids
  pids="$(lsof -tiTCP:"$PORT" -sTCP:LISTEN || true)"
  if [ -z "$pids" ]; then
    echo "not running"
    return 0
  fi
  # shellcheck disable=SC2086
  kill $pids
  echo "stopped ($pids)"
}

status() {
  if is_running; then
    echo "running: $URL"
    curl -sf "$URL/health" || true
    echo
  else
    echo "not running (port $PORT)"
  fi
}

case "${1:-start}" in
  start) start ;;
  stop) stop ;;
  restart) stop; sleep 0.4; start ;;
  status) status ;;
  *)
    echo "usage: $0 {start|stop|restart|status}" >&2
    exit 64
    ;;
esac
