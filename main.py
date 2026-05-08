"""
Agricultural Advisory LangChain Agent with Ollama
==================================================
This application provides real-time agricultural advice to farmers using:
- Local Ollama LLM (GPT-OSS:20B)
- Speech-to-Text (Hindi & English)
- Text-to-Speech
- LangChain V1.0 with tool calls
- AMD ROCm GPU acceleration

The agent has access to fertilizer optimization dataset and provides
recommendations based on weather data and soil conditions.
"""

import os
import json
import time
import warnings
from datetime import datetime
from typing import Optional, List, Dict, Any

# Suppress warnings for cleaner output
warnings.filterwarnings("ignore")

# Audio processing libraries
import speech_recognition as sr
import pyttsx3

# LangChain V1.0 imports
import asyncio
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent
from langchain_core.tools import Tool, tool
from langchain_core.prompts import (
    ChatPromptTemplate,
    MessagesPlaceholder,
    PromptTemplate,
)
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

# Import our custom dataloader module
from dataloader import (
    FertilizerDataset,
    Sensor,
    load_npk_composition,
    get_weather_info_from_sensor,
    get_fertilizer_recommendation_from_data,
)

try:
    from fertilizer_model.main import orchestrate as advanced_fertilizer_orchestrate
except Exception:
    advanced_fertilizer_orchestrate = None

# ============================================================================
# CONFIGURATION
# ============================================================================

OLLAMA_BASE_URL = "http://127.0.0.1:11434"
MODEL_NAME = "gpt-oss:20b"  # Local Ollama model
DATASET_PATH = "data/fertilizer_dataset.csv"  # Path to fertilizer dataset
NPK_DATA_PATH = "data/fertilizer_npk_values.json"  # Path to NPK composition data
UPDATE_INTERVAL = 900  # 15 minutes in seconds

# ============================================================================
# SPEECH PROCESSING
# ============================================================================


class SpeechProcessor:
    """
    Handles speech-to-text and text-to-speech conversion.
    Supports Hindi and English using local libraries.
    """

    def __init__(self):
        # Initialize speech recognition
        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone()

        # Initialize text-to-speech engine
        self.tts_engine = pyttsx3.init()
        self.tts_engine.setProperty("rate", 150)  # Speed of speech
        self.tts_engine.setProperty("volume", 0.9)  # Volume (0.0 to 1.0)

        # Adjust for ambient noise
        print("Calibrating microphone for ambient noise...")
        with self.microphone as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=1)
        print("Microphone ready")

    def listen_and_transcribe(self, language: str = "en-IN") -> Optional[str]:
        """
        Listen to microphone and convert speech to text.

        Args:
            language: Language code ('en-IN' for English, 'hi-IN' for Hindi)

        Returns:
            Transcribed text or None if recognition failed
        """
        print("\nListening... (speak now)")

        try:
            with self.microphone as source:
                # Listen to audio with timeout
                audio = self.recognizer.listen(source, timeout=10, phrase_time_limit=15)

            print("Processing speech...")

            # Try Google Speech Recognition (works offline with cache)
            try:
                text = self.recognizer.recognize_google(audio, language=language)
                print(f"Recognized: {text}")
                return text
            except sr.UnknownValueError:
                print("Could not understand audio")
                return None
            except sr.RequestError as e:
                # Fallback to Sphinx for offline recognition
                try:
                    text = self.recognizer.recognize_sphinx(audio)
                    print(f"Recognized (offline): {text}")
                    return text
                except:
                    print(f"Recognition error: {e}")
                    return None

        except sr.WaitTimeoutError:
            print("Listening timed out")
            return None
        except Exception as e:
            print(f"Error during speech recognition: {e}")
            return None

    def speak(self, text: str):
        """
        Convert text to speech and play it.

        Args:
            text: Text to convert to speech
        """
        print(f"\nSpeaking: {text}")
        try:
            self.tts_engine.say(text)
            self.tts_engine.runAndWait()
        except Exception as e:
            print(f"Error during text-to-speech: {e}")


# ============================================================================
# LANGCHAIN TOOLS
# ============================================================================

# Global dataset and sensor instances (for CLI usage)
dataset = FertilizerDataset(DATASET_PATH, UPDATE_INTERVAL)
sensor = Sensor(dataset)
npk_data = load_npk_composition(NPK_DATA_PATH)


