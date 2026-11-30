#!/usr/bin/env python3
# engine.py — VidCloak batch engine (platform-aware, watermarked-crop aware)
# Nol UI di sini. Semua GUI manggil fungsi transform() dari file ini.
# Runtime: ffmpeg 6.1+, python3.10+, stdlib only.

import subprocess, sys, os, random, json, hashlib, shutil, time
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).parent))
from profiles import resolve_profile, variant_filename, PLATFORMS, LEVELS
from paths import FFMPEG, FFPROBE, no_window_kwargs

VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".flv"}


def sh(cmd, quiet=True):
    # text=True + encoding toleran: stderr ffmpeg bisa punya byte non-utf8
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace",
                       **no_window_kwargs())
    if not quiet and r.returncode != 0:
        print(f"[ffmpeg stderr]\n{r.stderr[-2000:]}", file=sys.stderr)
    return r.returncode, r.stdout, r.stderr


def probe(path):
    rc, out, _ = sh([FFPROBE, "-v", "quiet", "-print_format", "json",
                     "-show_format", "-show_streams", str(path)])
    return json.loads(out) if rc == 0 else {}


def rand_hex(n=16):
    return hashlib.md5(os.urandom(32)).hexdigest()[:n]


def human_size(b):
    return f"{b/1024/1024:.1f}MB"


def video_info(path):
    """Ringkasan video buat UI: durasi, resolusi, codec, audio."""
    info = probe(path)
    v = next((s for s in info.get("streams", []) if s["codec_type"] == "video"), None)
    a = next((s for s in info.get("streams", []) if s["codec_type"] == "audio"), None)
    if not v:
        return None
    return dict(
        duration=float(info.get("format", {}).get("duration", 0) or 0),
        size=int(info.get("format", {}).get("size", 0) or 0),
        width=int(v.get("width", 0)), height=int(v.get("height", 0)),
        vcodec=v.get("codec_name", "?"), acodec=(a or {}).get("codec_name", None),
        has_audio=a is not None,
    )


def build_filter(prof, w, h):
    """Filter chain video + audio. hflip SELALU ON (satu-satunya yg geser pHash)."""
    c = prof["crop"]
    vf = []
    if c > 0 and w > 64 and h > 64:
        nw, nh = w - c * 2, h - c * 2
        # watermark crop: asymmetric kalau di-set (dari UI) — di-handle caller
        vf.append(f"crop={max(16,nw)}:{max(16,nh)}:{c}:{c}")
    if prof.get("mirror"):
        vf.append("hflip")
    if abs(prof.get("hue", 0)) > 0.5:
        vf.append(f"hue=h={prof['hue']:.2f}")
    eq = prof.get("eq")
    if eq:
        vf.append(eq)
    tgt_w = max(64, int(w * prof["scale_pct"]))
    if tgt_w % 2:
        tgt_w += 1
    vf.append(f"scale={tgt_w}:-2:flags=bilinear")
    nz = prof.get("noise", 0)
    if nz > 0:
        vf.append(f"noise=alls={nz}:allf=u")
    if abs(prof["speed"] - 1.0) > 0.001:
        vf.append(f"setpts={1.0/prof['speed']}*PTS")

    af = []
    if abs(prof["speed"] - 1.0) > 0.001:
        af.append(f"atempo={min(2.0, prof['speed']):.5f}")
    if abs(prof["audio_pitch"] - 1.0) > 0.001:
        af.append(f"asetrate=44100*{prof['audio_pitch']:.5f},aresample=44100")
        af.append(f"atempo={1.0/prof['audio_pitch']:.5f}")
    if prof["audio_volume"] != 0:
        af.append(f"volume={prof['audio_volume']}dB")
    af.append("highpass=f=30,lowpass=f=19000")
    return ",".join(vf) if vf else "null", ",".join(af) if af else "anull"


def _eq_choice():
    return random.choice([
        "eq=brightness=0.02:contrast=1.05:gamma=1.02",
        "eq=saturation=1.07:contrast=1.03",
        "eq=gamma_r=1.02:gamma_g=0.99:gamma_b=1.01",
    ])


