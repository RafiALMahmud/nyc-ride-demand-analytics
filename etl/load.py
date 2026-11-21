from __future__ import annotations

import csv
import os
from io import BytesIO, StringIO
from pathlib import Path

import psycopg2
import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq


ROOT = Path(__file__).resolve().parents[1]
PARQUET_PATH = ROOT / "data" / "fhvhv_tripdata_2026-09.parquet"
ZONES_PATH = ROOT / "data" / "taxi_zone_lookup.csv"
TRIP_COLUMNS = [
    "hvfhs_license_num",
    "pickup_datetime",
    "dropoff_datetime",
    "PULocationID",
    "DOLocationID",
    "trip_miles",
    "trip_time",
    "base_passenger_fare",
    "tips",
    "driver_pay",
]
COPY_TRIP_COLUMNS = [
    "hvfhs_license_num",
    "pickup_datetime",
    "dropoff_datetime",
    "pu_location_id",
    "do_location_id",
    "trip_miles",
    "trip_time",
    "base_passenger_fare",
    "tips",
    "driver_pay",
]


def connect():
    required = ["PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD"]
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise RuntimeError("Missing PostgreSQL environment variables: " + ", ".join(missing))
    return psycopg2.connect(
        host=os.environ["PGHOST"],
        port=os.environ["PGPORT"],
        dbname=os.environ["PGDATABASE"],
        user=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"],
    )


def copy_zones(cursor) -> None:
    buffer = StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    with ZONES_PATH.open("r", newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        expected = {"LocationID", "Borough", "Zone", "service_zone"}
        if not expected.issubset(reader.fieldnames or []):
            raise ValueError(f"Unexpected zone CSV headers: {reader.fieldnames}")
        for row in reader:
            writer.writerow(
                [row["LocationID"], row["Borough"], row["Zone"], row["service_zone"]]
            )
    buffer.seek(0)
    cursor.copy_expert(
        "COPY zones (location_id, borough, zone, service_zone) FROM STDIN WITH (FORMAT CSV)",
        buffer,
    )


def copy_trips(cursor, parquet: pq.ParquetFile) -> None:
    copy_sql = (
        "COPY trips (" + ", ".join(COPY_TRIP_COLUMNS) + ") "
        "FROM STDIN WITH (FORMAT CSV, NULL '')"
    )
    for batch in parquet.iter_batches(batch_size=200_000, columns=TRIP_COLUMNS):
        # Keep conversion in Arrow's native code and hold only one batch in memory.
        arrow_batch = batch.rename_columns(COPY_TRIP_COLUMNS)
        output = pa.BufferOutputStream()
        pacsv.write_csv(
            arrow_batch,
            output,
            write_options=pacsv.WriteOptions(
                include_header=False,
                null_string="",
                quoting_style="needed",
            ),
        )
        buffer = BytesIO(output.getvalue().to_pybytes())
        cursor.copy_expert(copy_sql, buffer)


def main() -> None:
    parquet = pq.ParquetFile(PARQUET_PATH)
    print("Parquet schema:", flush=True)
    print(parquet.schema, flush=True)
    print(f"Parquet row count: {parquet.metadata.num_rows:,}", flush=True)

    if not ZONES_PATH.is_file():
        raise FileNotFoundError(ZONES_PATH)

    with connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute("TRUNCATE TABLE trips, zones")
            copy_zones(cursor)
            copy_trips(cursor, parquet)
            cursor.execute("SELECT COUNT(*) FROM zones")
            zone_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM trips")
            trip_count = cursor.fetchone()[0]
    print(f"Loaded zones: {zone_count:,}")
    print(f"Loaded trips: {trip_count:,}")


if __name__ == "__main__":
    main()
