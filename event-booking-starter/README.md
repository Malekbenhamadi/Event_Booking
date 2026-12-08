# Event Booking Starter (AWS learning project)

A small web app for learning AWS, not software engineering. Visitors browse seeded events, see remaining tickets, reserve tickets and view a confirmation. **Learning use only**: no payments, no emails, no real personal data (use an optional made-up *alias*).

Stack: Flask + PostgreSQL, server-rendered HTML/CSS, Gunicorn. Everything runs locally with Docker Compose; nothing needs AWS to run.

## 1. Folder tree (put files exactly here)

```
event-booking-starter/
├── README.md
├── .env.example
├── .gitignore
├── .dockerignore
├── Dockerfile
├── compose.yaml
├── requirements.txt
├── manage.py                  # init-db / seed / check-db commands
├── wsgi.py                    # Gunicorn entry point
├── app/
│   ├── __init__.py            # create_app(): wires everything together
│   ├── config.py              # reads environment variables
│   ├── db.py                  # tables + all SQL (transaction, capacity rule)
│   ├── seed_data.py           # sample events
│   ├── validation.py          # form validation
│   ├── security.py            # stateless CSRF token
│   ├── logging_config.py      # JSON logs to stdout
│   ├── routes.py              # pages + /healthz + /readyz
│   ├── static/
│   │   ├── style.css
│   │   └── hero.svg
│   └── templates/
│       ├── base.html
│       ├── events.html
│       ├── event_detail.html
│       ├── confirmation.html
│       └── error.html
└── tests/
    ├── __init__.py
    ├── test_app.py
    ├── test_db.py
    ├── test_logging.py
    ├── test_security.py
    └── test_validation.py
```

### If you received the bundle download

You have two downloads: `event-booking-starter-bundle.txt` and `unpack_bundle.py`. Save **both in the same empty working folder, side by side and outside the project folder** (the project folder does not exist yet), for example:

```
my-aws-learning/                 <- any folder you choose
├── event-booking-starter-bundle.txt
├── unpack_bundle.py
└── event-booking-starter/       <- created for you by the next command
```

```bash
cd my-aws-learning
python3 unpack_bundle.py event-booking-starter-bundle.txt
cd event-booking-starter
```

Expected: `Created 30 files in .../event-booking-starter`. The script creates a brand-new `event-booking-starter/` folder and **refuses to run if that name already exists** (rename or delete the old one first). It never overwrites files. If the end marker or file count is missing or inconsistent it stops and leaves nothing behind (it cannot detect other kinds of corruption). Every later command in this README is run from inside `event-booking-starter/`.

## 2. Run with Docker Compose (recommended)

Needs Docker with Compose v2. Run from inside `event-booking-starter/`.

```bash
cp .env.example .env
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Edit `.env`: paste that output as `SECRET_KEY`, and set `POSTGRES_PASSWORD` (letters and digits only). Then:

```bash
docker compose up -d --build
docker compose exec web python manage.py init-db
docker compose exec web python manage.py seed
```

Expected: `OK: tables are present ...` and `OK: 4 sample event(s) added.` (a second `seed` prints `0`).

Open http://localhost:8000 (Compose publishes the port on your own computer only, `127.0.0.1`; to let other devices connect, deliberately change `127.0.0.1:8000:8000` to `8000:8000` in `compose.yaml`). You should see 4 events. Try:
- Open "VPC Networking Night" (only 3 seats), reserve 2, see the confirmation code; the list now shows `1 of 3 tickets left`.
- Reserve 2 more: you get "Only 1 ticket(s) left" (no overbooking).
- `curl -i localhost:8000/healthz` -> `200` `{"status":"ok"}`; `curl -i localhost:8000/readyz` -> `200` `{"database":"up","status":"ok"}`.
- `docker compose logs web` shows one JSON log line per request (see "Logs" in section 6 for exactly what is and is not logged).

Stop: `docker compose down` (keeps data) or `docker compose down -v` (also deletes the database volume).

## 3. Optional: run without Docker

Needs Python 3.10+ and a running PostgreSQL.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
createdb eventbooking     # or create the database any way you like
export DATABASE_URL='postgresql+psycopg2://USER:PASSWORD@localhost:5432/eventbooking'
export SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
python manage.py init-db && python manage.py seed
gunicorn --bind 127.0.0.1:8000 wsgi:app
```

(Windows: use WSL or Docker.)

## 4. Run the tests

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -t . -v
```

Tests use a temporary SQLite file by default. To run the database tests against PostgreSQL, set `TEST_DATABASE_URL` to a **throwaway** database (the tests delete rows in `events` and `reservations`).
Without Flask installed, the `test_app.py` tests are skipped.

## 5. Environment variables

| Variable | Required | Meaning |
|---|---|---|
| `SECRET_KEY` | yes | Signs CSRF tokens. 32+ chars. **Same value on every instance.** |
| `DATABASE_URL` | yes (Compose builds it) | `postgresql+psycopg2://user:pass@host:5432/db` |
| `POSTGRES_USER/PASSWORD/DB` | Compose only | Creates the local database container |
| `STATIC_BASE_URL` | no | Empty = serve `/static` from the app. Set to a CloudFront/S3 URL to load CSS/image from there |
| `MAX_TICKETS_PER_RESERVATION` | no | Default 5 (Compose passes it through from `.env`) |
| `COOKIE_SECURE` | no | Set `true` when users connect over HTTPS |
| `LOG_LEVEL` | no | Default `INFO`; `DEBUG` also logs `/healthz` and `/readyz` requests |

