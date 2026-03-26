"""
Flask Web Application for Agricultural Advisory System
=======================================================
This Flask app provides a REST API for the agricultural advisory system.
Integrates with LangChain agent, sensor data, and frontend interface.

Endpoints:
- GET  /                    - Serve frontend (index.html)
- GET  /api/sensor          - Get current sensor readings
- POST /api/chat            - Send message to LLM agent
- POST /api/transcribe      - Transcribe audio to text (speech-to-text)
- GET  /api/recommendation  - Get fertilizer recommendation
- GET  /api/crops           - Get available crop types
- GET  /api/fertilizers     - Get available fertilizers
- GET  /api/health          - Health check endpoint
"""

import os
import sys
import json
import importlib.util
from dotenv import load_dotenv
load_dotenv() 
from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_cors import CORS
from typing import Dict, Any
import logging
from datetime import datetime
import io
import tempfile
import requests
# Audio processing
import speech_recognition as sr
from pydub import AudioSegment

# Import our custom modules
from dataloader import (
    FertilizerDataset,
    Sensor,
    load_npk_composition,
    get_weather_info_from_sensor,
    get_fertilizer_recommendation_from_data
)

# Import agent creation from main.py
from main import create_agricultural_agent

# Import the fertilizer advisory orchestrator from fertilizer_model/main.py.
# We use importlib so the name 'main' here doesn't shadow the root main.py.
_fm_spec = importlib.util.spec_from_file_location(
    "fertilizer_model.main",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "fertilizer_model", "main.py")
)
_fm_module = importlib.util.module_from_spec(_fm_spec)
_fm_spec.loader.exec_module(_fm_module)
fertilizer_orchestrate = _fm_module.orchestrate

# Import LangChain components
from langchain_core.messages import HumanMessage, AIMessage

# ============================================================================
# CONFIGURATION
# ============================================================================
from auth import init_db, login_required, get_current_user
from auth_routes import register_auth_routes
# Flask configuration
app = Flask(__name__, 
            static_folder='Static',
            template_folder='Templates')


# NEW
app.secret_key = os.environ.get("SECRET_KEY", "agri-advisor-secret-key-change-me-2024")
CORS(app, supports_credentials=True)
register_auth_routes(app)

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
# AGENT INITIALIZATION (using main.py)
# ============================================================================

# Initialize agent from main.py with app.py's dataset/sensor instances
try:
    agent = create_agricultural_agent(
        sensor_instance=sensor,
        dataset_instance=dataset,
        npk_data_instance=npk_data
    )
    logger.info("✓ Agricultural agent initialized successfully from main.py")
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
@login_required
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
@login_required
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
@login_required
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
        
        # Invoke agent with full conversation history for proper RAG context
        logger.info(f"Processing message from session {session_id}: {user_message[:50]}...")

        # Build message list: interleave stored history then append current query
        history_messages = []
        for exchange in conversation_history[session_id]:
            history_messages.append(HumanMessage(content=exchange['user']))
            history_messages.append(AIMessage(content=exchange['agent']))
        history_messages.append(HumanMessage(content=user_message))

        response = agent.invoke({"messages": history_messages})

        # Extract response text (LangGraph returns a dict with a 'messages' list)
        if isinstance(response, dict) and 'messages' in response and len(response['messages']) > 0:
            last_msg = response['messages'][-1]
            agent_response = last_msg.content if hasattr(last_msg, 'content') else str(last_msg)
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
@login_required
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
@login_required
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

@app.route('/api/advisory', methods=['POST'])
@login_required
def fertilizer_advisory():
    """
    Run the full fertilizer advisory pipeline.

    Expects JSON body:
    {
      "crop":       "wheat",          # wheat/rice/cotton/maize/sugarcane
      "stage":      "vegetative",      # basal/vegetative/flowering/maturity
      "soil_type":  "loam",            # loam/clay loam/sandy loam/clay/silty loam
      "N":          40,                # soil nitrogen  kg/ha
      "P":          20,                # soil phosphorus kg/ha
      "K":          30,                # soil potassium  kg/ha
      "pH":         6.5,

      // Weather – supply ONE of:
      "city":       "Ludhiana",        // auto-fetches from Open-Meteo
      // OR provide values directly:
      "rainfall_24h":  5,
      "temp":         28,
      "humidity":     65,
      "wind_speed":   12,

      "top_k":      4                  // optional: number of candidates (default 4)
    }
    """
    try:
        data = request.json
        if not data:
            return jsonify({'success': False, 'error': 'Request body is required'}), 400

        result = fertilizer_orchestrate(data)
        return jsonify({'success': True, **result})

    except ValueError as exc:
        logger.warning(f"Advisory validation error: {exc}")
        return jsonify({'success': False, 'error': str(exc)}), 400
    except Exception as exc:
        logger.error(f"Error in advisory endpoint: {exc}", exc_info=True)
        return jsonify({'success': False, 'error': str(exc)}), 500


@app.route('/api/history/<session_id>', methods=['GET'])
@login_required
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

@app.route('/api/transcribe', methods=['POST'])