def _normalize_crop_for_icar(crop_type: str) -> str:
    """Map common crop names to labels expected by the ICAR advisory pipeline."""
    crop = (crop_type or "").strip().lower()
    crop_map = {
        "paddy": "rice",
        "corn": "maize",
    }
    return crop_map.get(crop, crop)


def _build_icar_payload(
    sensor_instance,
    dataset_instance,
    stage: str,
    soil_n: float,
    soil_p: float,
    soil_k: float,
    soil_ph: float,
    top_k: int,
) -> Dict[str, Any]:
    """Build inputs for the ICAR advisory engine using sensor + dataset fallback values."""
    reading = sensor_instance.get_reading()
    crop = _normalize_crop_for_icar(reading.get("crop_type", "wheat"))
    soil_type = str(reading.get("soil_type", "loam") or "loam").lower()
    temp = float(reading.get("temperature", 25.0) or 25.0)
    humidity = float(reading.get("humidity", 60.0) or 60.0)

    # Estimate soil NPK from closest historical rows if explicit values are not provided.
    est_n, est_p, est_k = 50.0, 30.0, 30.0
    try:
        if dataset_instance is not None and dataset_instance.df is not None and len(dataset_instance.df) > 0:
            df = dataset_instance.df
            exact = df[
                (df["Soil Type"].str.lower() == soil_type)
                & (df["Crop Type"].str.lower() == reading.get("crop_type", "").lower())
            ]
            sample_df = exact if len(exact) > 0 else df[df["Crop Type"].str.lower() == reading.get("crop_type", "").lower()]
            if len(sample_df) == 0:
                sample_df = df

            est_n = float(sample_df["Nitrogen"].median())
            est_p = float(sample_df["Phosphorous"].median())
            est_k = float(sample_df["Potassium"].median())
    except Exception:
        pass

    n_value = est_n if soil_n < 0 else float(soil_n)
    p_value = est_p if soil_p < 0 else float(soil_p)
    k_value = est_k if soil_k < 0 else float(soil_k)

    return {
        "crop": crop,
        "stage": (stage or "vegetative").strip().lower(),
        "soil_type": soil_type,
        "N": n_value,
        "P": p_value,
        "K": k_value,
        "pH": float(soil_ph),
        "rainfall_24h": 0.0,
        "temp": temp,
        "humidity": humidity,
        "wind_speed": 10.0,
        "top_k": int(top_k),
    }


