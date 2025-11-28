"""
Flask Web Application for Agricultural Advisory System
=======================================================
This Flask app provides a REST API for the agricultural advisory system.
Integrates with LangChain agent, sensor data, and frontend interface.

Endpoints:
- GET  /                    - Serve frontend (index.html)
- GET  /api/sensor          - Get current sensor readings
- POST /api/chat            - Send message to LLM agent
- GET  /api/recommendation  - Get fertilizer recommendation
- GET  /api/crops           - Get available crop types
- GET  /api/fertilizers     - Get available fertilizers
- GET  /api/health          - Health check endpoint
"""

import os
import json
from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_cors import CORS
from typing import Dict, Any
import logging
from datetime import datetime

# Import our custom modules
from dataloader import (
    FertilizerDataset,
    Sensor,
    load_npk_composition,
    get_weather_info_from_sensor,
    get_fertilizer_recommendation_from_data
)

# Import LangChain components
from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from langchain_core.tools import Tool
from langchain_core.messages import HumanMessage

# ============================================================================
# CONFIGURATION
# ============================================================================

# Flask configuration
app = Flask(__name__, 
            static_folder='Static',
            template_folder='Templates')
CORS(app)  # Enable CORS for all routes

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# LLM Configuration
OLLAMA_BASE_URL = "http://127.0.0.1:11434"
MODEL_NAME = "gpt-oss:20b"
DATASET_PATH = "data/fertilizer_dataset.csv"
NPK_DATA_PATH = "data/fertilizer_npk_values.json"
UPDATE_INTERVAL = 900  # 15 minutes

# ============================================================================
# GLOBAL INSTANCES
# ============================================================================

# Initialize dataset, sensor, and NPK data
dataset = FertilizerDataset(DATASET_PATH, UPDATE_INTERVAL)
sensor = Sensor(dataset)
npk_data = load_npk_composition(NPK_DATA_PATH)

# Conversation history for each session (in-memory, use Redis for production)
conversation_history = {}

# ============================================================================
# TOOL FUNCTIONS (for LangChain Agent)
# ============================================================================

def get_weather_info(query: str = "") -> str:
    """Get current weather information from sensors."""
    reading = sensor.get_reading()
    return f"""CURRENT SENSOR READINGS FROM FIELD:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📊 Real-Time Environmental Data (Last updated: {reading['timestamp']})
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

🌡️  Temperature: {reading['temperature']:.1f}°C
💧 Air Humidity: {reading['humidity']:.1f}%
🌊 Soil Moisture: {reading['moisture']:.1f}%
🏜️  Soil Type: {reading['soil_type']}
🌾 Current Crop: {reading['crop_type']}
📡 Sensor Status: {reading['sensor_status'].upper()}
🔋 Battery Level: {reading['battery_level']}%

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚡ Data Source: IoT Field Sensors (Updated every 60 seconds)
🌍 Weather Forecast: Based on local meteorological data
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Note: These are LIVE readings from your field sensors."""

