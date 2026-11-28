from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import Json


REQUIRED_ENV = ("PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD")


@dataclass(frozen=True)
class Metric:
    metric: str
    dimension_key: str
    value: Any


def connect() -> psycopg2.extensions.connection:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    missing = [name for name in REQUIRED_ENV if not os.environ.get(name)]
    if missing:
        raise RuntimeError("Missing PostgreSQL environment variables: " + ", ".join(missing))
    return psycopg2.connect(
        host=os.environ["PGHOST"],
        port=os.environ["PGPORT"],
        dbname=os.environ["PGDATABASE"],
        user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"],
    )


def available_columns(cursor: Any) -> set[str]:
    cursor.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %s",
        ("trips",),
    )
    return {row[0] for row in cursor.fetchall()}


def latest_report_date(cursor: Any) -> date:
    cursor.execute("SELECT MAX(pickup_datetime)::date FROM trips")
    row = cursor.fetchone()
    if not row or row[0] is None:
        raise ValueError("trips has no dated pickup records")
    return row[0]


def percent_change(current: int, previous: int | None) -> dict[str, Any]:
    return {
        "current": current,
        "previous": previous,
        "change_pct": (
            round((current - previous) * 100.0 / previous, 2)
            if previous not in (None, 0)
            else None
        ),
    }


def compute_metrics(cursor: Any, report_date: date, columns: set[str]) -> list[Metric]:
    metrics: list[Metric] = []
    cursor.execute(
        "SELECT COUNT(*) FROM trips WHERE pickup_datetime >= %s AND pickup_datetime < %s",
        (report_date, report_date.fromordinal(report_date.toordinal() + 1)),
    )
    total = int(cursor.fetchone()[0])
    if total == 0:
        raise ValueError(f"No trips found for report date {report_date.isoformat()}")
    metrics.append(Metric("total_trips", "", total))

    cursor.execute(
        "SELECT EXTRACT(HOUR FROM pickup_datetime)::int AS hour, COUNT(*) "
        "FROM trips WHERE pickup_datetime >= %s AND pickup_datetime < %s "
        "GROUP BY hour ORDER BY hour",
        (report_date, report_date.fromordinal(report_date.toordinal() + 1)),
    )
    hourly = {int(hour): int(count) for hour, count in cursor.fetchall()}
    for hour in range(24):
        metrics.append(Metric("trips_per_hour", f"{hour:02d}", hourly.get(hour, 0)))
    peak_hour = max(range(24), key=lambda hour: hourly.get(hour, 0)) if total else None
    metrics.append(Metric("peak_hour", "", peak_hour))

    fields = {
        "avg_trip_distance": "trip_miles",
        "avg_trip_time_seconds": "trip_time",
        "avg_base_passenger_fare": "base_passenger_fare",
        "avg_driver_pay": "driver_pay",
    }
    if "request_datetime" in columns:
        fields["avg_wait_time_seconds"] = "EXTRACT(EPOCH FROM (pickup_datetime - request_datetime))"
    for metric_name, expression in fields.items():
        cursor.execute(
            f"SELECT AVG({expression}) FROM trips "
            "WHERE pickup_datetime >= %s AND pickup_datetime < %s",
            (report_date, report_date.fromordinal(report_date.toordinal() + 1)),
        )
        result = cursor.fetchone()[0]
        metrics.append(Metric(metric_name, "", round(float(result), 2) if result is not None else None))
    metrics.append(Metric("wait_time_available", "", "request_datetime" in columns))

    for metric_name, zone_column in (("top_pickup_zone", "pu_location_id"), ("top_dropoff_zone", "do_location_id")):
        cursor.execute(
            f"SELECT z.location_id, z.zone, z.borough, COUNT(*) AS trips "
            f"FROM trips t LEFT JOIN zones z ON z.location_id = t.{zone_column} "
            f"WHERE t.{('pickup_datetime' if zone_column == 'pu_location_id' else 'dropoff_datetime')} >= %s "
            f"AND t.{('pickup_datetime' if zone_column == 'pu_location_id' else 'dropoff_datetime')} < %s "
            f"GROUP BY z.location_id, z.zone, z.borough ORDER BY trips DESC, z.location_id NULLS LAST LIMIT 10",
            (report_date, report_date.fromordinal(report_date.toordinal() + 1)),
        )
        for rank, (location_id, zone, borough, trips) in enumerate(cursor.fetchall(), start=1):
            value = {"location_id": location_id, "zone": zone, "borough": borough, "trips": int(trips)}
            metrics.append(Metric(metric_name, str(rank), value))

    cursor.execute(
        "SELECT COALESCE(z.borough, 'Unknown'), COUNT(*) FROM trips t "
        "LEFT JOIN zones z ON z.location_id = t.pu_location_id "
        "WHERE t.pickup_datetime >= %s AND t.pickup_datetime < %s "
        "GROUP BY COALESCE(z.borough, 'Unknown') ORDER BY 1",
        (report_date, report_date.fromordinal(report_date.toordinal() + 1)),
    )
    for borough, count in cursor.fetchall():
        count = int(count)
        metrics.append(Metric("borough_share", borough, {
            "borough": borough, "trips": count, "share": round(count / total, 6) if total else 0.0
        }))

    for metric_name, prior_date in (
        ("day_over_day_change", date.fromordinal(report_date.toordinal() - 1)),
        ("same_weekday_last_week_change", date.fromordinal(report_date.toordinal() - 7)),
    ):
        cursor.execute(
            "SELECT COUNT(*) FROM trips WHERE pickup_datetime >= %s AND pickup_datetime < %s",
            (prior_date, prior_date.fromordinal(prior_date.toordinal() + 1)),
        )
        previous = int(cursor.fetchone()[0])
        metrics.append(Metric(metric_name, "", percent_change(total, previous)))

    if "request_datetime" in columns:
        cursor.execute(
            "WITH hourly_median AS ("
            " SELECT EXTRACT(HOUR FROM pickup_datetime)::int AS hr, "
            " percentile_cont(0.5) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM pickup_datetime-request_datetime)) AS median_wait "
            " FROM trips WHERE pickup_datetime >= %s AND pickup_datetime < %s AND request_datetime IS NOT NULL "
            " GROUP BY hr), zone_hour AS ("
            " SELECT pu_location_id, EXTRACT(HOUR FROM pickup_datetime)::int AS hr, COUNT(*) AS trips, "
            " AVG(EXTRACT(EPOCH FROM pickup_datetime-request_datetime)) AS avg_wait "
            " FROM trips WHERE pickup_datetime >= %s AND pickup_datetime < %s AND request_datetime IS NOT NULL "
            " GROUP BY pu_location_id, hr), top_demand AS ("
            " SELECT *, ROW_NUMBER() OVER (PARTITION BY hr ORDER BY trips DESC, pu_location_id) AS demand_rank "
            " FROM zone_hour) "
            "SELECT d.pu_location_id, z.zone, z.borough, d.hr, d.trips, d.avg_wait "
            "FROM top_demand d JOIN hourly_median m USING (hr) "
            "LEFT JOIN zones z ON z.location_id=d.pu_location_id "
            "WHERE d.demand_rank <= 20 AND d.avg_wait > m.median_wait "
            "ORDER BY d.hr, d.trips DESC",
            (report_date, report_date.fromordinal(report_date.toordinal() + 1), report_date,
             report_date.fromordinal(report_date.toordinal() + 1)),
        )
        for location_id, zone, borough, hour, trips, wait in cursor.fetchall():
            key = f"{int(hour):02d}:{location_id}"
            metrics.append(Metric("supply_gap", key, {
                "location_id": location_id, "zone": zone, "borough": borough,
                "hour": int(hour), "trips": int(trips), "avg_wait_time_seconds": round(float(wait), 2)
            }))
    return metrics


