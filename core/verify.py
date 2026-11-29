#!/usr/bin/env python3
# verify.py — jalanin fingerprint_v2.py (dHash+pHash+audio RMS) buat cek hasil.
# Cross-platform: nol shell, nol window console di Windows.
import subprocess, sys, re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from paths import no_window_kwargs

SCRIPT = Path(__file__).parent / "fingerprint_v2.py"


def verify_pair(original: Path, transformed: Path, log=None):
    cmd = [sys.executable, str(SCRIPT), str(original), str(transformed)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300,
                           **no_window_kwargs())
        out = (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return dict(ok=False, msg=str(e))

    def g(pat, default=0.0):
        m = re.search(pat, out)
        return float(m.group(1)) if m else default

    dhash = g(r"dHash Hamming:.*\(([\d.]+)%\)")
    phash = g(r"pHash Hamming:.*\(([\d.]+)%\)")
    audio = g(r"Hamming: \d+/\d+ \(([\d.]+)%\)")
    lolos = re.search(r"LAYER LOLOS \((\d+)\)", out)
    layers = int(lolos.group(1)) if lolos else 0
    ok = layers >= 3

    if log:
        log(f"  verify: pHash {phash:.1f}% | audio {audio:.1f}% | {layers}/5 layer "
            f"{'OK' if ok else 'WARN'}")
    return dict(ok=ok, phash=phash, dhash=dhash, audio=audio, layers=layers, raw=out[-1500:])
