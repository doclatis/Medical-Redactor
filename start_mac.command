#!/bin/bash
# Medical Redactor - macOS launcher
# Sets up a virtual environment on first run, then starts the app.
set -e
cd "$(dirname "$0")"
echo "=== Medical Redactor (macOS) ==="

PY=$(command -v python3 || true)
[ -z "$PY" ] && { echo "ERROR: python3 not found. Install Python 3.10+ from python.org"; exit 1; }
echo "Python: $($PY --version)"

if [ ! -d ".venv" ]; then
  echo
  echo ">>> First run: creating virtual environment (a few minutes, ~2 GB download)"
  "$PY" -m venv .venv
  ./.venv/bin/pip install --upgrade pip -q
  echo ">>> Installing dependencies..."
  ./.venv/bin/pip install -q -r requirements.txt
  echo ">>> Pinning torch below 2.16 (2.16 removed torch.jit.script, which breaks GLiNER)"
  ./.venv/bin/pip install -q "torch<2.16" "transformers>=4.42,<5"
else
  echo "Virtual environment found."
fi

echo
echo ">>> Verifying the AI layer actually imports (not just that it is installed)"
if ./.venv/bin/python -c "from gliner import GLiNER" 2>/dev/null; then
  echo "    OK - GLiNER imports. The AI detection layer will run."
else
  echo "    *** WARNING: GLiNER does NOT import. ***"
  echo "    The app will still start but will run regex-only, which does NOT"
  echo "    catch patient names. Do not export real documents in this state."
  echo
  read -p "    Continue anyway? [y/N] " a; [ "$a" = "y" ] || exit 1
fi

if command -v tesseract >/dev/null 2>&1; then
  echo ">>> Tesseract: $(tesseract --version 2>&1 | head -1)"
  tesseract --list-langs 2>/dev/null | grep -q '^ita' && echo "    Italian data: present" || echo "    Italian data: MISSING (needed later for OCR of scans)"
else
  echo ">>> Tesseract: not installed (only needed later for OCR of scanned PDFs)"
fi

echo
echo ">>> Starting. The app opens in your browser. Press Ctrl+C here to stop."
echo
exec ./.venv/bin/streamlit run src/main.py
