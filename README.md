# Live City Weather, AQI & Comfort Logger

An automated end-to-end data pipeline and Flask web dashboard that collects hourly weather and PM2.5 air quality readings, calculates Heat Index and rolling Z-score anomalies, and serves live alerts across Gaya, Patna, Delhi, and Lucknow.

## Preview

![Atmospulse Sample](sample.png)

## Architecture

Open-Meteo Weather & Air Quality APIs
              ↓
        collector.py          #(90-day backfill + live hourly ingestion)
              ↓
      SQLite (weather.db)     #(Normalized schema, foreign key & unique constraints)
              ↓
        analyzer.py           #(Heat Index + 24-hour rolling Z-score anomaly detection)
              ↓
    Flask Dashboard & API     #(KPI cards, alert banners, Chart.js trends, /api/latest)

## Key Features

- **Automated Ingestion (collector.py):** Pulls real-time and 90-day historical hourly weather (temperature_2m, relative_humidity_2m, wind_speed_10m) and air quality (pm2_5) data from Open-Meteo in IST (Asia/Kolkata).
  
- **Relational Database (schema.sql):** Normalized cities and weather_readings tables with FOREIGN KEY, UNIQUE(city_id, recorded_at) constraints for idempotent INSERT OR IGNORE writes, and a composite time-series index.
  
- **Statistical Analysis (analyzer.py):** Computes NOAA Heat Index (°C) and 24-hour rolling Z-scores in pandas to flag temperature and PM2.5 anomalies (|Z| ≥ 2.5).
  
- **Web Dashboard & REST API (app.py):** City filter dropdown, real-time KPI cards, live alert banners (Extreme Heat, Poor/Moderate Air Quality, Anomaly Detected), 48-hour Chart.js trend lines, and a JSON endpoint at /api/latest?city=<name>.
  
- Scheduled Automation: GitHub Actions workflow (.github/workflows/update_weather.yml) runs hourly to fetch fresh readings, re-run anomaly detection, and update weather.db.

## Tech Stack

- Backend & Data: Python, Flask, pandas, NumPy, Requests, Gunicorn
  
- Database: SQLite
  
- Frontend: HTML, CSS, Jinja2, Chart.js
  
- Automation & Hosting: GitHub Actions, Render

## Project Structure

Live-Weather-tracker/
├── .github/workflows/
│   └── update_weather.yml   # Hourly data collection & analysis workflow
├── static/
│   └── style.css            # Dashboard styling
├── templates/
│   └── index.html           # Jinja2 template with KPI cards, alerts & Chart.js
├── analyzer.py              # Heat Index & rolling Z-score anomaly detection
├── app.py                   # Flask routes & /api/latest JSON endpoint
├── collector.py             # Open-Meteo live fetcher & 90-day backfill
├── requirements.txt         # Python dependencies
├── schema.sql               # SQLite schema & indexes
└── weather.db               # SQLite database

## Run Locally

git clone [https://github.com/affyishere/AtmosPulse.git](https://github.com/affyishere/AtmosPulse)

cd Live-Weather-tracker

python -m venv venv

 Windows (PowerShell):

.\venv\Scripts\Activate.ps1
 macOS / Linux:

source venv/bin/activate

python -m pip install -r requirements.txt

python collector.py --backfill

python analyzer.py

python app.py

Open http://127.0.0.1:5000 in your browser.

## API Endpoint

- GET /api/latest — Returns the 10 most recent readings across all cities as JSON.
  
- GET /api/latest?city=Gaya — Filters the latest 10 readings for a specific city (Gaya, Patna, Delhi, or Lucknow).

## Deployment & Automation

• Repository: https://github.com/affyshere/Atmopulse

• Workflows: Hourly runs via .github/workflows/update_weather.yml

• Live Hosting: https://atmospulse.onrender.com/ (Render web service)

## Data Source

Weather and air quality data provided by the free [Open-Meteo API](https://open-meteo.com/)
