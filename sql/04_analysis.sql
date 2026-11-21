-- Top 5 zones by monthly trip count for each borough and hour of day.
WITH zone_hour AS (
    SELECT z.borough,
           d.hr,
           d.pu_location_id AS location_id,
           z.zone,
           SUM(d.trips)::BIGINT AS trips
    FROM mv_demand d
    JOIN zones z ON z.location_id = d.pu_location_id
    GROUP BY z.borough, d.hr, d.pu_location_id, z.zone
), ranked AS (
    SELECT *, RANK() OVER (PARTITION BY borough, hr ORDER BY trips DESC) AS zone_rank
    FROM zone_hour
)
SELECT borough, hr, location_id, zone, trips, zone_rank
FROM ranked
WHERE zone_rank <= 5
ORDER BY borough, hr, zone_rank, location_id;

-- Three consecutive hourly buckets per zone, with missing hours filled as zero.
WITH hourly AS (
    SELECT z.location_id,
           z.borough,
           z.zone,
           gs.hour_start,
           COALESCE(SUM(d.trips), 0)::BIGINT AS trips
    FROM zones z
    CROSS JOIN generate_series(
        TIMESTAMP '2026-09-01 00:00:00',
        TIMESTAMP '2026-09-30 23:00:00',
        INTERVAL '1 hour'
    ) AS gs(hour_start)
    LEFT JOIN mv_demand d
      ON d.pu_location_id = z.location_id
     AND d.trip_date = gs.hour_start::DATE
     AND d.hr = EXTRACT(HOUR FROM gs.hour_start)::INTEGER
    GROUP BY z.location_id, z.borough, z.zone, gs.hour_start
), rolling AS (
    SELECT *,
           AVG(trips::NUMERIC) OVER (
               PARTITION BY location_id
               ORDER BY hour_start
               ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
           ) AS rolling_3_hour_avg
    FROM hourly
)
SELECT location_id, borough, zone, hour_start, trips, rolling_3_hour_avg
FROM rolling
ORDER BY trips DESC, rolling_3_hour_avg DESC, location_id, hour_start;

-- Largest absolute net pickup imbalance by hour of day (aggregated over September).
WITH ranked AS (
    SELECT n.location_id,
           z.borough,
           z.zone,
           n.hr,
           n.pickups,
           n.dropoffs,
           n.net_pickups,
           RANK() OVER (
               PARTITION BY n.hr
               ORDER BY ABS(n.net_pickups) DESC
           ) AS flow_rank
    FROM mv_net_flow n
    LEFT JOIN zones z ON z.location_id = n.location_id
)
SELECT location_id, borough, zone, hr, pickups, dropoffs, net_pickups, flow_rank
FROM ranked
WHERE flow_rank <= 10
ORDER BY hr, flow_rank, location_id;