Real secrets live in `.env` (git-ignored) or, on AWS, in a managed secret store. Never commit them.

## 6. How the important parts work

- **No overbooking:** `reserve_tickets()` in `app/db.py` does one conditional `UPDATE ... WHERE reserved + qty <= capacity` plus the reservation `INSERT` in one transaction; a database `CHECK` constraint is a second safety net.
- **Input checks:** quantity 1..max (ASCII digits), alias optional, max 30 chars, letters/digits/space/`._-`. SQL is always parameterized.
- **CSRF:** the booking form carries a signed token that must match a cookie (signed double-submit). No server session, so any instance can verify it.
- **Database setup is explicit:** tables are created only by `manage.py init-db`, samples only by `manage.py seed`. Both are safe to repeat and never delete data. App start-up does not touch the schema.
- **Logs (exact scope):**
  - The app writes JSON lines to stdout. Request lines contain only method, route *pattern* (for example `/reservations/<code>`, never the real reservation code or a query string), status and duration. Other lines are a few named events: `reservation_created` (event slug and ticket count), `csrf_rejected`, `not_ready`, `database_error`, `unhandled_exception`.
  - `/healthz` and `/readyz` requests are logged at `DEBUG` only, so the ALB's frequent checks do not flood the default `INFO` log.
  - Errors are logged as the exception *class name* only, with no message or traceback (for uncaught errors the app replaces Flask's default error log, which would print the request path, with a fixed `unhandled_exception` line plus `exception_type`; the visitor still gets a 500 page), because those can contain SQL or connection details. The trade-off: debugging an unexpected error needs you to reproduce it, since the details are not in the log.
  - Gunicorn's access log is switched off (it would print full request paths, including reservation codes). Gunicorn's own start-up and worker messages still appear on stderr as plain text (not JSON); they contain no secrets. Container-runtime and PostgreSQL logs are separate and not JSON.
  - Nothing here has been checked against CloudWatch.

## 7. Health endpoints (for an ALB)

| Path | Checks | Returns |
|---|---|---|
| `/healthz` | liveness: the web process answers; **no database call** | `200` |
| `/readyz` | readiness: DB reachable **and** both tables (`events`, `reservations`) exist | `200`, or `503` when not |

**Intended ALB target-group health check path: `/healthz`.** Trade-off: if the check included the database, a database outage would mark *every* instance unhealthy at once; the ALB would then have no healthy targets (and an Auto Scaling group using ELB health checks might replace healthy instances for no benefit). With `/healthz`, instances stay in service and pages that need the database return a friendly `503`. The cost: the ALB will not notice an instance that is up but cannot reach the database. Use `/readyz` for smoke tests after a deployment, manual checks, or monitoring/alarms.

## 8. Mapping to AWS (for later exercises - nothing here is deployed for you)

| This project | Possible AWS service |
|---|---|
| Flask/Gunicorn container or process | EC2 instances in an Auto Scaling group behind an ALB |
| PostgreSQL | Amazon RDS for PostgreSQL in private subnets; allow port 5432 only from the app's security group |
| `/static` files (`STATIC_BASE_URL`) | S3 bucket + CloudFront |
| `.env` values | Systems Manager Parameter Store / Secrets Manager (injected as environment variables) |
| JSON stdout logs | CloudWatch Logs (needs an agent or log driver) |
| `/healthz`, `/readyz` | ALB target group health check / post-deploy checks |

Stateless design: no local files or server sessions, so instances can be added or replaced freely. All instances must share the same `SECRET_KEY` and database. TLS is expected to end at the ALB (then set `COOKIE_SECURE=true`).

## 9. Limits and cost (please read)

- Learning project, not security-reviewed or production-certified. No login, no rate limiting, no payments, no emails.
- A reservation page is reachable by anyone who has its (random) code in the URL. Do not enter real personal data.
- Pressing Reserve twice creates two reservations (no duplicate-submit protection).
- This local setup does not create or bill AWS resources. **AWS resources (EC2, ALB, RDS, NAT, CloudFront, data transfer) can cost money**; check pricing, set a budget alert and delete resources when done.
- Verification status: 26 unit/database/logging tests ran and passed against SQLite (including a 20-thread concurrency test and a missing-table readiness test). The 12 tests in `tests/test_app.py` need Flask and were **skipped** where the project was built, so the Flask web layer, templates and the uncaught-error log override (including its regression test) have not been executed by the author. The Docker build/Compose setup, Gunicorn, PostgreSQL (including its row-locking behaviour) and every AWS service were **not executed either**. Run sections 2 and 4 on your machine and report any failure.
