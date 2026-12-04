# OpRendszerek_II – Device Inventory

*Beadandó – Operációs rendszerek 2. gyakorlat*

![CI](https://github.com/Dabe-git/OpRendszerek_II/actions/workflows/ci.yml/badge.svg)

A small IT inventory app. Admins keep track of the company's PCs: who has which one, what's in repair and what's been retired. Users can see their own devices and report problems with them. It runs as two Docker containers, a Flask web app and a PostgreSQL database, on an Ubuntu Server VM in VirtualBox.

## Running it

On a machine with Docker:

```
git clone https://github.com/Dabe-git/OpRendszerek_II.git
cd OpRendszerek_II
cp .env.example .env
docker compose up --build -d
```

Then open http://localhost:8080. The admin accounts are `admin` and `kovacs.anna` (password `admin123`). The normal users are `nagy.peter`, `szabo.eszter`, `toth.bence`, `horvath.lilla` and `varga.mate` (password `user123`).

`docker compose ps` shows whether both containers are up and healthy, `docker compose logs -f web` follows the app's log, and `docker compose down -v` stops everything and wipes the database, so the next start begins from the seed data again.

## The VM

The VM runs Ubuntu Server, and its network adapter is set to NAT. With NAT the VM can reach the internet (for apt, git and Docker images), but nothing outside can reach the VM directly. So I added two port forwarding rules in VirtualBox (Settings → Network → Adapter 1 → Port Forwarding):

```
host 2222  →  VM 22     SSH
host 8080  →  VM 8080   the web app
```

That way I can SSH in from the host with `ssh -p 2222 dabe@localhost`, and the app is at `localhost:8080` in the host's browser. A request travels through two forwards: VirtualBox passes it from the host to the VM, then Docker passes it from the VM into the `web` container.

Docker came from Docker's own apt repository rather than Ubuntu's `docker.io` package, because that one is often out of date and the project needs the Compose v2 plugin (`docker compose`, with a space). After installing it, I ran `sudo systemctl enable docker` so Docker starts on boot, and `sudo usermod -aG docker $USER` so I don't need `sudo` for every command.

## How the pieces fit together

```
 browser ──► :8080 ──► ┌───────────────┐    DATABASE_URL     ┌────────────────┐
                       │  web          │ ──────────────────► │  db            │
                       │  Flask        │    host "db",       │  PostgreSQL 16 │
                       │  + Gunicorn   │    port 5432        │  init.sql      │
                       └───────────────┘                     └───────┬────────┘
                                                                     │
                                                              volume: pgdata
```

`docker-compose.yml` describes both containers. Compose puts them on a private network where the service names work as hostnames, so the app reaches the database simply as `db`. The database has no port published at all, so only the app can talk to it.

Postgres needs a few seconds to start up, so `db` has a healthcheck (`pg_isready`), and `web` only starts once that passes. `web` also has its own healthcheck on `/health`, which runs `SELECT 1`, so "healthy" means the app is up and can reach the database. Both containers have `restart: unless-stopped`, so they come back by themselves after a crash or a VM reboot.

The data lives in the `pgdata` volume rather than inside the container, so it survives `docker compose down`. On the very first start, when the volume is empty, Postgres runs `db/init.sql`, which creates the tables and loads some sample data.

### Where the passwords come from

The passwords aren't in the repo. They live in a `.env` file next to `docker-compose.yml`, which is in `.gitignore`. The repo only has `.env.example` as a template.

They get from that file to the programs in three steps:

1. When you run `docker compose up`, Compose reads `.env` and fills in every `${...}` in `docker-compose.yml`. So `POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}` becomes `POSTGRES_PASSWORD: change-me`.
2. Everything under `environment:` is set as an environment variable inside the container, just like `docker run -e`. You can check with `docker compose exec db env | grep POSTGRES`.
3. The program inside reads those variables. The official Postgres image has a startup script that looks for exactly `POSTGRES_DB`, `POSTGRES_USER` and `POSTGRES_PASSWORD`, and uses them to create the database and its user on first start. On the web side, `db.py` reads `DATABASE_URL` with `os.environ`.

```
.env  ──►  docker-compose.yml  ──┬──►  db:  POSTGRES_USER / POSTGRES_PASSWORD  ──►  creates the user
                                 └──►  web: DATABASE_URL=postgresql://user:pass@db:5432/inventory  ──►  logs in
```

Both containers get their values from the same `.env`, so the app always logs in with the same password the database was created with.

The catch is that Postgres only reads these variables the first time. After that, the password is stored in the volume. If you change `.env` later, you have to run `docker compose down -v` and start again.

## What the app does

Users see their own devices and their history, and can open a repair or replacement request for any of them. They can then follow its status and read the admin's reply.

Admins get a dashboard with the counts, the oldest open requests and the latest activity. They can add, edit and delete devices, search and filter the list, and move devices through their lifecycle. Only sensible moves are allowed:

```
in_stock ──deploy──► deployed ──receive──► in_stock
in_stock / deployed ──repair──► in_repair ──repair done──► back to the owner (or to stock)
in_stock / in_repair ──retire──► retired
```

Every change goes into a history log. Requests go `open → in_progress → done / rejected`, with a note from the admin. The device list can be exported to CSV, and devices can be imported from CSV. The import only ever adds new devices: rows whose asset tag or serial number already exists are skipped and highlighted, and broken rows are reported line by line. `samples/devices_import.csv` is a good file to try it with.

## The database

There are four tables: `users`, `devices`, `requests` and `device_history`, which has one row per event. Passwords are stored as PBKDF2 hashes.

The rules are enforced by the database too, not just the Python code. Every status and role has a `CHECK` constraint, a deployed device must have an owner, and a device in stock or retired can't have one. On top of that there are foreign keys, and the asset tag and serial number are unique.

## Code layout

```
db/init.sql             tables + sample data
web/app.py              creates the app, error pages, /health
web/db.py               database connection and small query helpers
web/auth.py             login/logout, login_required, admin_required
web/dashboard.py        start page
web/devices.py          devices and their lifecycle
web/service_requests.py repair/replacement requests
web/device_csv.py       CSV export and import
web/templates/          HTML pages (base.html is the shared layout)
web/tests/              pytest tests
```

## Tests and CI

There are 60 pytest tests, and they run against a real PostgreSQL database. Before each test, the schema is dropped and rebuilt from `init.sql`, so every test starts from the same data. They use a separate `inventory_test` database, and refuse to run against any database whose name doesn't end in `_test`, so they can't wipe the real one.

```
docker compose --profile test run --rm tests
```

The `tests` service sits behind a Compose profile, so a normal `docker compose up` doesn't start it.

GitHub Actions runs two jobs on every push and pull request. The first runs the tests against a Postgres container. The second builds the real setup with `docker compose up --build --wait`, then checks `/health` and the login page with `curl`.
