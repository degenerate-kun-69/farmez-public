#!/bin/sh
set -e

# Default Ollama base URL to the host machine (Docker Desktop) or host gateway.
if [ -z "${OLLAMA_BASE_URL}" ]; then
  export OLLAMA_BASE_URL="http://host.docker.internal:11434"
fi

install_torch_cuda() {
  python -m pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cu126
}

install_torch_rocm() {
  python -m pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/rocm7.2
}

install_torch_cpu() {
  python -m pip install --no-cache-dir torch torchvision
}

if command -v nvidia-smi >/dev/null 2>&1; then
  if nvidia-smi >/dev/null 2>&1; then
    echo "Detected NVIDIA GPU: installing CUDA torch..."
    install_torch_cuda
  else
    echo "nvidia-smi failed: falling back to ROCm/CPU detection."
  fi
fi

if ! python -c "import torch" >/dev/null 2>&1; then
  if command -v rocm-smi >/dev/null 2>&1; then
    if rocm-smi >/dev/null 2>&1; then
      echo "Detected ROCm GPU: installing ROCm torch..."
      install_torch_rocm
    else
      echo "rocm-smi failed: installing CPU torch."
      install_torch_cpu
    fi
  else
    echo "No GPU detected: installing CPU torch."
    install_torch_cpu
  fi
fi

exec "$@"
