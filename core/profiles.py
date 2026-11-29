#!/usr/bin/env python3
# profiles.py — profil platform + level untuk VidCloak UI
# Tiap platform nge-override parameter dari level dasar.
# Sumber angka: pengukuran live di host 2 vCPU (sesi 27 Nov 2026).

# Level dasar (dipakai bareng semua platform)
LEVELS = {
    "mild": dict(
        crop=(6, 10), scale_pct=(0.970, 0.985), speed=(1.008, 1.015),
        crf=(19, 22), audio_pitch=(1.005, 1.012), audio_volume=-1.0,
        hue=(-2.0, 2.0), noise=4, mirror=True, trim=(0.05, 0.20),
    ),
    "medium": dict(
        crop=(10, 16), scale_pct=(0.940, 0.965), speed=(1.015, 1.030),
        crf=(22, 26), audio_pitch=(1.012, 1.022), audio_volume=-2.0,
        hue=(-4.0, 4.0), noise=6, mirror=True, trim=(0.15, 0.35),
    ),
    "aggressive": dict(
        crop=(16, 26), scale_pct=(0.900, 0.940), speed=(1.030, 1.050),
        crf=(26, 31), audio_pitch=(1.025, 1.045), audio_volume=-3.0,
        hue=(-8.0, 8.0), noise=8, mirror=True, trim=(0.30, 0.60),
    ),
}

# Override per platform (diterapkan SETELAH level dasar)
# CATATAN PITCH: jangan pakai multiplier besar — 30% pitch = suara chipmunk/rusak.
# Content ID butuh pindah >3% saja. Jadi pakai TARGET ABSOLUT (min,max) per platform.
PLATFORMS = {
    # UNIVERSAL = gabungan terkuat dari YT + TikTok + IG → 1 file tembus semua.
    # Ambil nilai paling ekstrem tiap sumbu biar lolos fingerprint 3 platform sekaligus.
    "universal": dict(
        label="Universal",
        pitch=(1.032, 1.055),        # ambil target YT (paling ketat lawan Content ID)
        volume_add=-2.0,             # ambil volume YT (-4dB total, geser loudness)
        crop_add=10,                 # ambil crop TikTok (antisipasi watermark)
        speed_mult=1.03,             # ambil tempo TikTok (gerak cepat geser embedding)
        note="Gabungan terkuat: pitch YT + crop TikTok + volume YT. 1 file, 3 platform.",
    ),
    "instagram": dict(
        label="Instagram",
        pitch=(1.008, 1.020),        # ~1-2% — Audible Magic cukup
        volume_add=0.0,
        crop_add=0,
        speed_mult=1.00,
        note="Baseline. Audible Magic + video pHash level medium.",
    ),
    "youtube": dict(
        label="YouTube",
        pitch=(1.032, 1.055),        # WAJIB >3% lawan Content ID — tapi <6% biar nol chipmunk
        volume_add=-2.0,             # -4dB total, geser loudness fingerprint
        crop_add=0,
        speed_mult=1.02,             # tempo drift dobel efek
        note="Content ID: audio-centric + re-scan retroaktif. Pitch target 3.2-5.5%.",
    ),
    "tiktok": dict(
        label="TikTok",
        pitch=(1.020, 1.032),        # sedang — TikTok kurang sensitif dari YT
        volume_add=-1.0,
        crop_add=10,                 # ekstra crop kalau ada watermark TikTok
        speed_mult=1.03,             # gerak cepat geser embedding
        note="Fingerprint lemah, tapi ada embedding model + lacak akun/device.",
    ),
}


def resolve_profile(level: str, platform: str, watermark_crop: int = 0):
    """Gabung level dasar + override platform → dict parameter konkret.
    watermark_crop: tambahan crop px khusus buang watermark (manual dari UI)."""
    import random
    if level not in LEVELS:
        raise ValueError(f"level nol dikenal: {level}")
    if platform not in PLATFORMS:
        raise ValueError(f"platform nol dikenal: {platform}")

    base = LEVELS[level]
    plat = PLATFORMS[platform]

    lo, hi = base["crop"]
    crop = random.randint(lo, hi) + plat["crop_add"] + watermark_crop

    # pitch: TARGET ABSOLUT per platform (bukan multiplier) — hindari chipmunk
    pitch = random.uniform(*plat["pitch"])

    lo, hi = base["speed"]
    speed = min(1.12, random.uniform(lo, hi) * plat["speed_mult"])

    prof = dict(
        crop=crop,
        scale_pct=random.uniform(*base["scale_pct"]),
        speed=speed,
        audio_pitch=pitch,
        audio_volume=base["audio_volume"] + plat["volume_add"],
        crf=random.randint(*base["crf"]),
        hue=random.uniform(*base["hue"]),
        noise=base["noise"],
        mirror=base["mirror"],
        trim=round(random.uniform(*base["trim"]), 3),
        platform=platform,
        level=level,
    )
    return prof


def variant_filename(stem: str, platform: str, level: str, ext: str = ".mp4") -> str:
    """Nama file output unik per platform."""
    return f"{stem}_{platform}_{level}{ext}"
