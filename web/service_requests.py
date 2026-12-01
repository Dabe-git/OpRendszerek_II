from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, url_for)

from auth import admin_required, login_required
from db import commit, execute, query
from devices import log

bp = Blueprint("requests", __name__, url_prefix="/requests")

TYPES = ["repair", "replacement"]
STATUSES = ["open", "in_progress", "done", "rejected"]
NEXT_STATUS = {
    "open": ["in_progress", "rejected"],
    "in_progress": ["done", "rejected"],
    "done": [],
    "rejected": [],
}

BASE_SQL = """
    SELECT r.*, u.full_name AS requester, d.asset_tag, d.brand, d.model
    FROM requests r
    JOIN users u ON u.id = r.user_id
    LEFT JOIN devices d ON d.id = r.device_id
"""


@bp.route("/")
@login_required
def list_requests():
    sql = BASE_SQL + " WHERE 1 = 1"
    params = []

    if g.user["role"] != "admin":
        sql += " AND r.user_id = %s"
        params.append(g.user["id"])

    status = request.args.get("status", "")
    if status in STATUSES:
        sql += " AND r.status = %s"
        params.append(status)

    sql += """ ORDER BY CASE r.status WHEN 'open' THEN 0 WHEN 'in_progress' THEN 1 ELSE 2 END,
               r.created_at DESC"""
    reqs = query(sql, params)
    return render_template("requests/list.html", reqs=reqs, statuses=STATUSES, status=status)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    my_devices = query("""
        SELECT id, asset_tag, brand, model FROM devices
        WHERE assigned_to = %s ORDER BY asset_tag
    """, (g.user["id"],))
    form = {"device_id": request.args.get("device_id", type=int)}

    if request.method == "POST":
        form = {
            "device_id": request.form.get("device_id", type=int),
            "type": request.form.get("type", ""),
            "description": request.form.get("description", "").strip(),
        }
        errs = []
        if form["device_id"] not in [d["id"] for d in my_devices]:
            errs.append("Pick one of your devices.")
        if form["type"] not in TYPES:
            errs.append("Pick repair or replacement.")
        if len(form["description"]) < 5:
            errs.append("Describe the problem in a few words.")

        if not errs:
            busy = query("""
                SELECT id FROM requests
                WHERE device_id = %s AND status IN ('open', 'in_progress')
            """, (form["device_id"],), one=True)
            if busy:
                errs.append(f"This device already has an open request (#{busy['id']}).")

        if not errs:
            row = execute("""
                INSERT INTO requests (user_id, device_id, type, description)
                VALUES (%s, %s, %s, %s) RETURNING id
            """, (g.user["id"], form["device_id"], form["type"], form["description"]))
            log(form["device_id"], "request", f"{form['type'].capitalize()} request #{row['id']} opened")
            commit()
            flash("Request sent, an admin will look at it soon.", "success")
            return redirect(url_for("requests.detail", request_id=row["id"]))

        for e in errs:
            flash(e, "error")

    return render_template("requests/form.html", devices=my_devices, form=form, types=TYPES)


@bp.route("/<int:request_id>")
@login_required
def detail(request_id):
    req = query(BASE_SQL + " WHERE r.id = %s", (request_id,), one=True)
    if req is None:
        abort(404)
    if g.user["role"] != "admin" and req["user_id"] != g.user["id"]:
        abort(403)
    return render_template("requests/detail.html", req=req, next_status=NEXT_STATUS[req["status"]])


@bp.route("/<int:request_id>/update", methods=["POST"])
@admin_required
def update(request_id):
    req = query("SELECT * FROM requests WHERE id = %s", (request_id,), one=True)
    if req is None:
        abort(404)

    new_status = request.form.get("status", "")
    note = request.form.get("admin_note", "").strip() or None
    back = redirect(url_for("requests.detail", request_id=request_id))

    if new_status not in NEXT_STATUS[req["status"]]:
        flash("That status change isn't allowed.", "error")
        return back

    execute("""
        UPDATE requests
        SET status = %s, admin_note = COALESCE(%s, admin_note), updated_at = now()
        WHERE id = %s
    """, (new_status, note, request_id))

    if req["device_id"]:
        details = f"{req['type'].capitalize()} request #{request_id}: {new_status.replace('_', ' ')}"
        if note:
            details += f" ({note})"
        log(req["device_id"], "request", details)

    commit()
    flash(f"Request #{request_id} is now {new_status.replace('_', ' ')}.", "success")
    return back
