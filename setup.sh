#!/bin/bash
# Quick Setup Script for Farm EZ on linux

echo "=========================================="
echo "Farm EZ - Setup"
echo "=========================================="
echo ""

echo " Installing dependencies.........."
set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

info()    { echo -e "${BLUE}[INFO]${NC} $*"; }
ok()      { echo -e "${GREEN}[ OK ]${NC} $*"; }
warn()    { echo -e "${YELLOW}[WARN]${NC} $*"; }
error()   { echo -e "${RED}[ERR ]${NC} $*" >&2; }
die()     { error "$*"; exit 1; }

# -- Detect distro ------------------------------------------------------------------
detect_distro() {
    if [[ -f /etc/os-release ]]; then
        # shellcheck disable = SC1091
        . /etc/os-release
        echo "${ID:-unknown}"
    else
        echo "unknown"
    fi
}

DISTRO=$(detect_distro)
info "Detected Distribution: ${DISTRO}"

# -- Install dependencies ------------------------------------------------------------------
install_deps(){
    case "${DISTRO}" in
        arch|cachyos|endeavouros|manjaro)
            info " Installing Arch-based dependencies......."
            packages=(
                alsa-utils
                curl
                docker
                docker-compose
                espeak-ng
                ffmpeg
                flac
                ollama
                portaudio
                python-pyaudio
            )
            missing=()
            for pkg in "${packages[@]}"; do
                if ! pacman -Qi "${pkg}" >/dev/null 2>&1; then
                    missing+=("${pkg}")
                fi
            done
            if [[ ${#missing[@]} -gt 0 ]]; then
                sudo pacman -Syu --needed --noconfirm "${missing[@]}"
            else
                ok "All Arch packages already installed"
            fi
            ;;
        debian|ubuntu|linuxmint|pop)
            info " Installing Debian-based dependencies........"
            packages=(
                alsa-utils
                ca-certificates
                curl
                docker.io
                docker-compose-plugin
                espeak
                ffmpeg
                flac
                portaudio19-dev
                python3-pyaudio
            )
            missing=()
            for pkg in "${packages[@]}"; do
                if ! dpkg -s "${pkg}" >/dev/null 2>&1; then
                    missing+=("${pkg}")
                fi
            done
            if [[ ${#missing[@]} -gt 0 ]]; then
                sudo apt-get update -qq
                sudo apt-get install -y "${missing[@]}"
            else
                ok "All Debian packages already installed"
            fi
            ;;
        fedora|nobara)
            info " Installing Fedora-based dependencies......."
            packages=(
                alsa-utils
                curl
                espeak-ng
                flac
                ollama
                portaudio-devel
                python3-pyaudio
            )

            if ! rpm -q ffmpeg-free >/dev/null 2>&1; then
                packages+=(ffmpeg-free)
            else
                ok "ffmpeg-free already installed"
            fi

            if ! rpm -q docker-desktop >/dev/null 2>&1; then
                packages+=(docker docker-compose)
            else
                warn "docker-desktop detected; skipping docker and docker-compose"
            fi
            missing=()
            for pkg in "${packages[@]}"; do
                if ! rpm -q "${pkg}" >/dev/null 2>&1; then
                    missing+=("${pkg}")
                fi
            done
            if [[ ${#missing[@]} -gt 0 ]]; then
                sudo dnf in -y "${missing[@]}"
            else
                ok "All Fedora packages already installed"
            fi
            ;;
        *)
            warn "Unknown distribution '${DISTRO}'. Skipping automatic dependency installation."
            warn "Please install the required packages manually before continuing"
            warn "See README.md for packages to install"
            read -rp "Continue anyway? [y/N] " ans
            [[ "${ans,,}" == "y" ]] || exit 0
            ;;
    esac

    if ! command -v ollama >/dev/null 2>&1; then
        info " Installing Ollama via official script......."
        curl -fsSL https://ollama.ai/install.sh | sh
    fi

    if command -v systemctl >/dev/null 2>&1; then
        info " Enabling Docker service......."
        sudo systemctl enable --now docker
    fi

    if command -v docker >/dev/null 2>&1; then
        if ! getent group docker >/dev/null 2>&1; then
            sudo groupadd docker
        fi
        info " Adding ${USER} to docker group......."
        sudo usermod -aG docker "${USER}"
        warn "Please log out and back in for docker group changes to take effect"
    fi

    ok "Dependencies installed"
    
}

install_deps

echo "Ge tout"