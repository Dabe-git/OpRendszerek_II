from flask import Blueprint, g, render_template, request

from auth import login_required
from db import query

bp = Blueprint("devices", __name__, url_prefix="/devices")

STATUSES = ["in_stock", "deployed", "in_repair", "retired"]


@bp.route("/")
@login_required
def list_devices():
    sql = """
        SELECT d.*, u.full_name AS owner
        FROM devices d
        LEFT JOIN users u ON u.id = d.assigned_to
        WHERE 1 = 1
    """
    params = []

    if g.user["role"] != "admin":
        sql += " AND d.assigned_to = %s"
        params.append(g.user["id"])

    status = request.args.get("status", "")
    if status in STATUSES:
        sql += " AND d.status = %s"
        params.append(status)

    q = request.args.get("q", "").strip()
    if q:
        sql += """ AND (d.asset_tag ILIKE %s OR d.serial_number ILIKE %s
                   OR d.brand ILIKE %s OR d.model ILIKE %s OR u.full_name ILIKE %s)"""
        params += [f"%{q}%"] * 5

    sql += " ORDER BY d.asset_tag"
    devices = query(sql, params)
    return render_template("devices/list.html", devices=devices,
                           statuses=STATUSES, status=status, q=q)
