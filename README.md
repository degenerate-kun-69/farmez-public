# Farm EZ

An intelligent agricultural advisory system that helps farmers optimize fertilizer usage while minimizing environmental impact. Built with LangChain V1.0, Ollama, and AMD ROCm/Nvidia CUDA GPU acceleration.
![Demo](demo.gif)
<video controls autoplay>
  <source src="demo.mp4" type="video/mp4" />
  Your browser does not support the video tag.
</video>


## Quick start for linux
```bash
git clone https://www.github.com/degenerate-kun-69/tungtungsahurtypeshi.git && cd tungtungsahurtypeshi
sudo ./setup.sh
sh run.sh
```

## ✨ Features

- 🤖 **Local LLM Processing**: Uses Ollama for complete privacy (no cloud API needed)
- 🎤 **Multilingual Voice Support**: Hindi and English speech-to-text and text-to-speech
- 🔧 **LangChain Tool Calling**: Agent with access to weather, fertilizer, and environmental data
- 🚀 **AMD ROCm Acceleration**: Optimized for AMD GPUs
- 🌱 **Sustainable Focus**: Recommendations optimized for yield AND environmental impact
- 📊 **Real-time Data**: Dataset updates every 15 minutes

## 🏗️ Architecture

```
User Voice Input → Speech-to-Text → LangChain Agent → Tools → Dataset
                                          ↓
                                     Ollama LLM
                                          ↓
User Voice Output ← Text-to-Speech ← Agent Response
```

## 📋 Prerequisites

### Hardware
- AMD GPU with ROCm support/ Nvidia GPU with CUDA
- Microphone and speakers
- 16GB+ RAM (for 20B parameter model)

### Software
- Linux (tested on Nobara/Fedora 43)
- Python 3.11.12+
- AMD ROCm stack (installed)
- PyTorch with ROCm support (installed)
- Ollama

## 🚀 Quick Start

### 1. Clone and Setup

```bash
cd /home/kokonut/Documents/Projects/final-year-proj
source .env/bin/activate  # If virtual environment exists
```

### 2. Install System Dependencies

For Fedora/Nobara/RHEL:
```bash
sudo dnf install -y portaudio-devel python3-pyaudio flac espeak-ng alsa-utils
```

For Ubuntu/Debian:
```bash
sudo apt-get install -y portaudio19-dev python3-pyaudio espeak ffmpeg flac alsa-utils
```

### 3. Install Python Packages

```bash
pip install -r requirements.txt
```

### 4. Install and Configure Ollama

**Install Ollama:**
```bash
curl -fsSL https://ollama.ai/install.sh | sh
```

**Pull the Model:**
```bash
# Option 1: GPT-OSS 20B (if available)
ollama pull gpt-oss:20b

# Option 2: Alternative models you can use:
ollama pull llama2:13b          # Llama 2 13B
ollama pull mistral:7b          # Mistral 7B
ollama pull neural-chat:7b      # Neural Chat 7B
ollama pull codellama:13b       # Code Llama 13B
```

**Verify Model:**
```bash
ollama list
```

**Start Ollama Server** (if not running):
```bash
ollama serve
```

### 5. Test the Setup

```bash
# Test Ollama connection
python test_ollama.py

# If using a different model, update MODEL_NAME in main.py
# For example, change "gpt-oss:20b" to "llama2:13b"
```

### 6. Run the Application

```bash
# Using the convenience script
./run.sh

# Or directly
python main.py
```

## 📖 Usage Guide

### Starting the Application

1. **Select Language**: Choose English or Hindi
2. **Select Mode**: Voice or Text interaction
3. **Start Asking Questions!**

### Example Questions

**Fertilizer Recommendations:**
- "What fertilizer should I use for my wheat crop?"
- "How much nitrogen do I need per hectare?"
- "When should I apply fertilizer next?"

**Weather Information:**
- "What is the current weather condition?"
- "Is it good weather for applying fertilizer?"
- "What is the soil moisture level?"

**Environmental Guidance:**
- "How can I reduce environmental impact?"
- "What are sustainable farming practices?"
- "How much fertilizer is safe for the environment?"

**Scheduling:**
- "When is the best time to apply fertilizer?"
- "Show me the application schedule for next week"

### Voice Mode Tips

- Speak clearly and at a moderate pace
- Minimize background noise
- Position microphone 6-12 inches from your mouth
- Say "exit", "quit", or "stop" to end the session

### Text Mode Tips

- Type your questions and press Enter
- Type "voice" to switch to voice mode
- Type "exit" to quit

## 🔧 Configuration

### Changing the LLM Model

Edit `main.py`, line 44:
```python
MODEL_NAME = "llama2:13b"  # Change to your preferred model
```

