# Calling `/api/advisory` from Flask

## Option A — HTTP request (from outside the app, or another service)

```python
import requests

payload = {
    # Required soil/crop fields
    "crop": "wheat",
    "stage": "vegetative",
    "soil_type": "loam",
    "N": 40.0,
    "P": 20.0,
    "K": 30.0,
    "pH": 6.5,

    # Weather – pick ONE option:

    # Option A: auto-fetch by city name
    "city": "Ludhiana",

    # Option B: supply values directly (use instead of "city")
    # "rainfall_24h": 5.0,
    # "temp": 28.0,
    # "humidity": 65.0,
    # "wind_speed": 12.0,

    # Optional
    "top_k": 4
}

response = requests.post("http://localhost:5000/api/advisory", json=payload)
data = response.json()

print(data["advisory"])                    # human-readable advisory text
print(data["deficiency_summary"])          # N/P/K deficiency breakdown
print(data["fertilizer_recommendations"]) # kg/ha for each fertilizer
print(data["timing"])                      # when/how to apply
print(data["weather_used"])               # what weather values were used
```

## Option B — Direct function call (inside app.py, no HTTP overhead)

`fertilizer_orchestrate` is already loaded as a module-level variable in `app.py`:

```python
result = fertilizer_orchestrate({
    "crop": "wheat",
    "stage": "vegetative",
    "soil_type": "loam",
    "N": 40.0, "P": 20.0, "K": 30.0,
    "pH": 6.5,
    "city": "Ludhiana"
})
```

## Response dict keys

| Key | Type | Description |
|-----|------|-------------|
| `success` | bool | `true` on success |
| `advisory` | str | Full text advisory |
| `deficiency_summary` | dict | Per-nutrient deficit levels |
| `candidates` | list | Scored fertilizer candidates |
| `fertilizer_recommendations` | list | kg/ha per fertilizer |
| `timing` | list | Apply/delay/avoid advice per fertilizer |
| `weather_used` | dict | Actual weather values used in the pipeline |
