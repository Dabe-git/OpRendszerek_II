def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.get_json() == {"status": "ok"}


def test_admin_dashboard(client, login):
    login("admin")
    page = client.get("/").data
    assert b'<span class="tile-value">25</span>' in page
    assert b"Needs attention" in page
    assert b"nav-count" in page


def test_user_dashboard(client, login):
    login("nagy.peter")
    page = client.get("/").data
    assert b"PC-0001" in page and b"PC-0006" in page
    assert b"Needs attention" not in page
    assert b"nav-count" not in page


def test_unknown_page(client, login):
    login("admin")
    assert client.get("/nope").status_code == 404
