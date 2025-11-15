# Agricultural Advisory System - Setup Guide

## Overview
This is a LangChain-based agricultural advisory system that uses:
- **Ollama** for local LLM inference (GPT-OSS:20B)
- **AMD ROCm** for GPU acceleration
- **Speech Recognition** for Hindi and English voice input
- **Text-to-Speech** for voice output
- **LangChain V1.0** with tool calling capabilities

## System Requirements

### Hardware
- AMD GPU with ROCm support
- Microphone for voice input
- Speakers/headphones for voice output
- At least 16GB RAM (recommended for 20B model)

### Software
- Linux (Ubuntu 20.04+ recommended)
- Python 3.10+
- AMD ROCm stack (already installed)
- Ollama server running on http://127.0.0.1:11434

## Installation Steps

### 1. System Dependencies

First, install system-level audio dependencies:

```bash
sudo apt-get update
sudo apt-get install -y \
    portaudio19-dev \
    python3-pyaudio \
    espeak \
    ffmpeg \
    flac \
    alsa-utils
```

### 2. Python Dependencies

Activate your virtual environment (if not already activated):

```bash
source .env/bin/activate
```

Install Python packages:

```bash
pip install -r requirements.txt
```

**Note**: If PyAudio installation fails, try:
```bash
pip install --upgrade pip
sudo apt-get install python3-dev
pip install pyaudio
```

### 3. Ollama Setup

Ensure Ollama is installed and running:

```bash
# Check if Ollama is running
curl http://127.0.0.1:11434/api/tags

# Pull the GPT-OSS:20B model (if not already available)
ollama pull gpt-oss:20b

# List available models
ollama list
```

### 4. Test Audio Devices

Test your microphone and speakers:

```bash
# List audio devices
arecord -l
aplay -l

# Test microphone
arecord -d 5 test.wav
aplay test.wav
```

### 5. Configure ROCm

Verify ROCm is working with PyTorch:

```bash
python -c "import torch; print(f'ROCm available: {torch.cuda.is_available()}'); print(f'Device: {torch.cuda.get_device_name(0) if torch.cuda.is_available() else \"CPU\"}')"
```

## Running the Application

### Basic Usage

```bash
python main.py
```

### Application Modes

1. **Voice Mode**: 
   - Speak your questions
   - Receive spoken responses
   - Supports Hindi and English

2. **Text Mode**:
   - Type your questions
   - Receive text responses
   - Can switch to voice mode anytime

### Example Workflow

1. Start the application
2. Select language (English or Hindi)
3. Select mode (Voice or Text)
4. Ask questions like:
   - "What fertilizer should I use for wheat?"
   - "What is the current weather condition?"
   - "When should I apply fertilizer next?"
   - "Tell me about environmental impact of fertilizers"

## Dataset Configuration

The application expects a dataset at path `x` containing:
- Weather data (temperature, humidity, rainfall, soil moisture)
- Fertilizer recommendations (NPK ratios)
- Application timing information
- Crop stage data

**Note**: Currently uses mock data. Replace with actual dataset by:

1. Create your dataset file at the path specified in `DATASET_PATH`
2. Update the `load_dataset()` method in `FertilizerDataset` class
3. Ensure dataset updates every 15 minutes from backend

Example dataset format (JSON):
```json
{
  "last_updated": "2025-11-15T10:30:00",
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
```

## Troubleshooting

### Issue: "Microphone not found"
```bash
# Check microphone permissions
sudo usermod -a -G audio $USER
# Logout and login again
```

### Issue: "Ollama connection failed"
```bash
# Start Ollama service
ollama serve

# Or check if it's running
systemctl status ollama
```

### Issue: "ALSA errors" (can be ignored)
These are warnings and don't affect functionality. To suppress:
```bash
export ALSA_CARD=default
```

### Issue: "ROCm not detected"
```bash
# Check ROCm installation
rocm-smi

# Verify PyTorch ROCm build
python -c "import torch; print(torch.version.hip)"
```

### Issue: "Speech recognition accuracy is low"
- Ensure you're in a quiet environment
- Speak clearly and at moderate pace
- Adjust microphone sensitivity in system settings
- For Hindi, ensure proper language pack is installed

## Performance Optimization

### For faster inference:
1. Reduce context window: Modify `num_ctx` in Ollama LLM initialization
2. Use quantized models: `ollama pull gpt-oss:20b-q4`
3. Adjust temperature for more deterministic responses

### For better speech recognition:
1. Use a quality microphone
2. Minimize background noise
3. Speak 6-12 inches from microphone
4. Use push-to-talk if needed (modify code to add button trigger)

## Development Notes

### Adding New Tools

To add new LangChain tools:

1. Create a tool function:
```python
def your_tool_function(param: str) -> str:
    """Tool description"""
    # Your logic
    return result
```

2. Add to tools list:
```python
Tool(
    name="YourTool",
    func=your_tool_function,
    description="When to use this tool"
)
```

### Modifying System Prompt

Edit the `system_prompt` in `create_agricultural_agent()` function to customize the agent's behavior.

### Changing LLM Parameters

Modify these in the `Ollama` initialization:
- `temperature`: Controls randomness (0.0 - 1.0)
- `num_ctx`: Context window size
- `num_gpu`: Number of GPUs to use

## Support

For issues related to:
- **LangChain**: https://python.langchain.com/docs/
- **Ollama**: https://ollama.ai/docs
- **ROCm**: https://rocm.docs.amd.com/

## License

See LICENSE file for details.
