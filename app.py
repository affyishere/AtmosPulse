import sqlite3
from pathlib import Path
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)
DB_PATH = Path("weather.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def build_alerts(latest_row):
    alerts = []
    if not latest_row:
        return alerts

    hi = latest_row["heat_index"]
    pm25 = latest_row["pm2_5"]

    if hi is not None and hi >= 40:
        alerts.append({"level": "danger", "text": f"Extreme Heat Warning: Heat Index {hi:.1f}°C"})
    if pm25 is not None and pm25 >= 90:
        alerts.append({"level": "danger", "text": f"Poor Air Quality Alert: PM2.5 is {pm25:.1f} µg/m³"})
    elif pm25 is not None and pm25 >= 60:
        alerts.append({"level": "warning", "text": f"Moderate Air Quality: PM2.5 is {pm25:.1f} µg/m³"})
    if latest_row["is_anomaly"] == 1:
        alerts.append({"level": "warning", "text": "Statistical Anomaly Detected in latest reading"})

    if not alerts:
        alerts.append({"level": "ok", "text": "Conditions Normal — No active alerts"})
    return alerts


@app.route("/")
def dashboard():
    conn = get_db()
    cities = [
        row["name"]
        for row in conn.execute("SELECT name FROM cities ORDER BY name").fetchall()
    ]
    selected_city = request.args.get("city", cities[0] if cities else "")

    latest = conn.execute(
        """
        SELECT c.name AS city, w.recorded_at, w.temp_c, w.humidity,
               w.wind_kmh, w.pm2_5, w.heat_index, w.is_anomaly
        FROM weather_readings w
        JOIN cities c ON w.city_id = c.city_id
        WHERE LOWER(c.name) = LOWER(?)
        ORDER BY w.recorded_at DESC
        LIMIT 1
        """,
        (selected_city,),
    ).fetchone()

    history = conn.execute(
        """
        SELECT w.recorded_at, w.temp_c, w.humidity, w.wind_kmh,
               w.pm2_5, w.heat_index, w.is_anomaly
        FROM weather_readings w
        JOIN cities c ON w.city_id = c.city_id
        WHERE LOWER(c.name) = LOWER(?)
        ORDER BY w.recorded_at DESC
        LIMIT 48
        """,
        (selected_city,),
    ).fetchall()
    conn.close()

    chart_rows = list(reversed(history))
    chart_data = {
        "labels": [r["recorded_at"][-11:-3] for r in chart_rows],
        "temp": [r["temp_c"] for r in chart_rows],
        "heat_index": [r["heat_index"] for r in chart_rows],
        "pm25": [r["pm2_5"] for r in chart_rows],
    }

    return render_template(
        "index.html",
        cities=cities,
        selected_city=selected_city,
        latest=latest,
        readings=history[:20],
        alerts=build_alerts(latest),
        chart_data=chart_data,
    )


@app.route("/api/latest")
def api_latest():
    city = request.args.get("city")
    conn = get_db()
    if city:
        rows = conn.execute(
            """
            SELECT c.name AS city, w.recorded_at, w.temp_c, w.humidity,
                   w.wind_kmh, w.pm2_5, w.heat_index, w.is_anomaly
            FROM weather_readings w
            JOIN cities c ON w.city_id = c.city_id
            WHERE LOWER(c.name) = LOWER(?)
            ORDER BY w.recorded_at DESC
            LIMIT 10
            """,
            (city,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT c.name AS city, w.recorded_at, w.temp_c, w.humidity,
                   w.wind_kmh, w.pm2_5, w.heat_index, w.is_anomaly
            FROM weather_readings w
            JOIN cities c ON w.city_id = c.city_id
            ORDER BY w.recorded_at DESC
            LIMIT 10
            """
        ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


if __name__ == "__main__":
    app.run(debug=True)