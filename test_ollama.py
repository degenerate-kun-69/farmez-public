#!/usr/bin/env python3
"""
Quick test script to verify Ollama connection and model availability
"""

import requests
import json

OLLAMA_BASE_URL = "http://127.0.0.1:11434"

def test_ollama_connection():
    """Test if Ollama server is running and responsive"""
    print("Testing Ollama connection...")
    
    try:
        response = requests.get(f"{OLLAMA_BASE_URL}/api/tags")
        if response.status_code == 200:
            print("✓ Ollama server is running")
            models = response.json().get('models', [])
            print(f"\nAvailable models ({len(models)}):")
            for model in models:
                print(f"  - {model.get('name', 'Unknown')}")
            return True
        else:
            print(f"✗ Ollama server returned status code: {response.status_code}")
            return False
    except requests.exceptions.ConnectionError:
        print("✗ Cannot connect to Ollama server")
        print(f"  Make sure Ollama is running on {OLLAMA_BASE_URL}")
        return False
    except Exception as e:
        print(f"✗ Error: {e}")
        return False

def test_model_generation(model_name="gpt-oss:20b"):
    """Test if the model can generate a response"""
    print(f"\nTesting model '{model_name}' generation...")
    
    try:
        payload = {
            "model": model_name,
            "prompt": "Hello! Please respond with a brief greeting.",
            "stream": False
        }
        
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json=payload,
            timeout=60
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✓ Model response: {result.get('response', 'No response')}")
            return True
        else:
            print(f"✗ Generation failed with status code: {response.status_code}")
            print(f"  Response: {response.text}")
            return False
            
    except requests.exceptions.Timeout:
        print("✗ Request timed out (model may be loading)")
        return False
    except Exception as e:
        print(f"✗ Error: {e}")
        return False

if __name__ == "__main__":
    print("="*70)
    print("Ollama Connection Test")
    print("="*70)
    
    if test_ollama_connection():
        print("\nAttempting to test model generation...")
        print("(This may take a while if the model needs to be loaded)")
        test_model_generation()
    
    print("\n" + "="*70)
    print("Test complete!")