def get_fertilizer_recommendation(crop_type: str = "") -> str:
    """Get fertilizer recommendations based on current sensor readings."""
    reading = sensor.get_reading()
    recommendation = dataset.get_recommendation(
        reading['temperature'], reading['humidity'],
        reading['moisture'], reading['soil_type'], reading['crop_type']
    )
    
    if not recommendation:
        return "Unable to generate recommendation with current sensor data."
    
    # Get NPK composition
    fert_name = recommendation['fertilizer_name']
    npk_info = ""
    if fert_name in npk_data:
        composition = npk_data[fert_name]
        npk_info = f"""
📋 Fertilizer Composition Details:
• Nitrogen (N): {composition['nitrogen_percent']:.1f}%
• Phosphorous (P₂O₅): {composition['phosphorous_percent']:.1f}%
• Potassium (K₂O): {composition['potassium_percent']:.1f}%
• Description: {composition.get('description', 'N/A')}
"""
    
    return f"""FERTILIZER RECOMMENDATION BASED ON CURRENT CONDITIONS:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📍 FIELD CONDITIONS (from sensors):
• Temperature: {reading['temperature']:.1f}°C
• Humidity: {reading['humidity']:.1f}%
• Soil Moisture: {reading['moisture']:.1f}%
• Soil Type: {reading['soil_type']}
• Crop: {reading['crop_type']}

✅ RECOMMENDED FERTILIZER: {recommendation['fertilizer_name']}

📊 Application Rates (per hectare):
• Nitrogen (N): {recommendation['nitrogen']:.0f} kg/ha
• Phosphorous (P): {recommendation['phosphorous']:.0f} kg/ha
• Potassium (K): {recommendation['potassium']:.0f} kg/ha
{npk_info}
🎯 Match Quality: {recommendation['match_quality'].upper()}
📈 Based on: {len(dataset.df)} historical records analysis

⚠️  WEATHER-BASED PRECAUTIONS:
{'• Soil moisture is LOW - consider irrigation before application' if reading['moisture'] < 35 else '• Soil moisture is ADEQUATE for application'}
{'• Temperature is HIGH - apply in early morning or evening' if reading['temperature'] > 32 else '• Temperature is SUITABLE for application'}
{'• Humidity is HIGH - monitor for fungal issues' if reading['humidity'] > 70 else '• Humidity is within normal range'}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Data Sources: Real-time field sensors + Historical weather patterns + Agronomic database
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

def get_application_schedule(days_ahead: int = 7) -> str:
    """Get fertilizer application schedule."""
    reading = sensor.get_reading()
    return f"""Fertilizer Application Schedule (Next {days_ahead} Days):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Current Conditions: {reading['crop_type']}, {reading['temperature']:.1f}°C
Best Time: Early morning (6-8 AM) or Late evening (4-6 PM)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

def get_environmental_impact_info(query: str = "") -> str:
    """Get environmental impact information."""
    return """Environmental Impact Guidelines:
- Use recommended amounts to prevent nutrient runoff
- Maintain 10m buffer from water bodies
- Apply during optimal weather conditions
"""

# Create LangChain tools
tools = [
    Tool(name="GetWeatherInfo", func=get_weather_info,
         description="Get real-time sensor readings: temperature, humidity, moisture, soil type, crop type"),
    Tool(name="GetFertilizerRecommendation", func=get_fertilizer_recommendation,
         description="Get fertilizer recommendations with NPK composition based on current conditions"),
    Tool(name="GetApplicationSchedule", func=get_application_schedule,
         description="Get fertilizer application timing and schedule"),
    Tool(name="GetEnvironmentalImpactInfo", func=get_environmental_impact_info,
         description="Get environmental impact and sustainable farming practices"),
]

# ============================================================================
# AGENT INITIALIZATION
# ============================================================================

def create_agricultural_agent():
    """Create and configure the LangChain agent."""
    llm = ChatOpenAI(
        base_url=f"{OLLAMA_BASE_URL}/v1",
        api_key="ollama",
        model=MODEL_NAME,
        temperature=0.7,
        max_tokens=4096,
    )
    
    system_prompt = """You are an expert agricultural advisor helping farmers optimize fertilizer usage.

Your Role:
- Provide accurate, actionable advice on fertilizer usage
- Consider real-time sensor data (temperature, humidity, soil moisture)
- Prioritize sustainable farming practices
- Communicate clearly in simple language
- Be empathetic and patient

Dataset: Real-time sensor data updated every minute, 8000+ historical records.

CRITICAL INSTRUCTIONS:
1. ALWAYS start your response by saying: "Based on your current sensor data and weather conditions..."
2. ALWAYS use the GetWeatherInfo tool FIRST to get current sensor readings
3. ALWAYS use the GetFertilizerRecommendation tool to get specific fertilizer advice
4. Reference the SPECIFIC sensor values in your response (e.g., "With temperature at 28°C...")
5. Mention that recommendations are based on "real-time field sensors" and "weather forecasts"

Response Format (FOLLOW THIS):
"Based on your current sensor data and weather conditions, I can see that [mention specific readings from tools]. 

For your [crop type] in [soil type], I recommend [specific fertilizer from tool].

Here's why: [explain based on actual sensor data]

Application advice: [timing and method]"

When answering:
1. ALWAYS call GetWeatherInfo first
2. ALWAYS call GetFertilizerRecommendation second
3. Reference the actual data from tools in your response
4. Explain reasoning based on sensor readings
5. Provide practical, implementable solutions
6. Warn about risks (rain, over-fertilization)
7. Be concise but comprehensive

Remember: Your advice impacts farmers' livelihoods and the environment. Always base recommendations on the CURRENT sensor data and tools."""
    
    agent = create_agent(model=llm, tools=tools, system_prompt=system_prompt)
    return agent

