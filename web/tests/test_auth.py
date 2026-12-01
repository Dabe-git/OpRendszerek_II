import pytest


def test_login_page_loads(client):
    r = client.get("/login")
    assert r.status_code == 200
    assert b"Log in" in r.data


def test_pages_need_login(client):
    r = client.get("/devices/")
    assert r.status_code == 302
    assert r.headers["Location"] == "/login?next=/devices/"


def test_login_with_right_password(client):
    r = client.post("/login", data={"username": "admin", "password": "admin123"})
    assert r.status_code == 302
    assert r.headers["Location"] == "/"
    assert client.get("/").status_code == 200


@pytest.mark.parametrize("username, password", [
    ("admin", "wrong"),
    ("nobody", "admin123"),
    ("nagy.peter", "admin123"),
])
def test_login_with_wrong_credentials(client, username, password):
    r = client.post("/login", data={"username": username, "password": password})
    assert r.status_code == 200
    assert b"Wrong username or password" in r.data
    assert client.get("/").status_code == 302


def test_login_sends_you_back_where_you_were(client):
    r = client.post("/login?next=/requests/", data={"username": "nagy.peter", "password": "user123"})
    assert r.headers["Location"] == "/requests/"


def test_login_ignores_outside_redirects(client):
    r = client.post("/login?next=//evil.com", data={"username": "admin", "password": "admin123"})
    assert r.headers["Location"] == "/"


def test_logout(client, login):
    login("admin")
    client.get("/logout")
    assert client.get("/").status_code == 302


def test_passwords_are_stored_hashed(sql):
    hashes = [r["password_hash"] for r in sql("SELECT password_hash FROM users")]
    assert all(h.startswith("pbkdf2:sha256:") for h in hashes)
    assert len(set(hashes)) == len(hashes)


@pytest.mark.parametrize("path", [
    "/devices/new",
    "/devices/1/edit",
    "/devices/history",
    "/devices/import",
    "/devices/export.csv",
])
def test_users_cant_open_admin_pages(client, login, path):
    login("nagy.peter")
    assert client.get(path).status_code == 403


def test_users_cant_do_admin_actions(client, login, device_id):
    login("nagy.peter")
    pc = device_id("PC-0001")
    assert client.post(f"/devices/{pc}/action", data={"action": "retire"}).status_code == 403
    assert client.post(f"/devices/{pc}/delete").status_code == 403
    assert client.post("/requests/1/update", data={"status": "done"}).status_code == 403
