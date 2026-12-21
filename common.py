from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import json
from pathlib import Path

import psycopg

import db


def run(create, present, html_path):
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    db.initialize()
    html = Path(html_path).read_text(encoding="utf-8")

    class Handler(BaseHTTPRequestHandler):
        def send(self, value, code=200, html=False):
            body = value.encode() if html else json.dumps(value, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8" if html else "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def db_unavailable(self):
            self.send({"error": "База данных временно недоступна"}, 503)

        def do_GET(self):
            if self.path == "/":
                self.send(html, html=True)
            elif self.path == "/healthz":
                try:
                    db.ready()
                except psycopg.OperationalError:
                    self.db_unavailable()
                    return
                self.send({"ok": True})
            elif self.path == "/api/items":
                try:
                    rows = db.list_items()
                except psycopg.OperationalError:
                    self.db_unavailable()
                    return
                self.send(present(rows))
            else:
                self.send({"error": "Не найдено"}, 404)

        def do_POST(self):
            if self.path != "/api/items":
                self.send({"error": "Не найдено"}, 404)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 4096:
                    raise ValueError("Недопустимый размер запроса")
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError("Ожидается объект JSON")
                values = create(data)
            except ValueError as exc:
                self.send({"error": str(exc)}, 400)
                return
            try:
                item_id = db.add_item(values)
            except psycopg.OperationalError:
                self.db_unavailable()
                return
            self.send({"id": item_id}, 201)

    with ThreadingHTTPServer((args.host, args.port), Handler) as server:
        server.serve_forever()


def clean(data, key, limit=80):
    value = data.get(key)
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit or "\x00" in value:
        raise ValueError("Заполни поле: " + key)
    return value.strip()


def one_of(data, key, choices):
    value = clean(data, key)
    if value not in choices:
        raise ValueError("Недопустимое значение: " + key)
    return value
