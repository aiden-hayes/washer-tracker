"""Maintenance schedule for a Honda GX690 engine driving an AR XW3028N pump.

Engine numbers come from Honda's GX690 owner's manual. The pump oil numbers are
common practice among pressure-washing pros; check them against the AR manual.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import utcnow
from .models import Job, ServiceRecord


@dataclass(frozen=True)
class Item:
    key: str
    label: str
    interval_hours: float
    first_hours: float | None = None  # break-in interval, used until the first service
    interval_days: int | None = None


SCHEDULE: list[Item] = [
    Item("engine_oil", "Engine oil change", 100, first_hours=20, interval_days=182),
    Item("air_filter", "Clean air filter", 50, interval_days=91),
    Item("pump_oil", "Pump oil change", 500, first_hours=50, interval_days=365),
]
ITEMS = {i.key: i for i in SCHEDULE}

WARN_FRACTION = 0.9  # show "due soon" once 90% of the interval is used


@dataclass
class Status:
    item: Item
    last_hours: float | None
    last_date: datetime | None
    interval: float
    hours_since: float
    hours_left: float
    days_left: int | None
    state: str  # ok | soon | due

    @property
    def used_fraction(self) -> float:
        return min(self.hours_since / self.interval, 1.0) if self.interval else 1.0


def current_hours(db: Session) -> float:
    latest = db.scalar(select(Job).order_by(Job.engine_hours_total.desc()).limit(1))
    return latest.engine_hours_total if latest else 0.0


def status_for(db: Session, item: Item, hours_now: float, now: datetime | None = None) -> Status:
    now = now or utcnow()
    last = db.scalar(
        select(ServiceRecord)
        .where(ServiceRecord.item == item.key)
        .order_by(ServiceRecord.hours_at_service.desc(), ServiceRecord.performed_at.desc())
        .limit(1)
    )
    if last is None:
        base_hours = 0.0
        interval = item.first_hours or item.interval_hours
    else:
        base_hours = last.hours_at_service
        interval = item.interval_hours
    hours_since = max(hours_now - base_hours, 0.0)
    hours_left = interval - hours_since

    days_left = None
    if item.interval_days and last is not None:
        days_left = item.interval_days - (now - last.performed_at).days

    if hours_left <= 0 or (days_left is not None and days_left <= 0):
        state = "due"
    elif hours_since >= interval * WARN_FRACTION or (days_left is not None and days_left <= 14):
        state = "soon"
    else:
        state = "ok"
    return Status(
        item=item,
        last_hours=last.hours_at_service if last else None,
        last_date=last.performed_at if last else None,
        interval=interval,
        hours_since=hours_since,
        hours_left=hours_left,
        days_left=days_left,
        state=state,
    )


def all_statuses(db: Session, hours_now: float | None = None) -> list[Status]:
    if hours_now is None:
        hours_now = current_hours(db)
    return [status_for(db, item, hours_now) for item in SCHEDULE]
