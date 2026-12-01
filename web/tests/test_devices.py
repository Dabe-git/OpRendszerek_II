import psycopg2.errors
import pytest


def device(sql, asset_tag):
    return sql("SELECT * FROM devices WHERE asset_tag = %s", (asset_tag,))[0]


def history(sql, did):
    return [h["action"] for h in sql(
        "SELECT action FROM device_history WHERE device_id = %s ORDER BY created_at, id", (did,))]


def count_devices(sql):
    return sql("SELECT count(*) AS n FROM devices")[0]["n"]


def test_admin_sees_every_device(client, login):
    login("admin")
    assert b"25 devices" in client.get("/devices/").data


def test_user_sees_only_own_devices(client, login):
    login("nagy.peter")
    page = client.get("/devices/").data
    assert b"2 devices" in page
    assert b"PC-0001" in page and b"PC-0006" in page
    assert b"PC-0002" not in page


def test_filter_and_search(client, login):
    login("admin")
    assert b"3 devices" in client.get("/devices/?status=in_repair").data
    assert b"2 devices" in client.get("/devices/?q=thinkcentre").data


def test_user_cant_see_someone_elses_device(client, login, device_id):
    login("nagy.peter")
    assert client.get(f"/devices/{device_id('PC-0002')}").status_code == 403


def test_create_device(client, login, sql):
    login("admin")
    r = client.post("/devices/new", data={
        "asset_tag": "PC-0100", "serial_number": "NEW-1", "type": "laptop",
        "brand": "Dell", "model": "XPS 13", "purchase_date": "2025-01-01",
    })
    assert r.status_code == 302

    new = device(sql, "PC-0100")
    assert new["status"] == "in_stock"
    assert new["assigned_to"] is None
    assert history(sql, new["id"]) == ["created"]


@pytest.mark.parametrize("asset_tag, serial", [
    ("PC-0001", "NEW-2"),
    ("PC-0100", "DL5440-7QK2M1"),
])
def test_create_duplicate_is_rejected(client, login, sql, asset_tag, serial):
    login("admin")
    r = client.post("/devices/new", data={
        "asset_tag": asset_tag, "serial_number": serial, "type": "laptop",
        "brand": "Dell", "model": "XPS 13",
    })
    assert r.status_code == 200
    assert b"already exists" in r.data
    assert count_devices(sql) == 25


def test_create_validates_fields(client, login, sql):
    login("admin")
    r = client.post("/devices/new", data={
        "asset_tag": "PC-0100", "serial_number": "", "type": "tablet",
        "brand": "Dell", "model": "XPS 13", "purchase_date": "01/01/2025",
    })
    assert b"Serial number is required" in r.data
    assert b"Type must be laptop or desktop" in r.data
    assert b"Purchase date must look like" in r.data
    assert count_devices(sql) == 25


def test_edit_logs_what_changed(client, login, sql, device_id):
    login("admin")
    pc = device_id("PC-0010")
    client.post(f"/devices/{pc}/edit", data={
        "asset_tag": "PC-0010", "serial_number": "HP840-5CD3401LR", "type": "laptop",
        "brand": "HP", "model": "EliteBook 860 G10", "purchase_date": "2025-03-02", "notes": "",
    })
    assert device(sql, "PC-0010")["model"] == "EliteBook 860 G10"
    log = sql("SELECT details FROM device_history WHERE device_id = %s AND action = 'updated'", (pc,))
    assert log[0]["details"] == "Model: EliteBook 840 G10 → EliteBook 860 G10"


def test_deploy_and_receive_back(client, login, sql, device_id):
    login("admin")
    pc = device_id("PC-0010")
    mate = sql("SELECT id FROM users WHERE username = 'varga.mate'")[0]["id"]

    client.post(f"/devices/{pc}/action", data={"action": "deploy", "user_id": mate})
    d = device(sql, "PC-0010")
    assert (d["status"], d["assigned_to"]) == ("deployed", mate)

    client.post(f"/devices/{pc}/action", data={"action": "receive"})
    d = device(sql, "PC-0010")
    assert (d["status"], d["assigned_to"]) == ("in_stock", None)

    assert history(sql, pc) == ["created", "deployed", "received"]


def test_repaired_device_goes_back_to_its_owner(client, login, sql, device_id):
    login("admin")
    pc = device_id("PC-0001")
    owner = device(sql, "PC-0001")["assigned_to"]

    client.post(f"/devices/{pc}/action", data={"action": "repair"})
    assert device(sql, "PC-0001")["status"] == "in_repair"

    client.post(f"/devices/{pc}/action", data={"action": "repair_done"})
    d = device(sql, "PC-0001")
    assert (d["status"], d["assigned_to"]) == ("deployed", owner)


@pytest.mark.parametrize("asset_tag, action", [
    ("PC-0010", "receive"),
    ("PC-0001", "deploy"),
    ("PC-0022", "repair"),
    ("PC-0001", "retire"),
    ("PC-0010", "nonsense"),
])
def test_impossible_actions_are_refused(client, login, sql, device_id, asset_tag, action):
    login("admin")
    before = device(sql, asset_tag)
    r = client.post(f"/devices/{device_id(asset_tag)}/action",
                    data={"action": action, "user_id": 3}, follow_redirects=True)
    assert b"possible for this device" in r.data
    assert device(sql, asset_tag) == before


def test_cant_delete_a_deployed_device(client, login, sql, device_id):
    login("admin")
    client.post(f"/devices/{device_id('PC-0001')}/delete")
    assert count_devices(sql) == 25


def test_delete_takes_the_history_with_it(client, login, sql, device_id):
    login("admin")
    pc = device_id("PC-0022")
    client.post(f"/devices/{pc}/delete")
    assert count_devices(sql) == 24
    assert history(sql, pc) == []


def test_database_refuses_deployed_device_without_owner(sql):
    with pytest.raises(psycopg2.errors.CheckViolation):
        sql("UPDATE devices SET status = 'deployed', assigned_to = NULL WHERE asset_tag = 'PC-0010'")


def test_database_refuses_unknown_status(sql):
    with pytest.raises(psycopg2.errors.CheckViolation):
        sql("UPDATE devices SET status = 'lost' WHERE asset_tag = 'PC-0010'")
