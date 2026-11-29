# VidCloak — Build & Distribusi

Aplikasi desktop buat transform video anti-detect (YouTube / TikTok / Instagram).

## Jalanin dari source (semua OS)

```bash
pip install -r requirements.txt
python app.py
```

Butuh **ffmpeg** di PATH (atau taruh `ffmpeg`/`ffprobe`/`ffplay` di folder `bin/`).

## Build Windows .exe

PyInstaller **nol bisa cross-compile** — .exe harus dibangun di Windows.

### Opsi 1 — GitHub Actions (nol perlu PC Windows)

1. Push folder ini ke repo GitHub **public**
2. Tab **Actions** → **Build VidCloak (Windows)** → **Run workflow**
3. Tunggu ~5 menit → download artifact **VidCloak-windows**
4. Isinya `VidCloak.exe` standalone (ffmpeg kebundle)

### Opsi 2 — PC Windows sendiri

```
build.bat
```

Butuh Python 3.12 + internet (buat download dependency).
Hasil: `dist/VidCloak.exe`.

### Opsi 3 — Linux/macOS

```bash
bash build.sh
```

Hasil: `dist/VidCloak` (binary).

## Catatan ffmpeg

- Video **input** butuh ffmpeg. Kalau `bin/ffmpeg(.exe)` ada, dia di-bundle otomatis.
- Kalau nol ada, app cari ffmpeg di PATH sistem + lokasi khas per-OS.
- Ukuran .exe: ~40-90 MB (tergantung ffmpeg kebundle atau ngga).

## Fitur

- **Mode Universal** — 1 file tembus YT + TikTok + IG sekaligus (profil gabungan terkuat)
- Mode per-platform / pisah 3 file
- Level: Mild / Medium / Aggressive
- Verifikasi fingerprint 5-layer (durasi, metadata, bitstream, pHash, audio FP)
- Antrian hasil yang bisa diputar langsung (tombol ▶)
- UI dua bahasa (ID/EN)
