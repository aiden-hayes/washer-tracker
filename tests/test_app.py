from .conftest import KEY, job, make_client


def test_post_job_requires_key(client):
    assert client.post("/api/jobs", json=job()).status_code == 401
    assert client.post("/api/jobs", json=job(), headers={"X-API-Key": "nope"}).status_code == 401


def test_post_and_list_job(client):
    r = client.post("/api/jobs", json=job(), headers=KEY)
    assert r.status_code == 201
    body = r.json()
    assert body["gallons"] == 212.4
    assert body["pump_hours_total"] == 41.7  # defaults to engine hours
    assert body["job_start"] == "2027-06-03T13:12:00"  # stored as UTC

    jobs = client.get("/api/jobs", headers=KEY).json()
    assert len(jobs) == 1


def test_retry_does_not_duplicate(client):
    assert client.post("/api/jobs", json=job(), headers=KEY).status_code == 201
    assert client.post("/api/jobs", json=job(), headers=KEY).status_code == 200
    assert len(client.get("/api/jobs", headers=KEY).json()) == 1


def test_timezone_offset_converted_to_utc(client):
    r = client.post(
        "/api/jobs",
        json=job(job_start="2027-06-03T09:12:00-04:00", job_end="2027-06-03T10:46:00-04:00"),
        headers=KEY,
    )
    assert r.json()["job_start"] == "2027-06-03T13:12:00"


def test_rejects_bad_job(client):
    assert client.post("/api/jobs", json=job(gallons=-1), headers=KEY).status_code == 422
    bad_order = job(job_end="2027-06-03T12:00:00Z")
    assert client.post("/api/jobs", json=bad_order, headers=KEY).status_code == 422


def test_summary(client):
    client.post("/api/jobs", json=job(gallons=100, run_minutes=60, engine_hours_total=1), headers=KEY)
    client.post(
        "/api/jobs",
        json=job(job_start="2027-06-04T13:00:00Z", job_end="2027-06-04T14:00:00Z", gallons=200, run_minutes=30, engine_hours_total=1.5),
        headers=KEY,
    )
    s = client.get("/api/summary", headers=KEY).json()
    assert s["jobs"] == 2
    assert s["total_gallons"] == 300
    assert s["avg_gallons"] == 150
    assert s["engine_hours"] == 1.5
    assert s["total_run_hours"] == 1.5


def _state(client, key):
    return next(m for m in client.get("/api/maintenance", headers=KEY).json() if m["item"] == key)


def test_engine_oil_break_in_then_regular_interval(client):
    client.post("/api/jobs", json=job(engine_hours_total=19), headers=KEY)
    oil = _state(client, "engine_oil")
    assert oil["state"] == "soon" and oil["hours_left"] == 1  # 20 h break-in

    client.post("/api/jobs", json=job(job_start="2027-06-05T13:00:00Z", job_end="2027-06-05T14:00:00Z", engine_hours_total=21), headers=KEY)
    assert _state(client, "engine_oil")["state"] == "due"

    r = client.post("/api/service", json={"item": "engine_oil"}, headers=KEY)
    assert r.status_code == 201 and r.json()["hours_at_service"] == 21
    oil = _state(client, "engine_oil")
    assert oil["state"] == "ok" and oil["hours_left"] == 100


def test_pump_oil_break_in_is_50_hours(client):
    client.post("/api/jobs", json=job(engine_hours_total=10), headers=KEY)
    assert _state(client, "pump_oil")["hours_left"] == 40


def test_unknown_service_item(client):
    assert client.post("/api/service", json={"item": "tires"}, headers=KEY).status_code == 422


def test_dashboard_renders_empty_and_with_data(client):
    r = client.get("/")
    assert r.status_code == 200 and "No jobs yet" in r.text
    client.post("/api/jobs", json=job(), headers=KEY)
    r = client.get("/")
    assert "212.4" in r.text and "Engine oil change" in r.text
    # 13:12 UTC shows as 09:12 AM Eastern (daylight time in June)
    assert "09:12 AM" in r.text


def test_edit_job_from_dashboard(client):
    job_id = client.post("/api/jobs", json=job(), headers=KEY).json()["id"]
    r = client.post(f"/jobs/{job_id}", data={"job_type": "House wash", "customer": "Smith", "price": "$350", "notes": ""}, follow_redirects=False)
    assert r.status_code == 303
    updated = client.get("/api/jobs", headers=KEY).json()[0]
    assert updated["job_type"] == "House wash" and updated["price"] == 350
    by_type = client.get("/api/summary", headers=KEY).json()["by_type"]
    assert by_type[0]["job_type"] == "House wash" and by_type[0]["avg_price"] == 350


def test_log_service_from_dashboard_form(client):
    client.post("/api/jobs", json=job(engine_hours_total=30), headers=KEY)
    r = client.post("/service", data={"item": "air_filter", "hours_at_service": "", "notes": "cleaned"}, follow_redirects=False)
    assert r.status_code == 303
    assert _state(client, "air_filter")["hours_left"] == 50


def test_delete_job(client):
    job_id = client.post("/api/jobs", json=job(), headers=KEY).json()["id"]
    client.post(f"/jobs/{job_id}/delete")
    assert client.get("/api/jobs", headers=KEY).json() == []


def test_dashboard_password(tmp_path):
    with make_client(tmp_path, password="secret") as c:
        assert c.get("/").status_code == 401
        assert c.get("/", auth=("jimmy", "wrong")).status_code == 401
        assert c.get("/", auth=("jimmy", "secret")).status_code == 200
        # The ESP32 API uses the key, not the password
        assert c.post("/api/jobs", json=job(), headers=KEY).status_code == 201
