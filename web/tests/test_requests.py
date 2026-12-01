def requests_for(sql, did):
    return sql("SELECT * FROM requests WHERE device_id = %s ORDER BY id", (did,))


def count_requests(sql):
    return sql("SELECT count(*) AS n FROM requests")[0]["n"]


def test_user_can_open_a_request(client, login, sql, device_id):
    me = login("nagy.peter")
    pc = device_id("PC-0006")
    r = client.post("/requests/new", data={
        "device_id": pc, "type": "repair", "description": "Screen flickers",
    })
    assert r.status_code == 302

    [req] = requests_for(sql, pc)
    assert (req["status"], req["user_id"], req["type"]) == ("open", me, "repair")

    log = sql("SELECT details FROM device_history WHERE device_id = %s AND action = 'request'", (pc,))
    assert log[0]["details"] == f"Repair request #{req['id']} opened"


def test_cant_request_for_someone_elses_device(client, login, sql, device_id):
    login("nagy.peter")
    r = client.post("/requests/new", data={
        "device_id": device_id("PC-0002"), "type": "repair", "description": "Not mine lol",
    })
    assert b"Pick one of your devices" in r.data
    assert count_requests(sql) == 5


def test_only_one_open_request_per_device(client, login, sql, device_id):
    login("nagy.peter")
    r = client.post("/requests/new", data={
        "device_id": device_id("PC-0001"), "type": "repair", "description": "Still broken",
    })
    assert b"already has an open request" in r.data
    assert count_requests(sql) == 5


def test_admin_moves_a_request_forward(client, login, sql, device_id):
    login("admin")
    [req] = requests_for(sql, device_id("PC-0002"))

    client.post(f"/requests/{req['id']}/update", data={"status": "in_progress", "admin_note": "Looking at it"})
    [req] = requests_for(sql, device_id("PC-0002"))
    assert (req["status"], req["admin_note"]) == ("in_progress", "Looking at it")

    client.post(f"/requests/{req['id']}/update", data={"status": "done", "admin_note": ""})
    [req] = requests_for(sql, device_id("PC-0002"))
    assert (req["status"], req["admin_note"]) == ("done", "Looking at it")


def test_request_cant_skip_steps(client, login, sql, device_id):
    login("admin")
    [req] = requests_for(sql, device_id("PC-0002"))
    client.post(f"/requests/{req['id']}/update", data={"status": "done"})
    assert requests_for(sql, device_id("PC-0002"))[0]["status"] == "open"


def test_closed_request_stays_closed(client, login, sql, device_id):
    login("admin")
    [req] = requests_for(sql, device_id("PC-0004"))
    assert req["status"] == "done"
    client.post(f"/requests/{req['id']}/update", data={"status": "in_progress"})
    assert requests_for(sql, device_id("PC-0004"))[0]["status"] == "done"


def test_user_sees_only_own_requests(client, login):
    login("nagy.peter")
    assert b"1 request" in client.get("/requests/").data


def test_user_cant_open_someone_elses_request(client, login, sql, device_id):
    login("nagy.peter")
    [req] = requests_for(sql, device_id("PC-0002"))
    assert client.get(f"/requests/{req['id']}").status_code == 403
