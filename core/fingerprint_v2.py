#!/usr/bin/env python3
# fingerprint_v2.py — Alat ukur PERBAIKAN: dHash+pHash proper + audio robust
# Fix: (1) hash 64-bit proper per frame + mode (2) audio ekstrak ke file unik (3) tambah ghash
#
# Pakai: python3 fingerprint_v2.py original.mp4 transformed.mp4

import subprocess, sys, json, hashlib, os, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from paths import FFMPEG, FFPROBE, no_window_kwargs

def sh(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", **no_window_kwargs())
    return r.returncode, r.stdout, r.stderr
def probe(p):
    rc, out, _ = sh([FFPROBE, "-v","quiet","-print_format","json","-show_format","-show_streams", p])
    return json.loads(out) if rc == 0 else {}

def frames(p, n=10):
    info = probe(p)
    dur = float(info.get("format", {}).get("duration", 10))
    d = Path(tempfile.mkdtemp(prefix="fp_"))
    out_paths = []
    for i in range(n):
        t = dur * (i + 1) / (n + 1)
        o = d / f"f{i:02d}.png"
        sh([FFMPEG, "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", p,
            "-frames:v", "1", str(o)])  # KEEP full res — jangan resize di ffmpeg
        if o.exists(): out_paths.append(str(o))
    return out_paths

def dhash(im):
    """Difference hash 64-bit — sensitif ke perubahan halus."""
    import numpy as np
    from PIL import Image
    g = np.asarray(im.convert("L").resize((9, 8), Image.LANCZOS), dtype=int)
    diff = g[:, 1:] > g[:, :-1]
    return "".join("1" if x else "0" for x in diff.flatten())

def phash(im):
    """DCT-based pHash 64-bit (pHash proper)."""
    import numpy as np
    from PIL import Image
    g = np.asarray(im.convert("L").resize((32, 32), Image.LANCZOS), dtype=float)
    dct = _dct2(g)
    low = dct[:8, :8].flatten()
    med = np.median(low[1:])  # skip DC
    return "".join("1" if x > med else "0" for x in low)

def _dct2(a):
    """2D DCT via scipy kalau ada, else numpy matmul."""
    import numpy as np
    try:
        from scipy.fftpack import dct
        return dct(dct(a.T, norm="ortho").T, norm="ortho")
    except ImportError:
        N, M = a.shape
        # matrix method
        n, m = np.arange(N), np.arange(M)
        C = np.cos(np.pi * (2*n[:, None] + 1) * n[None, :] / (2*N))
        C2 = np.cos(np.pi * (2*m[:, None] + 1) * m[None, :] / (2*M))
        return C.T @ a @ C2

def hamming(a, b):
    return sum(1 for x, y in zip(a, b) if x != y)

def vhash_frames(p, n=10):
    """Balikin list (dH, pH) per frame."""
    import numpy as np
    from PIL import Image
    out = []
    for fp in frames(p, n):
        try:
            im = Image.open(fp)
            out.append((dhash(im), phash(im)))
        except Exception as e:
            continue
    return out

def audio_bits(p):
    """Ekstrak audio → RMS envelope bits, path unik per file."""
    info = probe(p)
    if not any(s["codec_type"] == "audio" for s in info.get("streams", [])):
        return None
    fd, raw = tempfile.mkstemp(suffix=".raw", prefix="fp_aud_")
    os.close(fd)
    rc, _, _ = sh([FFMPEG, "-y", "-loglevel", "error", "-i", p, "-vn", "-ac", "1",
                   "-ar", "16000", "-f", "s16le", raw])
    if rc != 0 or not os.path.exists(raw):
        return None
    try:
        import numpy as np
        data = np.fromfile(raw, dtype="<i2").astype(float)
        os.unlink(raw)
        if len(data) < 1600: return None
        chunk = 8000  # 0.5s
        n = len(data) // chunk
        if n < 2: return None
        rms = np.sqrt((data[:n*chunk].reshape(n, chunk)**2).mean(axis=1))
        med = np.median(rms)
        return "".join("1" if x > med else "0" for x in rms)
    except ImportError:
        return None

def meta(p):
    info = probe(p)
    fmt = info.get("format", {})
    return {
        "dur": round(float(fmt.get("duration", 0)), 3),
        "br": fmt.get("bit_rate", "?"),
        "tags": sorted(fmt.get("tags", {}).keys()),
        "vstreams": [ (s.get("codec_name"), s.get("profile"), s.get("width"), s.get("height"), s.get("r_frame_rate")) for s in info.get("streams",[]) if s["codec_type"]=="video"],
        "astreams": [ (s.get("codec_name"), s.get("sample_rate"), s.get("channels")) for s in info.get("streams",[]) if s["codec_type"]=="audio"],
    }

def main(a, b):
    ma, mb = meta(a), meta(b)
    print("="*64)
    print(f"  FINGERPRINT v2 — {Path(a).name}  vs  {Path(b).name}")
    print("="*64)
    flags = []

    # metadata
    print("\n[1] METADATA")
    print(f"  A dur={ma['dur']}s br={ma['br']} tags={ma['tags']}")
    print(f"  B dur={mb['dur']}s br={mb['br']} tags={mb['tags']}")
    dd = abs(ma['dur'] - mb['dur'])
    if dd > 0.05: flags.append(f"durasi(+{dd:.2f}s)"); print(f"  ✅ durasi beda {dd:.3f}s")
    else: print(f"  ⚠️ durasi mirip ({dd:.3f}s)")
    if ma['tags'] != mb['tags']: flags.append("metadata-tags"); print("  ✅ tag set beda")

    # bitstream
    print("\n[2] BITSTREAM")
    print(f"  A video: {ma['vstreams']}")
    print(f"  B video: {mb['vstreams']}")
    if ma['vstreams'] and mb['vstreams'] and ma['vstreams'] != mb['vstreams']:
        flags.append("bitstream"); print("  ✅ signature beda")

    # pHash/dHash
    print("\n[3] VIDEO PERCEPTUAL HASH (dHash + pHash proper)")
    fa, fb = vhash_frames(a, 10), vhash_frames(b, 10)
    if fa and fb:
        n = min(len(fa), len(fb))
        dh = [hamming(fa[i][0], fb[i][0]) for i in range(n)]
        ph = [hamming(fa[i][1], fb[i][1]) for i in range(n)]
        adh, aph = sum(dh)/n, sum(ph)/n
        print(f"  frames: {n}")
        print(f"  dHash Hamming: {adh:.1f}/64 ({adh/64*100:.1f}%)")
        print(f"  pHash Hamming: {aph:.1f}/64 ({aph/64*100:.1f}%)")
        # verdict: dHash >6 or pHash >6 = beda signifikan
        if adh > 6 or aph > 6:
            flags.append(f"pHash(d={adh:.0f},p={aph:.0f})")
            print("  ✅ perceptual hash BEDA SIGNIFIKAN")
        else:
            print("  ❌ perceptual hash MASIH MIRIP")
    else:
        print("  ⚠️ gagal ekstrak frame")

    # audio
    print("\n[4] AUDIO FINGERPRINT")
    aa, ab_ = audio_bits(a), audio_bits(b)
    print(f"  A audio bits: {len(aa) if aa else 'NOL ADA'}")
    print(f"  B audio bits: {len(ab_) if ab_ else 'NOL ADA'}")
    if aa and ab_:
        n = min(len(aa), len(ab_))
        d = hamming(aa[:n], ab_[:n])
        pct = d/n*100
        print(f"  Hamming: {d}/{n} ({pct:.1f}%)")
        if pct > 10: flags.append(f"audioFP({pct:.0f}%)"); print("  ✅ audio fingerprint BEDA")
        else: print("  ❌ audio fingerprint MASIH MIRIP")

    print("\n" + "="*64)
    print(f"  LAYER LOLOS ({len(flags)}): {flags}")
    if len(flags) >= 3: print("  STATUS: ✅ KEMUNGKINAN BESAR LOLOS DETEKSI")
    elif len(flags) >= 2: print("  STATUS: ⚠️ SEBAGIAN — perlu upgrade")
    else: print("  STATUS: ❌ MASIH KE-DETECT")
    print("="*64)
    return len(flags)

if __name__ == "__main__":
    if len(sys.argv) < 3: print("pakai: python3 fingerprint_v2.py a.mp4 b.mp4"); sys.exit(2)
    sys.exit(0 if main(sys.argv[1], sys.argv[2]) >= 3 else 1)
