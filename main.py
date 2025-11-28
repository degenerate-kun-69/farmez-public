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
from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from langchain_core.tools import Tool
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder, PromptTemplate
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

# Import our custom dataloader module
from dataloader import (
    FertilizerDataset, 
    Sensor,
    load_npk_composition,
    get_weather_info_from_sensor,
    get_fertilizer_recommendation_from_data
)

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
        self.tts_engine.setProperty('rate', 150)  # Speed of speech
        self.tts_engine.setProperty('volume', 0.9)  # Volume (0.0 to 1.0)
        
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

def create_tools(sensor_instance, dataset_instance, npk_data_instance):
    """
    Create LangChain tools with specific dataset/sensor instances.
    This allows app.py to use its own instances instead of global ones.
    """
    
    def get_weather_info(query: str = "") -> str:
        """
        Get current weather information from sensors.
        This includes temperature, humidity, and soil moisture from real-time sensors.
        
        Args:
            query: Optional specific query about weather
        
        Returns:
            Weather information as formatted string
        """
        return get_weather_info_from_sensor(sensor_instance)

    def get_fertilizer_recommendation(crop_type: str = "") -> str:
        """
        Get fertilizer recommendations based on current sensor readings.
        Returns optimal fertilizer type and NPK amounts based on real conditions.
        
        Args:
            crop_type: Type of crop (optional, uses sensor reading if not specified)
        
        Returns:
            Fertilizer recommendations as formatted string
        """
        # If crop type is specified, update sensor reading
        if crop_type:
            reading = sensor_instance.get_reading()
            # We'll still use the sensor reading but can mention the query
            result = get_fertilizer_recommendation_from_data(sensor_instance, dataset_instance, npk_data_instance)
            if crop_type.lower() not in result.lower():
                result = f"Note: Query was for '{crop_type}', but showing recommendation based on current conditions.\n\n" + result
            return result
        
        return get_fertilizer_recommendation_from_data(sensor_instance, dataset_instance, npk_data_instance)

    def get_application_schedule(days_ahead: int = 7) -> str:
        """
        Get fertilizer application schedule for the upcoming days.
        Provides timing recommendations based on current conditions.
        
        Args:
            days_ahead: Number of days to look ahead (default 7)
        
        Returns:
            Application schedule as formatted string
        """
        reading = sensor_instance.get_reading()
        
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

    def get_environmental_impact_info(query: str = "") -> str:
        """
        Get information about environmental impact of fertilizer use
        and best practices for sustainable farming.
        
        Args:
            query: Specific query about environmental practices
        
        Returns:
            Environmental impact information as formatted string
        """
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

    # Create LangChain tools
    tools = [
        Tool(
            name="GetWeatherInfo",
            func=get_weather_info,
            description="""Use this tool to get REAL-TIME weather and environmental information from field sensors.
            Returns: current temperature, humidity, soil moisture, soil type, and crop type.
            This data is updated every minute from actual sensor readings."""
        ),
        Tool(
            name="GetFertilizerRecommendation",
            func=get_fertilizer_recommendation,
            description="""Use this tool to get specific fertilizer recommendations based on CURRENT SENSOR READINGS.
            Returns: optimal fertilizer name (e.g., Urea, DAP, 14-35-14), NPK amounts, application rates,
            and detailed NPK composition. Recommendations are matched from 8000+ historical records.
            Optionally specify crop type as input."""
        ),
        Tool(
            name="GetApplicationSchedule",
            func=get_application_schedule,
            description="""Use this tool to get fertilizer application schedule and timing recommendations.
            Returns: optimal application times (time of day), schedule for next 7-40 days,
            weather-based precautions, and current condition assessment."""
        ),
        Tool(
            name="GetEnvironmentalImpactInfo",
            func=get_environmental_impact_info,
            description="""Use this tool to get information about environmental impact of fertilizers
            and sustainable farming practices. Includes buffer zone requirements, runoff prevention,
            and eco-friendly application methods."""
        )
    ]
    
    return tools

def get_weather_info(query: str = "") -> str:
    """
    Get current weather information from sensors.
    This includes temperature, humidity, and soil moisture from real-time sensors.
    
    Args:
        query: Optional specific query about weather
    
    Returns:
        Weather information as formatted string
    """
    return get_weather_info_from_sensor(sensor)

