DROP MATERIALIZED VIEW IF EXISTS mv_demand;
CREATE MATERIALIZED VIEW mv_demand AS
SELECT
    pickup_datetime::DATE AS trip_date,
    EXTRACT(HOUR FROM pickup_datetime)::INTEGER AS hr,
    pu_location_id,
    COUNT(*)::BIGINT AS trips,
    SUM(base_passenger_fare) AS fare_sum,
    SUM(trip_time)::BIGINT AS seconds_sum
FROM trips
WHERE pickup_datetime IS NOT NULL
  AND pu_location_id IS NOT NULL
GROUP BY pickup_datetime::DATE, EXTRACT(HOUR FROM pickup_datetime)::INTEGER, pu_location_id;

CREATE UNIQUE INDEX mv_demand_date_hour_zone_idx
    ON mv_demand (trip_date, hr, pu_location_id);
CREATE INDEX mv_demand_zone_date_hour_idx
    ON mv_demand (pu_location_id, trip_date, hr);

DROP MATERIALIZED VIEW IF EXISTS mv_net_flow;
CREATE MATERIALIZED VIEW mv_net_flow AS
WITH pickups AS (
    SELECT pu_location_id AS location_id,
           EXTRACT(HOUR FROM pickup_datetime)::INTEGER AS hr,
           COUNT(*)::BIGINT AS pickups
    FROM trips
    WHERE pickup_datetime IS NOT NULL AND pu_location_id IS NOT NULL
    GROUP BY pu_location_id, EXTRACT(HOUR FROM pickup_datetime)::INTEGER
),
dropoffs AS (
    SELECT do_location_id AS location_id,
           EXTRACT(HOUR FROM dropoff_datetime)::INTEGER AS hr,
           COUNT(*)::BIGINT AS dropoffs
    FROM trips
    WHERE dropoff_datetime IS NOT NULL AND do_location_id IS NOT NULL
    GROUP BY do_location_id, EXTRACT(HOUR FROM dropoff_datetime)::INTEGER
)
SELECT
    COALESCE(p.location_id, d.location_id) AS location_id,
    COALESCE(p.hr, d.hr) AS hr,
    COALESCE(p.pickups, 0)::BIGINT AS pickups,
    COALESCE(d.dropoffs, 0)::BIGINT AS dropoffs,
    (COALESCE(p.pickups, 0) - COALESCE(d.dropoffs, 0))::BIGINT AS net_pickups
FROM pickups p
FULL JOIN dropoffs d
    ON p.location_id = d.location_id AND p.hr = d.hr;

CREATE UNIQUE INDEX mv_net_flow_zone_hour_idx
    ON mv_net_flow (location_id, hr);
CREATE INDEX mv_net_flow_hour_net_idx
    ON mv_net_flow (hr, net_pickups);
