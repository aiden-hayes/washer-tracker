from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base, utcnow


class Job(Base):
    """One finished job, as reported by the ESP32 box (times stored in UTC)."""

    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("device", "job_start", name="uq_device_job_start"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    device: Mapped[str] = mapped_column(String(64), index=True)
    job_start: Mapped[datetime] = mapped_column(DateTime, index=True)
    job_end: Mapped[datetime] = mapped_column(DateTime)
    run_minutes: Mapped[float] = mapped_column(Float)
    gallons: Mapped[float] = mapped_column(Float)
    engine_hours_total: Mapped[float] = mapped_column(Float)
    pump_hours_total: Mapped[float] = mapped_column(Float)
    # Filled in later from the dashboard.
    job_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    customer: Mapped[str | None] = mapped_column(String(128), nullable=True)
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ServiceRecord(Base):
    """A maintenance task you did, e.g. an engine oil change at 102.4 hours."""

    __tablename__ = "service_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item: Mapped[str] = mapped_column(String(32), index=True)
    hours_at_service: Mapped[float] = mapped_column(Float)
    performed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
