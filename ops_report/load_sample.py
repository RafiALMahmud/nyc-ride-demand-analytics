from __future__ import annotations

import csv
import os
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import execute_values


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PATH = ROOT / "data" / "sample" / "fhvhv_tripdata_2026-09_sample.parquet"
ZONES_PATH = ROOT / "data" / "sample" / "taxi_zone_lookup.csv"
TRIP_FIELDS = (
    "hvfhs_license_num", "pickup_datetime", "dropoff_datetime", "PULocationID",
    "DOLocationID", "trip_miles", "trip_time", "base_passenger_fare", "tips", "driver_pay",
)


def database_connection() -> psycopg2.extensions.connection:
    load_dotenv(ROOT / ".env")
    required = ("PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD")
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise RuntimeError("Missing PostgreSQL environment variables: " + ", ".join(missing))
    return psycopg2.connect(
        host=os.environ["PGHOST"], port=os.environ["PGPORT"],
        dbname=os.environ["PGDATABASE"], user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"],
    )


def zone_rows() -> list[tuple[Any, ...]]:
    with ZONES_PATH.open("r", newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        expected = {"LocationID", "Borough", "Zone", "service_zone"}
        if not expected.issubset(reader.fieldnames or []):
            raise ValueError(f"Unexpected zone CSV headers: {reader.fieldnames}")
        return [
            (int(row["LocationID"]), row["Borough"], row["Zone"], row["service_zone"])
            for row in reader
        ]


def trip_rows() -> list[tuple[Any, ...]]:
    table = pq.read_table(SAMPLE_PATH, columns=list(TRIP_FIELDS))
    source_fields = ["PULocationID", "DOLocationID"]
    values = table.to_pylist()
    return [
        tuple(row[field] for field in TRIP_FIELDS[:3])
        + (row[source_fields[0]], row[source_fields[1]])
        + tuple(row[field] for field in TRIP_FIELDS[5:])
        for row in values
    ]


def load_sample() -> tuple[int, int]:
    zones = zone_rows()
    trips = trip_rows()
    with database_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "CREATE TABLE IF NOT EXISTS zones (location_id integer PRIMARY KEY, borough text, zone text, service_zone text)"
            )
            cursor.execute(
                "CREATE TABLE IF NOT EXISTS trips (hvfhs_license_num text, pickup_datetime timestamp, "
                "dropoff_datetime timestamp, pu_location_id integer, do_location_id integer, "
                "trip_miles double precision, trip_time bigint, base_passenger_fare numeric(14,2), "
                "tips numeric(14,2), driver_pay numeric(14,2))"
            )
            cursor.execute("TRUNCATE TABLE trips, zones")
            execute_values(
                cursor,
                "INSERT INTO zones (location_id, borough, zone, service_zone) VALUES %s",
                zones,
                page_size=1000,
            )
            execute_values(
                cursor,
                "INSERT INTO trips (hvfhs_license_num, pickup_datetime, dropoff_datetime, pu_location_id, "
                "do_location_id, trip_miles, trip_time, base_passenger_fare, tips, driver_pay) VALUES %s",
                trips,
                page_size=1000,
            )
    return len(trips), len(zones)


if __name__ == "__main__":
    trip_count, zone_count = load_sample()
    print(f"Loaded {trip_count:,} sample trips and {zone_count:,} zones")
