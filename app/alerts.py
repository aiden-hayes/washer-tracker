import logging
import urllib.request

log = logging.getLogger(__name__)


def send_ntfy(server: str, topic: str, title: str, message: str) -> None:
    """Push a phone notification through ntfy. Failures are logged, never raised."""
    if not topic:
        return
    req = urllib.request.Request(
        f"{server.rstrip('/')}/{topic}",
        data=message.encode(),
        headers={"Title": title, "Tags": "wrench", "Priority": "high"},
        method="POST",
    )
    try:
        urllib.request.urlopen(req, timeout=10).close()
    except Exception:  # noqa: BLE001 - an alert failing must not break job logging
        log.exception("ntfy alert failed")
