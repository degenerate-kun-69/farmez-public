# Frontend Integration Guide & Weather APIs
# ==========================================

## PART 1: Frontend Integration Recommendations

### Directory Structure
Your existing structure:
```
Templates/        - HTML templates for Flask
Static/           - CSS, images, fonts
JS/               - JavaScript files
```

### Required Changes for Templates/

#### 1. Templates/index.html
Create or modify the main page with these sections:

```html
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Agricultural Advisory System</title>
    <link rel="stylesheet" href="/static/css/style.css">
</head>
<body>
    <!-- Header -->
    <header>
        <h1>🌾 Agricultural Advisory System</h1>
        <div id="sensor-status"></div>
    </header>

    <!-- Main Container -->
    <div class="container">
        <!-- Sensor Data Panel -->
        <div class="panel" id="sensor-panel">
            <h2>📊 Current Sensor Readings</h2>
            <div id="sensor-data"></div>
            <button onclick="refreshSensor()">Refresh</button>
        </div>

        <!-- Recommendation Panel -->
        <div class="panel" id="recommendation-panel">
            <h2>✅ Fertilizer Recommendation</h2>
            <div id="recommendation-data"></div>
            <button onclick="getRecommendation()">Get Recommendation</button>
        </div>

        <!-- Chat Interface -->
        <div class="panel" id="chat-panel">
            <h2>💬 Ask the Agricultural Advisor</h2>
            <div id="chat-messages"></div>
            <div class="chat-input">
                <input type="text" id="user-input" placeholder="Ask a question...">
                <button onclick="sendMessage()">Send</button>
            </div>
        </div>
    </div>

    <!-- Scripts -->
    <script src="/static/js/app.js"></script>
</body>
</html>
```

### Required Changes for Static/

#### 1. Static/css/style.css
Add these critical styles:

```css
/* Modern Agricultural UI */
:root {
    --primary-green: #2ecc71;   
    --dark-green: #27ae60;
    --bg-color: #f5f7fa;
    --text-dark: #2c3e50;
    --border-radius: 12px;
}

body {
    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    background-color: var(--bg-color);
    margin: 0;
    padding: 0;
}

header {
    background: linear-gradient(135deg, var(--primary-green), var(--dark-green));
    color: white;
    padding: 1.5rem;
    text-align: center;
}

.container {
    max-width: 1200px;
    margin: 2rem auto;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(350px, 1fr));
    gap: 1.5rem;
    padding: 0 1rem;
}

.panel {
    background: white;
    border-radius: var(--border-radius);
    padding: 1.5rem;
    box-shadow: 0 4px 6px rgba(0,0,0,0.1);
}

#chat-messages {
    height: 400px;
    overflow-y: auto;
    border: 1px solid #ddd;
    border-radius: 8px;
    padding: 1rem;
    margin-bottom: 1rem;
}

.message {
    margin-bottom: 1rem;
    padding: 0.75rem;
    border-radius: 8px;
}

.user-message {
    background-color: #e3f2fd;
    text-align: right;
}

.agent-message {
    background-color: #f1f8e9;
}

button {
    background-color: var(--primary-green);
    color: white;
    border: none;
    padding: 0.75rem 1.5rem;
    border-radius: 8px;
    cursor: pointer;
    font-size: 1rem;
}

button:hover {
    background-color: var(--dark-green);
}

.sensor-reading {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 1rem;
    margin: 1rem 0;
}

.reading-item {
    background: #f8f9fa;
    padding: 1rem;
    border-radius: 8px;
    text-align: center;
}

.reading-value {
    font-size: 1.5rem;
    font-weight: bold;
    color: var(--primary-green);
}
```

### Required Changes for JS/

#### 1. JS/app.js (or Static/js/app.js)
Create the main JavaScript file:

```javascript
// Agricultural Advisory System - Frontend JS

const API_BASE = '';  // Same origin
let sessionId = generateSessionId();

// Generate unique session ID
function generateSessionId() {
    return 'session_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
}

// Refresh sensor data
async function refreshSensor() {
    try {
        const response = await fetch('/api/sensor?force_new=true');
        const data = await response.json();
        
        if (data.success) {
            displaySensorData(data.data);
        } else {
            alert('Error loading sensor data: ' + data.error);
        }
    } catch (error) {
        console.error('Error:', error);
        alert('Failed to connect to server');
    }
}

// Display sensor data
function displaySensorData(reading) {
    const html = `
        <div class="sensor-reading">
            <div class="reading-item">
                <div class="reading-label">🌡️ Temperature</div>
                <div class="reading-value">${reading.temperature.toFixed(1)}°C</div>
            </div>
            <div class="reading-item">
                <div class="reading-label">💧 Humidity</div>
                <div class="reading-value">${reading.humidity.toFixed(1)}%</div>
            </div>
            <div class="reading-item">
                <div class="reading-label">🌊 Moisture</div>
                <div class="reading-value">${reading.moisture.toFixed(1)}%</div>
            </div>
            <div class="reading-item">
                <div class="reading-label">🌾 Crop</div>
                <div class="reading-value">${reading.crop_type}</div>
            </div>
            <div class="reading-item">
                <div class="reading-label">🏜️ Soil Type</div>
                <div class="reading-value">${reading.soil_type}</div>
            </div>
            <div class="reading-item">
                <div class="reading-label">🔋 Battery</div>
                <div class="reading-value">${reading.battery_level}%</div>
            </div>
        </div>
        <small>Last updated: ${new Date(reading.timestamp).toLocaleString()}</small>
    `;
    document.getElementById('sensor-data').innerHTML = html;
}

// Get fertilizer recommendation
async function getRecommendation() {
    try {
        const response = await fetch('/api/recommendation');
        const data = await response.json();
        
        if (data.success) {
            displayRecommendation(data.recommendation);
        } else {
            alert('Error getting recommendation: ' + data.error);
        }
    } catch (error) {
        console.error('Error:', error);
        alert('Failed to get recommendation');
    }
}

// Display recommendation
function displayRecommendation(rec) {
    const composition = rec.npk_composition || {};
    const html = `
        <div class="recommendation">
            <h3>✅ ${rec.fertilizer_name}</h3>
            <div class="npk-info">
                <p><strong>Nitrogen:</strong> ${rec.nitrogen} kg/ha</p>
                <p><strong>Phosphorous:</strong> ${rec.phosphorous} kg/ha</p>
                <p><strong>Potassium:</strong> ${rec.potassium} kg/ha</p>
            </div>
            ${composition.description ? `<p><em>${composition.description}</em></p>` : ''}
            <div class="conditions">
                <small>
                    Based on: ${rec.crop_type} in ${rec.soil_type} soil<br>
                    Match quality: ${rec.match_quality}
                </small>
            </div>
        </div>
    `;
    document.getElementById('recommendation-data').innerHTML = html;
}

// Send chat message
async function sendMessage() {
    const input = document.getElementById('user-input');
    const message = input.value.trim();
    
    if (!message) return;
    
    // Display user message
    appendMessage('user', message);
    input.value = '';
    
    try {
        const response = await fetch('/api/chat', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                message: message,
                session_id: sessionId
            })
        });
        
        const data = await response.json();
        
        if (data.success) {
            appendMessage('agent', data.response);
        } else {
            appendMessage('error', 'Error: ' + data.error);
        }
    } catch (error) {
        console.error('Error:', error);
        appendMessage('error', 'Failed to send message');
    }
}

// Append message to chat
function appendMessage(type, text) {
    const messagesDiv = document.getElementById('chat-messages');
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${type}-message`;
    messageDiv.textContent = text;
    messagesDiv.appendChild(messageDiv);
    messagesDiv.scrollTop = messagesDiv.scrollHeight;
}