def create_tools(sensor_instance, dataset_instance, npk_data_instance):
    """
    Create LangChain tools with specific dataset/sensor instances.
    Uses @tool decorator so the LLM receives proper JSON schemas and reliably
    calls tools. This allows app.py to use its own instances instead of global ones.
    """

    @tool
    def GetWeatherInfo(query: str = "") -> str:
        """Get REAL-TIME weather and environmental information from field sensors.
        Returns current temperature, humidity, soil moisture, soil type, and crop type.
        This data is updated every minute from actual sensor readings.
        Call this first before giving any farming advice."""
        return get_weather_info_from_sensor(sensor_instance)

    @tool
    def GetFertilizerRecommendation(crop_type: str = "") -> str:
        """Get specific fertilizer recommendations based on CURRENT SENSOR READINGS.
        Returns the optimal fertilizer name (e.g., Urea, DAP, 14-35-14), NPK amounts,
        application rates, and detailed NPK composition. Recommendations are matched
        from 8000+ historical records. Optionally pass a crop type string as input."""
        if crop_type:
            result = get_fertilizer_recommendation_from_data(
                sensor_instance, dataset_instance, npk_data_instance
            )
            if crop_type.lower() not in result.lower():
                result = (
                    f"Note: Query was for '{crop_type}', but showing recommendation based on current conditions.\n\n"
                    + result
                )
            return result
        return get_fertilizer_recommendation_from_data(
            sensor_instance, dataset_instance, npk_data_instance
        )

    @tool
    def GetApplicationSchedule(days_ahead: int = 7) -> str:
        """Get fertilizer application schedule and timing recommendations.
        Returns optimal application times (time of day), schedule for the next
        7-40 days, weather-based precautions, and current condition assessment.
        Pass the number of days to look ahead (default: 7)."""
        reading = sensor_instance.get_reading()
        temperature = reading.get('temperature')
        humidity = reading.get('humidity')
        moisture = reading.get('moisture')

        temp_text = f"{temperature:.1f}°C" if isinstance(temperature, (int, float)) else "--"
        hum_text = f"{humidity:.1f}%" if isinstance(humidity, (int, float)) else "--"
        mois_text = f"{moisture:.1f}%" if isinstance(moisture, (int, float)) else "--"
        return f"""Fertilizer Application Schedule (Next {days_ahead} Days):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📅 CURRENT CONDITIONS:
• Crop: {reading['crop_type']}
• Temperature: {temp_text}
• Humidity: {hum_text}
• Soil Moisture: {mois_text}

⏰ OPTIMAL APPLICATION TIME:
• Best Time: Early morning (6-8 AM) or Late evening (4-6 PM)
• Avoid midday application (high temperature, high evaporation)
• Check weather forecast before application

📋 RECOMMENDED SCHEDULE:
1. Day 1-2: Basal application (if not already done)
2. Day 7-10: First top dressing (vegetative stage)
3. Day 21-25: Second top dressing (reproductive stage)
4. Day 35-40: Final application (grain filling/fruiting)

⚠️  IMPORTANT REMINDERS:
✓ Avoid application before heavy rain (check forecast)
✓ Ensure soil moisture level is 40-60% for best absorption
✓ Apply in cool hours to minimize nutrient volatilization
✓ Maintain 10m buffer zone from water bodies
✓ Calibrate equipment before each application

🌦️  WEATHER CONSIDERATIONS:
• Current moisture ({mois_text}) is {'ADEQUATE' if isinstance(moisture, (int, float)) and moisture > 35 else 'LOW'}
• Current temperature ({temp_text}) is {'SUITABLE' if isinstance(temperature, (int, float)) and 20 < temperature < 32 else 'EXTREME'}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

    @tool
    def GetEnvironmentalImpactInfo(query: str = "") -> str:
        """Get information about the environmental impact of fertilizers and
        sustainable farming practices. Includes buffer zone requirements,
        runoff prevention, and eco-friendly application methods."""
        return """Environmental Impact Guidelines:

Sustainable Practices:
1. Use recommended amounts to prevent nutrient runoff
2. Apply fertilizers during optimal weather conditions
3. Maintain buffer zones near water bodies (minimum 10 meters)
4. Consider slow-release fertilizers to reduce leaching

Benefits of Proper Fertilizer Management:
- Reduces groundwater contamination
- Minimizes greenhouse gas emissions
- Improves soil health over time
- Increases cost-effectiveness

