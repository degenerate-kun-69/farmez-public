# services/weather_service.py
"""
Weather service using Open-Meteo SDK + Geocoding.

Exports:
 - get_weather_for_city(city_name)
Returns:
 {
   "rain_24h": float,
   "rain_48h": float,
   "temp_avg_24h": float,
   "humidity_avg_24h": float,
   "wind_avg_24h": float
 }
"""

import requests
import pandas as pd
import requests_cache
from retry_requests import retry
import openmeteo_requests
from datetime import datetime, timedelta

# Setup cached session + retries
cache_session = requests_cache.CachedSession('.cache', expire_after=3600)
retry_session = retry(cache_session, retries=5, backoff_factor=0.2)
openmeteo = openmeteo_requests.Client(session=retry_session)


def geocode_city(city_name: str):
    """Convert city → latitude, longitude using Open-Meteo geocoding API."""
    url = "https://geocoding-api.open-meteo.com/v1/search"
    params = {"name": city_name, "count": 1}

    res = requests.get(url, params=params)
    data = res.json()

    if "results" not in data or len(data["results"]) == 0:
        raise ValueError(f"City '{city_name}' not found.")

    loc = data["results"][0]
    return float(loc["latitude"]), float(loc["longitude"]), loc["name"]


def fetch_hourly_forecast(lat, lon):
    """Fetch next 48 hours hourly forecast using Open-Meteo SDK."""
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": [
            "temperature_2m",
            "relative_humidity_2m",
            "wind_speed_10m",
            "rain"
        ],
        "forecast_days": 2,
        "timezone": "auto"
    }
    responses = openmeteo.weather_api(url, params=params)
    return responses[0]


def summarize_forecast(response):
    """Convert hourly forecast into compact summary."""
    hourly = response.Hourly()

    temps = hourly.Variables(0).ValuesAsNumpy()
    humidity = hourly.Variables(1).ValuesAsNumpy()
    wind_m_s = hourly.Variables(2).ValuesAsNumpy()
    rain = hourly.Variables(3).ValuesAsNumpy()

    timestamps = pd.date_range(
        start=pd.to_datetime(hourly.Time(), unit="s"),
        end=pd.to_datetime(hourly.TimeEnd(), unit="s"),
        freq=pd.Timedelta(seconds=hourly.Interval()),
        inclusive="left"
    )

    df = pd.DataFrame({
        "time": timestamps,
        "temp": temps,
        "humidity": humidity,
        "wind_m_s": wind_m_s,
        "rain": rain
    })

    now = datetime.utcnow()
    df_future = df[df["time"] >= now]

    df_24 = df_future[df_future["time"] < now + timedelta(hours=24)].copy()
    df_48 = df_future[df_future["time"] < now + timedelta(hours=48)]

    df_24["wind_kmh"] = df_24["wind_m_s"] * 3.6

    return {
        "rain_24h": round(df_24["rain"].sum(), 2),
        # "rain_24h": 50,  # Temporary fixed value for testing
        "rain_48h": round(df_48["rain"].sum(), 2),
        "temp_avg_24h": round(df_24["temp"].mean(), 2),
        "humidity_avg_24h": round(df_24["humidity"].mean(), 2),
        "wind_avg_24h": round(df_24["wind_kmh"].mean(), 2)
    }


def get_weather_for_city(city_name: str):
    """High-level wrapper: city → forecast → summary dict."""
    lat, lon, resolved = geocode_city(city_name)
    forecast = fetch_hourly_forecast(lat, lon)
    return summarize_forecast(forecast)
