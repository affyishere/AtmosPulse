import csv
import io
import sqlite3
from pathlib import Path
from flask import Flask, Response, jsonify, render_template, request

app = Flask(__name__)
DB_PATH = Path("weather.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def aqi_category(pm25):
    if pm25 is None:
        return {"label": "Unknown", "class": "muted"}
    if pm25 <= 30:
        return {"label": "Good", "class": "good"}
    if pm25 <= 60:
        return {"label": "Satisfactory", "class": "ok"}
    if pm25 <= 90:
        return {"label": "Moderate", "class": "warning"}
    if pm25 <= 120:
        return {"label": "Poor", "class": "danger"}
    if pm25 <= 250:
        return {"label": "Very Poor", "class": "severe"}
    return {"label": "Severe", "class": "severe"}


def build_alerts(latest_row):
    alerts = []
    if not latest_row:
        return alerts

    hi = latest_row["heat_index"]
    pm25 = latest_row["pm2_5"]

    if hi is not None and hi >= 40:
        alerts.append({"level": "danger", "icon": "🔥", "text": f"Extreme Heat Warning — Heat Index {hi:.1f}°C"})
    elif hi is not None and hi >= 35:
        alerts.append({"level": "warning", "icon": "☀️", "text": f"High Heat Advisory — Feels like {hi:.1f}°C"})

    if pm25 is not None and pm25 >= 90:
        alerts.append({"level": "danger", "icon": "😷", "text": f"Poor Air Quality Alert — PM2.5 is {pm25:.1f} µg/m³"})
    elif pm25 is not None and pm25 >= 60:
        alerts.append({"level": "warning", "icon": "🌫️", "text": f"Moderate Air Quality — PM2.5 is {pm25:.1f} µg/m³"})

    if latest_row["is_anomaly"] == 1:
        alerts.append({"level": "warning", "icon": "⚡", "text": "Statistical Anomaly Detected in latest reading"})

    if not alerts:
        alerts.append({"level": "ok", "icon": "✅", "text": "All clear — Weather & air quality within normal range"})
    return alerts


def fetch_city_payload(city, hours=48):
    conn = get_db()
    rows = conn.execute(
        """
        SELECT c.name AS city, w.recorded_at, w.temp_c, w.humidity,
               w.wind_kmh, w.pm2_5, w.heat_index, w.is_anomaly
        FROM weather_readings w
        JOIN cities c ON w.city_id = c.city_id
        WHERE LOWER(c.name) = LOWER(?)
        ORDER BY w.recorded_at DESC
        LIMIT ?
        """,
        (city, hours),
    ).fetchall()

    prev_24 = conn.execute(
        """
        SELECT temp_c, pm2_5, humidity
        FROM weather_readings w
        JOIN cities c ON w.city_id = c.city_id
        WHERE LOWER(c.name) = LOWER(?)
        ORDER BY w.recorded_at DESC
        LIMIT 1 OFFSET 24
        """,
        (city,),
    ).fetchone()

    summary = conn.execute(
        """
        SELECT
            MIN(temp_c) AS min_temp,
            MAX(temp_c) AS max_temp,
            AVG(temp_c) AS avg_temp,
            AVG(pm2_5) AS avg_pm25,
            SUM(is_anomaly) AS anomaly_count
        FROM (
            SELECT w.temp_c, w.pm2_5, w.is_anomaly
            FROM weather_readings w
            JOIN cities c ON w.city_id = c.city_id
            WHERE LOWER(c.name) = LOWER(?)
            ORDER BY w.recorded_at DESC
            LIMIT ?
        )
        """,
        (city, hours),
    ).fetchone()

    compare_rows = conn.execute(
        """
        SELECT c.name AS city, w.temp_c, w.pm2_5, w.humidity, w.heat_index
        FROM weather_readings w
        JOIN cities c ON w.city_id = c.city_id
        WHERE w.reading_id IN (
            SELECT MAX(reading_id) FROM weather_readings GROUP BY city_id
        )
        ORDER BY c.name
        """
    ).fetchall()
    conn.close()

    latest = dict(rows[0]) if rows else None
    chart_rows = list(reversed(rows))

    # Format labels cleanly depending on range
    labels = []
    for r in chart_rows:
        ts = r["recorded_at"]  # e.g. 2026-12-23T15:00
        if hours <= 48:
            labels.append(ts[11:16])
        else:
            labels.append(ts[5:10] + " " + ts[11:16])
    deltas = {}
    if latest and prev_24:
        deltas["temp"] = round(latest["temp_c"] - prev_24["temp_c"], 1)
        deltas["humidity"] = round(latest["humidity"] - prev_24["humidity"], 0)
        if latest["pm2_5"] is not None and prev_24["pm2_5"] is not None:
            deltas["pm25"] = round(latest["pm2_5"] - prev_24["pm2_5"], 1)

    return {
        "city": city,
        "hours": hours,
        "latest": latest,
        "aqi": aqi_category(latest["pm2_5"] if latest else None),
        "deltas": deltas,
        "alerts": build_alerts(latest),
        "stats": {
            "min_temp": round(summary["min_temp"], 1) if summary["min_temp"] is not None else None,
            "max_temp": round(summary["max_temp"], 1) if summary["max_temp"] is not None else None,
            "avg_temp": round(summary["avg_temp"], 1) if summary["avg_temp"] is not None else None,
            "avg_pm25": round(summary["avg_pm25"], 1) if summary["avg_pm25"] is not None else None,
            "anomaly_count": int(summary["anomaly_count"] or 0),
        },
        "chart": {
            "labels": labels,
            "temp": [r["temp_c"] for r in chart_rows],
            "heat_index": [r["heat_index"] for r in chart_rows],
            "pm25": [r["pm2_5"] for r in chart_rows],
            "humidity": [r["humidity"] for r in chart_rows],
            "wind": [r["wind_kmh"] for r in chart_rows],
            "anomaly": [r["is_anomaly"] for r in chart_rows],
        },
        "readings": [dict(r) for r in rows[:48]],
        "compare": [dict(r) for r in compare_rows],
    }


@app.route("/")
def dashboard():
    conn = get_db()
    cities = [r["name"] for r in conn.execute("SELECT name FROM cities ORDER BY name").fetchall()]
    conn.close()

    selected_city = request.args.get("city", cities[0] if cities else "")
    hours = request.args.get("hours", 48, type=int)
    if hours not in (24, 48, 168, 720):
        hours = 48

    payload = fetch_city_payload(selected_city, hours) if selected_city else {}
    return render_template(
        "index.html",
        cities=cities,
        selected_city=selected_city,
        payload=payload,
    )


@app.route("/api/history")
def api_history():
    city = request.args.get("city", "Gaya")
    hours = request.args.get("hours", 48, type=int)
    hours = min(max(hours, 12), 2160)
    return jsonify(fetch_city_payload(city, hours))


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


@app.route("/api/export")
def api_export():
    city = request.args.get("city", "Gaya")
    conn = get_db()
    rows = conn.execute(
        """
        SELECT c.name AS city, w.recorded_at, w.temp_c, w.heat_index,
               w.humidity, w.wind_kmh, w.pm2_5, w.is_anomaly
        FROM weather_readings w
        JOIN cities c ON w.city_id = c.city_id
        WHERE LOWER(c.name) = LOWER(?)
        ORDER BY w.recorded_at DESC
        LIMIT 720
        """,
        (city,),
    ).fetchall()
    conn.close()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["city", "recorded_at", "temp_c", "heat_index", "humidity", "wind_kmh", "pm2_5", "is_anomaly"])
    for r in rows:
        writer.writerow([r["city"], r["recorded_at"], r["temp_c"], r["heat_index"], r["humidity"], r["wind_kmh"], r["pm2_5"], r["is_anomaly"]])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={city.lower()}_weather_history.csv"},
    )


if __name__ == "__main__":
    app.run(debug=True)