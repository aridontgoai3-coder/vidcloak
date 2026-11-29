# -*- mode: python ; coding: utf-8 -*-
# vidcloak.spec — PyInstaller build config buat VidCloak (Windows & Linux)
# Build: pyinstaller --clean --noconfirm vidcloak.spec
#
# Hasil: dist/VidCloak.exe (Windows, onefile) / dist/VidCloak (Linux)
# ffmpeg/ffprobe/ffplay di-bundle dari folder bin/ kalau ada.
# Kalau bin/ kosong → app pakai ffmpeg dari PATH sistem.

import os
from pathlib import Path

HERE = Path(SPECPATH)

# --- kumpulin ffmpeg binari kalau ada di bin/ ---
bin_dir = HERE / "bin"
extra_bins = []
for name in ("ffmpeg", "ffprobe", "ffplay"):
    for cand in (bin_dir / name, bin_dir / (name + ".exe")):
        if cand.exists():
            # (src, dest_folder_di_bundle)
            extra_bins.append((str(cand), "bin"))

# --- customtkinter punya asset tema (.json) yang WAJIB kebawa ---
from PyInstaller.utils.hooks import collect_data_files, collect_submodules
datas = collect_data_files("customtkinter")
hidden = collect_submodules("customtkinter")

a = Analysis(
    ["app.py"],
    pathex=[str(HERE), str(HERE / "core")],
    binaries=extra_bins,
    datas=datas,
    hiddenimports=hidden + ["PIL._tkinter_finder"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["scipy", "matplotlib", "pandas", "playwright", "pygame"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="VidCloak",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                 # UPX sering bikin AV false-positive — matikan
    console=False,             # nol jendela hitam di Windows
    disable_windowed_traceback=False,
    onefile=True,
)
