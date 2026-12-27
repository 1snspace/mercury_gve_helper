#!/bin/bash
# Установщик Меркурий-помощника ГВЭ для macOS.
# Запуск: открыть Терминал в папке проекта и выполнить: bash install_mac.sh
# Данные (data/, rules.json) установщик не трогает. Повторный запуск безопасен: он обновляет пакеты и пересоздаёт ярлыки.
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR" || exit 1

step() { echo; echo "▶ $1"; }
fail() { echo; echo "✖ $1"; echo; read -r -p "Нажмите Enter, чтобы закрыть… " _; exit 1; }

# Иконка ярлыка из mercury.png. Если не получилось, ярлык остаётся со стандартной иконкой.
set_icon() {
  [ -f "$DIR/mercury.png" ] || return 0
  local tmp iconset s
  tmp="$(mktemp -d)" || return 0
  iconset="$tmp/icon.iconset"
  mkdir "$iconset" || return 0
  for s in 16 32 128 256 512; do
    sips -z "$s" "$s" "$DIR/mercury.png" --out "$iconset/icon_${s}x${s}.png" > /dev/null 2>&1
    sips -z "$((s * 2))" "$((s * 2))" "$DIR/mercury.png" --out "$iconset/icon_${s}x${s}@2x.png" > /dev/null 2>&1
  done
  if iconutil -c icns "$iconset" -o "$tmp/icon.icns" > /dev/null 2>&1; then
    cp "$tmp/icon.icns" "$1/Contents/Resources/applet.icns" 2> /dev/null && touch "$1"
  fi
  rm -rf "$tmp"
}

# Ярлык на рабочем столе: приложение без окна Терминала. Если создать приложение не удалось — файл .command.
make_shortcut() {
  local name="$1" arg="$2"
  [ -n "$name" ] || return 1
  local app="$HOME/Desktop/$name.app"
  rm -rf "$app"
  if osacompile -o "$app" -e "do shell script \"/bin/bash '$DIR/scripts/mac_launch.sh' $arg > /dev/null 2>&1 &\"" > /dev/null 2>&1; then
    set_icon "$app"
    echo "  ✔ Ярлык на рабочем столе: «$name»"
  else
    local cmd="$HOME/Desktop/$name.command"
    printf '#!/bin/bash\nbash "%s/scripts/mac_launch.sh" %s\n' "$DIR" "$arg" > "$cmd"
    chmod +x "$cmd"
    echo "  ✔ Ярлык на рабочем столе (файл .command): «$name»"
  fi
}

echo "=== Установка Меркурий-помощника ГВЭ ==="
echo "Папка проекта: $DIR"

step "Шаг 1 из 5. Проверяю Python"
PY3="$(command -v python3)" || fail "Python 3 не найден. Установите Python 3.11 или новее с python.org/downloads (установщик для macOS) и запустите установщик снова."
"$PY3" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || fail "Нужен Python 3.9 или новее, у вас: $($PY3 --version). Установите новую версию с python.org/downloads."
echo "  ✔ $($PY3 --version)"

step "Шаг 2 из 5. Создаю окружение .venv"
if [ -x "$DIR/.venv/bin/python" ]; then
  echo "  ✔ Уже есть, оставляю"
else
  "$PY3" -m venv "$DIR/.venv" || fail "Не удалось создать .venv."
  echo "  ✔ Создано"
fi

step "Шаг 3 из 5. Устанавливаю пакеты (нужен интернет, займёт до нескольких минут)"
"$DIR/.venv/bin/python" -m pip install --upgrade pip -q > /dev/null 2>&1
"$DIR/.venv/bin/python" -m pip install -r "$DIR/requirements.txt" || fail "Не удалось установить пакеты. Проверьте интернет и запустите установщик снова."
echo "  ✔ Пакеты установлены"

step "Шаг 4 из 5. Проверяю, что сервис запускается"
"$DIR/.venv/bin/python" -c 'import fastapi, uvicorn' || fail "Пакеты установлены неполностью."
echo "  ✔ Готово"

step "Шаг 5 из 5. Создаю ярлыки на рабочем столе"
make_shortcut "Меркурий-помощник" ""
make_shortcut "Меркурий-помощник (перезапуск)" "--restart"

echo
echo "=== Готово ==="
echo "• «Меркурий-помощник» — запускает сервис и открывает админку в браузере."
echo "• «… (перезапуск)» — нужен после обновления проекта (git pull): останавливает старый сервис и запускает новый."
echo "• Если перенесёте папку проекта, запустите установщик ещё раз: ярлыки запоминают путь."
echo
echo "Расширение для браузера устанавливается вручную (один раз):"
echo "  1. Откройте chrome://extensions и включите «Режим разработчика»."
echo "  2. Нажмите «Загрузить распакованное» и выберите папку: $DIR/extension"
open -R "$DIR/extension" > /dev/null 2>&1
open -a "Google Chrome" "chrome://extensions" > /dev/null 2>&1
echo
read -r -p "Запустить помощника сейчас? Enter — да, n — нет: " answer
if [ "$answer" != "n" ] && [ "$answer" != "N" ]; then
  bash "$DIR/scripts/mac_launch.sh"
fi
