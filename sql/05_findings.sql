-- Total trips remaining after sql/02_clean.sql.
SELECT COUNT(*) AS total_trips_after_cleaning
FROM trips;

-- September trip volume by hour, with peak and trough ranks for the README.
WITH hourly AS (
    SELECT EXTRACT(HOUR FROM pickup_datetime)::INTEGER AS hr,
           COUNT(*)::BIGINT AS trips
    FROM trips
    GROUP BY EXTRACT(HOUR FROM pickup_datetime)::INTEGER
)
SELECT hr,
       trips,
       RANK() OVER (ORDER BY trips DESC) AS peak_rank,
       RANK() OVER (ORDER BY trips ASC) AS trough_rank
FROM hourly
ORDER BY hr;

-- Top 10 pickup zones across the cleaned month.
SELECT z.location_id,
       z.borough,
       z.zone,
       SUM(d.trips)::BIGINT AS trips
FROM mv_demand d
JOIN zones z ON z.location_id = d.pu_location_id
GROUP BY z.location_id, z.borough, z.zone
ORDER BY trips DESC, z.location_id
LIMIT 10;

-- Sum divided by trip count, calculated from trip-level rows rather than
-- averaging any pre-aggregated averages.
SELECT COALESCE(z.borough, 'Unknown') AS borough,
       COUNT(*)::BIGINT AS trips,
       ROUND(SUM(t.base_passenger_fare) / COUNT(*)::NUMERIC, 2) AS avg_fare,
       ROUND(SUM(t.trip_time)::NUMERIC / COUNT(*)::NUMERIC / 60, 2) AS avg_duration_min
FROM trips t
LEFT JOIN zones z ON z.location_id = t.pu_location_id
GROUP BY COALESCE(z.borough, 'Unknown')
ORDER BY borough;

-- Aggregate net pickups over each requested hour-of-day window, then return
-- the five largest positive and five most negative zone totals per window.
WITH windows(window_name, first_hr, last_hr) AS (
    VALUES
        ('07:00-09:59', 7, 9),
        ('17:00-19:59', 17, 19),
        ('22:00-23:59', 22, 23),
        ('00:00-02:59', 0, 2)
), window_zone AS (
    SELECT w.window_name,
           n.location_id,
           z.borough,
           z.zone,
           SUM(n.net_pickups)::BIGINT AS net_pickups
    FROM windows w
    JOIN mv_net_flow n ON n.hr BETWEEN w.first_hr AND w.last_hr
    LEFT JOIN zones z ON z.location_id = n.location_id
    WHERE n.location_id NOT IN (264, 265)
    GROUP BY w.window_name, n.location_id, z.borough, z.zone
), positive AS (
    SELECT window_name,
           'positive'::TEXT AS flow_direction,
           location_id,
           borough,
           zone,
           net_pickups,
           ROUND(net_pickups::NUMERIC / 30, 1) AS approx_per_day,
           ROW_NUMBER() OVER (
               PARTITION BY window_name ORDER BY net_pickups DESC, location_id
           ) AS flow_rank
    FROM window_zone
    WHERE net_pickups > 0
), negative AS (
    SELECT window_name,
           'negative'::TEXT AS flow_direction,
           location_id,
           borough,
           zone,
           net_pickups,
           ROUND(net_pickups::NUMERIC / 30, 1) AS approx_per_day,
           ROW_NUMBER() OVER (
               PARTITION BY window_name ORDER BY net_pickups ASC, location_id
           ) AS flow_rank
    FROM window_zone
    WHERE net_pickups < 0
)
SELECT window_name, flow_direction, flow_rank, location_id, borough, zone,
       net_pickups, approx_per_day
FROM (
    SELECT * FROM positive
    UNION ALL
    SELECT * FROM negative
) ranked
WHERE flow_rank <= 5
ORDER BY window_name,
         CASE flow_direction WHEN 'positive' THEN 1 ELSE 2 END,
         flow_rank;
