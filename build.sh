#!/usr/bin/env bash
# build.sh — bangun VidCloak standalone buat Linux/macOS
# Pakai: bash build.sh
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
echo "[1/4] venv build ..."
"$PY" -m venv .buildvenv
# shellcheck disable=SC1091
source .buildvenv/bin/activate

echo "[2/4] install dependency ..."
pip install -q --upgrade pip
pip install -q -r requirements.txt pyinstaller

echo "[3/4] cek ffmpeg bin/ ..."
if [ ! -f bin/ffmpeg ]; then
  echo "    bin/ffmpeg nol ada — bundle pakai ffmpeg PATH (hasil exe butuh ffmpeg terpasang)"
fi

echo "[4/4] build ..."
pyinstaller --clean --noconfirm vidcloak.spec
echo
echo "SELESAI → dist/VidCloak"
ls -lh dist/ 2>/dev/null || true
