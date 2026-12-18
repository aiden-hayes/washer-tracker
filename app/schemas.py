from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _to_naive_utc(value: datetime) -> datetime:
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


class JobIn(BaseModel):
    """What the ESP32 sends when a job ends. Times should be UTC (e.g. 2027-06-03T13:12:00Z)."""

    device: str = Field(min_length=1, max_length=64)
    job_start: datetime
    job_end: datetime
    run_minutes: float = Field(ge=0)
    gallons: float = Field(ge=0)
    engine_hours_total: float = Field(ge=0)
    pump_hours_total: float | None = Field(default=None, ge=0)

    _utc = field_validator("job_start", "job_end")(_to_naive_utc)

    @model_validator(mode="after")
    def check_order(self):
        if self.job_end < self.job_start:
            raise ValueError("job_end is before job_start")
        if self.pump_hours_total is None:
            # The pump is driven straight off the engine, so it runs the same hours.
            self.pump_hours_total = self.engine_hours_total
        return self


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device: str
    job_start: datetime
    job_end: datetime
    run_minutes: float
    gallons: float
    engine_hours_total: float
    pump_hours_total: float
    job_type: str | None
    customer: str | None
    price: float | None
    notes: str | None


class ServiceIn(BaseModel):
    item: str
    hours_at_service: float | None = Field(default=None, ge=0)
    performed_at: datetime | None = None
    notes: str | None = None

    _utc = field_validator("performed_at")(lambda v: _to_naive_utc(v) if v else v)


class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item: str
    hours_at_service: float
    performed_at: datetime
    notes: str | None
