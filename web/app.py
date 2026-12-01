import os

import psycopg2
import psycopg2.extras
from flask import Flask, g, render_template

app = Flask(__name__)


def get_db():
    if "db" not in g:
        g.db = psycopg2.connect(
            os.environ["DATABASE_URL"],
            cursor_factory=psycopg2.extras.RealDictCursor,
        )
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@app.route("/")
def devices():
    with get_db().cursor() as cur:
        cur.execute("""
            SELECT d.asset_tag, d.type, d.brand, d.model, d.status, u.full_name AS owner
            FROM devices d
            LEFT JOIN users u ON u.id = d.assigned_to
            ORDER BY d.asset_tag
        """)
        rows = cur.fetchall()
    return render_template("devices.html", devices=rows)
