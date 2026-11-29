#!/usr/bin/env python3
# paths.py — resolver binary + path cross-platform (Linux / macOS / Windows).
# Urutan cari ffmpeg/ffprobe:
#   1) folder "bin/" di sebelah app (bundle PyInstaller / portable)
#   2) PATH sistem
#   3) lokasi khas per-OS
# Nol hardcode path. Nol shell=True.

import os
import sys
import shutil
from pathlib import Path


def app_dir() -> Path:
    """Folder aplikasi (tempat exe/script berada)."""
    if getattr(sys, "frozen", False):
        # PyInstaller onefile → folder exe; onedir → juga folder exe
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def resource_dir() -> Path:
    """Folder resource bundel (PyInstaller _MEIPASS kalau ada)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return app_dir()


def _exe(name: str) -> str:
    return name + ".exe" if os.name == "nt" else name


def find_binary(name: str) -> str:
    """Cari ffmpeg/ffprobe. Balikin path absolut atau nama (biar PATH yg cari)."""
    fname = _exe(name)

    # 1) bundel: bin/ di sebelah app, lalu _MEIPASS
    for base in (app_dir() / "bin", resource_dir() / "bin", app_dir()):
        cand = base / fname
        if cand.exists():
            return str(cand)

    # 2) PATH
    found = shutil.which(name)
    if found:
        return found

    # 3) lokasi khas per OS
    guesses = []
    if os.name == "nt":
        for base in ("C:/ffmpeg/bin", "C:/Program Files/ffmpeg/bin"):
            guesses.append(base + "/" + fname)
    else:
        guesses += [
            "/usr/bin/" + name,
            "/usr/local/bin/" + name,
            "/opt/homebrew/bin/" + name,   # macOS Apple Silicon
        ]
    for g in guesses:
        if Path(g).exists():
            return g

    # fallback: balikin nama telanjang (biar error-nya jelas dari subprocess)
    return name


def no_window_kwargs() -> dict:
    """Flag subprocess biar nol ada jendela console nongol di Windows."""
    if os.name == "nt":
        si = None
        try:
            import subprocess
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = 0  # SW_HIDE
        except Exception:
            si = None
        return dict(
            creationflags=getattr(__import__("subprocess"), "CREATE_NO_WINDOW", 0x08000000),
            startupinfo=si,
        )
    return {}


def open_path(path: str):
    """Buka file/folder pakai aplikasi default OS (nol blocking)."""
    import subprocess
    p = str(path)
    if os.name == "nt":
        os.startfile(p)  # noqa
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


FFMPEG = find_binary("ffmpeg")
FFPROBE = find_binary("ffprobe")