### Adjusting LLM Parameters

Edit the `Ollama` initialization in `create_agricultural_agent()`:
```python
llm = Ollama(
    base_url=OLLAMA_BASE_URL,
    model=MODEL_NAME,
    temperature=0.7,      # 0.0 = deterministic, 1.0 = creative
    num_ctx=4096,         # Context window size
    num_gpu=1,            # Number of GPUs to use
    verbose=False
)
```

### Dataset Configuration

Currently uses mock data. To integrate real dataset:

1. Place your dataset at path `x` (or update `DATASET_PATH` in main.py)
2. Modify `FertilizerDataset.load_dataset()` to read your actual data format
3. Ensure backend updates the file every 15 minutes

Example dataset structure (JSON):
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

## 🛠️ Troubleshooting

### Ollama Not Found
```bash
# Check if Ollama is running
curl http://127.0.0.1:11434/api/tags

# Start Ollama if needed
ollama serve &
```

### Model Not Available
```bash
# List available models
ollama list

# Pull the model you want to use
ollama pull <model-name>
```

### Microphone Issues
```bash
# List audio devices
arecord -l

# Test microphone
arecord -d 5 test.wav && aplay test.wav

# Add user to audio group (if needed)
sudo usermod -a -G audio $USER
# Then logout and login again
```

### ROCm Not Detected
```bash
# Check ROCm
rocm-smi

# Verify PyTorch ROCm
python -c "import torch; print(torch.cuda.is_available())"
```

### Import Errors
```bash
# Ensure virtual environment is activated
source .env/bin/activate

# Reinstall packages
pip install -r requirements.txt
```

### ALSA Warnings (Can Ignore)
These are harmless warnings. To suppress:
```bash
export ALSA_CARD=default
```

## 📁 Project Structure

```
final-year-proj/
├── main.py              # Main application with LangChain agent
├── test_ollama.py       # Ollama connection test script
├── run.sh               # Convenience run script
├── requirements.txt     # Python dependencies
├── SETUP.md            # Detailed setup guide
├── README.md           # This file
├── .gitignore          # Git ignore rules
└── .env/               # Virtual environment (not in git)
```

## 🧩 Code Structure

### Key Components

1. **FertilizerDataset**: Manages fertilizer and weather data
2. **SpeechProcessor**: Handles speech-to-text and text-to-speech
3. **LangChain Tools**: Agent tools for data access
   - `GetWeatherInfo`: Current weather conditions
   - `GetFertilizerRecommendation`: NPK recommendations
   - `GetApplicationSchedule`: Timing information
   - `GetEnvironmentalImpactInfo`: Sustainability guidance
4. **AgriculturalAdvisoryApp**: Main CLI application

### Adding New Tools

```python
def your_custom_tool(param: str) -> str:
    """Tool description for the agent"""
    # Your logic here
    return result

# Add to tools list
tools.append(
    Tool(
        name="YourToolName",
        func=your_custom_tool,
        description="When to use this tool"
    )
)
```

## 🚀 Performance Tips

### Faster Inference
- Use quantized models: `ollama pull llama2:13b-q4_0`
- Reduce context window in LLM config
- Lower temperature for more deterministic responses

### Better Speech Recognition
- Use high-quality microphone
- Minimize background noise
- Speak at consistent volume
- Position mic properly

### Memory Optimization
- Close other GPU-intensive applications
- Use smaller models if RAM limited
- Reduce `num_ctx` in Ollama config

## 🔐 Security & Privacy

- **100% Local**: No data sent to external APIs
- **Privacy First**: All speech processing happens on-device
- **No Cloud**: LLM runs entirely on your hardware

## 📚 Technologies Used

- **LangChain V1.0**: Agent orchestration and tool calling
- **Ollama**: Local LLM inference
- **PyTorch + ROCm**: AMD GPU acceleration
- **SpeechRecognition**: Voice input processing
- **pyttsx3**: Text-to-speech synthesis
- **PocketSphinx**: Offline speech recognition fallback

## 🤝 Contributing

This is a final year project. Suggestions and improvements welcome!

## 📄 License

See LICENSE file for details.

## 🙏 Acknowledgments

- LangChain team for the excellent framework
- Ollama team for local LLM serving
- AMD for ROCm GPU support

## 📞 Support

For issues:
- LangChain: https://python.langchain.com/docs/
- Ollama: https://ollama.ai/docs
- ROCm: https://rocm.docs.amd.com/

---

**Note**: This project requires the model specified in `MODEL_NAME` to be available in Ollama. If `gpt-oss:20b` is not available, use an alternative model like `llama2:13b` or `mistral:7b`.
