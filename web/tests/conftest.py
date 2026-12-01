import os
from pathlib import Path

import psycopg2
import psycopg2.extras
import pytest
from psycopg2.extensions import make_dsn, parse_dsn

ROOT = Path(__file__).resolve().parents[2]
INIT_SQL = ROOT / "db" / "init.sql"
SAMPLE_CSV = ROOT / "samples" / "devices_import.csv"
TEST_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql://inventory:inventory@localhost:5432/inventory_test",
)


@pytest.fixture(scope="session")
def database_url():
    dbname = parse_dsn(TEST_URL)["dbname"]
    if not dbname.endswith("_test"):
        pytest.exit(f"Refusing to run against '{dbname}': the test database name must end with _test")

    conn = psycopg2.connect(make_dsn(TEST_URL, dbname="postgres"))
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (dbname,))
        if cur.fetchone() is None:
            cur.execute(f'CREATE DATABASE "{dbname}"')
    conn.close()
    return TEST_URL


@pytest.fixture
def app(database_url, monkeypatch):
    conn = psycopg2.connect(database_url)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        cur.execute(INIT_SQL.read_text(encoding="utf-8"))
    conn.close()

    monkeypatch.setenv("DATABASE_URL", database_url)
    from app import create_app
    flask_app = create_app()
    flask_app.config.update(TESTING=True, SECRET_KEY="test")
    return flask_app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def sql(app, database_url):
    conn = psycopg2.connect(database_url, cursor_factory=psycopg2.extras.RealDictCursor)
    conn.autocommit = True

    def run(query, params=()):
        with conn.cursor() as cur:
            cur.execute(query, params)
            return cur.fetchall() if cur.description else None

    yield run
    conn.close()


@pytest.fixture
def login(client, sql):
    def as_user(username):
        user_id = sql("SELECT id FROM users WHERE username = %s", (username,))[0]["id"]
        with client.session_transaction() as session:
            session["user_id"] = user_id
        return user_id
    return as_user


@pytest.fixture
def device_id(sql):
    def find(asset_tag):
        return sql("SELECT id FROM devices WHERE asset_tag = %s", (asset_tag,))[0]["id"]
    return find