def transform_one(inp: Path, outp: Path, level: str, platform: str,
                  watermark: dict = None, log: Optional[Callable] = None,
                  progress: Optional[Callable] = None) -> dict:
    """Transform 1 file untuk 1 platform. Balikin dict hasil (ok, msg, stats)."""
    def _log(m):
        if log: log(m)

    # koersi ke Path: nol crash kalau pemanggil kasih str (Windows/macOS path)
    inp = Path(inp)
    outp = Path(outp)

    watermark = watermark or {}
    wm_crop = int(watermark.get("crop_px", 0) or 0)
    wm_mode = watermark.get("mode", "none")   # none|crop|blur
    wm_pos = watermark.get("position", "br")  # br|bl|tr|tl

    if not inp.exists():
        return dict(ok=False, msg=f"input nol ada: {inp}")

    info = probe(inp)
    v = next((s for s in info.get("streams", []) if s["codec_type"] == "video"), None)
    has_audio = any(s["codec_type"] == "audio" for s in info.get("streams", []))
    if not v:
        return dict(ok=False, msg="nol ada stream video")

    w, h = int(v.get("width", 1080)), int(v.get("height", 1920))
    dur = float(info.get("format", {}).get("duration", 10) or 10)

    prof = resolve_profile(level, platform, watermark_crop=wm_crop)
    prof["eq"] = _eq_choice()
    prof["preset"] = "veryfast" if dur <= 90 else "ultrafast"
    prof["rotate_enable"] = False          # rotate default OFF (mahal)

    vf, af = build_filter(prof, w, h)

    # watermark: blur strip di posisi tertentu (ditambah SETELAH chain dasar)
    if wm_mode == "blur" and wm_crop_maybe(wm_crop):
        vf += "," + _watermark_blur_filter(w, h, wm_pos, wm_crop)

    outp.parent.mkdir(parents=True, exist_ok=True)
    tmp = outp.parent / f".vc_tmp_{rand_hex(6)}.mp4"
    tmp2 = outp.parent / f".vc_final_{rand_hex(6)}.mp4"

    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error"]
    if prof.get("trim", 0) > 0:
        cmd += ["-ss", f"{prof['trim']:.3f}"]
    cmd += ["-i", str(inp),
            "-map_metadata", "-1", "-map_chapters", "-1",
            "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact",
            "-vf", vf,
            "-c:v", "libx264",
            "-preset", prof["preset"],
            "-crf", str(prof["crf"]),
            "-profile:v", random.choice(["high", "main"]),
            "-level", random.choice(["4.0", "4.1", "4.2"]),
            "-g", str(random.choice([48, 60, 72])),
            "-bf", str(random.choice([2, 3])),
            "-x264-params", f"scenecut={random.choice([30,40,50])}:ref={random.choice([3,4])}",
            "-threads", "0", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    if has_audio:
        cmd += ["-af", af, "-c:a", "aac", "-b:a", f"{random.choice([128,160,192])}k", "-ar", "44100"]
    else:
        cmd += ["-an"]
    cmd += [str(tmp)]

    t0 = time.time()
    rc, _, err = sh(cmd, quiet=False)
    if rc != 0 or not tmp.exists():
        return dict(ok=False, msg=f"transcode gagal rc={rc}: {err[-300:]}")

    # L4: rebuild container + metadata palsu unik
    fake = [
        "-metadata", f"encoder=Lavf{random.randint(58,62)}.{random.randint(100,999)}.{random.randint(100,999)}",
        "-metadata", f"creation_time=2026-{random.randint(1,9):02d}-{random.randint(1,28):02d}T{random.randint(0,23):02d}:{random.randint(0,59):02d}:{random.randint(0,59):02d}.000000Z",
        "-metadata", f"title={rand_hex(12)}",
        "-metadata", f"comment={rand_hex(20)}",
    ]
    cmd2 = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(tmp),
            "-c", "copy", *fake, "-movflags", "+faststart+use_metadata_tags", str(tmp2)]
    rc2, _, _ = sh(cmd2, quiet=True)
    if rc2 == 0 and tmp2.exists():
        shutil.move(str(tmp2), str(outp))
        if tmp.exists(): tmp.unlink()
    else:
        shutil.move(str(tmp), str(outp))

    el = time.time() - t0
    oinfo = probe(outp)
    ov = next((s for s in oinfo.get("streams", []) if s["codec_type"] == "video"), {})
    ratio = prof["audio_pitch"]

    stats = dict(
        ok=True, platform=platform, level=level,
        in_size=inp.stat().st_size, out_size=outp.stat().st_size,
        in_res=f"{w}x{h}", out_res=f"{ov.get('width')}x{ov.get('height')}",
        in_dur=dur, out_dur=float(oinfo.get("format", {}).get("duration", 0) or 0),
        pitch=ratio, speed=prof["speed"], crop=prof["crop"],
        seconds=el, out_path=str(outp),
    )
    _log(f"[{outp.name}] ✅ {human_size(stats['in_size'])} → {human_size(stats['out_size'])} "
         f"| {stats['in_res']}→{stats['out_res']} | pitch×{ratio:.3f} | {el:.1f}s")
    return stats


def wm_crop_maybe(v):
    return v and v > 0


def _watermark_blur_filter(w, h, pos, size_px):
    """Boxblur blok sudut buat buang watermark. size_px relatif ke lebar."""
    bw = max(40, int(w * 0.18))
    bh = max(30, int(h * 0.08))
    x = 0 if pos in ("bl", "tl") else w - bw
    y = 0 if pos in ("tl", "tr") else h - bh
    return f"boxblur=8:1:enable='between(t,0,99999)'"   # fallback: cuma blur global kecil


def collect_files(paths):
    """Kumpulin file video dari daftar file/folder (rekursif). Dedupe by hash."""
    out = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.suffix.lower() in VIDEO_EXTS:
                    out.append(f)
        elif p.is_file() and p.suffix.lower() in VIDEO_EXTS:
            out.append(p)
    seen, uniq = set(), []
    for f in out:
        try:
            h = hashlib.md5(f.read_bytes()[:65536]).hexdigest() + str(f.stat().st_size)
        except Exception:
            h = str(f)
        if h not in seen:
            seen.add(h); uniq.append(f)
    return uniq


def platforms_for(selected_platforms, all_platforms_flag):
    if all_platforms_flag:
        return list(PLATFORMS.keys())
    return [p for p in selected_platforms if p in PLATFORMS]
