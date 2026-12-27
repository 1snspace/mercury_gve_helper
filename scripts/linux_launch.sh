#!/bin/bash
# Запуск сервиса Меркурий-помощника и открытие админки в браузере (Linux, РЕД ОС).
# Без аргументов: если сервис уже работает, просто открывает админку. --restart: сначала останавливает сервис, запущенный этим же скриптом.
# Журнал сервиса: /tmp/mercury_helper.log
DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$DIR" || exit 1
URL="http://127.0.0.1:8000/admin"
PIDFILE="/tmp/mercury_helper.pid"
PY="$DIR/.venv/bin/python"
[ -x "$PY" ] || PY="python3"

# Сервис отвечает? Проверяем через Python, дополнительных программ не нужно
up() {
  "$PY" -c 'import sys, urllib.request, urllib.error
try:
    urllib.request.urlopen(sys.argv[1], timeout=2)
except urllib.error.HTTPError:
    pass
except Exception:
    sys.exit(1)' "$URL" > /dev/null 2>&1
}

if [ "$1" = "--restart" ] && [ -f "$PIDFILE" ]; then
  pid="$(cat "$PIDFILE")"
  if [ -n "$pid" ] && ps -p "$pid" -o args= 2> /dev/null | grep -q "run.py"; then
    kill "$pid"
    sleep 1
  fi
fi

if ! up; then
  nohup "$PY" run.py > /tmp/mercury_helper.log 2>&1 &
  echo $! > "$PIDFILE"
  for _ in $(seq 1 30); do
    sleep 1
    up && break
  done
fi
xdg-open "$URL" > /dev/null 2>&1 &
