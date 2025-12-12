# engines/sensor_agent.py
"""
Sensor Data Agent: for now uses input(), returns normalized dict.
Later: replace input() with sensor calls or API.
"""
def get_manual_input():
    print("Enter current soil & context values.")
    crop = input("Crop (wheat/rice/cotton/maize/sugarcane): ").strip().lower()
    stage = input("Growth stage (basal/vegetative/flowering/maturity): ").strip().lower()
    soil_type = input("Soil type (loam/clay loam/sandy loam/clay/silty loam): ").strip().lower()
    try:
        N = float(input("Soil Nitrogen (N) in kg/ha (or ppm equivalent): ").strip())
        P = float(input("Soil Phosphorus (P) in kg/ha (or ppm): ").strip())
        K = float(input("Soil Potassium (K) in kg/ha (or ppm): ").strip())
        ph = float(input("Soil pH (e.g., 6.5): ").strip())
        temp = float(input("Soil temperature (°C): ").strip())
        humidity = float(input("Relative humidity (%): ").strip())
        rainfall_next_24h = float(input("Expected rainfall next 24h (mm): ").strip())
    except ValueError:
        raise ValueError("Please enter numeric values for N, P, K, pH, temp, humidity, rainfall.")
    return {
        "crop": crop,
        "stage": stage,
        "soil_type": soil_type,
        "N": N,
        "P": P,
        "K": K,
        "pH": ph,
        "temp": temp,
        "humidity": humidity,
        "rainfall_24h": rainfall_next_24h
    }
