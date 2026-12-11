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
import json
import re
import sqlite3
import importlib.util
import csv
from dotenv import load_dotenv
load_dotenv('config.env')
load_dotenv('.env')
from flask import Flask, request, jsonify, render_template, send_from_directory, Response, stream_with_context
from flask_cors import CORS
from typing import Dict, Any
import logging
from datetime import datetime
import tempfile
import time
# Audio processing
import speech_recognition as sr
from pydub import AudioSegment

# Import our custom modules
from dataloader import (
    FertilizerDataset,
    Sensor,
    load_npk_composition,
)

# Import agent creation from main.py
from main import create_agricultural_agent
import rag_metrics_server as rag_metrics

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
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from context_compression import compress_history_messages
from rate_limit_and_cache import (
    RateLimiter,
    ResponseCache,
    build_response_cache_key,
)
from supabase_store import (
    ensure_chat_session_supabase,
    is_supabase_configured,
    load_session_messages_supabase,
    load_user_histories_supabase,
    save_chat_message_supabase,
    update_session_compression_supabase,
)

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
MODEL_NAME = "qwen3.5:9b"
DATASET_PATH = "data/fertilizer_dataset.csv"
NPK_DATA_PATH = "data/fertilizer_npk_values.json"
UPDATE_INTERVAL = 900  # 15 minutes
CHAT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "chat_history.db")

# ============================================================================
# GLOBAL INSTANCES
# ============================================================================

# Initialize dataset, sensor, and NPK data
dataset = FertilizerDataset(DATASET_PATH, UPDATE_INTERVAL)
sensor = Sensor(dataset)
npk_data = load_npk_composition(NPK_DATA_PATH)

# Conversation history for each session (in-memory, use Redis for production)
conversation_history = {}
rate_limiter = RateLimiter()
response_cache = ResponseCache(CHAT_DB_PATH)


def _client_ip() -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "local"


@app.before_request
def enforce_api_rate_limit():
    if not request.path.startswith("/api/") or request.path == "/api/health":
        return None
    ip = _client_ip()
    general = rate_limiter.check("api_general", ip, limit=60, window_seconds=60)
    if not general["allowed"]:
        resp = jsonify({
            "success": False,
            "error": f"Too many requests. Try again in {general['reset_seconds']}s.",
            "retry_after": general["reset_seconds"],
        })
        resp.status_code = 429
        for k, v in RateLimiter.headers(general).items():
            resp.headers[k] = v
        return resp

    if request.path in ("/api/auth/login", "/api/auth/register") and request.method == "POST":
        auth_rl = rate_limiter.check("api_auth", ip, limit=15, window_seconds=60)
        if not auth_rl["allowed"]:
            resp = jsonify({
                "success": False,
                "error": f"Too many auth attempts. Try again in {auth_rl['reset_seconds']}s.",
                "retry_after": auth_rl["reset_seconds"],
            })
            resp.status_code = 429
            for k, v in RateLimiter.headers(auth_rl).items():
                resp.headers[k] = v
            return resp
    return None


def _history_cache_key(username: str, session_id: str) -> str:
    return f"{username}::{session_id}"


