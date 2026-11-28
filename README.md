# RiderDemand

## Problem

This project measures September 2026 High Volume For-Hire Vehicle demand by pickup zone and hour so an NYC operations team can compare trip activity with net zone flows when planning vehicle deployment.

## Data source

The trip source is the NYC TLC High Volume FHV Parquet release for September 2026. The zone names and boroughs come from the TLC Taxi Zone Lookup CSV. Download instructions and expected local filenames are in [data/README.md](data/README.md); the official [TLC Trip Record Data page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) publishes the trip records and lookup table. The source files are kept locally and excluded from Git.

## Schema

`zones` maps `location_id` to borough, zone, and service zone. `trips` holds the selected trip license, pickup and dropoff timestamps and zone IDs, distance, duration in seconds, base fare, tips, and driver pay. `mv_demand` aggregates pickups by date, hour, and pickup zone, with trip count, fare sum, and duration sum. `mv_net_flow` full-joins pickup counts by pickup hour with dropoff counts by dropoff hour for each zone and hour of day; it stores pickups, dropoffs, and pickups minus dropoffs. Its hour values aggregate the month across dates.

## How to run

Install PostgreSQL and Python, create the local `tlc` database, and place the two source files in `data/`. Copy `.env.example` to `.env` as a local reference, then set `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, and `PGPASSWORD` in the active PowerShell process; PowerShell does not load `.env` automatically. Keep real credentials in the ignored `.env` file or the shell, not in Git. Then install the Python dependencies and run the SQL and loader in order:

```powershell
python -m pip install -r requirements.txt
psql -h $env:PGHOST -p $env:PGPORT -U $env:PGUSER -d $env:PGDATABASE -f sql/01_schema.sql
python etl/load.py
psql -h $env:PGHOST -p $env:PGPORT -U $env:PGUSER -d $env:PGDATABASE -f sql/02_clean.sql
psql -h $env:PGHOST -p $env:PGPORT -U $env:PGUSER -d $env:PGDATABASE -f sql/03_views.sql
```

Run `sql/04_analysis.sql` for the window-function analyses and `sql/05_findings.sql` to reproduce the figures below. The loader prints the Parquet schema and row count before copying selected columns in batches. Cleaning reported zero rows outside September, 2,561 rows with a null or negative base fare, and 79 rows with zero trip time. The remaining trip count and the findings below are query results from the local database.

## Dashboard screenshots

![Page 1: demand overview](screenshots/page-1.png)

![Page 2: net flow](screenshots/page-2.png)

Power BI model and layout instructions are in [powerbi/SETUP.md](powerbi/SETUP.md).

## Findings

The figures in this section come from [sql/05_findings.sql](sql/05_findings.sql), run against the cleaned local database. There are 20,985,041 trips after cleaning. Hour 18 is the peak pickup hour with 1,198,771 trips; hour 3 is the trough with 301,468 trips.

The top pickup zones for the month are:

| Location ID | Borough | Zone | Trips |
|---:|---|---|---:|
| 138 | Queens | LaGuardia Airport | 447,771 |
| 132 | Queens | JFK Airport | 374,908 |
| 61 | Brooklyn | Crown Heights North | 266,019 |
| 230 | Manhattan | Times Sq/Theatre District | 257,129 |
| 161 | Manhattan | Midtown Center | 244,415 |
| 76 | Brooklyn | East New York | 239,253 |
| 79 | Manhattan | East Village | 237,978 |
| 37 | Brooklyn | Bushwick South | 227,589 |
| 246 | Manhattan | West Chelsea/Hudson Yards | 223,820 |
| 68 | Manhattan | East Chelsea | 221,573 |

Average fare and trip duration use the sum divided by trip count within each pickup borough:

| Borough | Trips | Average fare | Average duration (minutes) |
|---|---:|---:|---:|
| Bronx | 2,743,738 | 19.64 | 16.47 |
| Brooklyn | 5,590,878 | 23.56 | 19.17 |
| EWR | 2 | 32.52 | 30.14 |
| Manhattan | 7,582,857 | 34.09 | 22.31 |
| N/A | 1,045 | 26.60 | 18.74 |
| Queens | 4,735,449 | 31.24 | 22.08 |
| Staten Island | 331,072 | 22.40 | 15.77 |

EWR and N/A are unmapped or out-of-area pickup categories with very few trips.

Summing hourly `net_pickups` within each time-of-day window gives these largest positive and negative zone totals, excluding catch-all locations 264 and 265:

| Window | Largest positive zone | Net pickups | Approx. per day | Largest negative zone | Net pickups | Approx. per day |
|---|---|---:|---:|---|---:|---:|
| 07:00-09:59 | Clinton East | 14,804 | 493.5 | LaGuardia Airport | -53,656 | -1,788.5 |
| 17:00-19:59 | LaGuardia Airport | 26,507 | 883.6 | Newark Airport (EWR) | -24,131 | -804.4 |
| 22:00-23:59 | LaGuardia Airport | 55,103 | 1,836.8 | Crown Heights North | -8,429 | -281.0 |
| 00:00-02:59 | JFK Airport | 30,896 | 1,029.9 | Crown Heights North | -10,413 | -347.1 |

Net pickups is pickups minus dropoffs, so a positive zone sends out more rides than it receives and supply drains, while a negative zone receives more than it sends and supply builds up. These are September totals mixing weekdays and weekends; the per-day values divide each total by 30.
## Automated daily ops report

The report reads daily trips from `trips` and zone names from `zones`, stores each KPI in `ops_daily_summary`, and serves the stored results through FastAPI. It computes hourly demand, averages, zone rankings, borough shares, and comparisons with the prior day and same weekday last week. Wait time and supply gaps are included only when request timestamps exist.

### Run locally

Install the pinned dependencies. Put the five PostgreSQL settings in the ignored repository `.env`; the scripts load it automatically. Then run from `ops_report/`:

```powershell
python -m pip install -r requirements.txt
python kpis.py --date 2026-09-15
uvicorn api:app --reload
```

Omit `--date` to use the latest pickup date in the database. The command creates `ops_daily_summary` when needed and can be rerun safely. Save a JSON file with `python kpis.py --date 2026-09-15 --output report.json`.

### Run in Docker

From `ops_report/`, copy `.env.example` to `.env` and set a local password. Start the API and PostgreSQL, load the checked-in 50,000-row sample, then compute its report:

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose run --rm api python -m ops_report.load_sample
docker compose run --rm api python -m ops_report.kpis
```

