#!/bin/bash
# Универсальный установщик: сам определяет систему и запускает нужный скрипт.
# macOS -> install_mac.sh, Linux (РЕД ОС и др.) -> install_linux.sh
DIR="$(cd "$(dirname "$0")" && pwd)"
case "$(uname -s)" in
  Darwin) exec bash "$DIR/install_mac.sh" ;;
  Linux) exec bash "$DIR/install_linux.sh" ;;
  *)
    echo "Эта система не поддерживается установщиком: $(uname -s). Нужны macOS или Linux."
    exit 1
    ;;
esac