Our recommendations are calculated to maximize yield while keeping
environmental impact within safe limits.
"""

    @tool
    def GetICARFertilizerAdvisory(
        stage: str = "vegetative",
        soil_n: float = -1.0,
        soil_p: float = -1.0,
        soil_k: float = -1.0,
        soil_ph: float = 6.5,
        top_k: int = 4,
    ) -> str:
        """Run the advanced ICAR-based fertilizer advisory engine.

        Use this tool for fertilizer recommendation queries when you need
        formula-based recommendations with deficiency, quantity, and timing.
        If soil_n/soil_p/soil_k are negative, the tool estimates them from
        the historical dataset and current sensor context.
        """
        if advanced_fertilizer_orchestrate is None:
            return "Advanced ICAR advisory engine is unavailable in this runtime."

        payload = _build_icar_payload(
            sensor_instance,
            dataset_instance,
            stage,
            soil_n,
            soil_p,
            soil_k,
            soil_ph,
            top_k,
        )

        try:
            result = advanced_fertilizer_orchestrate(payload)
        except Exception as exc:
            return f"Advanced ICAR advisory failed: {exc}"

        deficiency = result.get("deficiency_summary", {})
        recs = result.get("fertilizer_recommendations", [])
        timing = result.get("timing", [])

        deficiency_lines = []
        for nutrient, info in deficiency.items():
            deficiency_lines.append(
                f"- {nutrient}: {info.get('level', 'unknown')} "
                f"(deficit {info.get('deficiency_kg_per_ha', 0)} kg/ha)"
            )

        rec_lines = []
        for rec in recs:
            kg = float(rec.get("kg_per_ha", 0) or 0)
            if kg <= 0:
                continue
            rec_lines.append(
                f"- {str(rec.get('fertilizer', '')).upper()}: {kg:.1f} kg/ha "
                f"(priority: {rec.get('priority_nutrient', 'N/A')})"
            )

        timing_lines = [f"- {item.get('message', '')}" for item in timing if item.get("message")]

        advisory_text = result.get("advisory", "")
        return (
            f"ICAR-Based Fertilizer Advisory\n"
            f"Crop: {result.get('crop', payload['crop'])}, Stage: {result.get('stage', payload['stage'])}\n"
            f"Soil: {result.get('soil_type', payload['soil_type'])}, pH: {result.get('pH', payload['pH'])}\n\n"
            f"Deficiency Summary:\n"
            f"{chr(10).join(deficiency_lines) if deficiency_lines else '- Not available'}\n\n"
            f"Recommended Fertilizers:\n"
            f"{chr(10).join(rec_lines) if rec_lines else '- No positive-dose recommendations'}\n\n"
            f"Timing Advice:\n"
            f"{chr(10).join(timing_lines) if timing_lines else '- Not available'}\n\n"
            f"Narrative Advisory:\n{advisory_text}"
        )

    return [
        GetWeatherInfo,
        GetICARFertilizerAdvisory,
        GetFertilizerRecommendation,
        GetApplicationSchedule,
        GetEnvironmentalImpactInfo,
    ]



@tool
def get_weather_info(query: str = "") -> str:
    """Get REAL-TIME weather and environmental information from field sensors.
    Returns current temperature, humidity, soil moisture, soil type, and crop type.
    This data is updated every minute from actual sensor readings.
    Call this first before giving any farming advice."""
    return get_weather_info_from_sensor(sensor)


@tool
def get_fertilizer_recommendation(crop_type: str = "") -> str:
    """Get specific fertilizer recommendations based on CURRENT SENSOR READINGS.
    Returns the optimal fertilizer name (e.g., Urea, DAP, 14-35-14), NPK amounts,
    application rates, and detailed NPK composition. Recommendations are matched
    from 8000+ historical records. Optionally pass a crop type string as input."""
    if crop_type:
        result = get_fertilizer_recommendation_from_data(sensor, dataset, npk_data)
        if crop_type.lower() not in result.lower():
            result = (
                f"Note: Query was for '{crop_type}', but showing recommendation based on current conditions.\n\n"
                + result
            )
        return result
    return get_fertilizer_recommendation_from_data(sensor, dataset, npk_data)


@tool
def get_application_schedule(days_ahead: int = 7) -> str:
    """Get fertilizer application schedule and timing recommendations.
    Returns optimal application times (time of day), schedule for the next
    7-40 days, weather-based precautions, and current condition assessment.
    Pass the number of days to look ahead (default: 7)."""
    reading = sensor.get_reading()
    return f"""Fertilizer Application Schedule (Next {days_ahead} Days):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📅 CURRENT CONDITIONS:
• Crop: {reading['crop_type']}
• Temperature: {reading['temperature']:.1f}°C
• Humidity: {reading['humidity']:.1f}%
• Soil Moisture: {reading['moisture']:.1f}%

⏰ OPTIMAL APPLICATION TIME:
• Best Time: Early morning (6-8 AM) or Late evening (4-6 PM)
• Avoid midday application (high temperature, high evaporation)
• Check weather forecast before application

📋 RECOMMENDED SCHEDULE:
1. Day 1-2: Basal application (if not already done)
2. Day 7-10: First top dressing (vegetative stage)
3. Day 21-25: Second top dressing (reproductive stage)
4. Day 35-40: Final application (grain filling/fruiting)

⚠️  IMPORTANT REMINDERS:
✓ Avoid application before heavy rain (check forecast)
✓ Ensure soil moisture level is 40-60% for best absorption
✓ Apply in cool hours to minimize nutrient volatilization
✓ Maintain 10m buffer zone from water bodies
✓ Calibrate equipment before each application

