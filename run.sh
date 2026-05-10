#!/bin/bash
# Convenience script to run the agricultural advisory system via Docker Compose

set -e

SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)

echo "=========================================="
echo "Farm EZ - Run"
echo "=========================================="
echo ""

if ! command -v docker >/dev/null 2>&1; then
	echo "Docker is not installed or not in PATH. Run setup.sh first."
	exit 1
fi

if ! docker info >/dev/null 2>&1; then
	echo "Docker daemon is not running. Start it, then rerun this script."
	exit 1
fi

if command -v docker-compose >/dev/null 2>&1; then
	COMPOSE_CMD="docker-compose"
else
	COMPOSE_CMD="docker compose"
fi

echo "Building and starting containers..."
${COMPOSE_CMD} up --build -d

GPU_MEM_GB=""

if command -v nvidia-smi >/dev/null 2>&1; then
	GPU_MEM_GB=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | awk 'BEGIN{max=0} {if ($1>max) max=$1} END{if (max>0) printf "%.0f", max/1024}')
fi

if [[ -z "${GPU_MEM_GB}" ]] && command -v rocm-smi >/dev/null 2>&1; then
	GPU_MEM_GB=$(rocm-smi --showmeminfo vram 2>/dev/null | awk '/VRAM Total/ {gsub("[^0-9]","",$4); if ($4>max) max=$4} END{if (max>0) printf "%.0f", max/1024/1024}')
fi

MODEL_NAME="qwen3.5-4b"
if [[ -n "${GPU_MEM_GB}" ]]; then
	if [[ "${GPU_MEM_GB}" -gt 14 ]]; then
		MODEL_NAME="gpt-oss:20b"
	elif [[ "${GPU_MEM_GB}" -gt 8 ]]; then
		MODEL_NAME="qwen3.5:9b"
	else
		MODEL_NAME="qwen3.5-4b"
	fi
fi

echo "Selected model: ${MODEL_NAME}"
if ! command -v ollama >/dev/null 2>&1; then
	echo "Ollama is not installed or not in PATH. Install Ollama, then rerun this script."
	exit 1
fi

echo "Pulling model from Ollama..."
ollama pull "${MODEL_NAME}"

python - <<PY
from pathlib import Path
import re

model = "${MODEL_NAME}"
path = Path("${SCRIPT_DIR}") / "main.py"
text = path.read_text(encoding="utf-8")

pattern = re.compile(r"^MODEL_NAME\s*=\s*\"([^\"]*)\"\s*(#.*)?$", re.MULTILINE)
match = pattern.search(text)
if not match:
	raise SystemExit("MODEL_NAME not found in main.py")

current = match.group(1)
if current == model:
	print(f"MODEL_NAME already set to {model}; no change needed.")
	raise SystemExit(0)

replacement = f"MODEL_NAME = \"{model}\"  # Local Ollama model"
new_text = pattern.sub(replacement, text, count=1)
path.write_text(new_text, encoding="utf-8")
print(f"Updated MODEL_NAME from {current} to {model}.")
PY

echo ""
echo "Flask app is starting. Access it at:"
echo "  http://localhost:5000"

