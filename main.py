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

# ============================================================================
# CONFIGURATION
# ============================================================================

OLLAMA_BASE_URL = "http://127.0.0.1:11434"
MODEL_NAME = "gpt-oss:20b"  # Local Ollama model
DATASET_PATH = "x"  # Path to fertilizer dataset
UPDATE_INTERVAL = 900  # 15 minutes in seconds

# ============================================================================
# DATASET MANAGEMENT
# ============================================================================

class FertilizerDataset:
    """
    Manages the fertilizer optimization dataset.
    Loads and provides access to weather data, fertilizer recommendations,
    application timing, and environmental impact data.
    """
    
    def __init__(self, dataset_path: str):
        self.dataset_path = dataset_path
        self.data = {}
        self.last_update = None
        self.load_dataset()
    
    def load_dataset(self):
        """Load or reload the dataset from file."""
        try:
            # In production, this would load from actual dataset file
            # For now, we'll use a mock structure
            self.data = {
                "last_updated": datetime.now().isoformat(),
                "weather": {
                    "temperature": 28.5,
                    "humidity": 65,
                    "rainfall": 10.2,
                    "soil_moisture": 45
                },
                "recommendations": {
                    "nitrogen": {"amount": 120, "unit": "kg/hectare"},
                    "phosphorus": {"amount": 60, "unit": "kg/hectare"},
                    "potassium": {"amount": 40, "unit": "kg/hectare"}
                },
                "timing": {
                    "next_application": "2 days",
                    "optimal_time": "early morning"
                },
                "crop_stage": "vegetative growth"
            }
            self.last_update = time.time()
            print(f"✓ Dataset loaded successfully at {self.data['last_updated']}")
        except Exception as e:
            print(f"✗ Error loading dataset: {e}")
            self.data = {}
    
    def get_weather_data(self) -> Dict[str, Any]:
        """Get current weather information."""
        return self.data.get("weather", {})
    
    def get_fertilizer_recommendations(self) -> Dict[str, Any]:
        """Get fertilizer recommendations based on current conditions."""
        return self.data.get("recommendations", {})
    
    def get_application_timing(self) -> Dict[str, Any]:
        """Get optimal timing for fertilizer application."""
        return self.data.get("timing", {})
    
    def should_update(self) -> bool:
        """Check if dataset needs updating (every 15 minutes)."""
        if self.last_update is None:
            return True
        return (time.time() - self.last_update) > UPDATE_INTERVAL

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
        print("🎤 Calibrating microphone for ambient noise...")
        with self.microphone as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=1)
        print("✓ Microphone ready")
    
    def listen_and_transcribe(self, language: str = "en-IN") -> Optional[str]:
        """
        Listen to microphone and convert speech to text.
        
        Args:
            language: Language code ('en-IN' for English, 'hi-IN' for Hindi)
        
        Returns:
            Transcribed text or None if recognition failed
        """
        print("\n🎤 Listening... (speak now)")
        
        try:
            with self.microphone as source:
                # Listen to audio with timeout
                audio = self.recognizer.listen(source, timeout=10, phrase_time_limit=15)
            
            print("🔄 Processing speech...")
            
            # Try Google Speech Recognition (works offline with cache)
            try:
                text = self.recognizer.recognize_google(audio, language=language)
                print(f"✓ Recognized: {text}")
                return text
            except sr.UnknownValueError:
                print("✗ Could not understand audio")
                return None
            except sr.RequestError as e:
                # Fallback to Sphinx for offline recognition
                try:
                    text = self.recognizer.recognize_sphinx(audio)
                    print(f"✓ Recognized (offline): {text}")
                    return text
                except:
                    print(f"✗ Recognition error: {e}")
                    return None
                    
        except sr.WaitTimeoutError:
            print("✗ Listening timed out")
            return None
        except Exception as e:
            print(f"✗ Error during speech recognition: {e}")
            return None
    
    def speak(self, text: str):
        """
        Convert text to speech and play it.
        
        Args:
            text: Text to convert to speech
        """
        print(f"\n🔊 Speaking: {text}")
        try:
            self.tts_engine.say(text)
            self.tts_engine.runAndWait()
        except Exception as e:
            print(f"✗ Error during text-to-speech: {e}")

# ============================================================================
# LANGCHAIN TOOLS
# ============================================================================

# Global dataset instance
dataset = FertilizerDataset(DATASET_PATH)