def init_chat_history_db() -> None:
    """Create local SQLite DB for chat history & context compression persistence."""
    os.makedirs(os.path.dirname(CHAT_DB_PATH), exist_ok=True)
    with sqlite3.connect(CHAT_DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_sessions (
                session_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                compressed_summary TEXT,
                compressed_through_id INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                session_id TEXT NOT NULL,
                sender TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_chat_user_session_time
            ON chat_messages (username, session_id, created_at)
            """
        )
        conn.commit()


def save_chat_message(
    username: str,
    session_id: str,
    sender: str,
    content: str,
    user_uuid: str = "",
) -> None:
    """Persist one chat message for a user/session (Supabase if configured, else SQLite)."""
    if not username or not session_id or not content:
        return

    if is_supabase_configured():
        try:
            save_chat_message_supabase(
                session_id=session_id,
                user_uuid=user_uuid or username,
                username=username,
                sender=sender,
                content=content,
            )
            return
        except Exception as exc:
            logger.error(f"Supabase save_chat_message failed, falling back to SQLite: {exc}")

    with sqlite3.connect(CHAT_DB_PATH) as conn:
        now = datetime.now().isoformat()
        conn.execute(
            """
            INSERT OR IGNORE INTO chat_sessions (session_id, username, compressed_through_id, updated_at)
            VALUES (?, ?, 0, ?)
            """,
            (session_id, username, now),
        )
        conn.execute(
            """
            INSERT INTO chat_messages (username, session_id, sender, content, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (username, session_id, sender, content, now),
        )
        conn.execute(
            "UPDATE chat_sessions SET updated_at = ? WHERE session_id = ?",
            (now, session_id),
        )
        conn.commit()


def _load_raw_session_messages(username: str, session_id: str) -> list:
    if is_supabase_configured():
        try:
            return load_session_messages_supabase(username, session_id)
        except Exception as exc:
            logger.error(f"Supabase load_session_messages failed, falling back to SQLite: {exc}")

    with sqlite3.connect(CHAT_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT id, sender, content, created_at
            FROM chat_messages
            WHERE username = ? AND session_id = ?
            ORDER BY id ASC
            """,
            (username, session_id),
        ).fetchall()
    return [dict(r) for r in rows]


def load_session_history(username: str, session_id: str) -> list:
    """Load a single session history for one username."""
    rows = _load_raw_session_messages(username, session_id)

    history = []
    pending_user = None
    for row in rows:
        if row["sender"] == "user":
            pending_user = {
                "user": row["content"],
                "timestamp": row["created_at"],
            }
        elif row["sender"] == "ai":
            if pending_user is not None:
                pending_user["agent"] = row["content"]
                history.append(pending_user)
                pending_user = None
            else:
                history.append(
                    {
                        "user": "",
                        "agent": row["content"],
                        "timestamp": row["created_at"],
                    }
                )

    if pending_user is not None:
        pending_user["agent"] = ""
        history.append(pending_user)

    return history


def load_user_histories(username: str) -> Dict[str, list]:
    """Load all sessions for a user as {session_id: [{sender, content, timestamp}, ...]}."""
    if is_supabase_configured():
        try:
            return load_user_histories_supabase(username)
        except Exception as exc:
            logger.error(f"Supabase load_user_histories failed, falling back to SQLite: {exc}")

    with sqlite3.connect(CHAT_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT session_id, sender, content, created_at
            FROM chat_messages
            WHERE username = ?
            ORDER BY created_at ASC, id ASC
            """,
            (username,),
        ).fetchall()

    sessions: Dict[str, list] = {}
    for row in rows:
        session_id = row["session_id"]
        sessions.setdefault(session_id, []).append(
            {
                "sender": row["sender"],
                "content": row["content"],
                "timestamp": row["created_at"],
            }
        )
    return sessions


def _summarize_with_local_agent(prior_summary: str | None, older_messages: list) -> str | None:
    """Use the active LangChain agent/LLM when available to compress older turns."""
    if agent is None:
        return None
    transcript = "\n\n".join(
        f"{'Farmer' if m.get('sender') == 'user' else 'Advisor'}: {m.get('content', '')}"
        for m in older_messages
    )
    prompt = (
        "Summarize the following agricultural conversation concisely (max 250 words), "
        "preserving crop, soil type, growth stage, location, sensor/NPK/pH/weather values, "
        "fertilizer quantities, timing advice, and farmer preferences.\n"
        + (f"\nExisting summary:\n{prior_summary}\n" if prior_summary else "")
        + f"\nOlder messages:\n{transcript}"
    )
    res = agent.invoke({"messages": [HumanMessage(content=prompt)]})
    if isinstance(res, dict) and res.get("messages"):
        return _extract_text_from_content(getattr(res["messages"][-1], "content", ""))
    return None


def _build_compressed_llm_messages(
    username: str,
    user_id: str,
    session_id: str,
    user_message: str,
) -> list:
    """Build LangChain messages using auto-context compression + recent turns."""
    raw_messages = _load_raw_session_messages(username, session_id)
    prior_summary = None
    compressed_through_id = 0

    if is_supabase_configured():
        try:
            meta = ensure_chat_session_supabase(session_id, user_id or username, username, user_message)
            prior_summary = meta.get("compressed_summary")
            compressed_through_id = int(meta.get("compressed_through_id") or 0)
        except Exception as exc:
            logger.warning(f"Failed to load Supabase session metadata: {exc}")
    else:
        with sqlite3.connect(CHAT_DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT compressed_summary, compressed_through_id FROM chat_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if row:
                prior_summary = row["compressed_summary"]
                compressed_through_id = int(row["compressed_through_id"] or 0)

    summary, recent, new_through_id = compress_history_messages(
        all_messages=raw_messages,
        prior_summary=prior_summary,
        compressed_through_id=compressed_through_id,
        summarizer=_summarize_with_local_agent,
    )

    if new_through_id is not None and summary:
        if is_supabase_configured():
            try:
                update_session_compression_supabase(session_id, summary, new_through_id)
            except Exception as exc:
                logger.warning(f"Failed to save Supabase context summary: {exc}")
        else:
            with sqlite3.connect(CHAT_DB_PATH) as conn:
                conn.execute(
                    """
                    INSERT INTO chat_sessions (session_id, username, compressed_summary, compressed_through_id, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(session_id) DO UPDATE SET
                        compressed_summary = excluded.compressed_summary,
                        compressed_through_id = excluded.compressed_through_id,
                        updated_at = excluded.updated_at
                    """,
                    (session_id, username, summary, new_through_id, datetime.now().isoformat()),
                )
                conn.commit()

    llm_messages = []
    if summary:
        llm_messages.append(
            SystemMessage(content=f"Compressed earlier conversation context:\n{summary}")
        )
    for m in recent:
        if m.get("sender") == "user":
            llm_messages.append(HumanMessage(content=m.get("content", "")))
        else:
            llm_messages.append(AIMessage(content=m.get("content", "")))
    llm_messages.append(HumanMessage(content=user_message))
    return llm_messages


def get_or_load_runtime_history(username: str, session_id: str) -> list:
    """Ensure in-memory history is available for a session."""
    cache_key = _history_cache_key(username, session_id)
    if cache_key not in conversation_history:
        conversation_history[cache_key] = load_session_history(username, session_id)
    return conversation_history[cache_key]


def _extract_text_from_content(content: Any) -> str:
    """Extract plain text from LangChain message content variants."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text", ""))
            elif isinstance(item, str):
                parts.append(item)
        return "".join(parts)
    return str(content)


def _tokenize_for_fallback_stream(text: str) -> list[str]:
    """Fallback tokenization preserving whitespace while streaming."""
    if not text:
        return []
    return re.findall(r"\S+\s*|\n", text)

# ============================================================================
# AGENT INITIALIZATION (using main.py)
# ============================================================================

# Initialize agent from main.py with app.py's dataset/sensor instances
try:
    init_chat_history_db()
    logger.info("✓ Chat history SQLite initialized")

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
        current_user = get_current_user()
        if not current_user:
            return jsonify({'success': False, 'error': 'Authentication required'}), 401
        user_id = current_user.get('user_uuid') or current_user.get('id')
        sensor.set_user_context(user_id)
        force_new = request.args.get('force_new', 'false').lower() == 'true'
        reading = sensor.get_reading(force_new=force_new, user_id=user_id)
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


@app.route('/api/sensor/manual-input', methods=['POST'])
@login_required
def submit_sensor_manual_input():
    """Submit manual sensor values when CSV inputs are missing."""
    try:
        current_user = get_current_user()
        if not current_user:
            return jsonify({'success': False, 'error': 'Authentication required'}), 401
        user_id = current_user.get('user_uuid') or current_user.get('id')

        payload = request.json or {}
        values = payload.get('values') or {}
        if not isinstance(values, dict) or not values:
            return jsonify({'success': False, 'error': 'values payload is required'}), 400

        sensor.submit_manual_input(user_id, values)

        sensor_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sensor")
        os.makedirs(sensor_dir, exist_ok=True)
        for key, raw_value in values.items():
            if raw_value is None:
                continue
            try:
                numeric_value = float(raw_value)
            except ValueError:
                continue
            csv_path = os.path.join(sensor_dir, f"{key}.csv")
            with open(csv_path, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow([datetime.now().isoformat(), numeric_value])
        return jsonify({'success': True})
    except Exception as e:
        logger.error(f"Error submitting manual sensor input: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/sensor/npk', methods=['POST'])
@login_required
def submit_npk_values():
    """Persist manual NPK values to sensor/npk.csv with timestamp."""
    try:
        payload = request.json or {}
        n_val = payload.get('nitrogen')
        p_val = payload.get('phosphorus')
        k_val = payload.get('potassium')

        if n_val is None or p_val is None or k_val is None:
            return jsonify({'success': False, 'error': 'nitrogen, phosphorus, potassium are required'}), 400

        try:
            n_val = float(n_val)
            p_val = float(p_val)
            k_val = float(k_val)
        except ValueError:
            return jsonify({'success': False, 'error': 'NPK values must be numeric'}), 400

        sensor_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sensor")
        os.makedirs(sensor_dir, exist_ok=True)
        npk_path = os.path.join(sensor_dir, "npk.csv")

        with open(npk_path, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([datetime.now().isoformat(), n_val, p_val, k_val])

        return jsonify({'success': True})
    except Exception as e:
        logger.error(f"Error submitting NPK values: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/rag-metrics/setup', methods=['GET'])
@login_required
def rag_metrics_setup():
    """Return hardcoded scenario/prompt and available models for GUI selection."""
    try:
        return jsonify({
            'success': True,
            'data': rag_metrics.get_default_setup(),
        })
    except Exception as e:
        logger.error(f"Error loading RAG metrics setup: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/rag-metrics/evaluate', methods=['POST'])
@login_required
def rag_metrics_evaluate():
    """Run RAG evaluation for a selected model and return summary stats."""
    try:
        payload = request.json or {}
        model_name = str(payload.get('model') or rag_metrics.MODEL_NAME)
        refresh = bool(payload.get('refresh', True))
        data = rag_metrics.get_cached_metrics(model_name, force_refresh=refresh)
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        logger.error(f"Error evaluating RAG metrics: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/rag-metrics/quality.png', methods=['GET'])
@login_required
def rag_metrics_quality_png():
    """Return quality chart PNG for selected model."""
    try:
        model_name = request.args.get('model', rag_metrics.MODEL_NAME)
        refresh = request.args.get('refresh', 'false').lower() == 'true'
        metrics_data = rag_metrics.get_cached_metrics(model_name, force_refresh=refresh)
        image = rag_metrics._quality_chart(metrics_data)
        return Response(image, mimetype='image/png')
    except Exception as e:
        logger.error(f"Error generating quality chart: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/rag-metrics/tokens.png', methods=['GET'])
@login_required
def rag_metrics_tokens_png():
    """Return token usage chart PNG for selected model."""
    try:
        model_name = request.args.get('model', rag_metrics.MODEL_NAME)
        refresh = request.args.get('refresh', 'false').lower() == 'true'
        metrics_data = rag_metrics.get_cached_metrics(model_name, force_refresh=refresh)
        image = rag_metrics._token_chart(metrics_data)
        return Response(image, mimetype='image/png')
    except Exception as e:
        logger.error(f"Error generating token chart: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/recommendation', methods=['GET', 'POST'])
@login_required
def get_recommendation():
    """Get fertilizer recommendation based on current or custom parameters."""
    try:
        current_user = get_current_user()
        if not current_user:
            return jsonify({'success': False, 'error': 'Authentication required'}), 401
        user_id = current_user.get('user_uuid') or current_user.get('id')
        sensor.set_user_context(user_id)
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
                reading = sensor.get_reading(user_id=user_id)
                if reading.get('requires_manual_input'):
                    return jsonify({
                        'success': False,
                        'error': 'Manual sensor input required',
                        'missing_fields': reading.get('missing_fields', []),
                    }), 409
                recommendation = dataset.get_recommendation(
                    reading['temperature'], reading['humidity'], 
                    reading['moisture'], reading['soil_type'], reading['crop_type']
                )
        else:
            # GET request - use current sensor reading
            reading = sensor.get_reading(user_id=user_id)
            if reading.get('requires_manual_input'):
                return jsonify({
                    'success': False,
                    'error': 'Manual sensor input required',
                    'missing_fields': reading.get('missing_fields', []),
                }), 409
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
        
        data = request.json or {}
        user_message = data.get('message', '')
        session_id = data.get('session_id', 'default')
        
        if not user_message:
            return jsonify({
                'success': False,
                'error': 'Message is required'
            }), 400
        
        current_user = get_current_user()
        if not current_user:
            return jsonify({'success': False, 'error': 'Authentication required'}), 401

        username = current_user.get('username', '').strip().lower()
        history = get_or_load_runtime_history(username, session_id)
        user_id = current_user.get('user_uuid') or current_user.get('id')
        sensor.set_user_context(user_id)
        sensor_ctx = data.get('sensor_context') if isinstance(data.get('sensor_context'), dict) else (sensor.get_reading(user_id=user_id) or {})
        resp_cache_key = build_response_cache_key(MODEL_NAME, user_message, sensor_ctx, current_user)
        cached_reply = response_cache.get(resp_cache_key)

        if cached_reply:
            history.append({
                'user': user_message,
                'agent': cached_reply,
                'timestamp': datetime.now().isoformat()
            })
            save_chat_message(username, session_id, 'user', user_message, user_uuid=str(user_id or ''))
            save_chat_message(username, session_id, 'ai', cached_reply, user_uuid=str(user_id or ''))
            resp = jsonify({
                'success': True,
                'response': cached_reply,
                'cached': True,
                'timestamp': datetime.now().isoformat(),
                'session_id': session_id
            })
            resp.headers['X-Cache'] = 'HIT'
            return resp

        ai_rl = rate_limiter.check("ai_chat", str(user_id or _client_ip()), limit=20, window_seconds=60)
        if not ai_rl["allowed"]:
            resp = jsonify({
                'success': False,
                'error': f"Rate limit exceeded. Try again in {ai_rl['reset_seconds']}s.",
                'retry_after': ai_rl['reset_seconds'],
            })
            resp.status_code = 429
            for k, v in RateLimiter.headers(ai_rl).items():
                resp.headers[k] = v
            return resp
        
        # Invoke agent with full conversation history for proper RAG context
        logger.info(f"Processing message from session {session_id}: {user_message[:50]}...")

        # Build compressed message list + recent turns
        history_messages = _build_compressed_llm_messages(username, user_id, session_id, user_message)

        response = agent.invoke({"messages": history_messages})

        # Extract response text (LangGraph returns a dict with a 'messages' list)
        if isinstance(response, dict) and 'messages' in response and len(response['messages']) > 0:
            last_msg = response['messages'][-1]
            agent_response = _extract_text_from_content(last_msg.content if hasattr(last_msg, 'content') else str(last_msg))
        else:
            agent_response = str(response)
        
        # Store in history & response cache
        if agent_response and agent_response.strip():
            response_cache.set(resp_cache_key, agent_response.strip())
        history.append({
            'user': user_message,
            'agent': agent_response,
            'timestamp': datetime.now().isoformat()
        })

        save_chat_message(username, session_id, 'user', user_message, user_uuid=str(user_id or ''))
        save_chat_message(username, session_id, 'ai', agent_response, user_uuid=str(user_id or ''))
        
        # Keep only last 20 exchanges
        cache_key = _history_cache_key(username, session_id)
        if len(history) > 20:
            conversation_history[cache_key] = history[-20:]
        else:
            conversation_history[cache_key] = history
        
        resp = jsonify({
            'success': True,
            'response': agent_response,
            'cached': False,
            'timestamp': datetime.now().isoformat(),
            'session_id': session_id
        })
        resp.headers['X-Cache'] = 'MISS'
        for k, v in RateLimiter.headers(ai_rl).items():
            resp.headers[k] = v
        return resp
        
    except Exception as e:
        logger.error(f"Error in chat endpoint: {e}", exc_info=True)
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/chat/stream', methods=['POST'])
@login_required
def chat_stream():
    """Stream chat response token-by-token via text/event-stream."""
    try:
        if agent is None:
            return jsonify({
                'success': False,
                'error': 'Agent not initialized. Please check Ollama server.'
            }), 503

        data = request.json or {}
        user_message = data.get('message', '').strip()
        session_id = data.get('session_id', 'default')

        if not user_message:
            return jsonify({'success': False, 'error': 'Message is required'}), 400

        current_user = get_current_user()
        if not current_user:
            return jsonify({'success': False, 'error': 'Authentication required'}), 401

        username = current_user.get('username', '').strip().lower()
        history = get_or_load_runtime_history(username, session_id)
        user_id = current_user.get('user_uuid') or current_user.get('id')
        sensor.set_user_context(user_id)
        sensor_ctx = data.get('sensor_context') if isinstance(data.get('sensor_context'), dict) else (sensor.get_reading(user_id=user_id) or {})
        resp_cache_key = build_response_cache_key(MODEL_NAME, user_message, sensor_ctx, current_user)
        cached_reply = response_cache.get(resp_cache_key)

        if cached_reply:
            def cached_stream():
                save_chat_message(username, session_id, 'user', user_message, user_uuid=str(user_id or ''))
                save_chat_message(username, session_id, 'ai', cached_reply, user_uuid=str(user_id or ''))
                history.append({
                    'user': user_message,
                    'agent': cached_reply,
                    'timestamp': datetime.now().isoformat(),
                })
                for tk in _tokenize_for_fallback_stream(cached_reply):
                    yield f"data: {json.dumps({'type': 'token', 'token': tk})}\n\n"
                yield f"data: {json.dumps({'type': 'done', 'session_id': session_id, 'cached': True})}\n\n"

            return Response(
                stream_with_context(cached_stream()),
                mimetype='text/event-stream',
                headers={
                    'Cache-Control': 'no-cache',
                    'X-Accel-Buffering': 'no',
                    'X-Cache': 'HIT',
                }
            )

        ai_rl = rate_limiter.check("ai_chat", str(user_id or _client_ip()), limit=20, window_seconds=60)
        if not ai_rl["allowed"]:
            resp = jsonify({
                'success': False,
                'error': f"Rate limit exceeded. Try again in {ai_rl['reset_seconds']}s.",
                'retry_after': ai_rl['reset_seconds'],
            })
            resp.status_code = 429
            for k, v in RateLimiter.headers(ai_rl).items():
                resp.headers[k] = v
            return resp

        history_messages = _build_compressed_llm_messages(username, user_id, session_id, user_message)

        def event_stream():
            accumulated_tokens = []
            streamed_anything = False

            # Persist user message first.
            save_chat_message(username, session_id, 'user', user_message, user_uuid=str(user_id or ''))

            try:
                for chunk in agent.stream({"messages": history_messages}, stream_mode="messages"):
                    msg_obj = None
                    msg_meta = {}
                    if isinstance(chunk, tuple) and chunk:
                        msg_obj = chunk[0]
                        if len(chunk) > 1 and isinstance(chunk[1], dict):
                            msg_meta = chunk[1]
                    else:
                        msg_obj = chunk

                    # Only stream assistant natural-language text, never tool
                    # calls/results or tool-node outputs.
                    if msg_meta.get("langgraph_node") == "tools":
                        continue
                    if not isinstance(msg_obj, AIMessage):
                        continue
                    if getattr(msg_obj, "tool_calls", None):
                        continue
                    if getattr(msg_obj, "additional_kwargs", {}).get("tool_calls"):
                        continue

                    text_piece = _extract_text_from_content(getattr(msg_obj, 'content', None))
                    if text_piece:
                        streamed_anything = True
                        accumulated_tokens.append(text_piece)
                        yield f"data: {json.dumps({'type': 'token', 'token': text_piece})}\n\n"

                full_response = ''.join(accumulated_tokens).strip()

                if not streamed_anything or not full_response:
                    response = agent.invoke({"messages": history_messages})
                    if isinstance(response, dict) and 'messages' in response and len(response['messages']) > 0:
                        last_msg = response['messages'][-1]
                        full_response = _extract_text_from_content(getattr(last_msg, 'content', ''))
                    else:
                        full_response = str(response)

                    for tk in _tokenize_for_fallback_stream(full_response):
                        yield f"data: {json.dumps({'type': 'token', 'token': tk})}\n\n"
                        time.sleep(0.01)

                history.append({
                    'user': user_message,
                    'agent': full_response,
                    'timestamp': datetime.now().isoformat(),
                })
                cache_key = _history_cache_key(username, session_id)
                if len(history) > 20:
                    conversation_history[cache_key] = history[-20:]
                else:
                    conversation_history[cache_key] = history

                if full_response and full_response.strip():
                    response_cache.set(resp_cache_key, full_response.strip())
                save_chat_message(username, session_id, 'ai', full_response, user_uuid=str(user_id or ''))
                yield f"data: {json.dumps({'type': 'done', 'session_id': session_id, 'cached': False})}\n\n"

            except Exception as stream_exc:
                logger.error(f"Error in chat stream endpoint: {stream_exc}", exc_info=True)
                yield f"data: {json.dumps({'type': 'error', 'error': str(stream_exc)})}\n\n"

        return Response(
            stream_with_context(event_stream()),
            mimetype='text/event-stream',
            headers={
                'Cache-Control': 'no-cache',
                'X-Accel-Buffering': 'no',
                'X-Cache': 'MISS',
                **RateLimiter.headers(ai_rl),
            }
        )

    except Exception as e:
        logger.error(f"Error preparing chat stream endpoint: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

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

        current_user = get_current_user()
        if current_user:
            user_id = current_user.get('user_uuid') or current_user.get('id')
            sensor.set_user_context(user_id)
        adv_cache_key = build_response_cache_key("advisory", "fertilizer_orchestrate", data, current_user)
        cached_adv = response_cache.get(adv_cache_key)
        if cached_adv:
            resp = jsonify({'success': True, 'cached': True, **json.loads(cached_adv)})
            resp.headers['X-Cache'] = 'HIT'
            return resp
        result = fertilizer_orchestrate(data)
        response_cache.set(adv_cache_key, json.dumps(result))
        resp = jsonify({'success': True, 'cached': False, **result})
        resp.headers['X-Cache'] = 'MISS'
        return resp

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
        current_user = get_current_user()
        if not current_user:
            return jsonify({'success': False, 'error': 'Authentication required'}), 401

        username = current_user.get('username', '').strip().lower()
        history = get_or_load_runtime_history(username, session_id)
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


@app.route('/api/history', methods=['GET'])
@login_required
def get_user_history():
    """Return all chat sessions and messages for the logged-in user."""
    try:
        current_user = get_current_user()
        if not current_user:
            return jsonify({'success': False, 'error': 'Authentication required'}), 401

        username = current_user.get('username', '').strip().lower()
        sessions = load_user_histories(username)

        # Keep in-memory cache warm for quick future calls.
        for session_id, messages in sessions.items():
            converted = []
            pending_user = None
            for message in messages:
                if message['sender'] == 'user':
                    pending_user = {'user': message['content'], 'timestamp': message['timestamp']}
                elif message['sender'] == 'ai':
                    if pending_user is not None:
                        pending_user['agent'] = message['content']
                        converted.append(pending_user)
                        pending_user = None
            if pending_user is not None:
                pending_user['agent'] = ''
                converted.append(pending_user)
            conversation_history[_history_cache_key(username, session_id)] = converted[-20:]

        return jsonify({
            'success': True,
            'username': username,
            'sessions': sessions,
            'count': len(sessions)
        })
    except Exception as e:
        logger.error(f"Error getting user history: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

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
        valid_languages = [
            'en-IN', 'hi-IN', 'pa-IN', 'mr-IN', 'ta-IN',
            'te-IN', 'bn-IN', 'gu-IN', 'kn-IN', 'ml-IN',
            'en-US', 'en-GB',
        ]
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
    print("  - GET  /api/rag-metrics/setup     - RAG eval hardcoded setup + models")
    print("  - POST /api/rag-metrics/evaluate  - Run RAG eval for selected model")
    print("  - GET  /api/rag-metrics/quality.png - Quality metrics chart")
    print("  - GET  /api/rag-metrics/tokens.png  - Token usage chart")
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

