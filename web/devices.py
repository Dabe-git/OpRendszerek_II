from datetime import date

from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, url_for)
from psycopg2 import errors

from auth import admin_required, login_required
from db import commit, execute, get_db, query

bp = Blueprint("devices", __name__, url_prefix="/devices")

STATUSES = ["in_stock", "deployed", "in_repair", "retired"]
TYPES = ["laptop", "desktop"]
FIELDS = {
    "asset_tag": "Asset tag",
    "serial_number": "Serial number",
    "type": "Type",
    "brand": "Brand",
    "model": "Model",
    "purchase_date": "Purchase date",
    "notes": "Notes",
}

# action -> (statuses it's allowed from, name written to the history log)
ACTIONS = {
    "deploy": (["in_stock"], "deployed"),
    "receive": (["deployed"], "received"),
    "repair": (["in_stock", "deployed"], "in_repair"),
    "repair_done": (["in_repair"], "repaired"),
    "retire": (["in_stock", "in_repair"], "retired"),
}


def clean_device(raw):
    data = {f: (raw.get(f) or "").strip() for f in FIELDS}
    errs = []

    for f in ("asset_tag", "serial_number", "brand", "model"):
        if not data[f]:
            errs.append(f"{FIELDS[f]} is required.")

    data["type"] = data["type"].lower()
    if data["type"] not in TYPES:
        errs.append("Type must be laptop or desktop.")

    if data["purchase_date"]:
        try:
            date.fromisoformat(data["purchase_date"])
        except ValueError:
            errs.append("Purchase date must look like 2024-03-15.")

    data["purchase_date"] = data["purchase_date"] or None
    data["notes"] = data["notes"] or None
    return data, errs


def log(device_id, action, details=None):
    execute(
        "INSERT INTO device_history (device_id, actor_id, action, details) VALUES (%s, %s, %s, %s)",
        (device_id, g.user["id"], action, details),
    )


def get_device(device_id):
    device = query("""
        SELECT d.*, u.full_name AS owner
        FROM devices d
        LEFT JOIN users u ON u.id = d.assigned_to
        WHERE d.id = %s
    """, (device_id,), one=True)
    if device is None:
        abort(404)
    return device


def filtered_devices(args):
    sql = """
        SELECT d.*, u.full_name AS owner, u.username AS owner_username
        FROM devices d
        LEFT JOIN users u ON u.id = d.assigned_to
        WHERE 1 = 1
    """
    params = []

    if g.user["role"] != "admin":
        sql += " AND d.assigned_to = %s"
        params.append(g.user["id"])

    status = args.get("status", "")
    if status in STATUSES:
        sql += " AND d.status = %s"
        params.append(status)

    q = args.get("q", "").strip()
    if q:
        sql += """ AND (d.asset_tag ILIKE %s OR d.serial_number ILIKE %s
                   OR d.brand ILIKE %s OR d.model ILIKE %s OR u.full_name ILIKE %s)"""
        params += [f"%{q}%"] * 5

    sql += " ORDER BY d.asset_tag"
    return query(sql, params), status, q


@bp.route("/")
@login_required
def list_devices():
    devices, status, q = filtered_devices(request.args)
    return render_template("devices/list.html", devices=devices,
                           statuses=STATUSES, status=status, q=q)


@bp.route("/<int:device_id>")
@login_required
def detail(device_id):
    device = get_device(device_id)
    if g.user["role"] != "admin" and device["assigned_to"] != g.user["id"]:
        abort(403)

    history = query("""
        SELECT h.*, u.full_name AS actor
        FROM device_history h
        LEFT JOIN users u ON u.id = h.actor_id
        WHERE h.device_id = %s
        ORDER BY h.created_at DESC, h.id DESC
    """, (device_id,))
    reqs = query("""
        SELECT r.*, u.full_name AS requester
        FROM requests r
        JOIN users u ON u.id = r.user_id
        WHERE r.device_id = %s
        ORDER BY r.created_at DESC
    """, (device_id,))
    users = query("SELECT id, full_name FROM users ORDER BY full_name")
    return render_template("devices/detail.html", device=device, history=history,
                           reqs=reqs, users=users, actions=ACTIONS)


