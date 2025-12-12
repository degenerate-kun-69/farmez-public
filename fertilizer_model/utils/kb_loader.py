# utils/kb_loader.py
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def load_json(path_relative):
    p = ROOT / path_relative
    with open(p, 'r', encoding='utf-8') as f:
        return json.load(f)

def load_crop_kb():
    return load_json('data/crop_requirements.json')

def load_fertilizer_kb():
    return load_json('data/fertilizer_composition.json')
