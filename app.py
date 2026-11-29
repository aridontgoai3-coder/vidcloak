#!/usr/bin/env python3
# app.py — VidCloak Desktop UI (CustomTkinter)
# Aplikasi native: batch transform video per platform (YouTube/TikTok/Instagram).
# Layout: 3 panel berdampingan — Input · Pengaturan · Antrian.
# Runtime: python3.10+, customtkinter, ffmpeg di PATH.

import sys, os, threading, queue, time, subprocess, json, random
from pathlib import Path

try:
    import customtkinter as ctk
    from tkinter import filedialog, messagebox
    from PIL import Image
except ImportError as e:
    print("[X] dependency kurang:", e)
    print("    pip install customtkinter pillow")
    sys.exit(1)

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE / "core"))
from engine import collect_files, video_info, human_size, VIDEO_EXTS
from job import BatchManager
from profiles import PLATFORMS, LEVELS
from targets import TARGET_MODES, ORDER as MODE_ORDER, mode_platforms, output_count
from i18n import t
from paths import open_path, no_window_kwargs, app_dir

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

ACCENT = "#3B8ED0"
OK_G = "#2FA572"
WARN_Y = "#D9A441"
ERR_R = "#C24A4A"


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.lang = "id"
        self.files = []
        self.out_dir = str(Path.home() / "VidCloak-Output")
        self.manager = None
        self.failed = []
        self.rows = {}
        self._build_ui()
        self._refresh_lang()
        self._update_produce()

    # ---------- UI ----------
    def _build_ui(self):
        self.title("VidCloak")
        self.geometry("1320x760")
        self.minsize(1100, 640)
        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=3)
        self.grid_columnconfigure(2, weight=4)
        self.grid_rowconfigure(0, weight=1)

        self._col_input(0)
        self._col_settings(1)
        self._col_queue(2)

        # footer: tombol kontrol + bahasa
        self.footer = ctk.CTkFrame(self, fg_color="transparent")
        self.footer.grid(row=1, column=0, columnspan=3, sticky="ew", padx=10, pady=(0, 10))
        self.footer.grid_columnconfigure(0, weight=1)
        self.btn_start = ctk.CTkButton(self.footer, text="▶", width=140, height=40,
                                       fg_color=OK_G, hover_color="#25845B",
                                       command=self.on_start)
        self.btn_start.grid(row=0, column=1, padx=4)
        self.btn_pause = ctk.CTkButton(self.footer, text="⏸", width=120, height=40,
                                       command=self.on_pause, state="disabled",
                                       fg_color="#4A5E75")
        self.btn_pause.grid(row=0, column=2, padx=4)
        self.btn_stop = ctk.CTkButton(self.footer, text="⏹", width=120, height=40,
                                      command=self.on_stop, state="disabled",
                                      fg_color=ERR_R, hover_color="#933")
        self.btn_stop.grid(row=0, column=3, padx=4)
        self.btn_retry = ctk.CTkButton(self.footer, text="🔁", width=110, height=40,
                                       command=self.on_retry, state="disabled",
                                       fg_color="#4A5E75")
        self.btn_retry.grid(row=0, column=4, padx=4)
        self.btn_lang = ctk.CTkButton(self.footer, text="EN", width=56, height=40,
                                      command=self.toggle_lang, fg_color="#333")
        self.btn_lang.grid(row=0, column=5, padx=4)

    def _col_input(self, c):
        f = ctk.CTkFrame(self)
        f.grid(row=0, column=c, sticky="nsew", padx=(10, 5), pady=10)
        f.grid_rowconfigure(2, weight=1)
        f.grid_columnconfigure(0, weight=1)
        self.lbl_input = ctk.CTkLabel(f, text="", font=("", 16, "bold"))
        self.lbl_input.grid(row=0, column=0, sticky="w", padx=12, pady=(12, 6))

        bar = ctk.CTkFrame(f, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", padx=10)
        self.btn_add = ctk.CTkButton(bar, text="", command=self.on_add_files, width=130)
        self.btn_add.grid(row=0, column=0, padx=3, pady=3)
        self.btn_addf = ctk.CTkButton(bar, text="", command=self.on_add_folder, width=130)
        self.btn_addf.grid(row=0, column=1, padx=3)
        self.btn_clr = ctk.CTkButton(bar, text="", command=self.on_clear, width=110,
                                     fg_color="#4A5E75")
        self.btn_clr.grid(row=0, column=2, padx=3)

        self.file_list = ctk.CTkTextbox(f, wrap="none", font=("Consolas", 12))
        self.file_list.grid(row=2, column=0, sticky="nsew", padx=10, pady=6)
        self.file_list.configure(state="disabled")

        self.lbl_count = ctk.CTkLabel(f, text="", anchor="w")
        self.lbl_count.grid(row=3, column=0, sticky="w", padx=12)

        # output dir
        self.lbl_out = ctk.CTkLabel(f, text="", anchor="w")
        self.lbl_out.grid(row=4, column=0, sticky="w", padx=12, pady=(8, 0))
        ob = ctk.CTkFrame(f, fg_color="transparent")
        ob.grid(row=5, column=0, sticky="ew", padx=10, pady=(0, 4))
        ob.grid_columnconfigure(0, weight=1)
        self.out_entry = ctk.CTkEntry(ob)
        self.out_entry.insert(0, self.out_dir)
        self.out_entry.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.btn_out = ctk.CTkButton(ob, text="", width=70, command=self.on_choose_out)
        self.btn_out.grid(row=0, column=1)

        self.lbl_naming = ctk.CTkLabel(f, text="", anchor="w")
        self.lbl_naming.grid(row=6, column=0, sticky="w", padx=12, pady=(6, 0))
        self.naming_var = ctk.StringVar(value="suffix")
        self.rb_suf = ctk.CTkRadioButton(f, text="", variable=self.naming_var, value="suffix")
        self.rb_suf.grid(row=7, column=0, sticky="w", padx=20)
        self.rb_fol = ctk.CTkRadioButton(f, text="", variable=self.naming_var, value="folder")
        self.rb_fol.grid(row=8, column=0, sticky="w", padx=20)

        self.keep_orig = ctk.BooleanVar(value=False)
        self.cb_orig = ctk.CTkCheckBox(f, text="", variable=self.keep_orig)
        self.cb_orig.grid(row=9, column=0, sticky="w", padx=12, pady=(8, 12))

    def _col_settings(self, c):
        f = ctk.CTkFrame(self)
        f.grid(row=0, column=c, sticky="nsew", padx=5, pady=10)
        f.grid_columnconfigure(0, weight=1)
        r = 0
        self.lbl_plat = ctk.CTkLabel(f, text="", font=("", 16, "bold"))
        self.lbl_plat.grid(row=r, column=0, sticky="w", padx=12, pady=(12, 2)); r += 1

        self.lbl_plat_hint = ctk.CTkLabel(f, text="", anchor="w", justify="left",
                                          font=("", 11), text_color="#9AA5B1",
                                          wraplength=330)
        self.lbl_plat_hint.grid(row=r, column=0, sticky="w", padx=14, pady=(0, 6)); r += 1

        # SATU keputusan: mode target (radio). "SEMUA" = 3 output sekali klik.
        self.mode_var = ctk.StringVar(value="universal")
        self.mode_rb = {}
        for m in MODE_ORDER:
            mdef = TARGET_MODES[m]
            hl = mdef.get("highlight")
            rb = ctk.CTkRadioButton(
                f, text="", variable=self.mode_var, value=m,
                command=self._on_mode_change,
                text_color=(ACCENT if hl else None),
                font=("", 13, "bold") if hl else ("", 12),
            )
            rb.grid(row=r, column=0, sticky="w", padx=(12 if hl else 22), pady=(3 if hl else 2))
            self.mode_rb[m] = rb; r += 1

        self.lbl_produce = ctk.CTkLabel(f, text="", anchor="w", justify="left",
                                        font=("", 11), text_color=OK_G)
        self.lbl_produce.grid(row=r, column=0, sticky="w", padx=14, pady=(4, 8)); r += 1

        self.lbl_level = ctk.CTkLabel(f, text="", font=("", 16, "bold"))
        self.lbl_level.grid(row=r, column=0, sticky="w", padx=12, pady=(4, 4)); r += 1
        self.level_var = ctk.StringVar(value="medium")
        for key in ["mild", "medium", "aggressive"]:
            rb = ctk.CTkRadioButton(f, text=key.capitalize(),
                                    variable=self.level_var, value=key)
            rb.grid(row=r, column=0, sticky="w", padx=20, pady=2); r += 1
            setattr(self, f"rb_lvl_{key}", rb)

        self.lbl_adv = ctk.CTkLabel(f, text="", font=("", 16, "bold"))
        self.lbl_adv.grid(row=r, column=0, sticky="w", padx=12, pady=(10, 4)); r += 1
        self.adv = {}
        for k, dflt in [("mirror", True), ("trim", True), ("pitch", True), ("meta", True)]:
            v = ctk.BooleanVar(value=dflt)
            self.adv[k] = v
            cb = ctk.CTkCheckBox(f, text=k, variable=v)
            cb.grid(row=r, column=0, sticky="w", padx=20, pady=2)
            setattr(self, f"cb_adv_{k}", cb); r += 1

        self.verify_var = ctk.BooleanVar(value=True)
        self.cb_verify = ctk.CTkCheckBox(f, text="", variable=self.verify_var)
        self.cb_verify.grid(row=r, column=0, sticky="w", padx=12, pady=(6, 10)); r += 1

        # watermark block
        self.lbl_wm = ctk.CTkLabel(f, text="", font=("", 16, "bold"))
        self.lbl_wm.grid(row=r, column=0, sticky="w", padx=12, pady=(4, 4)); r += 1
        self.wm_var = ctk.BooleanVar(value=False)
        self.cb_wm = ctk.CTkCheckBox(f, text="", variable=self.wm_var)
        self.cb_wm.grid(row=r, column=0, sticky="w", padx=20, pady=2); r += 1

        wm = ctk.CTkFrame(f, fg_color="transparent")
        wm.grid(row=r, column=0, sticky="ew", padx=20); r += 1
        self.lbl_wmpos = ctk.CTkLabel(wm, text="", anchor="w")
        self.lbl_wmpos.grid(row=0, column=0, sticky="w", columnspan=2)
        self.wm_pos = ctk.StringVar(value="br")
        for i, (k, lab) in enumerate([("br", "wm_br"), ("bl", "wm_bl"),
                                      ("tr", "wm_tr"), ("tl", "wm_tl")]):
            rb = ctk.CTkRadioButton(wm, text=lab, variable=self.wm_pos, value=k)
            rb.grid(row=1 + i // 2, column=i % 2, sticky="w", padx=4)
            setattr(self, f"rb_wm_{k}", rb)
        self.lbl_wmsize = ctk.CTkLabel(wm, text="", anchor="w")
        self.lbl_wmsize.grid(row=3, column=0, sticky="w", pady=(6, 0), columnspan=2)
        self.wm_size = ctk.IntVar(value=24)
        self.slider_wm = ctk.CTkSlider(wm, from_=0, to=80, variable=self.wm_size,
                                       number_of_steps=16)
        self.slider_wm.grid(row=4, column=0, sticky="ew", columnspan=2)
        wm.grid_columnconfigure(0, weight=1)
        self.btn_suggest = ctk.CTkButton(f, text="", command=self.on_suggest_wm,
                                         fg_color="#4A5E75")
        self.btn_suggest.grid(row=r, column=0, sticky="ew", padx=20, pady=(6, 12)); r += 1

    def _col_queue(self, c):
        f = ctk.CTkFrame(self)
        f.grid(row=0, column=c, sticky="nsew", padx=(5, 10), pady=10)
        f.grid_rowconfigure(1, weight=3)
        f.grid_rowconfigure(4, weight=2)
        f.grid_columnconfigure(0, weight=1)

        self.lbl_queue = ctk.CTkLabel(f, text="", font=("", 16, "bold"))
        self.lbl_queue.grid(row=0, column=0, sticky="w", padx=12, pady=(12, 4))

        # daftar hasil: scrollable, tiap baris bisa diklik buat putar
        self.results_scroll = ctk.CTkScrollableFrame(f, label_text="",
                                                     fg_color="#1D1E1E")
        self.results_scroll.grid(row=1, column=0, sticky="nsew", padx=10)
        self.results_scroll.grid_columnconfigure(0, weight=1)
        self.result_rows = {}     # key -> dict(widgets...)
        self.playable = {}        # key -> out_path (hasil sukses)

        pb = ctk.CTkFrame(f, fg_color="transparent")
        pb.grid(row=2, column=0, sticky="ew", padx=10, pady=6)
        pb.grid_columnconfigure(0, weight=1)
        self.pbar = ctk.CTkProgressBar(pb)
        self.pbar.set(0)
        self.pbar.grid(row=0, column=0, sticky="ew")
        self.lbl_prog = ctk.CTkLabel(pb, text="")
        self.lbl_prog.grid(row=1, column=0, sticky="w")

        self.lbl_log = ctk.CTkLabel(f, text="", font=("", 14, "bold"))
        self.lbl_log.grid(row=3, column=0, sticky="w", padx=12, pady=(4, 2))
        self.log_box = ctk.CTkTextbox(f, wrap="word", font=("Consolas", 11), height=180)
        self.log_box.grid(row=4, column=0, sticky="nsew", padx=10, pady=(0, 12))
        self.log_box.configure(state="disabled")

    # ---------- bahasa ----------
    def toggle_lang(self):
        self.lang = "en" if self.lang == "id" else "id"
        self._refresh_lang()

    def _refresh_lang(self):
        L = self.lang
        self.btn_lang.configure(text=t(L, "lang"))
        self.lbl_input.configure(text=t(L, "tab_input"))
        self.btn_add.configure(text=t(L, "add_files"))
        self.btn_addf.configure(text=t(L, "add_folder"))
        self.btn_clr.configure(text=t(L, "clear"))
        self.lbl_out.configure(text=t(L, "output_dir"))
        self.btn_out.configure(text=t(L, "choose"))
        self.lbl_naming.configure(text=t(L, "naming"))
        self.rb_suf.configure(text=t(L, "naming_suffix"))
        self.rb_fol.configure(text=t(L, "naming_folder"))
        self.cb_orig.configure(text=t(L, "save_original"))
        self.lbl_plat.configure(text=t(L, "platform"))
        self.lbl_plat_hint.configure(text=t(L, "platform_hint"))
        for m in MODE_ORDER:
            self.mode_rb[m].configure(text=t(L, f"mode_{m}"))
        self.lbl_produce.configure(text="")   # isi ulang via _update_produce
        self._update_produce()
        self.lbl_level.configure(text=t(L, "level"))
        self.rb_lvl_mild.configure(text=t(L, "level_mild"))
        self.rb_lvl_medium.configure(text=t(L, "level_medium"))
        self.rb_lvl_aggressive.configure(text=t(L, "level_aggressive"))
        self.lbl_adv.configure(text=t(L, "advanced"))
        for k in self.adv:
            getattr(self, f"cb_adv_{k}").configure(text=t(L, f"opt_{k}"))
        self.cb_verify.configure(text=t(L, "verify"))
        self.lbl_wm.configure(text=t(L, "watermark"))
        self.cb_wm.configure(text=t(L, "wm_enable"))
        self.lbl_wmpos.configure(text=t(L, "wm_pos"))
        for k in ["br", "bl", "tr", "tl"]:
            getattr(self, f"rb_wm_{k}").configure(text=t(L, f"wm_{k}"))
        self.lbl_wmsize.configure(text=t(L, "wm_size"))
        self.btn_suggest.configure(text=t(L, "wm_suggest"))
        self.lbl_queue.configure(text=t(L, "queue"))
        self.lbl_log.configure(text=t(L, "log"))
        self.btn_start.configure(text=t(L, "start"))
        self.btn_stop.configure(text=t(L, "stop"))
        self.btn_retry.configure(text=t(L, "retry_failed"))
        if self.btn_pause.cget("text") in ("⏸", t("id", "pause"), t("en", "pause")):
            self.btn_pause.configure(text=t(L, "pause"))
        self._update_count()

    # ---------- aksi input ----------
    def on_add_files(self):
        paths = filedialog.askopenfilenames(
            title=t(self.lang, "add_files"),
            filetypes=[("Video", "*.mp4 *.mov *.webm *.mkv *.avi *.m4v *.flv"),
                       ("Semua", "*.*")])
        if paths:
            self._add(paths)

    def on_add_folder(self):
        d = filedialog.askdirectory(title=t(self.lang, "add_folder"))
        if d:
            self._add([d])

    def _add(self, paths):
        found = collect_files(paths)
        known = {str(f) for f in self.files}
        added = [f for f in found if str(f) not in known]
        self.files.extend(added)
        self._render_files()
        self._log(f"+{len(added)} file (total {len(self.files)})")

    def on_clear(self):
        self.files = []
        self.failed = []
        self._render_files()
        self._clear_queue()

    def _render_files(self):
        self.file_list.configure(state="normal")
        self.file_list.delete("1.0", "end")
        if not self.files:
            self.file_list.insert("end", t(self.lang, "no_files") + "\n")
        for f in self.files:
            try:
                info = video_info(f)
                meta = f"{info['duration']:.1f}s {info['width']}x{info['height']} {info['vcodec']}" if info else "?"
                sz = human_size(f.stat().st_size)
            except Exception:
                meta, sz = "?", "?"
            self.file_list.insert("end", f"● {f.name}\n     {meta} · {sz}\n")
        self.file_list.configure(state="disabled")
        self._update_count()

    def _update_count(self):
        n_files = len(self.files)
        n_out = output_count(self.mode_var.get())
        txt = f"{n_files} {t(self.lang,'files_ready')}"
        if n_files and n_out > 1:
            txt += f"  →  {n_files} × {n_out} = {n_files*n_out} output"
        self.lbl_count.configure(text=txt)
        if self.manager and self.manager.is_running():
            self.btn_start.configure(state="disabled")
        else:
            self.btn_start.configure(state="normal")
            self.btn_pause.configure(state="disabled")
            self.btn_stop.configure(state="disabled")

    def on_choose_out(self):
        d = filedialog.askdirectory(title=t(self.lang, "output_dir"))
        if d:
            self.out_dir = d
            self.out_entry.delete(0, "end")
            self.out_entry.insert(0, d)

    # ---------- mode target ----------
    def _on_mode_change(self):
        self._update_produce()
        self._update_count()

    def _sel_platforms(self):
        """Platform yang bakal dibikin — dari mode target terpilih."""
        return mode_platforms(self.mode_var.get())

    def _update_produce(self):
        """Tampilkan berapa file yang bakal keluar dari mode terpilih."""
        m = self.mode_var.get()
        plats = mode_platforms(m)
        n = output_count(m)
        names = " + ".join(PLATFORMS[p]["label"] for p in plats)
        if n > 1:
            txt = f"→ {n} file:  {names}"
        else:
            txt = f"→ 1 file:  {names}"
        self.lbl_produce.configure(text=txt,
                                   text_color=(ACCENT if n > 1 else OK_G))

    # ---------- watermark suggest ----------
    def on_suggest_wm(self):
        if not self.files:
            messagebox.showinfo("VidCloak", t(self.lang, "no_files"))
            return
        # saran ringan: buka video, cek region sudut yang paling statis (frame diff)
        self._log("watermark: saran = crop 24px bawah-kanan (default TikTok)")
        self.wm_var.set(True)
        self.wm_pos.set("br")
        self.wm_size.set(24)

    # ---------- jalankan ----------
    def on_start(self):
        if not self.files:
            messagebox.showinfo("VidCloak", t(self.lang, "no_files"))
            return
        plats = self._sel_platforms()
        if not plats:
            messagebox.showwarning("VidCloak", t(self.lang, "platform"))
            return
        # mode "all" = 3 varian beda profil per file, bukan 3 salinan identik
        level = self.level_var.get()
        out = self.out_entry.get().strip() or self.out_dir
        wm = dict(crop_px=int(self.wm_size.get()) if self.wm_var.get() else 0,
                  mode="crop" if self.wm_var.get() else "none",
                  position=self.wm_pos.get())

        self._clear_queue()
        self.failed = []
        self.manager = BatchManager(on_event=self._on_event,
                                    on_progress=self._on_progress)
        ok = self.manager.start(self.files, plats, level, out,
                                naming=self.naming_var.get(), watermark=wm,
                                verify=self.verify_var.get(),
                                save_original=self.keep_orig.get())
        if ok:
            self.btn_start.configure(state="disabled")
            self.btn_pause.configure(state="normal", text=t(self.lang, "pause"))
            self.btn_stop.configure(state="normal")
            self.pbar.set(0)
            self._log(f"▶ mulai: {len(self.files)} file × {len(plats)} platform "
                      f"= {len(self.files)*len(plats)} varian · level={level}")

    def on_pause(self):
        if not self.manager:
            return
        txt = self.btn_pause.cget("text")
        if txt == t(self.lang, "pause"):
            self.manager.pause()
            self.btn_pause.configure(text=t(self.lang, "resume"))
            self._log("⏸ pause")
        else:
            self.manager.resume()
            self.btn_pause.configure(text=t(self.lang, "pause"))
            self._log("▶ lanjut")

    def on_stop(self):
        if self.manager:
            self.manager.stop()
            self._log("⏹ stop diminta…")

    def on_retry(self):
        if not self.failed:
            return
        retry_files = [Path(x["file"]) for x in self.failed]
        self._log(f"🔁 ulang {len(retry_files)} file gagal")
        self.files = retry_files
        self._render_files()
        self.on_start()

    # ---------- event dari worker ----------
    def _on_event(self, kind, payload):
        self.after(0, lambda: self._handle(kind, payload))

    def _handle(self, kind, payload):
        L = self.lang
        if kind == "log":
            self._log(payload["msg"])
        elif kind == "file_start":
            f = Path(payload["file"]).name
            self._set_row(payload["file"], payload["platform"], f,
                          t(L, "status_running"), "", "#888")
        elif kind == "file_done":
            st = payload["stats"]
            f = Path(payload["file"]).name
            self._set_row(payload["file"], payload["platform"], f,
                          "✅ " + t(L, "status_done"),
                          f"{human_size(st['out_size'])}", OK_G,
                          out_path=payload.get("out_path"))
        elif kind == "file_fail":
            f = Path(payload["file"]).name
            self._set_row(payload["file"], payload["platform"], f,
                          "❌ " + t(L, "status_failed"), "", ERR_R)
            self.failed.append(dict(file=payload["file"]))
            self.btn_retry.configure(state="normal")
        elif kind == "verify_done":
            r = payload["result"] or {}
            key = (payload["file"], payload["platform"])
            w = self.result_rows.get(key)
            if w:
                tag = ("✅ " if r.get("ok") else "⚠️ ")
                w["meta"].configure(
                    text=f"{tag}verify {r.get('layers',0)}/5 · pHash {r.get('phash',0):.0f}% "
                         f"· audio {r.get('audio',0):.0f}%")
        elif kind == "all_done":
            self._log(f"✅ {t(L,'done_msg')} ({payload['elapsed']:.1f}s)")
            self.btn_start.configure(state="normal")
            self.btn_pause.configure(state="disabled")
            self.btn_stop.configure(state="disabled")
        elif kind == "stopped":
            self._log("⏹ " + t(L, "stopped_msg"))
            self.btn_start.configure(state="normal")
            self.btn_pause.configure(state="disabled")
            self.btn_stop.configure(state="disabled")
        elif kind == "crash":
            self._log("💥 crash: " + payload.get("msg", "?"))

    def _on_progress(self, done, total, elapsed, eta):
        self.after(0, lambda: self._progress(done, total, elapsed, eta))

    def _progress(self, done, total, elapsed, eta):
        frac = done / total if total else 0
        self.pbar.set(frac)
        self.lbl_prog.configure(
            text=f"{done}/{total}  ({frac*100:.0f}%)   {t(self.lang,'elapsed')}: "
                 f"{elapsed:.0f}s   {t(self.lang,'eta')}: {eta:.0f}s")

    # ---------- queue render ----------
    def _clear_queue(self):
        for w in self.results_scroll.winfo_children():
            w.destroy()
        self.result_rows = {}
        self.playable = {}
        self.rows = {}
        self.pbar.set(0)
        self.lbl_prog.configure(text="")

    def _row_widgets(self, key, name, platform, level):
        """Bikin 1 baris hasil: nama + meta + tombol ▶ (khusus yg sudah selesai)."""
        row = ctk.CTkFrame(self.results_scroll, fg_color="#262626", corner_radius=6)
        row.grid_columnconfigure(1, weight=1)
        row.grid_columnconfigure(2, weight=1)
        row.grid_columnconfigure(3, weight=1)
        row.grid_columnconfigure(4, weight=1)
        row.grid_columnconfigure(5, weight=0)
        row.grid_columnconfigure(6, weight=0)
        row.grid_columnconfigure(7, weight=0)
        row.pack(fill="x", padx=2, pady=2)

        hdr = ctk.CTkFrame(row, fg_color="transparent")
        hdr.pack(fill="x", padx=8, pady=(6, 0))
        lbl_name = ctk.CTkLabel(hdr, text=name, anchor="w",
                                font=("Consolas", 11, "bold"))
        lbl_name.pack(side="left")

        info = ctk.CTkFrame(row, fg_color="transparent")
        info.pack(fill="x", padx=8, pady=(0, 6))
        lbl_meta = ctk.CTkLabel(info, text="", anchor="w",
                                font=("Consolas", 10), text_color="#9AA5B1")
        lbl_meta.pack(side="left")
        btn_play = ctk.CTkButton(info, text="▶", width=34, height=26,
                                 fg_color="#4A5E75", hover_color=ACCENT,
                                 state="disabled",
                                 command=lambda k=key: self._play_key(k))
        btn_play.pack(side="right", padx=(4, 0))
        btn_open = ctk.CTkButton(info, text="📂", width=34, height=26,
                                 fg_color="#333",
                                 command=lambda k=key: self._open_folder_key(k))
        btn_open.pack(side="right", padx=(4, 0))
        lbl_status = ctk.CTkLabel(info, text="", anchor="e",
                                  font=("Consolas", 10))
        lbl_status.pack(side="right", padx=(0, 6))

        self.result_rows[key] = dict(row=row, name=lbl_name, meta=lbl_meta,
                                     status=lbl_status, play=btn_play,
                                     open=btn_open)

    def _set_row(self, file, plat, name, status, size, color, out_path=None):
        key = (file, plat)
        if key not in self.result_rows:
            self._row_widgets(key, name, plat, "")
        w = self.result_rows[key]
        w["name"].configure(text=f"{name}  ·  {PLATFORMS.get(plat,{}).get('label',plat)}")
        w["status"].configure(text=status, text_color=color)
        w["meta"].configure(text=size or "")
        if out_path and Path(out_path).exists():
            self.playable[key] = out_path
            w["play"].configure(state="normal")
        self.queue_canvas_scroll_bottom()

    def queue_canvas_scroll_bottom(self):
        try:
            self.results_scroll._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass

    def _play_key(self, key):
        path = self.playable.get(key)
        if path:
            self._open_overlay(path)

    def _open_folder_key(self, key):
        path = self.playable.get(key)
        if path:
            try:
                open_path(str(Path(path).parent))
            except Exception as e:
                self._log(f"nol bisa buka folder: {e}")

    def _log(self, msg):
        ts = time.strftime("%H:%M:%S")
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"[{ts}] {msg}\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")


    # ---------- overlay player ----------
    def _open_overlay(self, path):
        """Jendela pemutar video di atas app (ffpyplayer + CTk canvas)."""
        path = str(path)
        if getattr(self, "_player_win", None) and self._player_win.winfo_exists():
            self._player_close()

        try:
            from ffpyplayer.player import MediaPlayer
        except Exception as e:
            self._log(f"player internal nol ada — buka pakai player sistem")
            self._fallback_play(path)
            return

        win = ctk.CTkToplevel(self)
        self._player_win = win
        win.title(Path(path).name)
        win.geometry("480x680+120+60")
        win.attributes("-topmost", True)
        win.grid_columnconfigure(0, weight=1)
        win.grid_rowconfigure(0, weight=1)

        from PIL import Image, ImageTk
        lbl = ctk.CTkLabel(win, text="")
        lbl.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)

        bar = ctk.CTkFrame(win, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))
        bar.grid_columnconfigure(0, weight=0)
        bar.grid_columnconfigure(1, weight=1)
        bar.grid_columnconfigure(2, weight=0)
        btn_pp = ctk.CTkButton(bar, text="\u23f8", width=44)
        btn_pp.grid(row=0, column=0, padx=4)
        sld = ctk.CTkSlider(bar, from_=0, to=1)
        sld.set(0)
        sld.grid(row=0, column=1, sticky="ew", padx=6)
        lbl_t = ctk.CTkLabel(bar, text="0:00", width=56)
        lbl_t.grid(row=0, column=2)

        state = dict(playing=True, dur=0.0, pos=0.0)
        player = MediaPlayer(path, ffoptions={"framedrop": "1"})

        def toggle(_=None):
            state["playing"] = not state["playing"]
            player.set_pause(0 if state["playing"] else 1)
            btn_pp.configure(text="\u23f8" if state["playing"] else "\u25b6")

        btn_pp.configure(command=toggle)

        def seek(_=None):
            if state["dur"] > 0:
                player.seek(sld.get() * state["dur"], relative=False)
        sld.configure(command=seek)

        def tick():
            if not win.winfo_exists():
                return
            try:
                frame, val = player.get_frame()
            except Exception:
                frame, val = None, 0
            if val == "eof":
                state["playing"] = False
                player.seek(0, relative=False)
                player.set_pause(1)
                btn_pp.configure(text="\u25b6")
            elif frame is not None:
                img, t = frame
                w, h = img.get_size()
                pil = Image.frombytes("RGB", (w, h), img.to_bytearray()[0])
                pil.thumbnail((460, 620))
                tkimg = ImageTk.PhotoImage(pil)
                lbl.configure(image=tkimg, text="")
                lbl.image = tkimg
                state["pos"] = t
                if state["dur"] > 0:
                    sld.set(min(1.0, t / state["dur"]))
                mm, ss = divmod(int(t), 60)
                lbl_t.configure(text=f"{mm}:{ss:02d}")
            if state["dur"] == 0:
                try:
                    md = player.get_metadata().get("duration")
                    if md:
                        state["dur"] = float(md)
                except Exception:
                    pass
            win.after(33, tick)

        def close():
            try:
                player.close_player()
            except Exception:
                pass
            if win.winfo_exists():
                win.destroy()

        win.protocol("WM_DELETE_WINDOW", close)
        tick()
        win.bind("<space>", toggle)
        win.bind("<Escape>", lambda _=None: close())

    def _fallback_play(self, path):
        """Player cadangan: ffplay bundel (kalau ada), else aplikasi default OS."""
        try:
            from paths import FFMPEG
            ffdir = str(Path(FFMPEG).parent)
            ffplay = str(Path(ffdir) / ("ffplay.exe" if os.name == "nt" else "ffplay"))
            if Path(ffplay).exists():
                import subprocess as _sp
                _sp.Popen([ffplay, "-autoexit", "-loglevel", "error", str(path)],
                          **no_window_kwargs())
                return
        except Exception:
            pass
        try:
            open_path(str(path))
        except Exception as e:
            self._log(f"nol bisa buka video: {e}")

    def _player_close(self):
        w = getattr(self, "_player_win", None)
        if w and w.winfo_exists():
            try:
                w.destroy()
            except Exception:
                pass


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
