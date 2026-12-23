import argparse
import sqlite3
from pathlib import Path
import requests

DB_PATH = Path("weather.db")
SCHEMA_PATH = Path("schema.sql")

CITIES = [
    ("Gaya", 24.7914, 85.0002),
    ("Patna", 25.5941, 85.1376),
    ("Delhi", 28.6139, 77.2090),
    ("lucknow", 26.8467, 80.9462),
]

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
AQI_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    with get_connection() as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        for name, lat, lon in CITIES:
            conn.execute(
                "INSERT OR IGNORE INTO cities (name, latitude, longitude) VALUES (?, ?, ?)",
                (name, lat, lon),
            )
    print(f"Database initialized at {DB_PATH.resolve()}")


def get_city_id(conn, name):
    return conn.execute(
        "SELECT city_id FROM cities WHERE name = ?", (name,)
    ).fetchone()[0]


def backfill_90_days(days=90):
    init_db()
    total_inserted = 0

    with get_connection() as conn:
        for name, lat, lon in CITIES:
            city_id = get_city_id(conn, name)

            weather_resp = requests.get(
                WEATHER_URL,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m",
                    "past_days": days,
                    "forecast_days": 1,
                    "timezone": "Asia/Kolkata",
                },
                timeout=20,
            )
            weather_resp.raise_for_status()
            w_hourly = weather_resp.json()["hourly"]

            aqi_resp = requests.get(
                AQI_URL,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "hourly": "pm2_5",
                    "past_days": days,
                    "forecast_days": 1,
                    "timezone": "Asia/Kolkata",
                },
                timeout=20,
            )
            aqi_resp.raise_for_status()
            a_hourly = aqi_resp.json()["hourly"]
            pm25_by_time = dict(zip(a_hourly["time"], a_hourly["pm2_5"]))

            rows = []
            for t, temp, hum, wind in zip(
                w_hourly["time"],
                w_hourly["temperature_2m"],
                w_hourly["relative_humidity_2m"],
                w_hourly["wind_speed_10m"],
            ):
                # Skip incomplete rows before inserting
                if temp is None or hum is None or wind is None:
                    continue
                rows.append((city_id, t, temp, hum, wind, pm25_by_time.get(t)))

            before = conn.total_changes
            conn.executemany(
                """
                INSERT OR IGNORE INTO weather_readings
                    (city_id, recorded_at, temp_c, humidity, wind_kmh, pm2_5)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            inserted = conn.total_changes - before
            total_inserted += inserted
            print(f"[{name}] Inserted {inserted} new hourly rows.")

    print(f"Backfill complete. Total new rows added: {total_inserted}")


def fetch_live():
    init_db()
    with get_connection() as conn:
        for name, lat, lon in CITIES:
            city_id = get_city_id(conn, name)

            weather_resp = requests.get(
                WEATHER_URL,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
                    "timezone": "Asia/Kolkata",
                },
                timeout=15,
            )
            weather_resp.raise_for_status()
            curr_w = weather_resp.json()["current"]
            aqi_resp = requests.get(
                AQI_URL,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "pm2_5",
                    "timezone": "Asia/Kolkata",
                },
                timeout=15,
            )
            aqi_resp.raise_for_status()
            curr_pm25 = aqi_resp.json().get("current", {}).get("pm2_5")

            before = conn.total_changes
            conn.execute(
                """
                INSERT OR IGNORE INTO weather_readings
                    (city_id, recorded_at, temp_c, humidity, wind_kmh, pm2_5)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    city_id,
                    curr_w["time"],
                    curr_w["temperature_2m"],
                    curr_w["relative_humidity_2m"],
                    curr_w["wind_speed_10m"],
                    curr_pm25,
                ),
            )
            status = "inserted" if conn.total_changes > before else "already exists"
            print(
                f"[{name}] {curr_w['time']} | {curr_w['temperature_2m']}°C | "
                f"RH {curr_w['relative_humidity_2m']}% | PM2.5 {curr_pm25} ({status})"
            )
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Live weather & AQI collector")
    parser.add_argument(
        "--backfill",
        action="store_true",
        help="Fetch the past 90 days of hourly weather and PM2.5 data",
    )
    args = parser.parse_args()

    if args.backfill:
        backfill_90_days()
    else:
        fetch_live()