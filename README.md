# Washer Tracker

Run-hour, water-usage and maintenance tracker for a commercial pressure washer
(Honda GX690 engine, AR XW3028N pump, 250 gal IBC tote).

An ESP32 box on the frame detects engine run time from vibration (MPU-6050) and
measures fill water with hall-effect flow sensors on the feeder hoses. When a job
ends, it posts one record to this app. The app stores jobs, tracks engine hours
against the maintenance schedule, sends phone alerts through
[ntfy](https://ntfy.sh) when service is due, and shows a dashboard used for
pricing jobs by water and time.

![Dashboard](docs/dashboard.png)

## Stack

- **FastAPI** + **SQLAlchemy** (SQLite locally, Postgres in production)
- Server-rendered **Jinja2** dashboard, no JavaScript build step
- **pytest** test suite
- Deployed on **Render**

## Run it locally

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Open http://localhost:8000. Then, in a second terminal, pretend to be the ESP32
and send some test jobs:

```bash
python scripts/fake_esp32.py --jobs 20 --start-hours 70
```

Run the tests with `pytest`.

## API (what the ESP32 talks to)

Every `/api` request needs the header `X-API-Key: <API_KEY>`.

| Method | Path | What it does |
| --- | --- | --- |
| `POST` | `/api/jobs` | Save a finished job. Re-sending the same job is safe (no duplicate). |
| `GET` | `/api/jobs` | List jobs, newest first |
| `GET` | `/api/summary` | Totals and averages, including per job type |
| `GET` | `/api/maintenance` | Hours left until each service |
| `POST` | `/api/service` | Log a service, e.g. `{"item": "engine_oil"}` |

Job record the ESP32 sends (times in UTC):

```json
{
  "device": "washer-1",
  "job_start": "2027-06-03T13:12:00Z",
  "job_end": "2027-06-03T14:46:00Z",
  "run_minutes": 94,
  "gallons": 212.4,
  "engine_hours_total": 41.7
}
```

`pump_hours_total` is optional and defaults to the engine hours, since the pump is
driven directly off the engine.

## Maintenance schedule

Defined in [`app/maintenance.py`](app/maintenance.py):

| Item | First service | Then every |
| --- | --- | --- |
| Engine oil | 20 h | 100 h or 6 months |
| Air filter (clean) | 50 h | 50 h or 3 months |
| Pump oil | 50 h | 500 h or 12 months |

Engine intervals are from the Honda GX690 owner's manual. The pump oil numbers are
common practice; check them against the AR pump manual.

## Deploy to Render

1. **Database.** Render's free Postgres is deleted after 30 days, so use a free
   database that doesn't expire, such as [Neon](https://neon.tech). Create a
   project there and copy its connection string.
2. In Render, choose **New → Blueprint** and pick this repo. It reads `render.yaml`.
3. Fill in the prompts: `DATABASE_URL` (the Neon string), `DASHBOARD_PASSWORD`,
   and optionally `NTFY_TOPIC` (a hard-to-guess name; subscribe to it in the ntfy
   phone app).
4. After it deploys, copy the generated `API_KEY` from the service's
   **Environment** tab into the ESP32 code.

Free Render services go to sleep after about 15 minutes without traffic and take
up to a minute to wake up, so the ESP32 should use a long HTTP timeout and retry
if an upload fails. Uploads are safe to repeat.

## Project status

- [x] API, dashboard, maintenance tracking, ntfy alerts, tests
- [ ] ESP32 firmware: accelerometer run detection, flow metering, flash storage
- [ ] Wi-Fi upload from the ESP32 to `/api/jobs`
- [ ] Real job-site data (summer 2027)
