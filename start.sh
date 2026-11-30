#!/bin/bash
# Start the Siri TTS API and open the test UI.
#
#   ./start.sh          start (build if needed) + open http://127.0.0.1:8790/
#   ./start.sh stop     stop the server
#   ./start.sh status   show status
#
# Env: TTS_PORT (8790), TTS_NO_OPEN=1 to skip opening the browser.
set -u

PROJECT="$(cd "$(dirname "$0")" && pwd)"
PORT="${TTS_PORT:-8790}"
URL="http://127.0.0.1:$PORT/"

pause() { [ -t 0 ] && read -n 1 -s -r -p "Nhấn phím bất kỳ để đóng..."; echo; }

if [ ! -x "$PROJECT/scripts/tts.sh" ]; then
  echo "Không tìm thấy scripts/tts.sh trong: $PROJECT"
  pause
  exit 1
fi

case "${1:-start}" in
  stop)
    "$PROJECT/scripts/tts.sh" stop
    exit 0
    ;;
  status)
    "$PROJECT/scripts/tts.sh" status
    pause
    exit 0
    ;;
esac

if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Server đã chạy sẵn: $URL"
else
  echo "Đang khởi động Siri TTS..."
  if ! "$PROJECT/scripts/tts.sh" start; then
    echo
    echo "Khởi động thất bại. Xem log: $PROJECT/.audio/server.log"
    pause
    exit 1
  fi
fi

[ "${TTS_NO_OPEN:-0}" = "1" ] || open "$URL"

echo
echo "UI:    $URL"
echo "Docs:  ${URL}docs"
echo "Guide: ${URL}guide"
echo "Dừng:  \"$0\" stop"
pause