def transcribe_audio():
    """
    Transcribe audio to text using speech recognition.
    Expects: multipart/form-data with 'audio' file and optional 'language' field
    Returns: JSON with transcribed text
    """
    try:
        # Check if audio file is present
        if 'audio' not in request.files:
            return jsonify({
                'success': False,
                'error': 'No audio file provided'
            }), 400
        
        audio_file = request.files['audio']
        language = request.form.get('language', 'en-IN')  # Default to English (India)
        
        # Validate language code
        valid_languages = ['en-IN', 'hi-IN', 'en-US', 'en-GB']
        if language not in valid_languages:
            language = 'en-IN'
        
        # Save uploaded audio to temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix='.webm') as temp_webm:
            audio_file.save(temp_webm.name)
            webm_path = temp_webm.name
        
        # Convert WebM to WAV (speech_recognition requires WAV/AIFF/FLAC)
        wav_path = webm_path.replace('.webm', '.wav')
        
        try:
            # Convert audio format using pydub
            audio = AudioSegment.from_file(webm_path, format='webm')
            # Export as WAV with proper settings for speech recognition
            audio = audio.set_frame_rate(16000).set_channels(1)  # 16kHz mono
            audio.export(wav_path, format='wav')
            
            # Initialize speech recognizer
            recognizer = sr.Recognizer()
            
            # Load converted WAV file
            with sr.AudioFile(wav_path) as source:
                # Adjust for ambient noise
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio_data = recognizer.record(source)
            
            # Try Google Speech Recognition first
            try:
                text = recognizer.recognize_google(audio_data, language=language)
                logger.info(f"Transcribed ({language}): {text[:50]}...")
                
                return jsonify({
                    'success': True,
                    'text': text,
                    'language': language,
                    'method': 'google'
                })
            
            except sr.UnknownValueError:
                # Try Sphinx as fallback for offline recognition
                try:
                    text = recognizer.recognize_sphinx(audio_data)
                    logger.info(f"Transcribed (offline): {text[:50]}...")
                    
                    return jsonify({
                        'success': True,
                        'text': text,
                        'language': language,
                        'method': 'sphinx'
                    })
                except Exception as sphinx_error:
                    logger.warning(f"Sphinx recognition failed: {sphinx_error}")
                    return jsonify({
                        'success': False,
                        'error': 'Could not understand audio. Please speak clearly and try again.'
                    }), 400
            
            except sr.RequestError as e:
                logger.error(f"Speech recognition service error: {e}")
                return jsonify({
                    'success': False,
                    'error': f'Speech recognition service unavailable: {str(e)}'
                }), 503
        
        except Exception as conversion_error:
            logger.error(f"Audio conversion error: {conversion_error}")
            return jsonify({
                'success': False,
                'error': f'Audio format conversion failed. Please check your microphone settings.'
            }), 400
        
        finally:
            # Clean up temporary files
            try:
                os.unlink(webm_path)
            except:
                pass
            try:
                os.unlink(wav_path)
            except:
                pass
    
    except Exception as e:
        logger.error(f"Error in transcribe endpoint: {e}", exc_info=True)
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
    import os
    import socket

    try:
        init_db()
    except Exception as e:
        print(f"✗ Database init failed: {e}")
    
    # HTTPS/SSL disabled - running in HTTP mode only
    # # Check if SSL certificates exist
    # cert_path = 'certs/cert.pem'
    # key_path = 'certs/key.pem'
    # use_https = os.path.exists(cert_path) and os.path.exists(key_path)
    
    # Get local IP address
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except:
        local_ip = "unable to detect"
    
    print("=" * 60)
    print("Agricultural Advisory Flask Application")
    print("=" * 60)
    print(f"Dataset: {len(dataset.df) if dataset.df is not None else 0} records loaded")
    print(f"Crops: {len(dataset.get_all_crops())} types available")
    print(f"Fertilizers: {len(dataset.get_all_fertilizers())} types available")
    print(f"Agent: {'Initialized' if agent else 'Not initialized'}")
    print("=" * 60)
    print("\nStarting Flask server...")
    
    # Force HTTP mode
    protocol = "http"
    print("⚠️  Running in HTTP mode")
    print("⚠️  Microphone access will only work on localhost, not on LAN")
    
    # if use_https:
    #     protocol = "https"
    #     print("✓ SSL certificates found - Running in HTTPS mode")
    #     print("⚠️  Your browser will show a security warning (self-signed certificate)")
    #     print("   Click 'Advanced' → 'Proceed to localhost (unsafe)' to continue")
    # else:
    #     protocol = "http"
    #     print("⚠️  Running in HTTP mode (SSL certificates not found)")
    #     print("⚠️  Microphone access will only work on localhost, not on LAN")
    #     print("   Run './generate_cert.sh' to enable HTTPS for LAN access")
    
    print(f"\nAccess the application at:")
    print(f"  - Local:   {protocol}://localhost:5000")
    print(f"  - Network: {protocol}://{local_ip}:5000")
    print("\nAPI Documentation:")
    print("  - GET  /api/health           - Health check")
    print("  - GET  /api/sensor           - Current sensor readings")
    print("  - POST /api/chat             - Chat with agent")
    print("  - POST /api/transcribe       - Transcribe audio to text")
    print("  - GET  /api/recommendation   - Get recommendation")
    print("  - GET  /api/crops            - Available crops")
    print("  - GET  /api/fertilizers      - Available fertilizers")
    print("  - POST /api/advisory         - Full fertilizer advisory")
    print("=" * 60)
    
    # Run Flask app in HTTP mode only
    # if use_https:
    #     app.run(
    #         host='0.0.0.0',
    #         port=5000,
    #         debug=True,
    #         threaded=True,
    #         ssl_context=(cert_path, key_path)
    #     )
    # else:
    app.run(
        host='127.0.0.1',
        port=5000,
        debug=True,
        threaded=True
    )
