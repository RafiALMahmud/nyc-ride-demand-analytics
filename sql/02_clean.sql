DO $$
DECLARE
    removed_count BIGINT;
BEGIN
    DELETE FROM trips
    WHERE pickup_datetime IS NULL
       OR pickup_datetime < TIMESTAMP '2026-09-01 00:00:00'
       OR pickup_datetime >= TIMESTAMP '2026-10-01 00:00:00';
    GET DIAGNOSTICS removed_count = ROW_COUNT;
    RAISE NOTICE 'Removed outside September 2026 by pickup_datetime: %', removed_count;

    DELETE FROM trips
    WHERE base_passenger_fare IS NULL OR base_passenger_fare < 0;
    GET DIAGNOSTICS removed_count = ROW_COUNT;
    RAISE NOTICE 'Removed null or negative base_passenger_fare: %', removed_count;

    DELETE FROM trips
    WHERE trip_time = 0;
    GET DIAGNOSTICS removed_count = ROW_COUNT;
    RAISE NOTICE 'Removed zero trip_time: %', removed_count;
END $$;

SELECT COUNT(*) AS trips_after_cleaning FROM trips;
