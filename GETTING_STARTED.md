# 📝 Getting Started Checklist

## Pre-Installation ✓ (Already Done)
- [x] Virtual environment activated (.env/)
- [x] PyTorch with ROCm installed
- [x] System audio dependencies installed
- [x] Python packages installed

## Required Steps 🔧

### 1. Install Ollama
```bash
curl -fsSL https://ollama.ai/install.sh | sh
```

**Verify:**
```bash
ollama --version
```

### 2. Start Ollama Server
```bash
# In a separate terminal or as background service
ollama serve
```

**Or check if already running:**
```bash
curl http://127.0.0.1:11434/api/tags
```

### 3. Pull a Model

**Option A: Recommended for testing (faster)**
```bash
ollama pull mistral:7b
```

**Option B: Better quality (larger)**
```bash
ollama pull llama2:13b
```

**Option C: If GPT-OSS:20B is available**
```bash
ollama pull gpt-oss:20b
```

**Verify model:**
```bash
ollama list
```

### 4. Update main.py

Edit line 44 in `main.py`:
```python
MODEL_NAME = "mistral:7b"  # or "llama2:13b" or whatever you pulled
```

### 5. Test the Setup

```bash
# Test Ollama connection
python test_ollama.py
```

Expected output:
```
✓ Ollama server is running
Available models (1):
  - mistral:7b
✓ Model response: [some greeting]
```

### 6. Run the Application

```bash
python main.py
```

## First Run Guide 🎯

When you run `python main.py`:

1. **System initializes** (3-5 seconds)
   ```
   🌾 Agricultural Advisory System
   📦 Initializing components...
   🎤 Calibrating microphone...
   ✓ System initialized successfully!
   ```

2. **Select language**
   ```
   Select language (1 for English, 2 for Hindi): 1
   ```

3. **Select mode**
   ```
   Select mode (1 or 2): 2  # 2 for text mode (easier to start)
   ```

4. **Ask a question**
   ```
   🌾 You: What is the current weather?
   ```

5. **See the response**
   ```
   🤖 Agent: Current Weather Conditions:
   - Temperature: 28.5°C
   - Humidity: 65%
   ...
   ```

## Example Questions to Try 💬

### Weather
```
What is the current weather condition?
Is it good weather for farming?
What is the soil moisture level?
```

### Fertilizer
```
What fertilizer should I use?
How much nitrogen do I need?
When should I apply fertilizer?
```

### Environment
```
How can I reduce environmental impact?
What are sustainable farming practices?
```

## Troubleshooting Common Issues 🔧

### Issue: "Cannot connect to Ollama"
```bash
# Start Ollama server
ollama serve &

# Check if running
curl http://127.0.0.1:11434/api/tags
```

### Issue: "Model not found"
```bash
# List models
ollama list

# Pull the model
ollama pull <model-name>

# Update MODEL_NAME in main.py
```

### Issue: "Microphone not working"
```bash
# Test microphone
arecord -d 3 test.wav && aplay test.wav

# List audio devices
arecord -l

# If still issues, use text mode instead of voice mode
```

### Issue: "Import errors"
```bash
# Verify virtual environment
which python
# Should show: /home/kokonut/Documents/Projects/final-year-proj/.env/bin/python

# Reinstall packages
pip install -r requirements.txt
```

### Issue: "Slow responses"
```bash
# Use smaller model
ollama pull mistral:7b

# Or use quantized version
ollama pull llama2:7b-q4_0

# Update main.py MODEL_NAME
```

## Quick Reference Commands 📚

### Start Application
```bash
python main.py
```

### Test Ollama
```bash
python test_ollama.py
```

### Check Packages
```bash
pip list | grep -E "(langchain|ollama|speech|pyttsx3)"
```

### Check GPU
```bash
python -c "import torch; print(f'ROCm: {torch.cuda.is_available()}')"
rocm-smi
```

### List Models
```bash
ollama list
```

### View Logs (if errors)
```bash
# Ollama logs
journalctl -u ollama -f

# Or if running in terminal
# Just check terminal output
```

## Tips for Best Experience 🌟

### Voice Mode
- Use in quiet environment
- Speak clearly and naturally
- Wait for "Listening..." prompt
- Say "exit" to quit

### Text Mode
- Type complete questions
- Can switch to voice mode by typing "voice"
- Type "exit" to quit

### Performance
- Close other heavy applications
- Use smaller models (7B) if RAM limited
- Reduce num_ctx in main.py if needed

## Next Steps After Working ✨

Once everything works:

1. **Integrate Real Dataset**
   - Update DATASET_PATH in main.py
   - Modify load_dataset() method
   - Test with real data

2. **Customize System Prompt**
   - Edit system_prompt in main.py (lines 292-330)
   - Add domain-specific knowledge
   - Adjust tone and style

3. **Add More Tools**
   - Create new tool functions
   - Add to tools list
   - Update system prompt to mention new tools

4. **Deploy for Farmers**
   - Create desktop shortcut
   - Add startup script
   - Create user manual

## Support 📞

If you encounter issues:

1. Check **PROJECT_SUMMARY.md** for overview
2. Read **SETUP.md** for detailed setup
3. Review **ARCHITECTURE.md** for technical details
4. Check **README.md** for usage guide

## Status Checklist ✅

- [ ] Ollama installed
- [ ] Model pulled
- [ ] MODEL_NAME updated in main.py
- [ ] test_ollama.py runs successfully
- [ ] main.py starts without errors
- [ ] Can ask questions and get responses
- [ ] Voice mode works (optional)
- [ ] Ready for real dataset integration

---

**When all boxes are checked, your system is fully operational! 🎉**

**Time to completion**: 10-15 minutes
**Difficulty**: Easy (following commands)
**Result**: Fully functional agricultural AI assistant!
