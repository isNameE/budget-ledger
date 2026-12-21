import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import unittest
from contextlib import contextmanager
from urllib.error import HTTPError, URLError
from urllib.request import Request, ProxyHandler, build_opener
from uuid import uuid4

import psycopg
from psycopg import sql

from app import create, present

ROOT = Path(__file__).resolve().parent
OPENER = build_opener(ProxyHandler({}))


def db_connect(**kwargs):
    return psycopg.connect(
        os.environ.get("DATABASE_URL", ""), connect_timeout=3, **kwargs
    )


@contextmanager
def isolated_database():
    schema = "ledger_test_" + uuid4().hex
    ident = sql.Identifier(schema)
    with db_connect(autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(ident))
        try:
            options = "-c search_path=" + schema
            yield options
        finally:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(ident))


@contextmanager
def running_server(options):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "PGOPTIONS": options}
    # Also put the isolated search path in the DSN if supplied, overriding any
    # existing DSN options rather than letting a test write to the app schema.
    dsn = psycopg.conninfo.make_conninfo(os.environ.get("DATABASE_URL", ""), options=options)
    env["DATABASE_URL"] = dsn
    with subprocess.Popen(
        [sys.executable, str(ROOT / "app.py"), "--port", str(port)], env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
    ) as proc:
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError(f"HTTP process stopped during start (code {proc.returncode})")
                try:
                    with OPENER.open(url + "/healthz", timeout=.5) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError):
                    time.sleep(.05)
            else:
                raise RuntimeError("HTTP process did not become ready")
            yield url
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def send(url, payload):
    req = Request(url + "/api/items", json.dumps(payload).encode(),
                  headers={"Content-Type": "application/json"})
    with OPENER.open(req, timeout=5) as response:
        return response.status, json.load(response)


class ValidationTests(unittest.TestCase):
    def test_rubles_and_kopecks(self):
        self.assertEqual(create({"title": "  Чек ", "kind": "expense", "amount": "12,34"}),
                         ("Чек", "expense", 1234))
        for value in ("0", "1.001", "1000000.01", "NaN", "-1"):
            with self.subTest(amount=value), self.assertRaises(ValueError):
                create({"title": "Чек", "kind": "expense", "amount": value})

    def test_empty_balance(self):
        self.assertEqual(present([]), {"items": [], "summary": "Баланс: 0.00 ₽"})


class PostgresSmokeTests(unittest.TestCase):
    def test_http_round_trip_and_restart(self):
        expense = {"title": "Кофе 'утром'", "kind": "expense", "amount": "199.90"}
        income = {"title": "Пополнение", "kind": "income", "amount": "500"}
        with isolated_database() as options:
            with running_server(options) as url:
                with OPENER.open(url, timeout=5) as response:
                    self.assertIn(b"<form>", response.read())
                with self.assertRaises(HTTPError) as wrong:
                    send(url, {**expense, "amount": "0.001"})
                self.assertEqual(wrong.exception.code, 400)
                with wrong.exception:
                    self.assertIn("error", json.load(wrong.exception))
                status, first = send(url, expense)
                self.assertEqual(status, 201)
                status, second = send(url, income)
                self.assertEqual(status, 201)
                self.assertGreater(second["id"], first["id"])

            # Restarting runs schema initialization again without losing records.
            with running_server(options) as url, OPENER.open(url + "/api/items", timeout=5) as response:
                self.assertEqual(json.load(response), {
                    "items": [
                        {"id": second["id"], "title": income["title"], "kind": "income", "cents": "500 ₽"},
                        {"id": first["id"], "title": expense["title"], "kind": "expense", "cents": "199.9 ₽"},
                    ],
                    "summary": "Баланс: 300.10 ₽",
                })


if __name__ == "__main__":
    unittest.main()
