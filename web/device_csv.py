import csv
import io
from datetime import date

from flask import (Blueprint, Response, flash, redirect, render_template,
                   request, url_for)

from auth import admin_required
from db import commit, execute, query
from devices import clean_device, filtered_devices, log

bp = Blueprint("device_csv", __name__, url_prefix="/devices")

EXPORT_COLUMNS = ["asset_tag", "serial_number", "type", "brand", "model",
                  "status", "owner", "purchase_date", "notes"]
REQUIRED_COLUMNS = {"asset_tag", "serial_number", "type", "brand", "model"}


@bp.route("/export.csv")
@admin_required
def export():
    devices, _, _ = filtered_devices(request.args)

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(EXPORT_COLUMNS)
    for d in devices:
        writer.writerow([
            d["asset_tag"], d["serial_number"], d["type"], d["brand"], d["model"],
            d["status"], d["owner_username"] or "", d["purchase_date"] or "", d["notes"] or "",
        ])

    # BOM so Excel opens it as UTF-8 and the accents survive
    body = "﻿" + out.getvalue()
    filename = f"devices-{date.today().isoformat()}.csv"
    return Response(body, mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


def read_csv(text):
    lines = text.splitlines()
    if not lines:
        raise ValueError("The file is empty.")

    header = lines[0]
    delimiter = ";" if header.count(";") > header.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    reader.fieldnames = [(f or "").strip().lower() for f in reader.fieldnames or []]

    missing = REQUIRED_COLUMNS - set(reader.fieldnames)
    if missing:
        raise ValueError("Missing column(s): " + ", ".join(sorted(missing)))
    return reader


def import_devices(text):
    reader = read_csv(text)

    tags, serials = {}, {}
    for d in query("SELECT id, asset_tag, serial_number FROM devices"):
        tags[d["asset_tag"].upper()] = ("db", d["id"])
        serials[d["serial_number"].upper()] = ("db", d["id"])

    results = []
    for line, raw in enumerate(reader, start=2):
        data, errs = clean_device(raw)
        row = {"line": line, "data": data, "device_id": None}

        if errs:
            results.append({**row, "outcome": "error", "message": " ".join(errs)})
            continue

        clash = None
        for key, seen, label in ((data["asset_tag"], tags, "Asset tag"),
                                 (data["serial_number"], serials, "Serial number")):
            hit = seen.get(key.upper())
            if hit and not clash:
                where, ref = hit
                if where == "db":
                    clash = (f"{label} {key} is already in the inventory.", ref)
                else:
                    clash = (f"{label} {key} is already on line {ref} of this file.", None)

        if clash:
            results.append({**row, "outcome": "duplicate", "message": clash[0], "device_id": clash[1]})
            continue

        new = execute("""
            INSERT INTO devices (asset_tag, serial_number, type, brand, model, purchase_date, notes)
            VALUES (%(asset_tag)s, %(serial_number)s, %(type)s, %(brand)s, %(model)s,
                    %(purchase_date)s, %(notes)s)
            RETURNING id
        """, data)
        log(new["id"], "created", "Imported from CSV")
        tags[data["asset_tag"].upper()] = ("file", line)
        serials[data["serial_number"].upper()] = ("file", line)
        results.append({**row, "outcome": "added", "message": "Added", "device_id": new["id"]})

    commit()
    return results


@bp.route("/import", methods=["GET", "POST"])
@admin_required
def import_csv():
    if request.method == "GET":
        return render_template("devices/import.html", results=None)

    file = request.files.get("file")
    if not file or not file.filename:
        flash("Pick a CSV file first.", "error")
        return redirect(url_for("device_csv.import_csv"))

    try:
        text = file.read().decode("utf-8-sig")
        results = import_devices(text)
    except UnicodeDecodeError:
        flash("The file isn't UTF-8. In Excel use 'CSV UTF-8' when saving.", "error")
        return redirect(url_for("device_csv.import_csv"))
    except (ValueError, csv.Error) as e:
        flash(f"Couldn't read the file: {e}", "error")
        return redirect(url_for("device_csv.import_csv"))

    counts = {k: sum(r["outcome"] == k for r in results) for k in ("added", "duplicate", "error")}
    return render_template("devices/import.html", results=results, counts=counts,
                           filename=file.filename)
