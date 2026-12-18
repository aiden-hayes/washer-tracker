import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import BackgroundTasks, Depends, FastAPI, Form, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import APIKeyHeader, HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import maintenance, stats
from .alerts import send_ntfy
from .config import Settings, get_settings
from .db import Base, make_engine, make_session_factory, utcnow
from .models import Job, ServiceRecord
from .schemas import JobIn, JobOut, ServiceIn, ServiceOut

HERE = Path(__file__).parent


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = make_engine(settings.database_url)
    SessionLocal = make_session_factory(engine)
    tz = ZoneInfo(settings.display_tz)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        Base.metadata.create_all(engine)
        yield

    app = FastAPI(title="Washer Tracker", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "templates")

    def local(dt: datetime | None, fmt: str = "%b %d, %Y %I:%M %p") -> str:
        if dt is None:
            return ""
        return dt.replace(tzinfo=timezone.utc).astimezone(tz).strftime(fmt)

    templates.env.filters["local"] = local

    def get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
    basic = HTTPBasic(auto_error=False)

    def require_api_key(key: str | None = Depends(api_key_header)):
        if not key or not secrets.compare_digest(key, settings.api_key):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing or wrong X-API-Key")

    def require_login(creds: HTTPBasicCredentials | None = Depends(basic)):
        if not settings.dashboard_password:
            return
        if creds is None or not secrets.compare_digest(creds.password, settings.dashboard_password):
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "Login required",
                headers={"WWW-Authenticate": 'Basic realm="washer-tracker"'},
            )

    def alert_new_due(before: list[maintenance.Status], after: list[maintenance.Status]):
        was_due = {s.item.key for s in before if s.state == "due"}
        for s in after:
            if s.state == "due" and s.item.key not in was_due:
                send_ntfy(
                    settings.ntfy_server,
                    settings.ntfy_topic,
                    f"{s.item.label} due",
                    f"{s.item.label} is due: {s.hours_since:.1f} h since last service "
                    f"(interval {s.interval:.0f} h).",
                )

    # ---------- API for the ESP32 ----------

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.post("/api/jobs", response_model=JobOut, status_code=201, dependencies=[Depends(require_api_key)])
    def create_job(payload: JobIn, response: Response, background: BackgroundTasks, db: Session = Depends(get_db)):
        existing = db.scalar(
            select(Job).where(Job.device == payload.device, Job.job_start == payload.job_start)
        )
        if existing:
            # The box retried an upload we already have. Accept it without duplicating.
            response.status_code = status.HTTP_200_OK
            return existing
        before = maintenance.all_statuses(db)
        job = Job(**payload.model_dump())
        db.add(job)
        db.commit()
        background.add_task(alert_new_due, before, maintenance.all_statuses(db))
        return job

    @app.get("/api/jobs", response_model=list[JobOut], dependencies=[Depends(require_api_key)])
    def list_jobs(limit: int = 100, db: Session = Depends(get_db)):
        return list(db.scalars(select(Job).order_by(Job.job_start.desc()).limit(min(limit, 1000))))

    @app.get("/api/summary", dependencies=[Depends(require_api_key)])
    def api_summary(db: Session = Depends(get_db)):
        return stats.summary(db)

    @app.get("/api/maintenance", dependencies=[Depends(require_api_key)])
    def api_maintenance(db: Session = Depends(get_db)):
        return [
            {
                "item": s.item.key,
                "label": s.item.label,
                "state": s.state,
                "hours_since": round(s.hours_since, 2),
                "hours_left": round(s.hours_left, 2),
                "days_left": s.days_left,
            }
            for s in maintenance.all_statuses(db)
        ]

    @app.post("/api/service", response_model=ServiceOut, status_code=201, dependencies=[Depends(require_api_key)])
    def api_log_service(payload: ServiceIn, db: Session = Depends(get_db)):
        return _log_service(db, payload)

    def _log_service(db: Session, payload: ServiceIn) -> ServiceRecord:
        if payload.item not in maintenance.ITEMS:
            raise HTTPException(422, f"item must be one of {sorted(maintenance.ITEMS)}")
        rec = ServiceRecord(
            item=payload.item,
            hours_at_service=(
                payload.hours_at_service
                if payload.hours_at_service is not None
                else maintenance.current_hours(db)
            ),
            performed_at=payload.performed_at or utcnow(),
            notes=payload.notes,
        )
        db.add(rec)
        db.commit()
        return rec

    # ---------- Dashboard ----------

    @app.get("/", response_class=HTMLResponse, dependencies=[Depends(require_login)])
    def dashboard(request: Request, db: Session = Depends(get_db)):
        jobs = list(db.scalars(select(Job).order_by(Job.job_start.desc()).limit(200)))
        services = list(db.scalars(select(ServiceRecord).order_by(ServiceRecord.performed_at.desc()).limit(20)))
        chart = [
            {"date": local(j.job_start, "%b %d"), "gallons": round(j.gallons, 1), "minutes": round(j.run_minutes)}
            for j in reversed(jobs)
        ]
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            {
                "summary": stats.summary(db),
                "maintenance": maintenance.all_statuses(db),
                "items": maintenance.SCHEDULE,
                "jobs": jobs,
                "services": services,
                "chart": chart,
            },
        )

    @app.get("/jobs/{job_id}", response_class=HTMLResponse, dependencies=[Depends(require_login)])
    def job_detail(job_id: int, request: Request, db: Session = Depends(get_db)):
        job = db.get(Job, job_id)
        if not job:
            raise HTTPException(404, "Job not found")
        known_types = sorted({t for t in db.scalars(select(Job.job_type).distinct()) if t})
        return templates.TemplateResponse(request, "job.html", {"job": job, "known_types": known_types})

    @app.post("/jobs/{job_id}", dependencies=[Depends(require_login)])
    def job_update(
        job_id: int,
        job_type: str = Form(""),
        customer: str = Form(""),
        price: str = Form(""),
        notes: str = Form(""),
        db: Session = Depends(get_db),
    ):
        job = db.get(Job, job_id)
        if not job:
            raise HTTPException(404, "Job not found")
        job.job_type = job_type.strip() or None
        job.customer = customer.strip() or None
        try:
            job.price = float(price.replace("$", "").replace(",", "")) if price.strip() else None
        except ValueError:
            raise HTTPException(422, "Price must be a number")
        job.notes = notes.strip() or None
        db.commit()
        return RedirectResponse("/", status_code=303)

    @app.post("/jobs/{job_id}/delete", dependencies=[Depends(require_login)])
    def job_delete(job_id: int, db: Session = Depends(get_db)):
        job = db.get(Job, job_id)
        if job:
            db.delete(job)
            db.commit()
        return RedirectResponse("/", status_code=303)

    @app.post("/service", dependencies=[Depends(require_login)])
    def service_form(
        item: str = Form(...),
        hours_at_service: str = Form(""),
        notes: str = Form(""),
        db: Session = Depends(get_db),
    ):
        try:
            hours = float(hours_at_service) if hours_at_service.strip() else None
        except ValueError:
            raise HTTPException(422, "Hours must be a number")
        _log_service(db, ServiceIn(item=item, hours_at_service=hours, notes=notes.strip() or None))
        return RedirectResponse("/", status_code=303)

    return app


app = create_app()