// Handle Enter key in input
document.addEventListener('DOMContentLoaded', function() {
    const input = document.getElementById('user-input');
    if (input) {
        input.addEventListener('keypress', function(e) {
            if (e.key === 'Enter') {
                sendMessage();
            }
        });
    }
    
    // Initial data load
    refreshSensor();
    getRecommendation();
});
```

---

## PART 2: Free Weather & Rainfall APIs

### 1. OpenWeatherMap (RECOMMENDED)
**Website:** https://openweathermap.org/api
**Free Tier:** 1,000 calls/day, 60 calls/minute
**Best For:** Agricultural applications

**Features:**
- Current weather
- 5-day forecast
- Historical data
- Soil temperature and moisture
- Agricultural weather data

**Example Integration:**

```python
import requests

API_KEY = "your_api_key_here"
LAT, LON = 28.6139, 77.2090  # Delhi coordinates

def get_weather_data():
    url = f"https://api.openweathermap.org/data/2.5/weather?lat={LAT}&lon={LON}&appid={API_KEY}&units=metric"
    response = requests.get(url)
    data = response.json()
    
    return {
        'temperature': data['main']['temp'],
        'humidity': data['main']['humidity'],
        'rainfall': data.get('rain', {}).get('1h', 0),  # mm in last hour
        'description': data['weather'][0]['description']
    }

# Agricultural Weather (requires subscription but has free trial)
def get_agro_weather():
    url = f"https://api.openweathermap.org/data/2.5/agro/weather?lat={LAT}&lon={LON}&appid={API_KEY}"
    response = requests.get(url)
    return response.json()
```

### 2. WeatherAPI.com
**Website:** https://www.weatherapi.com/
**Free Tier:** 1 million calls/month
**Best For:** Comprehensive weather data

**Features:**
- Real-time weather
- Forecast up to 14 days
- Historical weather
- Astronomy data
- Air quality

**Example:**

```python
API_KEY = "your_api_key"
LOCATION = "Delhi"

def get_weather_weatherapi():
    url = f"http://api.weatherapi.com/v1/current.json?key={API_KEY}&q={LOCATION}"
    response = requests.get(url)
    data = response.json()
    
    return {
        'temperature': data['current']['temp_c'],
        'humidity': data['current']['humidity'],
        'rainfall': data['current']['precip_mm'],
        'condition': data['current']['condition']['text']
    }
```

### 3. Open-Meteo (NO API KEY REQUIRED!)
**Website:** https://open-meteo.com/
**Free Tier:** Unlimited (non-commercial)
**Best For:** No registration needed

**Features:**
- Weather forecast
- Historical weather
- Soil moisture & temperature
- Free forever for non-commercial

**Example:**

```python
def get_weather_openmeteo(lat=28.6139, lon=77.2090):
    url = f"https://api.open-meteo.com/v1/forecast"
    params = {
        'latitude': lat,
        'longitude': lon,
        'current': 'temperature_2m,relative_humidity_2m,precipitation,soil_moisture_0_to_1cm',
        'timezone': 'Asia/Kolkata'
    }
    response = requests.get(url, params=params)
    data = response.json()
    
    current = data['current']
    return {
        'temperature': current['temperature_2m'],
        'humidity': current['relative_humidity_2m'],
        'rainfall': current['precipitation'],
        'soil_moisture': current['soil_moisture_0_to_1cm']
    }
```

### 4. India Meteorological Department (IMD) API
**Website:** https://mausam.imd.gov.in/
**Status:** Public data, some APIs available
**Best For:** India-specific data

**Note:** IMD provides city-wise forecasts. You may need to scrape or use their mobile app API.

### 5. Ambee Weather API
**Website:** https://www.getambee.com/
**Free Tier:** Limited free calls
**Best For:** Indian agricultural data

**Features:**
- Hyperlocal weather
- Soil data
- Crop health monitoring
- India-focused

### 6. Tomorrow.io (formerly ClimaCell)
**Website:** https://www.tomorrow.io/
**Free Tier:** 500 calls/day
**Best For:** Microweather forecasting

### Recommended Implementation Strategy

```python
# weather_service.py
import requests
from typing import Dict, Any
import os

