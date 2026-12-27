#!/bin/bash
# Запуск сервиса Меркурий-помощника и открытие админки в браузере.
# Без аргументов: если сервис уже работает, просто открывает админку. --restart: сначала останавливает старый сервис.
# Журнал сервиса: /tmp/mercury_helper.log
DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$DIR" || exit 1
URL="http://127.0.0.1:8000/admin"
PY="$DIR/.venv/bin/python"
[ -x "$PY" ] || PY="python3"

if [ "$1" = "--restart" ]; then
  for pid in $(lsof -ti tcp:8000 -sTCP:LISTEN 2> /dev/null); do
    if ps -p "$pid" -o command= | grep -q -E "run.py|uvicorn"; then
      kill "$pid"
    fi
  done
  sleep 1
fi

if ! curl -s -o /dev/null "$URL"; then
  nohup "$PY" run.py > /tmp/mercury_helper.log 2>&1 &
  for _ in $(seq 1 30); do
    sleep 1
    curl -s -o /dev/null "$URL" && break
  done
fi
open "$URL"
