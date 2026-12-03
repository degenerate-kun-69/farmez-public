# engines/sensor_agent.py
"""
Sensor Data Agent (API-ready)

Provides:
 - get_weather_data(city)    – fetch live weather for a city (no user input)
 - build_sensor_context(data) – validate & structure an incoming API payload
   into the canonical dict consumed by the rest of the pipeline.

Expected keys in `data`:
  Required : crop, stage, soil_type, N, P, K, pH
  Weather (one of):
    a) city           – auto-fetched from Open-Meteo
    b) rainfall_24h, temp, humidity, wind_speed  – provided directly
       (defaults: rainfall_24h=0, temp=25, humidity=60, wind_speed=10)
"""

from ..services.weather_service import get_weather_for_city


# ---------------------------------------------------------------------------
# Weather helper
# ---------------------------------------------------------------------------

def get_weather_data(city: str) -> dict:
    """Fetch weather summary for a city name. Returns structured dict."""
    weather = get_weather_for_city(city)
    return {
        "rainfall_24h": weather["rain_24h"],
        "temperature": weather["temp_avg_24h"],
        "humidity": weather["humidity_avg_24h"],
        "wind_speed": weather["wind_avg_24h"],
    }


# ---------------------------------------------------------------------------
# Context builder (replaces get_manual_input)
# ---------------------------------------------------------------------------

VALID_CROPS = {"wheat", "rice", "cotton", "maize", "sugarcane"}
VALID_STAGES = {"basal", "vegetative", "flowering", "maturity"}
VALID_SOILS = {"loam", "clay loam", "sandy loam", "clay", "silty loam"}


def build_sensor_context(data: dict) -> dict:
    """
    Validate and normalise an API payload into the pipeline context dict.

    Parameters
    ----------
    data : dict
        Keys (all strings / numbers, case-insensitive for enums):
          crop, stage, soil_type, N, P, K, pH
          Optionally: city  OR  rainfall_24h, temp, humidity, wind_speed

    Returns
    -------
    dict with keys: crop, stage, soil_type, N, P, K, pH,
                    rainfall_24h, temp, humidity, wind_speed
    """
    required = ["crop", "stage", "soil_type", "N", "P", "K", "pH"]
    missing = [f for f in required if data.get(f) is None]
    if missing:
        raise ValueError(f"Missing required fields: {missing}")

    crop = str(data["crop"]).strip().lower()
    stage = str(data["stage"]).strip().lower()
    soil_type = str(data["soil_type"]).strip().lower()

    try:
        N = float(data["N"])
        P = float(data["P"])
        K = float(data["K"])
        pH = float(data["pH"])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"N, P, K, and pH must be numeric values. {exc}") from exc

    if crop not in VALID_CROPS:
        raise ValueError(f"Unknown crop '{crop}'. Valid: {sorted(VALID_CROPS)}")
    if stage not in VALID_STAGES:
        raise ValueError(f"Unknown stage '{stage}'. Valid: {sorted(VALID_STAGES)}")
    if soil_type not in VALID_SOILS:
        raise ValueError(f"Unknown soil_type '{soil_type}'. Valid: {sorted(VALID_SOILS)}")

    # --- weather ---
    city = (data.get("city") or "").strip()
    if city:
        weather = get_weather_data(city)
        rainfall_24h = weather["rainfall_24h"]
        temp = weather["temperature"]
        humidity = weather["humidity"]
        wind_speed = weather["wind_speed"]
    else:
        try:
            rainfall_24h = float(data.get("rainfall_24h", 0))
            temp = float(data.get("temp", 25.0))
            humidity = float(data.get("humidity", 60.0))
            wind_speed = float(data.get("wind_speed", 10.0))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Weather fields must be numeric. {exc}") from exc

    return {
        "crop": crop,
        "stage": stage,
        "soil_type": soil_type,
        "N": N,
        "P": P,
        "K": K,
        "pH": pH,
        "rainfall_24h": rainfall_24h,
        "temp": temp,
        "humidity": humidity,
        "wind_speed": wind_speed,
    }
