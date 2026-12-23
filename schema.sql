CREATE TABLE IF NOT EXISTS cities (
    city_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS weather_readings (
    reading_id INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id INTEGER NOT NULL,
    recorded_at TEXT NOT NULL,
    temp_c REAL NOT NULL,
    humidity REAL NOT NULL,
    wind_kmh REAL NOT NULL,
    pm2_5 REAL,
    heat_index REAL,
    is_anomaly INTEGER DEFAULT 0,
    FOREIGN KEY (city_id) REFERENCES cities(city_id),
    UNIQUE(city_id, recorded_at)
);

CREATE INDEX IF NOT EXISTS idx_readings_city_time
ON weather_readings(city_id, recorded_at DESC);