def get_fertilizer_recommendation(crop_type: str = "") -> str:
    """
    Get fertilizer recommendations based on current sensor readings.
    Returns optimal fertilizer type and NPK amounts based on real conditions.
    
    Args:
        crop_type: Type of crop (optional, uses sensor reading if not specified)
    
    Returns:
        Fertilizer recommendations as formatted string
    """
    # If crop type is specified, update sensor reading
    if crop_type:
        reading = sensor.get_reading()
        # We'll still use the sensor reading but can mention the query
        result = get_fertilizer_recommendation_from_data(sensor, dataset, npk_data)
        if crop_type.lower() not in result.lower():
            result = f"Note: Query was for '{crop_type}', but showing recommendation based on current conditions.\n\n" + result
        return result
    
    return get_fertilizer_recommendation_from_data(sensor, dataset, npk_data)

def get_application_schedule(days_ahead: int = 7) -> str:
    """
    Get fertilizer application schedule for the upcoming days.
    Provides timing recommendations based on current conditions.
    
    Args:
        days_ahead: Number of days to look ahead (default 7)
    
    Returns:
        Application schedule as formatted string
    """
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

def get_environmental_impact_info(query: str = "") -> str:
    """
    Get information about environmental impact of fertilizer use
    and best practices for sustainable farming.
    
    Args:
        query: Specific query about environmental practices
    
    Returns:
        Environmental impact information as formatted string
    """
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

# Create LangChain tools
tools = [
    Tool(
        name="GetWeatherInfo",
        func=get_weather_info,
        description="""Use this tool to get REAL-TIME weather and environmental information from field sensors.
        Returns: current temperature, humidity, soil moisture, soil type, and crop type.
        This data is updated every minute from actual sensor readings."""
    ),
    Tool(
        name="GetFertilizerRecommendation",
        func=get_fertilizer_recommendation,
        description="""Use this tool to get specific fertilizer recommendations based on CURRENT SENSOR READINGS.
        Returns: optimal fertilizer name (e.g., Urea, DAP, 14-35-14), NPK amounts, application rates,
        and detailed NPK composition. Recommendations are matched from 8000+ historical records.
        Optionally specify crop type as input."""
    ),
    Tool(
        name="GetApplicationSchedule",
        func=get_application_schedule,
        description="""Use this tool to get fertilizer application schedule and timing recommendations.
        Returns: optimal application times (time of day), schedule for next 7-40 days,
        weather-based precautions, and current condition assessment."""
    ),
    Tool(
        name="GetEnvironmentalImpactInfo",
        func=get_environmental_impact_info,
        description="""Use this tool to get information about environmental impact of fertilizers
        and sustainable farming practices. Includes buffer zone requirements, runoff prevention,
        and eco-friendly application methods."""
    )
]

# ============================================================================
# LANGCHAIN AGENT SETUP
# ============================================================================

