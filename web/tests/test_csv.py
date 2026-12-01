import csv
import io

import pytest
from flask import g

from conftest import SAMPLE_CSV
from device_csv import import_devices


@pytest.fixture
def run_import(app, sql):
    admin = sql("SELECT * FROM users WHERE username = 'admin'")[0]

    def run(text):
        with app.test_request_context():
            g.user = admin
            return import_devices(text)
    return run


def outcomes(results):
    return {r["line"]: r["outcome"] for r in results}


def count_devices(sql):
    return sql("SELECT count(*) AS n FROM devices")[0]["n"]


def upload(client, content, name="devices.csv"):
    return client.post("/devices/import", data={"file": (io.BytesIO(content), name)},
                       content_type="multipart/form-data", follow_redirects=True)


def test_sample_file(run_import, sql):
    results = run_import(SAMPLE_CSV.read_text(encoding="utf-8"))
    assert outcomes(results) == {
        2: "added", 3: "added", 4: "added",
        5: "duplicate", 6: "duplicate",
        7: "error", 8: "error", 9: "error",
        10: "duplicate",
        11: "added",
    }
    assert count_devices(sql) == 29

    new = sql("SELECT status, assigned_to FROM devices WHERE asset_tag = 'PC-0030'")[0]
    assert (new["status"], new["assigned_to"]) == ("in_stock", None)


def test_duplicate_messages_say_what_matched(run_import):
    results = {r["line"]: r for r in run_import(SAMPLE_CSV.read_text(encoding="utf-8"))}
    assert "Asset tag PC-0001" in results[5]["message"]
    assert "Serial number HP840-5CD3401KQ" in results[6]["message"]
    assert "line 2" in results[10]["message"]


def test_importing_twice_adds_nothing_new(run_import, sql):
    run_import(SAMPLE_CSV.read_text(encoding="utf-8"))
    again = run_import(SAMPLE_CSV.read_text(encoding="utf-8"))
    assert [r["outcome"] for r in again].count("added") == 0
    assert count_devices(sql) == 29


def test_duplicates_are_never_overwritten(run_import, sql):
    before = sql("SELECT * FROM devices WHERE asset_tag = 'PC-0001'")[0]
    run_import(
        "asset_tag,serial_number,type,brand,model\n"
        "PC-0001,SOMETHING-ELSE,desktop,Apple,Mac mini\n"
    )
    assert sql("SELECT * FROM devices WHERE asset_tag = 'PC-0001'")[0] == before


def test_duplicate_check_ignores_case(run_import):
    results = run_import(
        "asset_tag,serial_number,type,brand,model\n"
        "pc-0001,NEW-1,laptop,Dell,X\n"
        "PC-0200,dl5440-7qk2m1,laptop,Dell,X\n"
    )
    assert outcomes(results) == {2: "duplicate", 3: "duplicate"}


def test_semicolons_and_odd_headers(run_import, sql):
    results = run_import(
        " Asset_Tag ;Serial_Number;TYPE;Brand;Model;Status\n"
        "PC-0200;NEW-1;Laptop;Dell;Latitude 3440;deployed\n"
    )
    assert outcomes(results) == {2: "added"}
    assert sql("SELECT type, status FROM devices WHERE asset_tag = 'PC-0200'")[0] == {
        "type": "laptop", "status": "in_stock",
    }


def test_missing_columns(run_import):
    with pytest.raises(ValueError, match="Missing column"):
        run_import("asset_tag,brand\nPC-0200,Dell\n")


def test_upload_page_shows_the_summary(client, login):
    login("admin")
    r = upload(client, SAMPLE_CSV.read_bytes())
    assert b"<span>4</span>added" in r.data
    assert b"<span>3</span>skipped" in r.data
    assert b"<span>3</span>with errors" in r.data


def test_upload_rejects_non_utf8(client, login, sql):
    login("admin")
    r = upload(client, "asset_tag,serial_number,type,brand,model\nPC-0200,X,laptop,Dell,Ő\n".encode("cp1250"))
    assert b"UTF-8. In Excel" in r.data
    assert count_devices(sql) == 25


def read_export(client, query=""):
    r = client.get("/devices/export.csv" + query)
    assert r.status_code == 200
    assert r.mimetype == "text/csv"
    return list(csv.DictReader(io.StringIO(r.data.decode("utf-8-sig"))))


def test_export_everything(client, login):
    login("admin")
    rows = read_export(client)
    assert len(rows) == 25
    pc1 = next(r for r in rows if r["asset_tag"] == "PC-0001")
    assert (pc1["status"], pc1["owner"]) == ("deployed", "nagy.peter")


def test_export_uses_the_filters(client, login):
    login("admin")
    rows = read_export(client, "?status=deployed")
    assert len(rows) == 8
    assert all(r["status"] == "deployed" for r in rows)


def test_export_then_import_is_all_duplicates(client, login, run_import, sql):
    login("admin")
    r = client.get("/devices/export.csv")
    results = run_import(r.data.decode("utf-8-sig"))
    assert {r["outcome"] for r in results} == {"duplicate"}
    assert count_devices(sql) == 25
