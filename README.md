# Меркурий-помощник

Веб-сервис и браузерное расширение для работы с актами и весами в Меркурии.

## Запуск без Docker

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

Сервис будет доступен по адресу:

http://127.0.0.1:8000

## Запуск через Docker

```bash
docker compose up -d --build
```

Проверка:

http://127.0.0.1:8000/docs

## База данных

База SQLite находится в папке:

```text
data/mercury.db
```

Эта папка подключается в Docker как volume, поэтому данные сохраняются при пересборке контейнера.

## Расширение

Папка расширения:

```text
extension/
```

В Яндекс Браузере открой `browser://extensions`, включи «Режим разработчика» и выбери «Загрузить распакованное расширение». Укажи папку `extension`.
