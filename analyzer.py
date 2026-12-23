import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd

DB_PATH = Path("weather.db")
ROLLING_WINDOW = 24
Z_THRESHOLD = 2.5


def compute_heat_index_c(temp_c, humidity):
    """Return Heat Index in °C (NOAA formula for warm/humid conditions)."""
    # NOAA Rothfusz regression expects °F, so convert C -> F -> C
    t_f = temp_c * 9 / 5 + 32
    hi_f = (
        -42.379
        + 2.04901523 * t_f
        + 10.14333127 * humidity
        - 0.22475541 * t_f * humidity
        - 0.00683783 * (t_f ** 2)
        - 0.05481717 * (humidity ** 2)
        + 0.00122874 * (t_f ** 2) * humidity
        + 0.00085282 * t_f * (humidity ** 2)
        - 0.00000199 * (t_f ** 2) * (humidity ** 2)
    )
    # Apply Rothfusz only when temp >= 27°C and RH >= 40%; otherwise use actual temp
    use_hi = (temp_c >= 27.0) & (humidity >= 40.0)
    hi_c = np.where(use_hi, (hi_f - 32) * 5 / 9, temp_c)
    return np.round(hi_c, 2)


def run_analysis():
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query(
            """
            SELECT r.reading_id, r.city_id, c.name AS city, r.recorded_at,
                   r.temp_c, r.humidity, r.wind_kmh, r.pm2_5
            FROM weather_readings r
            JOIN cities c ON r.city_id = c.city_id
            ORDER BY r.city_id, r.recorded_at ASC
            """,
            conn,
        )

    if df.empty:
        print("No readings found. Run 'python collector.py --backfill' first.")
        return

    # 1. Heat Index calculation
    df["heat_index"] = compute_heat_index_c(df["temp_c"], df["humidity"])

    # 2. 24-hour rolling stats & Z-scores per city
    df["temp_ma24"] = df.groupby("city_id")["temp_c"].transform(
        lambda s: s.rolling(ROLLING_WINDOW, min_periods=12).mean()
    )
    df["temp_std24"] = df.groupby("city_id")["temp_c"].transform(
        lambda s: s.rolling(ROLLING_WINDOW, min_periods=12).std()
    )
    df["temp_z"] = (df["temp_c"] - df["temp_ma24"]) / df["temp_std24"].replace(0, np.nan)

    df["pm25_ma24"] = df.groupby("city_id")["pm2_5"].transform(
        lambda s: s.rolling(ROLLING_WINDOW, min_periods=12).mean()
    )
    df["pm25_std24"] = df.groupby("city_id")["pm2_5"].transform(
        lambda s: s.rolling(ROLLING_WINDOW, min_periods=12).std()
    )
    df["pm25_z"] = (df["pm2_5"] - df["pm25_ma24"]) / df["pm25_std24"].replace(0, np.nan)

    # 3. Flag statistical anomalies (temperature spike/drop OR PM2.5 spike)
    temp_anom = df["temp_z"].abs() >= Z_THRESHOLD
    pm25_anom = df["pm25_z"] >= Z_THRESHOLD
    df["is_anomaly"] = (temp_anom.fillna(False) | pm25_anom.fillna(False)).astype(int)

    # 4. Save computed fields back to SQLite
    updates = list(
        zip(
            df["heat_index"].astype(float),
            df["is_anomaly"].astype(int),
            df["reading_id"].astype(int),
        )
    )
    with sqlite3.connect(DB_PATH) as conn:
        conn.executemany(
            """
            UPDATE weather_readings
            SET heat_index = ?, is_anomaly = ?
            WHERE reading_id = ?
            """,
            updates,
        )

    print(f"Updated {len(updates)} rows in {DB_PATH}.\n")

    summary = (
        df.groupby("city")
        .agg(
            readings=("reading_id", "count"),
            avg_temp_c=("temp_c", "mean"),
            max_heat_index=("heat_index", "max"),
            avg_pm25=("pm2_5", "mean"),
            anomalies=("is_anomaly", "sum"),
        )
        .round(2)
    )
    print(summary.to_string())


if __name__ == "__main__":
    run_analysis()