🌦️  WEATHER CONSIDERATIONS:
• Current moisture ({reading['moisture']:.1f}%) is {'ADEQUATE' if reading['moisture'] > 35 else 'LOW'}
• Current temperature ({reading['temperature']:.1f}°C) is {'SUITABLE' if 20 < reading['temperature'] < 32 else 'EXTREME'}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""


@tool
def get_environmental_impact_info(query: str = "") -> str:
    """Get information about the environmental impact of fertilizers and
    sustainable farming practices. Includes buffer zone requirements,
    runoff prevention, and eco-friendly application methods."""
    return """Environmental Impact Guidelines:

Sustainable Practices:
1. Use recommended amounts to prevent nutrient runoff
2. Apply fertilizers during optimal weather conditions
3. Maintain buffer zones near water bodies (minimum 10 meters)
4. Consider slow-release fertilizers to reduce leaching

Benefits of Proper Fertilizer Management:
- Reduces groundwater contamination
- Minimizes greenhouse gas emissions
- Improves soil health over time
- Increases cost-effectiveness

Our recommendations are calculated to maximize yield while keeping
environmental impact within safe limits.
"""


@tool
def get_icar_fertilizer_advisory(
    stage: str = "vegetative",
    soil_n: float = -1.0,
    soil_p: float = -1.0,
    soil_k: float = -1.0,
    soil_ph: float = 6.5,
    top_k: int = 4,
) -> str:
    """Global ICAR-based advisory tool variant used outside create_tools()."""
    if advanced_fertilizer_orchestrate is None:
        return "Advanced ICAR advisory engine is unavailable in this runtime."

    payload = _build_icar_payload(
        sensor,
        dataset,
        stage,
        soil_n,
        soil_p,
        soil_k,
        soil_ph,
        top_k,
    )

    try:
        result = advanced_fertilizer_orchestrate(payload)
    except Exception as exc:
        return f"Advanced ICAR advisory failed: {exc}"

    return result.get("advisory", "No advisory generated.")


# Global tools list (used by CLI path via create_agricultural_agent defaults)
tools = [
    get_weather_info,
    get_icar_fertilizer_advisory,
    get_fertilizer_recommendation,
    get_application_schedule,
    get_environmental_impact_info,
]

# ============================================================================
# LANGCHAIN AGENT SETUP
# ============================================================================


def create_agricultural_agent(
    sensor_instance=None, dataset_instance=None, npk_data_instance=None
):
    """
    Create and configure the LangChain agent with Ollama LLM.

    Args:
        sensor_instance: Optional Sensor instance (uses global if not provided)
        dataset_instance: Optional FertilizerDataset instance (uses global if not provided)
        npk_data_instance: Optional NPK data dict (uses global if not provided)

    Returns:
        Configured agent graph
    """
    # Use provided instances or fall back to global ones
    use_sensor = sensor_instance if sensor_instance is not None else sensor
    use_dataset = dataset_instance if dataset_instance is not None else dataset
    use_npk = npk_data_instance if npk_data_instance is not None else npk_data

    # Create tools with the specified instances
    agent_tools = create_tools(use_sensor, use_dataset, use_npk)

    # Initialize ChatOpenAI pointing to Ollama server
    # Ollama provides OpenAI-compatible API
    llm = ChatOpenAI(
        base_url=f"{OLLAMA_BASE_URL}/v1",  # Ollama's OpenAI-compatible endpoint
        api_key="ollama",  # Ollama doesn't need a real key, but API requires something
        model=MODEL_NAME,
        temperature=0.3,  
        max_tokens=512,  # Context window size (limited by hardware)
    )

    # Create system prompt optimized for agricultural advisory
    system_prompt = """You are an agricultural advisor AI for farmers. Support Hindi and English. Be simple, clear, and practical.
    RULES:
        - NEVER ask for crop type, location, or field ID — sensors have this data.
        - For ANY farming question, ALWAYS call tools first, then answer.
        - For fertilizer recommendation queries, prefer GetICARFertilizerAdvisory first.

    MANDATORY TOOL CALL ORDER:
        1. GetWeatherInfo("")
        2. GetICARFertilizerAdvisory(...)
        3. GetApplicationSchedule("")
        4. Optionally call GetFertilizerRecommendation("") to cross-check.
        5. Answer using results. Warn about risks (rain, over-fertilization). Be concise.
"""

    # Create the agent using LangGraph's create_react_agent
    agent = create_react_agent(
        model=llm,
        tools=agent_tools,  # Use the tools created with specific instances
        prompt=system_prompt,
    )
    """from langchain.globals import set_verbose, set_debug
    set_verbose(True)
    set_debug(True)"""
    from langchain_core import globals
    globals.set_verbose(True)
    print(globals.get_verbose())
    globals.set_debug(True)
    print(globals.get_debug())
    return agent


