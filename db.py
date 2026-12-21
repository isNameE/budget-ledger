"""PostgreSQL persistence for the local budget ledger."""
from pathlib import Path
import os

import psycopg
from psycopg.rows import dict_row


def connect():
    # Empty conninfo lets libpq use PGHOST/PGDATABASE/PGUSER/PGPASSWORD.
    return psycopg.connect(os.environ.get("DATABASE_URL", ""), connect_timeout=3)


def initialize():
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with connect() as db:
        db.execute(schema)


def ready():
    with connect() as db:
        db.execute("SELECT 1 FROM items LIMIT 1")


def list_items():
    with connect() as db, db.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(
            "SELECT id, title, kind, cents FROM items ORDER BY id DESC"
        ).fetchall()


def add_item(values):
    with connect() as db:
        row = db.execute(
            "INSERT INTO items (title, kind, cents) VALUES (%s, %s, %s) RETURNING id",
            values,
        ).fetchone()
        return row[0]
