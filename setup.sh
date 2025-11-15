#!/bin/bash
# Quick Setup Script for Agricultural Advisory System

echo "=========================================="
echo "Agricultural Advisory System - Setup"
echo "=========================================="
echo ""

# Check if running on Fedora/RHEL-based system
if [ -f /etc/redhat-release ]; then
    echo "📦 Installing system dependencies (Fedora/RHEL)..."
    sudo dnf install -y portaudio-devel python3-pyaudio flac espeak-ng alsa-utils
elif [ -f /etc/debian_version ]; then
    echo "📦 Installing system dependencies (Debian/Ubuntu)..."
    sudo apt-get update
    sudo apt-get install -y portaudio19-dev python3-pyaudio espeak ffmpeg flac alsa-utils
else
    echo "⚠️  Unknown Linux distribution. Please install audio dependencies manually."
    echo "    See SETUP.md for details."
fi

echo ""
echo "🐍 Installing Python packages..."
pip install -r requirements.txt

echo ""
echo "✅ Setup complete!"
echo ""
echo "Next steps:"
echo "1. Install Ollama: curl -fsSL https://ollama.ai/install.sh | sh"
echo "2. Pull a model: ollama pull llama2:13b"
echo "3. Update MODEL_NAME in main.py if not using gpt-oss:20b"
echo "4. Run: python main.py"
echo ""
