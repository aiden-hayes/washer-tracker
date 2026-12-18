"""Pretend to be the ESP32 box: send made-up jobs to the API.

Usage:
    python scripts/fake_esp32.py                       # 12 jobs to http://localhost:8000
    python scripts/fake_esp32.py --url https://your-app.onrender.com --key YOUR_API_KEY --jobs 30

Uses only the standard library, so it runs anywhere Python does.
"""

import argparse
import json
import random
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

JOB_TYPES = {
    # rough (gallons-per-minute of engine time, typical minutes)
    "House wash": (2.4, 90),
    "Driveway": (2.9, 60),
    "Deck": (2.2, 75),
    "Fence": (2.0, 50),
}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--key", default="dev-key")
    p.add_argument("--jobs", type=int, default=12)
    p.add_argument("--device", default="washer-1")
    p.add_argument("--start-hours", type=float, default=0.0, help="engine hour meter before the first job")
    p.add_argument("--seed", type=int, default=None)
    args = p.parse_args()

    rng = random.Random(args.seed)
    hours = args.start_hours
    day = datetime.now(timezone.utc).replace(hour=13, minute=0, second=0, microsecond=0) - timedelta(days=args.jobs * 3)

    for _ in range(args.jobs):
        day += timedelta(days=rng.randint(1, 4))
        kind = rng.choice(list(JOB_TYPES))
        gpm, typical = JOB_TYPES[kind]
        minutes = max(15, rng.gauss(typical, typical * 0.2))
        gallons = minutes * gpm * rng.uniform(0.85, 1.15)
        start = day + timedelta(minutes=rng.randint(0, 240))
        end = start + timedelta(minutes=minutes * 1.25)  # setup time with the engine off
        hours += minutes / 60
        job = {
            "device": args.device,
            "job_start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "job_end": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "run_minutes": round(minutes, 1),
            "gallons": round(gallons, 1),
            "engine_hours_total": round(hours, 2),
        }
        req = urllib.request.Request(
            args.url.rstrip("/") + "/api/jobs",
            data=json.dumps(job).encode(),
            headers={"Content-Type": "application/json", "X-API-Key": args.key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                print(resp.status, kind, job["job_start"], f'{job["gallons"]} gal', f'{hours:.1f} h')
        except urllib.error.HTTPError as e:
            print("Error", e.code, e.read().decode())
            raise SystemExit(1)


if __name__ == "__main__":
    main()