# Initialize agent
try:
    agent = create_agricultural_agent()
    logger.info("✓ Agricultural agent initialized successfully")
except Exception as e:
    logger.error(f"✗ Failed to initialize agent: {e}")
    agent = None

# ============================================================================
# ROUTES - FRONTEND
# ============================================================================

@app.route('/')
def index():
    """Serve the main frontend page."""
    return render_template('index.html')

@app.route('/test')
def test_page():
    """Serve the API test page."""
    return render_template('test.html')

@app.route('/static/<path:path>')
def send_static(path):
    """Serve static files (CSS, JS, images)."""
    return send_from_directory('Static', path)

@app.route('/Static/<path:path>')
def send_static_capital(path):
    """Serve Static folder files (case-sensitive)."""
    return send_from_directory('Static', path)

@app.route('/JS/<path:path>')
def send_js(path):
    """Serve JavaScript files."""
    return send_from_directory('JS', path)

# ============================================================================
# ROUTES - API ENDPOINTS
# ============================================================================

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint."""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'agent_status': 'ready' if agent else 'not initialized',
        'dataset_records': len(dataset.df) if dataset.df is not None else 0,
        'sensor_status': sensor.current_reading.get('sensor_status', 'unknown') if sensor.current_reading else 'no reading'
    })

@app.route('/api/sensor', methods=['GET'])
def get_sensor_data():
    """Get current sensor readings."""
    try:
        force_new = request.args.get('force_new', 'false').lower() == 'true'
        reading = sensor.get_reading(force_new=force_new)
        return jsonify({
            'success': True,
            'data': reading,
            'timestamp': datetime.now().isoformat()
        })
    except Exception as e:
        logger.error(f"Error getting sensor data: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/recommendation', methods=['GET', 'POST'])
def get_recommendation():
    """Get fertilizer recommendation based on current or custom parameters."""
    try:
        if request.method == 'POST':
            data = request.json
            # Allow custom parameters
            temperature = data.get('temperature')
            humidity = data.get('humidity')
            moisture = data.get('moisture')
            soil_type = data.get('soil_type')
            crop_type = data.get('crop_type')
            
            if all([temperature, humidity, moisture, soil_type, crop_type]):
                recommendation = dataset.get_recommendation(
                    temperature, humidity, moisture, soil_type, crop_type
                )
            else:
                # Use current sensor reading
                reading = sensor.get_reading()
                recommendation = dataset.get_recommendation(
                    reading['temperature'], reading['humidity'], 
                    reading['moisture'], reading['soil_type'], reading['crop_type']
                )
        else:
            # GET request - use current sensor reading
            reading = sensor.get_reading()
            recommendation = dataset.get_recommendation(
                reading['temperature'], reading['humidity'],
                reading['moisture'], reading['soil_type'], reading['crop_type']
            )
        
        if recommendation:
            # Enrich with NPK composition if available
            fert_name = recommendation['fertilizer_name']
            if fert_name in npk_data:
                recommendation['npk_composition'] = npk_data[fert_name]
            
            return jsonify({
                'success': True,
                'recommendation': recommendation,
                'timestamp': datetime.now().isoformat()
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Unable to generate recommendation'
            }), 404
            
    except Exception as e:
        logger.error(f"Error getting recommendation: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/chat', methods=['POST'])
def chat():
    """
    Chat with the agricultural advisor agent.
    Expects JSON: { "message": "user message", "session_id": "optional_session_id" }
    """
    try:
        if agent is None:
            return jsonify({
                'success': False,
                'error': 'Agent not initialized. Please check Ollama server.'
            }), 503
        
        data = request.json
        user_message = data.get('message', '')
        session_id = data.get('session_id', 'default')
        
        if not user_message:
            return jsonify({
                'success': False,
                'error': 'Message is required'
            }), 400
        
        # Get or create conversation history for this session
        if session_id not in conversation_history:
            conversation_history[session_id] = []
        
        # Invoke agent with user message
        logger.info(f"Processing message from session {session_id}: {user_message[:50]}...")
        
        response = agent.invoke({
            "messages": [HumanMessage(content=user_message)]
        })
        
        # Extract response text
        if hasattr(response, 'messages') and len(response.messages) > 0:
            agent_response = response.messages[-1].content
        else:
            agent_response = str(response)
        
        # Store in history
        conversation_history[session_id].append({
            'user': user_message,
            'agent': agent_response,
            'timestamp': datetime.now().isoformat()
        })
        
        # Keep only last 20 exchanges
        if len(conversation_history[session_id]) > 20:
            conversation_history[session_id] = conversation_history[session_id][-20:]
        
        return jsonify({
            'success': True,
            'response': agent_response,
            'timestamp': datetime.now().isoformat(),
            'session_id': session_id
        })
        
    except Exception as e:
        logger.error(f"Error in chat endpoint: {e}", exc_info=True)
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/crops', methods=['GET'])
def get_crops():
    """Get list of all available crop types."""
    try:
        crops = dataset.get_all_crops()
        return jsonify({
            'success': True,
            'crops': crops,
            'count': len(crops)
        })
    except Exception as e:
        logger.error(f"Error getting crops: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/fertilizers', methods=['GET'])
def get_fertilizers():
    """Get list of all available fertilizers with NPK composition."""
    try:
        fertilizers = dataset.get_all_fertilizers()
        
        # Enrich with NPK data
        fertilizer_data = []
        for fert in fertilizers:
            fert_info = {'name': fert}
            if fert in npk_data:
                fert_info['composition'] = npk_data[fert]
            fertilizer_data.append(fert_info)
        
        return jsonify({
            'success': True,
            'fertilizers': fertilizer_data,
            'count': len(fertilizers)
        })
    except Exception as e:
        logger.error(f"Error getting fertilizers: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/history/<session_id>', methods=['GET'])
def get_history(session_id):
    """Get conversation history for a session."""
    try:
        history = conversation_history.get(session_id, [])
        return jsonify({
            'success': True,
            'history': history,
            'count': len(history)
        })
    except Exception as e:
        logger.error(f"Error getting history: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

# ============================================================================
# ERROR HANDLERS
# ============================================================================

@app.errorhandler(404)
def not_found(error):
    """Handle 404 errors."""
    return jsonify({
        'success': False,
        'error': 'Endpoint not found'
    }), 404

@app.errorhandler(500)
def internal_error(error):
    """Handle 500 errors."""
    return jsonify({
        'success': False,
        'error': 'Internal server error'
    }), 500

# ============================================================================
# MAIN
# ============================================================================

if __name__ == '__main__':
    print("=" * 60)
    print("Agricultural Advisory Flask Application")
    print("=" * 60)
    print(f"Dataset: {len(dataset.df) if dataset.df is not None else 0} records loaded")
    print(f"Crops: {len(dataset.get_all_crops())} types available")
    print(f"Fertilizers: {len(dataset.get_all_fertilizers())} types available")
    print(f"Agent: {'Initialized' if agent else 'Not initialized'}")
    print("=" * 60)
    print("\nStarting Flask server...")
    print("Access the application at: http://localhost:5000")
    print("API Documentation:")
    print("  - GET  /api/health           - Health check")
    print("  - GET  /api/sensor           - Current sensor readings")
    print("  - POST /api/chat             - Chat with agent")
    print("  - GET  /api/recommendation   - Get recommendation")
    print("  - GET  /api/crops            - Available crops")
    print("  - GET  /api/fertilizers      - Available fertilizers")
    print("=" * 60)
    
    # Run Flask app
    app.run(
        host='0.0.0.0',
        port=5000,
        debug=True,
        threaded=True
    )