def get_weather_info(query: str = "") -> str:
    """
    Get current weather information relevant to farming.
    This includes temperature, humidity, rainfall, and soil moisture.
    
    Args:
        query: Optional specific query about weather
    
    Returns:
        Weather information as formatted string
    """
    if dataset.should_update():
        dataset.load_dataset()
    
    weather = dataset.get_weather_data()
    
    return f"""Current Weather Conditions:
- Temperature: {weather.get('temperature', 'N/A')}°C
- Humidity: {weather.get('humidity', 'N/A')}%
- Recent Rainfall: {weather.get('rainfall', 'N/A')} mm
- Soil Moisture: {weather.get('soil_moisture', 'N/A')}%
"""

def get_fertilizer_recommendation(crop_type: str = "general") -> str:
    """
    Get fertilizer recommendations based on current conditions.
    Returns optimal amounts of nitrogen, phosphorus, and potassium.
    
    Args:
        crop_type: Type of crop (optional, defaults to general recommendation)
    
    Returns:
        Fertilizer recommendations as formatted string
    """
    if dataset.should_update():
        dataset.load_dataset()
    
    recommendations = dataset.get_fertilizer_recommendations()
    timing = dataset.get_application_timing()
    
    nitrogen = recommendations.get('nitrogen', {})
    phosphorus = recommendations.get('phosphorus', {})
    potassium = recommendations.get('potassium', {})
    
    return f"""Fertilizer Recommendations for {crop_type.title()}:

Nutrient Requirements:
- Nitrogen (N): {nitrogen.get('amount', 'N/A')} {nitrogen.get('unit', '')}
- Phosphorus (P): {phosphorus.get('amount', 'N/A')} {phosphorus.get('unit', '')}
- Potassium (K): {potassium.get('amount', 'N/A')} {potassium.get('unit', '')}

Application Timing:
- Next Application: {timing.get('next_application', 'N/A')}
- Best Time: {timing.get('optimal_time', 'N/A')}
- Current Crop Stage: {dataset.data.get('crop_stage', 'N/A')}

Note: These recommendations are optimized for maximum yield while minimizing environmental impact.
"""

def get_application_schedule(days_ahead: int = 7) -> str:
    """
    Get fertilizer application schedule for the upcoming days.
    
    Args:
        days_ahead: Number of days to look ahead (default 7)
    
    Returns:
        Application schedule as formatted string
    """
    if dataset.should_update():
        dataset.load_dataset()
    
    timing = dataset.get_application_timing()
    
    return f"""Fertilizer Application Schedule (Next {days_ahead} Days):

Upcoming Application:
- Scheduled In: {timing.get('next_application', 'N/A')}
- Recommended Time: {timing.get('optimal_time', 'Early morning (6-8 AM)')}
- Weather Consideration: Check forecast before application

Important Reminders:
1. Avoid application before heavy rain
2. Ensure adequate soil moisture
3. Apply in cool hours to minimize volatilization
4. Maintain proper equipment calibration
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
        description="""Use this tool to get current weather information including temperature, 
        humidity, rainfall, and soil moisture. This is essential for fertilizer recommendations."""
    ),
    Tool(
        name="GetFertilizerRecommendation",
        func=get_fertilizer_recommendation,
        description="""Use this tool to get specific fertilizer recommendations including 
        nitrogen, phosphorus, and potassium amounts. You can specify crop type as input."""
    ),
    Tool(
        name="GetApplicationSchedule",
        func=get_application_schedule,
        description="""Use this tool to get the fertilizer application schedule and timing 
        recommendations for upcoming days."""
    ),
    Tool(
        name="GetEnvironmentalImpactInfo",
        func=get_environmental_impact_info,
        description="""Use this tool to get information about environmental impact of 
        fertilizers and sustainable farming practices."""
    )
]

# ============================================================================
# LANGCHAIN AGENT SETUP
# ============================================================================

def create_agricultural_agent():
    """
    Create and configure the LangChain agent with Ollama LLM.
    
    Returns:
        Configured agent graph
    """
    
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
        tools=tools,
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
                    print("❓ I couldn't hear you clearly. Please try again.")
                    continue
                
                # Check for exit commands
                if user_speech.lower() in ['exit', 'quit', 'stop', 'bye', 'goodbye']:
                    farewell = "Thank you for using Agricultural Advisory System. Happy farming!"
                    print(f"\n👋 {farewell}")
                    self.speech_processor.speak(farewell)
                    break
                
                # Process query through agent
                print(f"\n🤔 Processing: {user_speech}")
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
