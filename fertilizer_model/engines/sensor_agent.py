# # engines/sensor_agent.py
# """
# Sensor Data Agent: for now uses input(), returns normalized dict.
# Later: replace input() with sensor calls or API.
# """
# def get_manual_input():
#     print("Enter current soil & context values.")
#     crop = input("Crop (wheat/rice/cotton/maize/sugarcane): ").strip().lower()
#     stage = input("Growth stage (basal/vegetative/flowering/maturity): ").strip().lower()
#     soil_type = input("Soil type (loam/clay loam/sandy loam/clay/silty loam): ").strip().lower()
#     try:
#         N = float(input("Soil Nitrogen (N) in kg/ha (or ppm equivalent): ").strip())
#         P = float(input("Soil Phosphorus (P) in kg/ha (or ppm): ").strip())
#         K = float(input("Soil Potassium (K) in kg/ha (or ppm): ").strip())
#         ph = float(input("Soil pH (e.g., 6.5): ").strip())
#         temp = float(input("Soil temperature (°C): ").strip())
#         humidity = float(input("Relative humidity (%): ").strip())
#         rainfall_next_24h = float(input("Expected rainfall next 24h (mm): ").strip())
#     except ValueError:
#         raise ValueError("Please enter numeric values for N, P, K, pH, temp, humidity, rainfall.")
#     return {
#         "crop": crop,
#         "stage": stage,
#         "soil_type": soil_type,
#         "N": N,
#         "P": P,
#         "K": K,
#         "pH": ph,
#         "temp": temp,
#         "humidity": humidity,
#         "rainfall_24h": rainfall_next_24h
#     }


##Modifying with weather api to automatically get the rainfall data

# engines/sensor_agent.py
"""
Sensor Data Agent (Weather-Aware)

Now also prints the fetched live weather data for clarity.
"""

from services.weather_service import get_weather_for_city


def get_weather_data():
    """Ask user for city → fetch weather summary → also print values."""
    city = input("Enter your city name (e.g., Hisar, Ludhiana, Karnal): ").strip()
    weather = get_weather_for_city(city)

    print("\n🔍 Live Weather Summary for:", city.title())
    print("---------------------------------------")
    print(f"🌧 Rainfall (next 24 hrs): {weather['rain_24h']} mm")
    print(f"🌡 Avg Temperature (24h): {weather['temp_avg_24h']} °C")
    print(f"💧 Avg Humidity (24h):   {weather['humidity_avg_24h']} %")
    print(f"💨 Avg Wind Speed (24h): {weather['wind_avg_24h']} km/h")
    print("---------------------------------------\n")

    return {
        "rainfall_24h": weather["rain_24h"],
        # "rainfall_24h": 50, # Temporary fixed value for testing
        "temperature": weather["temp_avg_24h"],
        "humidity": weather["humidity_avg_24h"],
        "wind_speed": weather["wind_avg_24h"],
    }


def get_manual_input():
    print("\nENTER SOIL & CROP DETAILS")
    print("-------------------------")
    # GET thru web interface and pass value
    crop = input("Crop (wheat/rice/cotton/maize/sugarcane): ").strip().lower()
    stage = (
        input("Growth stage (basal/vegetative/flowering/maturity): ").strip().lower()
    )
    soil_type = (
        input("Soil type (loam/clay loam/sandy loam/clay/silty loam): ").strip().lower()
    )
    # GET thru
    try:
        N = float(input("Soil Nitrogen (N) in kg/ha: ").strip())
        P = float(input("Soil Phosphorus (P) in kg/ha: ").strip())
        K = float(input("Soil Potassium (K) in kg/ha: ").strip())
        ph = float(input("Soil pH (e.g., 6.5): ").strip())
    except ValueError:
        raise ValueError("Please enter numeric values for N, P, K, and pH.")

    print("\nFetching live weather data...\n")
    weather = get_weather_data()

    # Final combined structured output
    return {
        "crop": crop,
        "stage": stage,
        "soil_type": soil_type,
        "N": N,
        "P": P,
        "K": K,
        "pH": ph,
        # auto weather values
        "rainfall_24h": weather["rainfall_24h"],
        # "rainfall_24h": 50, # Temporary fixed value for testing
        "temp": weather["temperature"],
        "humidity": weather["humidity"],
        "wind_speed": weather["wind_speed"],
    }
