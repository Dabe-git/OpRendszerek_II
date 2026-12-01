from flask import Blueprint, g, render_template

from auth import login_required
from db import query

bp = Blueprint("dashboard", __name__)


def counts(sql, params=()):
    return {r["key"]: r["n"] for r in query(sql, params)}


@bp.route("/")
@login_required
def index():
    if g.user["role"] == "admin":
        return admin_dashboard()
    return user_dashboard()


def admin_dashboard():
    device_counts = counts("SELECT status AS key, count(*) AS n FROM devices GROUP BY status")
    request_counts = counts("SELECT status AS key, count(*) AS n FROM requests GROUP BY status")
    by_brand = query("""
        SELECT brand, count(*) AS n,
               count(*) FILTER (WHERE status = 'deployed') AS deployed
        FROM devices
        WHERE status <> 'retired'
        GROUP BY brand
        ORDER BY n DESC, brand
    """)
    waiting = query("""
        SELECT r.id, r.type, r.status, r.created_at, u.full_name AS requester, d.asset_tag,
               (now()::date - r.created_at::date) AS age_days
        FROM requests r
        JOIN users u ON u.id = r.user_id
        LEFT JOIN devices d ON d.id = r.device_id
        WHERE r.status IN ('open', 'in_progress')
        ORDER BY r.created_at
        LIMIT 6
    """)
    recent = query("""
        SELECT h.*, d.asset_tag, u.full_name AS actor
        FROM device_history h
        JOIN devices d ON d.id = h.device_id
        LEFT JOIN users u ON u.id = h.actor_id
        ORDER BY h.created_at DESC, h.id DESC
        LIMIT 8
    """)
    return render_template(
        "dashboard.html",
        device_counts=device_counts,
        device_total=sum(device_counts.values()),
        request_counts=request_counts,
        by_brand=by_brand,
        brand_max=max([b["n"] for b in by_brand] or [1]),
        waiting=waiting,
        recent=recent,
    )


def user_dashboard():
    my_devices = query("""
        SELECT id, asset_tag, type, brand, model, status
        FROM devices WHERE assigned_to = %s ORDER BY asset_tag
    """, (g.user["id"],))
    my_requests = query("""
        SELECT r.id, r.type, r.status, r.created_at, r.admin_note, d.asset_tag
        FROM requests r
        LEFT JOIN devices d ON d.id = r.device_id
        WHERE r.user_id = %s
        ORDER BY r.updated_at DESC
        LIMIT 5
    """, (g.user["id"],))
    request_counts = counts(
        "SELECT status AS key, count(*) AS n FROM requests WHERE user_id = %s GROUP BY status",
        (g.user["id"],),
    )
    return render_template("dashboard.html", my_devices=my_devices,
                           my_requests=my_requests, request_counts=request_counts)
