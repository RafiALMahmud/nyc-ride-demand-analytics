from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

if __package__:
    from .kpis import connect
else:
    from kpis import connect


class ZoneMetric(BaseModel):
    location_id: int | None
    zone: str | None
    borough: str | None
    trips: int


class BoroughShare(BaseModel):
    borough: str
    trips: int
    share: float


class ChangeMetric(BaseModel):
    current: int
    previous: int | None
    change_pct: float | None


class SupplyGap(BaseModel):
    location_id: int | None
    zone: str | None
    borough: str | None
    hour: int
    trips: int
    avg_wait_time_seconds: float


class HourMetric(BaseModel):
    hour: int
    trips: int


class ReportResponse(BaseModel):
    report_date: date
    total_trips: int
    trips_per_hour: list[HourMetric]
    peak_hour: int | None
    avg_trip_distance: float | None
    avg_trip_time_seconds: float | None
    avg_base_passenger_fare: float | None
    avg_driver_pay: float | None
    avg_wait_time_seconds: float | None
    wait_time_available: bool
    top_pickup_zones: list[ZoneMetric]
    top_dropoff_zones: list[ZoneMetric]
    borough_share: list[BoroughShare]
    day_over_day_change: ChangeMetric
    same_weekday_last_week_change: ChangeMetric
    supply_gaps: list[SupplyGap]


class ZonesResponse(BaseModel):
    report_date: date
    pickup: list[ZoneMetric]
    dropoff: list[ZoneMetric]
    supply_gaps: list[SupplyGap]


app = FastAPI(title="RiderDemand Daily Ops Report", version="1.0.0")


def stored_metrics(report_date: date | None = None) -> tuple[date, dict[str, list[tuple[str, Any]]]]:
    with connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass(%s)", ("public.ops_daily_summary",))
            if cursor.fetchone()[0] is None:
                raise HTTPException(status_code=404, detail="No daily report data is available")
            if report_date is None:
                cursor.execute("SELECT MAX(report_date) FROM ops_daily_summary")
                row = cursor.fetchone()
                if not row or row[0] is None:
                    raise HTTPException(status_code=404, detail="No daily report data is available")
                report_date = row[0]
            cursor.execute(
                "SELECT metric, dimension_key, value FROM ops_daily_summary "
                "WHERE report_date = %s ORDER BY metric, dimension_key",
                (report_date,),
            )
            rows = cursor.fetchall()
    if not rows:
        raise HTTPException(status_code=404, detail=f"No report data found for {report_date.isoformat()}")
    result: dict[str, list[tuple[str, Any]]] = {}
    for metric, dimension, value in rows:
        result.setdefault(metric, []).append((dimension, value))
    return report_date, result


def one(metrics: dict[str, list[tuple[str, Any]]], name: str, default: Any = None) -> Any:
    entries = metrics.get(name, [])
    return entries[0][1] if entries else default


def ranked(metrics: dict[str, list[tuple[str, Any]]], name: str, limit: int = 10) -> list[Any]:
    entries = sorted(metrics.get(name, []), key=lambda item: int(item[0]))
    return [value for _, value in entries[:limit]]


def make_report(report_date: date, metrics: dict[str, list[tuple[str, Any]]]) -> ReportResponse:
    hourly = [
        HourMetric(hour=int(key), trips=int(value))
        for key, value in sorted(metrics.get("trips_per_hour", []), key=lambda item: int(item[0]))
    ]
    return ReportResponse(
        report_date=report_date,
        total_trips=one(metrics, "total_trips", 0),
        trips_per_hour=hourly,
        peak_hour=one(metrics, "peak_hour"),
        avg_trip_distance=one(metrics, "avg_trip_distance"),
        avg_trip_time_seconds=one(metrics, "avg_trip_time_seconds"),
        avg_base_passenger_fare=one(metrics, "avg_base_passenger_fare"),
        avg_driver_pay=one(metrics, "avg_driver_pay"),
        avg_wait_time_seconds=one(metrics, "avg_wait_time_seconds"),
        wait_time_available=one(metrics, "wait_time_available", False),
        top_pickup_zones=ranked(metrics, "top_pickup_zone"),
        top_dropoff_zones=ranked(metrics, "top_dropoff_zone"),
        borough_share=[value for _, value in sorted(metrics.get("borough_share", []))],
        day_over_day_change=one(metrics, "day_over_day_change", {"current": 0, "previous": None, "change_pct": None}),
        same_weekday_last_week_change=one(metrics, "same_weekday_last_week_change", {"current": 0, "previous": None, "change_pct": None}),
        supply_gaps=[value for _, value in sorted(metrics.get("supply_gap", []))],
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/report/latest", response_model=ReportResponse)
def latest_report() -> ReportResponse:
    report_date, metrics = stored_metrics()
    return make_report(report_date, metrics)


@app.get("/report/{report_date}/zones", response_model=ZonesResponse)
def report_zones(report_date: date, limit: int = Query(default=10, ge=1, le=100)) -> ZonesResponse:
    selected_date, metrics = stored_metrics(report_date)
    return ZonesResponse(
        report_date=selected_date,
        pickup=ranked(metrics, "top_pickup_zone", limit),
        dropoff=ranked(metrics, "top_dropoff_zone", limit),
        supply_gaps=[value for _, value in sorted(metrics.get("supply_gap", []))],
    )


@app.get("/report/{report_date}", response_model=ReportResponse)
def report_for_date(report_date: date) -> ReportResponse:
    selected_date, metrics = stored_metrics(report_date)
    return make_report(selected_date, metrics)
