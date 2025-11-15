# Configuration Template
# Copy this to config.py and customize as needed

# ============================================================================
# OLLAMA CONFIGURATION
# ============================================================================

OLLAMA_CONFIG = {
    "base_url": "http://127.0.0.1:11434",
    "model": "llama2:13b",  # Change to your model
    "temperature": 0.7,     # 0.0 = factual, 1.0 = creative
    "num_ctx": 4096,        # Context window size
    "num_gpu": 1,           # Number of GPUs
    "timeout": 60,          # Request timeout in seconds
}

# ============================================================================
# DATASET CONFIGURATION
# ============================================================================

DATASET_CONFIG = {
    "path": "x",                    # Path to dataset
    "update_interval": 900,         # 15 minutes in seconds
    "format": "json",               # json, csv, etc.
    "encoding": "utf-8",
}

# ============================================================================
# SPEECH RECOGNITION CONFIGURATION
# ============================================================================

SPEECH_CONFIG = {
    "default_language": "en-IN",    # en-IN for English, hi-IN for Hindi
    "timeout": 10,                  # Listening timeout
    "phrase_time_limit": 15,        # Maximum phrase duration
    "energy_threshold": 300,        # Mic sensitivity
    "pause_threshold": 0.8,         # Pause detection
}

# Language codes
LANGUAGES = {
    "english": "en-IN",
    "hindi": "hi-IN",
}

# ============================================================================
# TEXT-TO-SPEECH CONFIGURATION
# ============================================================================

TTS_CONFIG = {
    "rate": 150,        # Words per minute
    "volume": 0.9,      # 0.0 to 1.0
    "voice": None,      # None for default, or specific voice ID
}

# ============================================================================
# AGENT CONFIGURATION
# ============================================================================

AGENT_CONFIG = {
    "verbose": True,                    # Show agent thinking
    "max_iterations": 5,                # Max tool calls per query
    "handle_parsing_errors": True,      # Error recovery
    "return_intermediate_steps": False, # Include tool calls in response
    "memory_size": 10,                  # Number of messages to remember
}

# ============================================================================
# SYSTEM PROMPT TEMPLATES
# ============================================================================

# Base system prompt (used if no custom prompt)
DEFAULT_SYSTEM_PROMPT = """You are an expert agricultural advisor AI assistant helping farmers optimize their crop yields while minimizing environmental impact.

Your Role:
- Provide accurate, actionable advice on fertilizer usage
- Consider weather conditions, soil health, and crop stages
- Prioritize sustainable farming practices
- Communicate clearly in simple language
- Support both Hindi and English speakers
- Be empathetic and patient

When answering:
1. ALWAYS use the available tools to get current data
2. Explain the reasoning behind your advice
3. Provide practical, implementable solutions
4. Warn about potential risks
5. Be concise but comprehensive
"""

# For Hindi speakers
HINDI_SYSTEM_PROMPT_ADDITION = """
When responding to Hindi speakers:
- Use simple, commonly understood words
- Avoid complex technical jargon
- Provide measurements in local units when possible
- Use culturally relevant examples
"""

# For English speakers
ENGLISH_SYSTEM_PROMPT_ADDITION = """
When responding to English speakers:
- Use clear, professional language
- Explain technical terms when used
- Provide measurements in metric units
- Use international best practices as reference
"""

# ============================================================================
# UI CONFIGURATION
# ============================================================================

UI_CONFIG = {
    "show_welcome_message": True,
    "show_tool_calls": True,        # Display tool usage
    "colored_output": True,         # Use colors in terminal
    "clear_screen": False,          # Clear screen between messages
}

# ============================================================================
# LOGGING CONFIGURATION
# ============================================================================

LOGGING_CONFIG = {
    "enabled": True,
    "level": "INFO",                # DEBUG, INFO, WARNING, ERROR
    "file": "app.log",              # Log file path
    "max_size_mb": 10,              # Max log file size
    "backup_count": 3,              # Number of backup files
}

# ============================================================================
# PERFORMANCE TUNING
# ============================================================================

PERFORMANCE_CONFIG = {
    "enable_gpu": True,
    "batch_size": 1,
    "cache_responses": False,       # Cache similar queries
    "preload_model": True,          # Load model on startup
}

# ============================================================================
# EXAMPLE DATASETS (for testing)
# ============================================================================

MOCK_DATA = {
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

# ============================================================================
# FEATURE FLAGS
# ============================================================================

FEATURES = {
    "enable_voice_mode": True,
    "enable_text_mode": True,
    "enable_hindi": True,
    "enable_english": True,
    "enable_offline_fallback": True,    # Use PocketSphinx if Google fails
    "enable_conversation_history": True,
    "enable_auto_update": True,         # Auto-update dataset
}

# ============================================================================
# SECURITY SETTINGS
# ============================================================================

SECURITY_CONFIG = {
    "require_authentication": False,    # Enable for production
    "max_query_length": 500,            # Prevent abuse
    "rate_limit": None,                 # Queries per minute (None = unlimited)
    "allowed_ips": [],                  # Empty = all IPs allowed
}

# ============================================================================
# CUSTOM TOOL CONFIGURATIONS
# ============================================================================

TOOL_CONFIGS = {
    "GetWeatherInfo": {
        "enabled": True,
        "cache_duration": 300,      # Cache for 5 minutes
    },
    "GetFertilizerRecommendation": {
        "enabled": True,
        "default_crop": "general",
    },
    "GetApplicationSchedule": {
        "enabled": True,
        "default_days": 7,
    },
    "GetEnvironmentalImpactInfo": {
        "enabled": True,
    },
}

# ============================================================================
# USAGE EXAMPLE
# ============================================================================

"""
To use this configuration in main.py:

1. Copy this file to config.py
2. Customize values as needed
3. Import in main.py:

    from config import OLLAMA_CONFIG, DATASET_CONFIG, ...

4. Use in code:

    llm = Ollama(
        base_url=OLLAMA_CONFIG["base_url"],
        model=OLLAMA_CONFIG["model"],
        temperature=OLLAMA_CONFIG["temperature"],
        ...
    )
"""

# ============================================================================
# VALIDATION
# ============================================================================

def validate_config():
    """Validate configuration values"""
    errors = []
    
    # Check temperature range
    if not 0 <= OLLAMA_CONFIG["temperature"] <= 1:
        errors.append("temperature must be between 0 and 1")
    
    # Check paths exist
    import os
    if DATASET_CONFIG["path"] != "x" and not os.path.exists(DATASET_CONFIG["path"]):
        errors.append(f"Dataset path does not exist: {DATASET_CONFIG['path']}")
    
    # Check GPU availability if enabled
    if PERFORMANCE_CONFIG["enable_gpu"]:
        try:
            import torch
            if not torch.cuda.is_available():
                errors.append("GPU enabled but ROCm/CUDA not available")
        except ImportError:
            errors.append("GPU enabled but PyTorch not installed")
    
    if errors:
        print("Configuration Errors:")
        for error in errors:
            print(f"  - {error}")
        return False
    
    print("✓ Configuration validated successfully")
    return True

if __name__ == "__main__":
    validate_config()
