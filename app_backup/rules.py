"""Чтение rules.json: настройки меняются на главной странице без правки кода."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "rules.json")
_cache = {"mtime": None, "data": {}}


def load():
    try:
        mtime = os.path.getmtime(PATH)
        if _cache["mtime"] != mtime:
            with open(PATH, encoding="utf-8") as f:
                _cache["data"] = json.load(f)
            _cache["mtime"] = mtime
    except (OSError, ValueError):
        pass
    return _cache["data"]


def get(path, default=None):
    """rules.get("freeze_percent.min", 92)"""
    cur = load()
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur