#!/usr/bin/env python3
# targets.py — MODE TARGET untuk VidCloak UI
# Satu keputusan radio:
#   universal  → 1 file output, tembus YT + TikTok + IG sekaligus (profil gabungan)
#   youtube/tiktok/instagram → 1 file output, profil platform itu saja
#   split      → 3 file output (satu per platform), profil masing-masing
#
# "Universal" = ambil nilai paling ekstrem tiap sumbu dari 3 platform -> 1 set
# transform terkuat. Satu file, upload ke platform mana pun.

TARGET_MODES = {
    "universal": dict(
        label_id="🚀 1 FILE tembus 3 platform (Universal)",
        label_en="🚀 1 FILE hits all 3 (Universal)",
        kind="single",                    # 1 file output
        platform="universal",             # profil gabungan terkuat
        desc_id="1 file, profil gabungan terkuat (pitch YT + crop TikTok). Upload ke mana pun.",
        desc_en="1 file, strongest merged profile (YT pitch + TikTok crop). Upload anywhere.",
        highlight=True,
    ),
    "youtube": dict(
        label_id="YouTube saja",
        label_en="YouTube only",
        kind="single", platform="youtube",
        desc_id="1 file — profil YouTube (Content ID, pitch 3.2-5.5%).",
        desc_en="1 file — YouTube profile (Content ID, pitch 3.2-5.5%).",
    ),
    "tiktok": dict(
        label_id="TikTok saja",
        label_en="TikTok only",
        kind="single", platform="tiktok",
        desc_id="1 file — profil TikTok (embedding model + anti-watermark crop).",
        desc_en="1 file — TikTok profile (embedding model + anti-watermark crop).",
    ),
    "instagram": dict(
        label_id="Instagram saja",
        label_en="Instagram only",
        kind="single", platform="instagram",
        desc_id="1 file — profil Instagram (Audible Magic baseline).",
        desc_en="1 file — Instagram profile (Audible Magic baseline).",
    ),
    "split": dict(
        label_id="Pisah 3 file (YT + TikTok + IG)",
        label_en="Split 3 files (YT + TikTok + IG)",
        kind="multi", platforms=["youtube", "tiktok", "instagram"],
        desc_id="3 file terpisah — satu varian per platform, profil masing-masing.",
        desc_en="3 separate files — one variant per platform, individual profiles.",
    ),
}

ORDER = ["universal", "youtube", "tiktok", "instagram", "split"]   # universal di atas


def mode_platforms(mode: str):
    """Daftar platform yang dipakai mode ini (profil yg dibangkitkan)."""
    m = TARGET_MODES.get(mode)
    if not m:
        raise ValueError(f"mode target nol dikenal: {mode}")
    if m["kind"] == "single":
        return [m["platform"]]
    return list(m["platforms"])


def output_count(mode: str) -> int:
    """Berapa file output per input file."""
    m = TARGET_MODES.get(mode)
    return 1 if (not m or m["kind"] == "single") else len(m["platforms"])


def is_universal(mode: str) -> bool:
    return TARGET_MODES.get(mode, {}).get("platform") == "universal"
