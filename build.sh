#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# SysBuddy — Build Script
# Run this on the TARGET platform (Windows → .exe, Linux → binary, Mac → app)
# ─────────────────────────────────────────────────────────────────────────────

set -e

echo ""
echo "==================================================="
echo "  SysBuddy — Building Standalone Executable"
echo "==================================================="
echo ""

# Detect Python
if command -v python3 &>/dev/null; then PY=python3
elif command -v python &>/dev/null; then PY=python
else echo "ERROR: Python 3 not found."; exit 1; fi

echo "→ Python: $($PY --version)"
echo ""

# Install deps
echo "→ Installing dependencies..."
$PY -m pip install --upgrade pip -q
$PY -m pip install psutil customtkinter thefuzz python-Levenshtein pyinstaller -q
echo "  Done."
echo ""

# Build
echo "→ Building with PyInstaller (one-file mode)..."
echo "  This takes 1–2 minutes — please wait."
echo ""

$PY -m PyInstaller \
    --onefile \
    --windowed \
    --name "SysBuddy" \
    --hidden-import psutil \
    --hidden-import customtkinter \
    --hidden-import thefuzz \
    --hidden-import thefuzz.fuzz \
    --hidden-import Levenshtein \
    --collect-all customtkinter \
    sysbuddy_gui.py

echo ""
echo "==================================================="
echo "  ✓ Build complete!"
echo ""
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "win32" ]]; then
    echo "  Output: dist\\SysBuddy.exe"
    echo "  → Send this .exe to anyone running Windows."
    echo "    They just double-click it. No Python needed."
elif [[ "$OSTYPE" == "darwin"* ]]; then
    echo "  Output: dist/SysBuddy"
    echo "  → Send this binary to any Mac user."
    echo "    They may need: chmod +x SysBuddy && ./SysBuddy"
else
    echo "  Output: dist/SysBuddy"
    echo "  → Send to any Linux machine. Run: ./SysBuddy"
fi
echo "==================================================="
echo ""