@bp.route("/new", methods=["GET", "POST"])
@admin_required
def create():
    data = {}
    if request.method == "POST":
        data, errs = clean_device(request.form)
        if not errs:
            try:
                row = execute("""
                    INSERT INTO devices (asset_tag, serial_number, type, brand, model, purchase_date, notes)
                    VALUES (%(asset_tag)s, %(serial_number)s, %(type)s, %(brand)s, %(model)s,
                            %(purchase_date)s, %(notes)s)
                    RETURNING id
                """, data)
                log(row["id"], "created", "Added to inventory")
                commit()
                flash(f"{data['asset_tag']} added.", "success")
                return redirect(url_for("devices.detail", device_id=row["id"]))
            except errors.UniqueViolation:
                get_db().rollback()
                errs.append("A device with this asset tag or serial number already exists.")
        for e in errs:
            flash(e, "error")

    return render_template("devices/form.html", device=data, types=TYPES, editing=False)


@bp.route("/<int:device_id>/edit", methods=["GET", "POST"])
@admin_required
def edit(device_id):
    device = get_device(device_id)
    data = device

    if request.method == "POST":
        data, errs = clean_device(request.form)
        if not errs:
            changes = [
                f"{label}: {device[f] or '—'} → {data[f] or '—'}"
                for f, label in FIELDS.items()
                if str(device[f] or "") != str(data[f] or "")
            ]
            if not changes:
                flash("Nothing changed.", "info")
                return redirect(url_for("devices.detail", device_id=device_id))
            try:
                execute("""
                    UPDATE devices
                    SET asset_tag = %(asset_tag)s, serial_number = %(serial_number)s, type = %(type)s,
                        brand = %(brand)s, model = %(model)s, purchase_date = %(purchase_date)s,
                        notes = %(notes)s
                    WHERE id = %(id)s
                """, {**data, "id": device_id})
                log(device_id, "updated", "; ".join(changes))
                commit()
                flash("Device updated.", "success")
                return redirect(url_for("devices.detail", device_id=device_id))
            except errors.UniqueViolation:
                get_db().rollback()
                errs.append("Another device already has this asset tag or serial number.")
        for e in errs:
            flash(e, "error")

    return render_template("devices/form.html", device=data, types=TYPES,
                           editing=True, device_id=device_id)


@bp.route("/<int:device_id>/delete", methods=["POST"])
@admin_required
def delete(device_id):
    device = get_device(device_id)
    if device["status"] == "deployed":
        flash("Receive the device back before deleting it.", "error")
        return redirect(url_for("devices.detail", device_id=device_id))

    execute("DELETE FROM devices WHERE id = %s", (device_id,))
    commit()
    flash(f"{device['asset_tag']} deleted.", "success")
    return redirect(url_for("devices.list_devices"))


@bp.route("/<int:device_id>/action", methods=["POST"])
@admin_required
def action(device_id):
    device = get_device(device_id)
    act = request.form.get("action")
    back = redirect(url_for("devices.detail", device_id=device_id))

    if act not in ACTIONS or device["status"] not in ACTIONS[act][0]:
        flash("That action isn't possible for this device right now.", "error")
        return back

    owner_id = device["assigned_to"]

    if act == "deploy":
        user = query("SELECT id, full_name FROM users WHERE id = %s",
                     (request.form.get("user_id", type=int),), one=True)
        if user is None:
            flash("Pick who gets the device.", "error")
            return back
        status, owner_id = "deployed", user["id"]
        details = f"Deployed to {user['full_name']}"
    elif act == "receive":
        status, owner_id = "in_stock", None
        details = f"Received back from {device['owner']}"
    elif act == "repair":
        status = "in_repair"
        details = "Sent to repair"
    elif act == "repair_done":
        if owner_id:
            status = "deployed"
            details = f"Back from repair, returned to {device['owner']}"
        else:
            status = "in_stock"
            details = "Back from repair, put in stock"
    else:
        status, owner_id = "retired", None
        details = "Retired"

    note = request.form.get("note", "").strip()
    if note:
        details += f" ({note})"

    execute("UPDATE devices SET status = %s, assigned_to = %s WHERE id = %s",
            (status, owner_id, device_id))
    log(device_id, ACTIONS[act][1], details)
    commit()
    flash(details + ".", "success")
    return back


@bp.route("/history")
@admin_required
def history():
    events = query("""
        SELECT h.*, d.asset_tag, u.full_name AS actor
        FROM device_history h
        JOIN devices d ON d.id = h.device_id
        LEFT JOIN users u ON u.id = h.actor_id
        ORDER BY h.created_at DESC, h.id DESC
        LIMIT 200
    """)
    return render_template("devices/history.html", events=events)
