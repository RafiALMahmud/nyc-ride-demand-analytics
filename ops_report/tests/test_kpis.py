from datetime import date

from ops_report.kpis import compute_metrics


class FixtureCursor:
    """Return a tiny, deterministic query result set for KPI transformation tests."""

    def __init__(self) -> None:
        self.result = None
        self.rows = []
        self.calls = 0

    def execute(self, query: str, params: tuple = ()) -> None:
        self.calls += 1
        if self.calls == 1:
            self.result = (3,)
        elif self.calls == 2:
            self.rows = [(0, 2), (5, 1)]
        elif 3 <= self.calls <= 6:
            self.result = (10.0 + self.calls,)
        elif self.calls == 7:
            self.rows = [(138, "LaGuardia Airport", "Queens", 2)]
        elif self.calls == 8:
            self.rows = [(230, "Times Sq/Theatre District", "Manhattan", 2)]
        elif self.calls == 9:
            self.rows = [("Queens", 2), ("Manhattan", 1)]
        elif self.calls in (10, 11):
            self.result = (2,)
        else:
            raise AssertionError(f"Unexpected query {self.calls}: {query}")

    def fetchone(self):
        return self.result

    def fetchall(self):
        return self.rows


def test_kpis_from_small_fixture() -> None:
    cursor = FixtureCursor()
    metrics = compute_metrics(cursor, date(2026, 9, 30), {
        "pickup_datetime", "dropoff_datetime", "pu_location_id", "do_location_id",
        "trip_miles", "trip_time", "base_passenger_fare", "driver_pay",
    })
    by_key = {(item.metric, item.dimension_key): item.value for item in metrics}
    assert by_key[("total_trips", "")] == 3
    assert by_key[("trips_per_hour", "00")] == 2
    assert by_key[("trips_per_hour", "05")] == 1
    assert by_key[("trips_per_hour", "23")] == 0
    assert by_key[("peak_hour", "")] == 0
    assert by_key[("borough_share", "Queens")] == {"borough": "Queens", "trips": 2, "share": 0.666667}
    assert by_key[("day_over_day_change", "")]["change_pct"] == 50.0
    assert by_key[("same_weekday_last_week_change", "")]["previous"] == 2

