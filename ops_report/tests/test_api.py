from datetime import date

from fastapi.testclient import TestClient

from ops_report import api


class FakeCursor:
    def __init__(self) -> None:
        self.result = None
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query: str, params: tuple = ()) -> None:
        if "to_regclass" in query:
            self.result = ("ops_daily_summary",)
        elif "MAX(report_date)" in query:
            self.result = (date(2026, 9, 30),)
        elif params and params[0] == date(2026, 10, 1):
            self.rows = []
        else:
            self.rows = [
                ("total_trips", "", 3),
                ("peak_hour", "", 0),
                ("trips_per_hour", "00", 2),
                ("trips_per_hour", "01", 1),
                ("top_pickup_zone", "1", {"location_id": 138, "zone": "LaGuardia Airport", "borough": "Queens", "trips": 2}),
                ("wait_time_available", "", False),
            ]

    def fetchone(self):
        return self.result

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def cursor(self):
        return FakeCursor()


def test_api_latest_and_missing_date(monkeypatch) -> None:
    monkeypatch.setattr(api, "connect", FakeConnection)
    client = TestClient(api.app)
    assert client.get("/health").json() == {"status": "ok"}
    response = client.get("/report/latest")
    assert response.status_code == 200
    assert response.json()["report_date"] == "2026-09-30"
    assert response.json()["total_trips"] == 3
    assert response.json()["trips_per_hour"] == [{"hour": 0, "trips": 2}, {"hour": 1, "trips": 1}]
    missing = client.get("/report/2026-10-01")
    assert missing.status_code == 404
    assert "No report data found" in missing.json()["detail"]
    zones = client.get("/report/2026-09-30/zones?limit=1")
    assert zones.status_code == 200
    assert len(zones.json()["pickup"]) == 1