class WeatherService:
    """
    Unified weather service that can use multiple providers.
    Falls back to alternatives if primary fails.
    """
    
    def __init__(self):
        self.openmeteo_base = "https://api.open-meteo.com/v1"
        self.openweather_key = os.getenv('OPENWEATHER_API_KEY', '')
        self.weatherapi_key = os.getenv('WEATHERAPI_KEY', '')
    
    def get_current_weather(self, lat: float, lon: float) -> Dict[str, Any]:
        """Get current weather with automatic fallback."""
        
        # Try Open-Meteo first (no API key needed)
        try:
            return self._get_openmeteo_weather(lat, lon)
        except Exception as e:
            print(f"Open-Meteo failed: {e}")
        
        # Fallback to OpenWeatherMap if available
        if self.openweather_key:
            try:
                return self._get_openweather_weather(lat, lon)
            except Exception as e:
                print(f"OpenWeatherMap failed: {e}")
        
        # Last resort: return mock data
        return self._get_mock_weather()
    
    def _get_openmeteo_weather(self, lat: float, lon: float) -> Dict[str, Any]:
        """Get weather from Open-Meteo (FREE, no key)."""
        url = f"{self.openmeteo_base}/forecast"
        params = {
            'latitude': lat,
            'longitude': lon,
            'current': 'temperature_2m,relative_humidity_2m,precipitation,soil_moisture_0_to_1cm',
            'timezone': 'auto'
        }
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        current = data['current']
        return {
            'temperature': current['temperature_2m'],
            'humidity': current['relative_humidity_2m'],
            'rainfall': current['precipitation'],
            'soil_moisture': current.get('soil_moisture_0_to_1cm', 45),
            'source': 'Open-Meteo'
        }
    
    def _get_openweather_weather(self, lat: float, lon: float) -> Dict[str, Any]:
        """Get weather from OpenWeatherMap."""
        url = f"https://api.openweathermap.org/data/2.5/weather"
        params = {
            'lat': lat,
            'lon': lon,
            'appid': self.openweather_key,
            'units': 'metric'
        }
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        return {
            'temperature': data['main']['temp'],
            'humidity': data['main']['humidity'],
            'rainfall': data.get('rain', {}).get('1h', 0),
            'soil_moisture': 45,  # Not available in basic plan
            'source': 'OpenWeatherMap'
        }
    
    def _get_mock_weather(self) -> Dict[str, Any]:
        """Return mock weather data as fallback."""
        import random
        return {
            'temperature': random.uniform(20, 35),
            'humidity': random.uniform(40, 80),
            'rainfall': random.uniform(0, 10),
            'soil_moisture': random.uniform(30, 60),
            'source': 'Mock Data (API unavailable)'
        }

# Usage in dataloader.py
weather_service = WeatherService()

def get_live_weather(lat=28.6139, lon=77.2090):
    """Get live weather data for location."""
    return weather_service.get_current_weather(lat, lon)
```

---

## Installation Requirements

Add to `requirements.txt`:

```
flask>=2.3.0
flask-cors>=4.0.0
requests>=2.31.0
```

Install:
```bash
pip install flask flask-cors requests
```

---

## Environment Variables

Create `.env` file:

```env
# Weather API Keys (optional, Open-Meteo works without keys)
OPENWEATHER_API_KEY=your_key_here
WEATHERAPI_KEY=your_key_here

# Location for weather data
LATITUDE=28.6139
LONGITUDE=77.2090
```

---

## Testing the APIs

```bash
# Test Open-Meteo (no key needed)
curl "https://api.open-meteo.com/v1/forecast?latitude=28.6139&longitude=77.2090&current=temperature_2m,relative_humidity_2m,precipitation"

# Test OpenWeatherMap (needs key)
curl "https://api.openweathermap.org/data/2.5/weather?lat=28.6139&lon=77.2090&appid=YOUR_KEY&units=metric"
```

---

## Summary

**Best Combination for Agricultural Use:**
1. **Primary:** Open-Meteo (FREE, unlimited, no key, includes soil moisture)
2. **Secondary:** OpenWeatherMap (1000 calls/day free, reliable)
3. **Tertiary:** WeatherAPI.com (1 million calls/month, very generous)

**Recommended Approach:**
- Use Open-Meteo for development (no registration)
- Add OpenWeatherMap for production (sign up for free key)
- Implement fallback mechanism as shown above
