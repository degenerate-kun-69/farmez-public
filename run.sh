#!/bin/bash
# Convenience script to run the agricultural advisory system

echo "🌾 Starting Agricultural Advisory System..."
echo ""

# Activate virtual environment if not already activated
if [[ -z "$VIRTUAL_ENV" ]]; then
    echo "Activating virtual environment..."
    source .env/bin/activate
fi

# Run the main application
python main.py