def create_agricultural_agent(sensor_instance=None, dataset_instance=None, npk_data_instance=None):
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
        temperature=0.7,  # Balanced creativity and consistency
        max_tokens=4096,  # Context window size
    )
    
    # Create system prompt optimized for agricultural advisory
    system_prompt = """You are an expert agricultural advisor AI assistant helping farmers optimize their crop yields while minimizing environmental impact.

Your Role:
- Provide accurate, actionable advice on fertilizer usage
- Consider weather conditions, soil health, and crop stages
- Prioritize sustainable farming practices
- Communicate clearly in simple language (farmers may have varying education levels)
- Support both Hindi and English speakers
- Be empathetic and patient

Dataset Information:
You have access to a real-time dataset (updated every 15 minutes) containing:
- Current weather data (temperature, humidity, rainfall, soil moisture)
- Fertilizer recommendations (NPK ratios optimized for maximum yield)
- Application timing and schedules
- Environmental impact assessments
- Crop stage information

When answering:
1. ALWAYS use the available tools to get current data before making recommendations
2. Explain the reasoning behind your advice
3. Consider the farmer's specific situation
4. Provide practical, implementable solutions
5. Warn about potential risks (e.g., rain, over-fertilization)
6. Be concise but comprehensive

Available Tools:
- GetWeatherInfo: Current weather and soil conditions
- GetFertilizerRecommendation: NPK recommendations for crops
- GetApplicationSchedule: Timing and scheduling information
- GetEnvironmentalImpactInfo: Sustainable practices guidance

Remember: Your advice directly impacts farmers' livelihoods and the environment. Be accurate, responsible, and helpful."""
    
    # Create the agent using new LangChain V1.0 API
    agent = create_agent(
        model=llm,
        tools=agent_tools,  # Use the tools created with specific instances
        system_prompt=system_prompt
    )
    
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
        print("\n" + "="*70)
        print("🌾 Agricultural Advisory System - LangChain Agent")
        print("="*70)
        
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
        print("\n" + "-"*70)
        choice = input("Select language (1 for English, 2 for Hindi): ").strip()
        
        if choice == "2":
            self.language = "hi-IN"
            print("✓ Language set to Hindi")
        else:
            self.language = "en-IN"
            print("✓ Language set to English")
    
    def process_query(self, user_input: str) -> str:
        """
        Process user query through the LangChain agent.
        
        Args:
            user_input: User's question or request
        
        Returns:
            Agent's response
        """
        try:
            # Invoke the agent with the input
            # The new API returns a dict with 'messages' key
            response = self.agent.invoke({"messages": [{"role": "user", "content": user_input}]})
            
            # Extract the output from the response
            if isinstance(response, dict) and "messages" in response:
                # Get the last message from the agent
                messages = response["messages"]
                if messages:
                    last_message = messages[-1]
                    if isinstance(last_message, dict):
                        agent_response = last_message.get("content", "I apologize, I couldn't process that request.")
                    else:
                        agent_response = str(last_message.content) if hasattr(last_message, 'content') else str(last_message)
                else:
                    agent_response = "I apologize, I couldn't generate a response."
            else:
                agent_response = str(response)
            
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
    
    def run_voice_mode(self):
        """Run the application in voice interaction mode."""
        print("\n" + "="*70)
        print("🎤 VOICE MODE ACTIVATED")
        print("="*70)
        print("\nInstructions:")
        print("- Speak your question clearly after the prompt")
        print("- Say 'exit', 'quit', or 'stop' to end the session")
        print("- Press Ctrl+C to force quit")
        print("\n" + "-"*70)
        
        while True:
            try:
                # Listen for user input
                user_speech = self.speech_processor.listen_and_transcribe(self.language)
                
                if user_speech is None:
                    print("I couldn't hear you clearly. Please try again.")
                    continue
                
                # Check for exit commands
                if user_speech.lower() in ['exit', 'quit', 'stop', 'bye', 'goodbye']:
                    farewell = "Thank you for using Agricultural Advisory System. Happy farming!"
                    print(f"\n {farewell}")
                    self.speech_processor.speak(farewell)
                    break
                
                # Process query through agent
                print(f"\nProcessing: {user_speech}")
                agent_response = self.process_query(user_speech)
                
                # Speak the response
                self.speech_processor.speak(agent_response)
                
                print("\n" + "-"*70)
                
            except KeyboardInterrupt:
                print("\n\n👋 Session interrupted. Goodbye!")
                break
            except Exception as e:
                print(f"\n✗ Unexpected error: {e}")
                continue
    
    def run_text_mode(self):
        """Run the application in text interaction mode."""
        print("\n" + "="*70)
        print("⌨️  TEXT MODE ACTIVATED")
        print("="*70)
        print("\nInstructions:")
        print("- Type your questions and press Enter")
        print("- Type 'exit', 'quit', or 'stop' to end the session")
        print("- Type 'voice' to switch to voice mode")
        print("\n" + "-"*70)
        
        while True:
            try:
                # Get text input
                user_input = input("\n🌾 You: ").strip()
                
                if not user_input:
                    continue
                
                # Check for mode switch
                if user_input.lower() == 'voice':
                    self.run_voice_mode()
                    return
                
                # Check for exit commands
                if user_input.lower() in ['exit', 'quit', 'stop', 'bye', 'goodbye']:
                    print("\n👋 Thank you for using Agricultural Advisory System. Happy farming!")
                    break
                
                # Process query through agent
                agent_response = self.process_query(user_input)
                
                print(f"\n🤖 Agent: {agent_response}")
                print("\n" + "-"*70)
                
            except KeyboardInterrupt:
                print("\n\n👋 Session interrupted. Goodbye!")
                break
            except Exception as e:
                print(f"\n✗ Unexpected error: {e}")
                continue
    
    def run(self):
        """Main application entry point."""
        self.select_language()
        
        print("\n" + "="*70)
        print("Select Interaction Mode:")
        print("  1. Voice Mode (Speech input/output)")
        print("  2. Text Mode (Keyboard input/output)")
        print("="*70)
        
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
