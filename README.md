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
## Recommendations

<!-- DRAFT - to be rewritten by the author -->

Between 07:00 and 09:59, LaGuardia Airport built supply with September net pickups of -53,656 (about -1,788.5 per day), while Clinton East drained supply at 14,804 (about 493.5 per day). Dispatchers could use vehicles accumulating at LaGuardia Airport to cover the morning demand in Clinton East.

Between 22:00 and 23:59, Crown Heights North built supply with September net pickups of -8,429 (about -281.0 per day), while LaGuardia Airport drained supply at 55,103 (about 1,836.8 per day). Late-evening dispatch could stage accumulating vehicles in Crown Heights North to support airport demand.
