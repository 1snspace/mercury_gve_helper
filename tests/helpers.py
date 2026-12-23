"""Вспомогательные функции для тестов: сборка актов в том виде, в каком их возвращает разбор файла."""


def make_act(point="tazovsky", date="2026-12-10", scopes=None, number="1", fingerprint="fp"):
    """scopes - варианты данных по владельцам."""
    scopes = scopes if scopes is not None else {"ivanov": {"label": "Иванов", "owner_type": "private", "title": "Иванов", "rows": {}}}
    return {"point": point, "date": date, "number": number, "fingerprint": fingerprint,
            "scopes": scopes, "default_scope": next(iter(scopes))}


def owner(label, owner_type="private", rows=None):
    return {"label": label, "owner_type": owner_type, "title": label, "rows": rows or {}}
