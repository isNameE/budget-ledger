from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import json
from pathlib import Path
import sqlite3

def run(schema, fields, create, present, html_path):
    p = argparse.ArgumentParser()
    p.add_argument("--db", default="demo.sqlite")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()
    with sqlite3.connect(args.db) as db:
        db.execute(schema)

    class Handler(BaseHTTPRequestHandler):
        def send(self, value, code=200, html=False):
            body = value.encode() if html else json.dumps(value, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8" if html else "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                self.send(Path(html_path).read_text(encoding="utf-8"), html=True)
            elif self.path == "/api/items":
                with sqlite3.connect(args.db) as db:
                    rows = db.execute("SELECT " + ", ".join(fields) + " FROM items ORDER BY id DESC").fetchall()
                self.send(present([dict(zip(fields, row)) for row in rows]))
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
            except (ValueError, KeyError) as exc:
                self.send({"error": str(exc)}, 400)
                return
            with sqlite3.connect(args.db) as db:
                names = fields[1:]
                sql = "INSERT INTO items (" + ", ".join(names) + ") VALUES (" + ", ".join(["?"] * len(names)) + ")"
                new_id = db.execute(sql, values).lastrowid
            self.send({"id": new_id}, 201)

    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.serve_forever()

def clean(data, key, limit=80):
    value = data.get(key)
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
        raise ValueError("Заполни поле: " + key)
    return value.strip()

def one_of(data, key, choices):
    value = clean(data, key)
    if value not in choices:
        raise ValueError("Недопустимое значение: " + key)
    return value