The API listens on port 8000. The sample file is derived from the real September source and has rows from September 1 through 30. The report command defaults to September 30, the latest date in the sample.

### Endpoints

`GET /health` checks the API process. `GET /report/latest` returns the latest stored report. `GET /report/2026-09-30` selects a date, and `GET /report/2026-09-30/zones?limit=10` returns pickup and dropoff rankings. A date without a stored report returns 404.

Example response from the loaded September 30 data:

```json
{
  "report_date": "2026-09-30",
  "total_trips": 676883,
  "trips_per_hour": [
    {"hour": 0, "trips": 17508},
    {"hour": 1, "trips": 10243},
    {"hour": 2, "trips": 6538},
    {"hour": 3, "trips": 5606},
    {"hour": 4, "trips": 7844},
    {"hour": 5, "trips": 13039},
    {"hour": 6, "trips": 22681},
    {"hour": 7, "trips": 37459},
    {"hour": 8, "trips": 43832},
    {"hour": 9, "trips": 35678},
    {"hour": 10, "trips": 29445},
    {"hour": 11, "trips": 27543},
    {"hour": 12, "trips": 28140},
    {"hour": 13, "trips": 30095},
    {"hour": 14, "trips": 34693},
    {"hour": 15, "trips": 34270},
    {"hour": 16, "trips": 35119},
    {"hour": 17, "trips": 39443},
    {"hour": 18, "trips": 40273},
    {"hour": 19, "trips": 40307},
    {"hour": 20, "trips": 36956},
    {"hour": 21, "trips": 35911},
    {"hour": 22, "trips": 34597},
    {"hour": 23, "trips": 29663}
  ],
  "peak_hour": 8,
  "avg_trip_distance": 5.01,
  "avg_trip_time_seconds": 1296.95,
  "avg_base_passenger_fare": 29.57,
  "avg_driver_pay": 22.87,
  "avg_wait_time_seconds": null,
  "wait_time_available": false,
  "top_pickup_zones": [
    {"location_id": 138, "zone": "LaGuardia Airport", "borough": "Queens", "trips": 15130}
  ],
  "top_dropoff_zones": [
    {"location_id": 265, "zone": "Outside of NYC", "borough": "N/A", "trips": 34705}
  ],
  "borough_share": [
    {"borough": "Bronx", "trips": 94624, "share": 0.139794},
    {"borough": "Brooklyn", "trips": 171155, "share": 0.252858},
    {"borough": "Manhattan", "trips": 249411, "share": 0.36847},
    {"borough": "N/A", "trips": 44, "share": 0.000065},
    {"borough": "Queens", "trips": 149992, "share": 0.221592},
    {"borough": "Staten Island", "trips": 11657, "share": 0.017222}
  ],
  "day_over_day_change": {"current": 676883, "previous": 634028, "change_pct": 6.76},
  "same_weekday_last_week_change": {"current": 676883, "previous": 665209, "change_pct": 1.75},
  "supply_gaps": []
}
```

### GitHub Actions

The workflow runs daily at 02:00 UTC and can also be started with `workflow_dispatch`. It runs the tests, starts a temporary PostgreSQL service, loads the checked-in sample, reports its latest date (September 30), and uploads the JSON. A separate job builds the Docker image.

### Validation screenshots

The manually dispatched run completed both jobs and uploaded the JSON artifact.

![Successful GitHub Actions run](screenshots/ops-report/actions-run.png)

![FastAPI documentation page](screenshots/ops-report/api-docs.png)

![September 30 JSON report response](screenshots/ops-report/api-report.json.png)

### Recommendations

<!-- DRAFT - to be rewritten by the author -->

Between 07:00 and 09:59, LaGuardia Airport built supply with September net pickups of -53,656 (about -1,788.5 per day), while Clinton East drained supply at 14,804 (about 493.5 per day). Dispatchers could use vehicles accumulating at LaGuardia Airport to cover the morning demand in Clinton East.

Between 22:00 and 23:59, Crown Heights North built supply with September net pickups of -8,429 (about -281.0 per day), while LaGuardia Airport drained supply at 55,103 (about 1,836.8 per day). Late-evening dispatch could stage accumulating vehicles in Crown Heights North to support airport demand.