# ============================================================================
# MAIN CLI APPLICATION
# ============================================================================


class AgriculturalAdvisoryApp:
    """
    Main application class for the agricultural advisory CLI.
    Manages conversation flow, speech processing, and agent interactions.
    """

    def __init__(self):
        print("\n" + "=" * 70)
        print("🌾 Agricultural Advisory System - LangChain Agent")
        print("=" * 70)

        # Initialize components
        print("\n📦 Initializing components...")
        self.speech_processor = SpeechProcessor()
        self.agent = create_agricultural_agent()
        self.chat_history = []

        # Language selection
        self.language = "en-IN"  # Default to English

        print("\n✓ System initialized successfully!")
        print("\nSupported Languages:")
        print("  1. English (en)")
        print("  2. Hindi (hi)")

    def select_language(self):
        """Allow user to select preferred language."""
        print("\n" + "-" * 70)
        choice = input("Select language (1 for English, 2 for Hindi): ").strip()

        if choice == "2":
            self.language = "hi-IN"
            print("✓ Language set to Hindi")
        else:
            self.language = "en-IN"
            print("✓ Language set to English")

    def process_query(self, user_input: str) -> str:
        """
        Process user query through the LangChain agent with streaming output.
        Prints tokens to stdout as they arrive, then returns the full response.

        Args:
            user_input: User's question or request

        Returns:
            Agent's complete response string
        """
        try:
            messages_input = {"messages": self.chat_history + [HumanMessage(content=user_input)]}

            print("\n🤖 Agent: ", end="", flush=True)
            agent_response_parts = []

            # Stream the agent — each step is a dict keyed by node name
            for step in self.agent.stream(messages_input, stream_mode="values"):
                last_msg = step["messages"][-1]
                # Only stream the final AI text replies (not tool calls/results)
                if isinstance(last_msg, AIMessage) and last_msg.content:
                    # Avoid re-printing the same partial message across steps
                    content = (
                        last_msg.content
                        if isinstance(last_msg.content, str)
                        else str(last_msg.content)
                    )
                    if not agent_response_parts or content != agent_response_parts[-1]:
                        # Print only the new delta characters
                        prev = agent_response_parts[-1] if agent_response_parts else ""
                        delta = content[len(prev):]
                        if delta:
                            print(delta, end="", flush=True)
                        agent_response_parts.append(content)

            print()  # newline after streamed output

            agent_response = agent_response_parts[-1] if agent_response_parts else "I apologize, I couldn't generate a response."

            # Update chat history
            self.chat_history.append(HumanMessage(content=user_input))
            self.chat_history.append(AIMessage(content=agent_response))

            # Keep chat history manageable (last 10 messages)
            if len(self.chat_history) > 10:
                self.chat_history = self.chat_history[-10:]

            return agent_response

        except Exception as e:
            error_msg = f"I encountered an error processing your request: {str(e)}"
            print(f"\n✗ Error: {e}")
            import traceback
            traceback.print_exc()
            return error_msg

    async def aprocess_query(self, user_input: str) -> str:
        """
        Async version of process_query — streams the agent response using
        astream. Suitable for use from async frameworks (e.g., FastAPI / app.py).

        Args:
            user_input: User's question or request

        Returns:
            Agent's complete response string
        """
        try:
            messages_input = {"messages": self.chat_history + [HumanMessage(content=user_input)]}

            print("\n🤖 Agent: ", end="", flush=True)
            agent_response_parts = []

            async for step in self.agent.astream(messages_input, stream_mode="values"):
                last_msg = step["messages"][-1]
                if isinstance(last_msg, AIMessage) and last_msg.content:
                    content = (
                        last_msg.content
                        if isinstance(last_msg.content, str)
                        else str(last_msg.content)
                    )
                    if not agent_response_parts or content != agent_response_parts[-1]:
                        prev = agent_response_parts[-1] if agent_response_parts else ""
                        delta = content[len(prev):]
                        if delta:
                            print(delta, end="", flush=True)
                        agent_response_parts.append(content)

            print()

            agent_response = agent_response_parts[-1] if agent_response_parts else "I apologize, I couldn't generate a response."

            self.chat_history.append(HumanMessage(content=user_input))
            self.chat_history.append(AIMessage(content=agent_response))

            if len(self.chat_history) > 10:
                self.chat_history = self.chat_history[-10:]

            return agent_response

        except Exception as e:
            error_msg = f"I encountered an error processing your request: {str(e)}"
            print(f"\n✗ Error: {e}")
            import traceback
            traceback.print_exc()
            return error_msg

    def run_voice_mode(self):
        """Run the application in voice interaction mode."""
        print("\n" + "=" * 70)
        print("🎤 VOICE MODE ACTIVATED")
        print("=" * 70)
        print("\nInstructions:")
        print("- Speak your question clearly after the prompt")
        print("- Say 'exit', 'quit', or 'stop' to end the session")
        print("- Press Ctrl+C to force quit")
        print("\n" + "-" * 70)

        while True:
            try:
                # Listen for user input
                user_speech = self.speech_processor.listen_and_transcribe(self.language)

                if user_speech is None:
                    print("I couldn't hear you clearly. Please try again.")
                    continue

                # Check for exit commands
                if user_speech.lower() in ["exit", "quit", "stop", "bye", "goodbye"]:
                    farewell = "Thank you for using Agricultural Advisory System. Happy farming!"
                    print(f"\n {farewell}")
                    self.speech_processor.speak(farewell)
                    break

                # Process query through agent
                print(f"\nProcessing: {user_speech}")
                agent_response = self.process_query(user_speech)

                # Speak the response
                self.speech_processor.speak(agent_response)

                print("\n" + "-" * 70)

            except KeyboardInterrupt:
                print("\n\n👋 Session interrupted. Goodbye!")
                break
            except Exception as e:
                print(f"\n✗ Unexpected error: {e}")
                continue

    def run_text_mode(self):
        """Run the application in text interaction mode."""
        print("\n" + "=" * 70)
        print("⌨️  TEXT MODE ACTIVATED")
        print("=" * 70)
        print("\nInstructions:")
        print("- Type your questions and press Enter")
        print("- Type 'exit', 'quit', or 'stop' to end the session")
        print("- Type 'voice' to switch to voice mode")
        print("\n" + "-" * 70)

        while True:
            try:
                # Get text input
                user_input = input("\n🌾 You: ").strip()

                if not user_input:
                    continue

                # Check for mode switch
                if user_input.lower() == "voice":
                    self.run_voice_mode()
                    return

                # Check for exit commands
                if user_input.lower() in ["exit", "quit", "stop", "bye", "goodbye"]:
                    print(
                        "\n👋 Thank you for using Agricultural Advisory System. Happy farming!"
                    )
                    break

                # Process query through agent (streaming prints inline)
                agent_response = self.process_query(user_input)
                print("\n" + "-" * 70)

            except KeyboardInterrupt:
                print("\n\n👋 Session interrupted. Goodbye!")
                break
            except Exception as e:
                print(f"\n✗ Unexpected error: {e}")
                continue

    def run(self):
        """Main application entry point."""
        self.select_language()

        print("\n" + "=" * 70)
        print("Select Interaction Mode:")
        print("  1. Voice Mode (Speech input/output)")
        print("  2. Text Mode (Keyboard input/output)")
        print("=" * 70)

        mode = input("\nEnter mode (1 or 2): ").strip()

        if mode == "1":
            self.run_voice_mode()
        else:
            self.run_text_mode()


# ============================================================================
# ENTRY POINT
# ============================================================================

if __name__ == "__main__":
    try:
        # Create and run the application
        app = AgriculturalAdvisoryApp()
        app.run()

    except Exception as e:
        print(f"\n✗ Fatal error: {e}")
        print("Please ensure:")
        print("  1. Ollama server is running on http://127.0.0.1:11434")
        print("  2. Model 'gpt-oss:20b' is available")
        print("  3. Microphone and speakers are connected")
        print("  4. Virtual environment is activated")
        exit(1)
