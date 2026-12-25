"""Кнопки: «Автозаполнение» (бывший «Весь день») и «Весь день: зарезка/заморозка» (бывший «Начать очередь») связаны по одним и тем же именам."""
import re
from pathlib import Path

EXT = Path(__file__).resolve().parent.parent / "extension"


def read(name):
    return (EXT / name).read_text(encoding="utf-8")


def test_the_old_day_button_is_now_autofill():
    src = read("day_run.js")
    assert "АВТОЗАПОЛНЕНИЕ</button>" in src and 'id="xday"' in src
    assert "ВЕСЬ ДЕНЬ" not in src and "«Весь день»" not in src
    assert "ВЕСЬ ДЕНЬ" not in read("queue_run.js")              # подсказки очереди называют кнопку так же, как она подписана


def test_the_queue_button_depends_on_the_run_kind():
    src = read("queue_run.js")
    assert "mhqStartLabel(run)" in src and "Начать очередь" not in src
    assert re.search(r"function\s+mhqStartLabel\s*\(", read("queue_logic.js"))


def test_continue_restarts_the_autofill_and_returns_to_the_transaction():
    src = read("queue_run.js")
    assert "mhqRetryTarget(next, txPk(), isTransactionPage())" in src and "Повторить шаг" not in src
    assert 'id="qretry">▶ Продолжить<' in src
    logic = read("queue_logic.js")
    assert re.search(r"function\s+mhqResume[^\n]*fillStarted:\s*false", logic)    # без этого флаг молча блокирует повторный запуск
    assert "if (!isTransactionPage() || st.fillStarted) return;" in src                         # защита от двойного запуска осталась
