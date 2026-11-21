CREATE TABLE IF NOT EXISTS zones (
    location_id INTEGER PRIMARY KEY,
    borough TEXT,
    zone TEXT,
    service_zone TEXT
);

CREATE TABLE IF NOT EXISTS trips (
    hvfhs_license_num TEXT,
    pickup_datetime TIMESTAMP,
    dropoff_datetime TIMESTAMP,
    pu_location_id INTEGER,
    do_location_id INTEGER,
    trip_miles DOUBLE PRECISION,
    trip_time BIGINT,
    base_passenger_fare NUMERIC(14, 2),
    tips NUMERIC(14, 2),
    driver_pay NUMERIC(14, 2)
);
