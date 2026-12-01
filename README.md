# OpRendszerek_II – Device Inventory

Beadandó – Operációs rendszerek 2. gyakorlat

A small IT inventory app: admins keep track of company PCs (who has which one, what's in repair, what's retired), users can report problems with their own devices. Two containers, a Flask web app and a PostgreSQL database, started together with Docker Compose on an Ubuntu Server VM.

![CI](https://github.com/Dabe-git/OpRendszerek_II/actions/workflows/ci.yml/badge.svg)

## Quick start

```
git clone https://github.com/Dabe-git/OpRendszerek_II.git
cd OpRendszerek_II
cp .env.example .env      # set the passwords in here
docker compose up --build -d
```

Open http://localhost:8080

| User | Password | Role |
|---|---|---|
| `admin`, `kovacs.anna` | `admin123` | admin |
| `nagy.peter`, `szabo.eszter`, `toth.bence`, `horvath.lilla`, `varga.mate` | `user123` | user |

## How it fits together

```
 browser ──► :8080 ──► ┌───────────────┐    DATABASE_URL     ┌────────────────┐
                       │  web          │ ──────────────────► │  db            │
                       │  Flask        │    host "db",       │  PostgreSQL 16 │
                       │  + Gunicorn   │    port 5432        │  init.sql      │
                       └───────────────┘                     └───────┬────────┘
                                                                     │
                                                              volume: pgdata
```

- Compose puts both containers on one network, so the web app reaches the database simply as `db`.
- `web` only starts once `db` passes its healthcheck (`pg_isready`).
- `web` has its own healthcheck on `/health`, which runs `SELECT 1`.
- Passwords and the Flask secret come from `.env`, which is never committed.
- On first start Postgres runs `db/init.sql` (tables + seed data). The data then lives in the `pgdata` volume.

On the VM, VirtualBox NAT forwards host `8080 → 8080` (web) and `2222 → 22` (SSH).

## Features

**Users**
- See their own devices and their history
- Open repair / replacement requests for their devices, follow their status and read the admin's note

**Admins**
- Dashboard: device and request counts, oldest open requests, devices per brand, recent activity
- Add / edit / delete devices, search and filter by status
- Device lifecycle, only valid moves are allowed:
  ```
  in_stock ──deploy──► deployed ──receive──► in_stock
  in_stock / deployed ──repair──► in_repair ──repair done──► owner (or stock)
  in_stock / in_repair ──retire──► retired
  ```
- History log of every change, per device and globally
- Handle requests: `open → in_progress → done / rejected`, with a note
- CSV export of the (filtered) device list
- CSV import, **add only**: rows matching an existing asset tag or serial number (case-insensitive, also within the same file) are skipped and highlighted, never overwritten. Invalid rows are reported per line, the rest still get imported. Try it with [`samples/devices_import.csv`](samples/devices_import.csv).

## Database

| Table | What's in it |
|---|---|
| `users` | login name, full name, password hash (PBKDF2 + salt), role |
| `devices` | asset tag and serial (both unique), type, brand, model, status, owner |
| `requests` | who, which device, repair / replacement, description, status, admin note |
| `device_history` | one row per event: device, who did it, what, when |

The rules are enforced by the database too, not just the app: `CHECK` constraints on every status and role, a deployed device must have an owner, a device in stock or retired can't have one, plus foreign keys and unique constraints.

## Project layout

```
db/
  Dockerfile          postgres:16-alpine + init.sql
  init.sql            schema + seed data (2 admins, 5 users, 25 PCs, 5 requests)
web/
  Dockerfile          python:3.12-slim, runs the app with Gunicorn
  app.py              creates the app, registers the parts, error pages, /health
  db.py               database connection + query helpers
  auth.py             login / logout, login_required, admin_required
  dashboard.py        start page for admins and users
  devices.py          device list, detail, add / edit / delete, lifecycle actions, history
  service_requests.py repair / replacement requests
  device_csv.py       CSV export and import
  templates/          Jinja templates (base.html is the shared layout)
  static/style.css
  tests/              pytest tests
samples/              example CSV for the import
docker-compose.yml
.env.example
.github/workflows/ci.yml
```

## Tests

60 pytest tests run against a real PostgreSQL database. Before every test the schema is dropped and rebuilt from `init.sql`, so each test starts from the same seed data. They use a separate `inventory_test` database and refuse to run against anything not ending in `_test`.

```
docker compose --profile test run --rm tests
```

The `tests` service is behind a compose profile, so a normal `docker compose up` doesn't start it.

**CI:** GitHub Actions runs on every push to `main` and on every pull request:
1. `tests`: pytest against a PostgreSQL service container
2. `compose`: `docker compose up --build --wait`, then checks `/health` and the login page

## Handy commands

```
docker compose ps                     # what's running, health status
docker compose logs -f web            # follow the web app's logs
docker compose exec db psql -U inventory inventory   # SQL shell
docker compose down                   # stop (data stays)
docker compose down -v                # stop and wipe the database
docker compose up --build -d          # rebuild after code changes
```