def save_metrics(cursor: Any, report_date: date, metrics: list[Metric]) -> None:
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS ops_daily_summary ("
        "report_date date NOT NULL, metric text NOT NULL, dimension_key text NOT NULL DEFAULT '', "
        "value jsonb NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(), "
        "PRIMARY KEY (report_date, metric, dimension_key))"
    )
    cursor.execute(
        "DELETE FROM ops_daily_summary WHERE report_date = %s",
        (report_date,),
    )
    for item in metrics:
        cursor.execute(
            "INSERT INTO ops_daily_summary (report_date, metric, dimension_key, value) "
            "VALUES (%s, %s, %s, %s) ON CONFLICT (report_date, metric, dimension_key) "
            "DO UPDATE SET value=EXCLUDED.value, updated_at=now()",
            (report_date, item.metric, item.dimension_key, Json(item.value)),
        )


def run(report_date: date | None = None, output: Path | None = None) -> dict[str, Any]:
    with connect() as connection:
        with connection.cursor() as cursor:
            columns = available_columns(cursor)
            selected_date = report_date or latest_report_date(cursor)
            metrics = compute_metrics(cursor, selected_date, columns)
            save_metrics(cursor, selected_date, metrics)
    result = {"report_date": selected_date.isoformat(), "metrics": {
        item.metric + (f"[{item.dimension_key}]" if item.dimension_key else ""): item.value
        for item in metrics
    }}
    encoded = json.dumps(result, indent=2, default=str)
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(encoded + "\n", encoding="utf-8")
    print(encoded)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute and store daily TLC operations KPIs")
    parser.add_argument("--date", type=date.fromisoformat, help="Report date (YYYY-MM-DD); defaults to latest data date")
    parser.add_argument("--output", type=Path, help="Also write the JSON result to this path")
    args = parser.parse_args()
    run(args.date, args.output)


if __name__ == "__main__":
    main()
