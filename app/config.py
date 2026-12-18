import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    api_key: str
    dashboard_password: str
    database_url: str
    display_tz: str
    ntfy_topic: str
    ntfy_server: str


def get_settings() -> Settings:
    url = os.getenv("DATABASE_URL", "sqlite:///./washer.db")
    # Render hands out postgres:// URLs; SQLAlchemy wants an explicit driver.
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return Settings(
        api_key=os.getenv("API_KEY", "dev-key"),
        dashboard_password=os.getenv("DASHBOARD_PASSWORD", ""),
        database_url=url,
        display_tz=os.getenv("DISPLAY_TZ", "America/New_York"),
        ntfy_topic=os.getenv("NTFY_TOPIC", ""),
        ntfy_server=os.getenv("NTFY_SERVER", "https://ntfy.sh"),
    )
