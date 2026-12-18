from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Job


def summary(db: Session) -> dict:
    jobs = list(db.scalars(select(Job).order_by(Job.job_start)))
    total_gal = sum(j.gallons for j in jobs)
    total_min = sum(j.run_minutes for j in jobs)
    by_type: dict[str, list[Job]] = defaultdict(list)
    for j in jobs:
        by_type[j.job_type or "Untagged"].append(j)

    types = []
    for name, group in sorted(by_type.items()):
        gal = sum(j.gallons for j in group)
        priced = [j for j in group if j.price]
        types.append(
            {
                "job_type": name,
                "jobs": len(group),
                "avg_gallons": gal / len(group),
                "avg_minutes": sum(j.run_minutes for j in group) / len(group),
                "avg_price": (sum(j.price for j in priced) / len(priced)) if priced else None,
            }
        )
    return {
        "jobs": len(jobs),
        "total_gallons": total_gal,
        "total_run_hours": total_min / 60,
        "avg_gallons": total_gal / len(jobs) if jobs else 0.0,
        "avg_minutes": total_min / len(jobs) if jobs else 0.0,
        "engine_hours": max((j.engine_hours_total for j in jobs), default=0.0),
        "by_type": types,
    }
