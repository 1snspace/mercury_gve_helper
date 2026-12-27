#!/bin/bash
# Установщик Меркурий-помощника ГВЭ для Linux (РЕД ОС).
# Запуск (одна команда, без sudo): bash install_linux.sh
# Данные (data/, rules.json) установщик не трогает. Повторный запуск безопасен: обновляет пакеты и пересоздаёт ярлыки.
# Если рядом с установщиком лежит папка wheels/, пакеты ставятся из неё, без интернета.
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR" || exit 1

step() { echo; echo "▶ $1"; }
fail() { echo; echo "✖ $1"; echo; read -r -p "Нажмите Enter, чтобы закрыть… " _; exit 1; }

# Ярлык в меню приложений и на рабочем столе: файл .desktop
make_shortcut() {
  local name="$1" arg="$2" file="$3"
  local apps="$HOME/.local/share/applications"
  mkdir -p "$apps"
  printf '[Desktop Entry]\nType=Application\nVersion=1.0\nName=%s\nComment=Меркурий-помощник ГВЭ\nExec=/bin/bash "%s/scripts/linux_launch.sh" %s\nIcon=%s/mercury.png\nTerminal=false\nCategories=Office;\nStartupNotify=false\n' "$name" "$DIR" "$arg" "$DIR" > "$apps/$file"
  cp "$apps/$file" "$DESKTOP/$file"
  chmod +x "$apps/$file" "$DESKTOP/$file"
  gio set "$DESKTOP/$file" metadata::trusted true > /dev/null 2>&1
  echo "  ✔ Ярлык на рабочем столе: «$name»"
}

echo "=== Установка Меркурий-помощника ГВЭ ==="
echo "Папка проекта: $DIR"

if [[ "$DIR" == *[\"\$\`\\]* ]]; then
  fail "В пути к папке есть двойная кавычка, доллар, обратная кавычка или обратная косая черта. Перенесите проект в папку без этих символов, например ~/mercury_helper."
fi

step "Шаг 1 из 5. Проверяю Python"
PY3="$(command -v python3)" || fail "Python 3 не найден. Установите его командой: sudo dnf install python3 python3-pip — и запустите установщик снова."
"$PY3" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || fail "Нужен Python 3.9 или новее, у вас: $($PY3 --version). Обновите: sudo dnf install python3 python3-pip"
echo "  ✔ $($PY3 --version)"

step "Шаг 2 из 5. Создаю окружение .venv"
if [ -x "$DIR/.venv/bin/python" ]; then
  echo "  ✔ Уже есть, оставляю"
else
  "$PY3" -m venv "$DIR/.venv" || fail "Не удалось создать .venv. Выполните: sudo dnf install python3 python3-pip — и запустите установщик снова."
  echo "  ✔ Создано"
fi

step "Шаг 3 из 5. Устанавливаю пакеты"
if [ -d "$DIR/wheels" ]; then
  echo "  Найдена папка wheels, ставлю без интернета"
  "$DIR/.venv/bin/python" -m pip install --no-index --find-links "$DIR/wheels" -r "$DIR/requirements.txt" || fail "Не удалось установить пакеты из wheels. Скачайте их на машине с такой же версией Python и такой же системой (см. INSTALL_LINUX.md)."
else
  echo "  Нужен интернет, это может занять несколько минут"
  "$DIR/.venv/bin/python" -m pip install --upgrade pip -q > /dev/null 2>&1
  "$DIR/.venv/bin/python" -m pip install -r "$DIR/requirements.txt" || fail "Не удалось установить пакеты. Проверьте интернет. Без интернета положите рядом папку wheels (см. INSTALL_LINUX.md)."
fi
echo "  ✔ Пакеты установлены"

step "Шаг 4 из 5. Проверяю, что сервис запускается"
"$DIR/.venv/bin/python" -c 'import fastapi, uvicorn' || fail "Пакеты установлены неполностью."
echo "  ✔ Готово"

step "Шаг 5 из 5. Создаю ярлыки на рабочем столе"
DESKTOP="$(xdg-user-dir DESKTOP 2> /dev/null)"
if [ -z "$DESKTOP" ] || [ ! -d "$DESKTOP" ] || [ "$DESKTOP" = "$HOME" ]; then
  DESKTOP=""
  for d in "$HOME/Рабочий стол" "$HOME/Desktop"; do
    if [ -d "$d" ]; then DESKTOP="$d"; break; fi
  done
fi
[ -n "$DESKTOP" ] || fail "Не нашёл папку рабочего стола. Ярлыки будут только в меню приложений, на стол скопируйте их из ~/.local/share/applications."
make_shortcut "Меркурий-помощник" "" "mercury-helper.desktop"
make_shortcut "Меркурий-помощник (перезапуск)" "--restart" "mercury-helper-restart.desktop"

echo
echo "=== Готово ==="
echo "• «Меркурий-помощник» — запускает сервис и открывает админку в браузере."
echo "• «… (перезапуск)» — нужен после обновления проекта: останавливает старый сервис и запускает новый."
echo "• Если ярлык не запускается: правый клик на нём → «Разрешить запуск» или «Доверять»."
echo "• Если перенесёте папку проекта, запустите установщик ещё раз: ярлыки запоминают путь."
echo
echo "Расширение для браузера устанавливается вручную (один раз):"
echo "  1. Откройте browser://extensions (Яндекс.Браузер) или chrome://extensions (Chromium/Chrome) и включите «Режим разработчика»."
echo "  2. Нажмите «Загрузить распакованное» и выберите папку: $DIR/extension"
echo
read -r -p "Запустить помощника сейчас? Enter — да, n — нет: " answer
if [ "$answer" != "n" ] && [ "$answer" != "N" ]; then
  bash "$DIR/scripts/linux_launch.sh"
fi
