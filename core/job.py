#!/usr/bin/env python3
# job.py — Manajer batch: antrian, worker thread, progress, pause/stop.
# UI nol pernah nge-block: semua kerja jalan di 1 thread background (2 vCPU = serial).

import threading, queue, time
from pathlib import Path
from typing import Callable, Optional

from engine import transform_one, platforms_for, video_info, human_size


class BatchManager:
    """Antrian batch. 1 worker serial (host 2 vCPU — jangan paralel)."""

    def __init__(self, on_event: Callable, on_progress: Callable):
        self.on_event = on_event          # (kind, payload) → GUI
        self.on_progress = on_progress    # (done, total, elapsed, eta) → GUI
        self._q: "queue.Queue" = queue.Queue()
        self._pause = threading.Event()
        self._pause.set()                 # set = tidak pause
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.results = []

    # ---- kontrol ----
    def start(self, files, platforms, level, out_dir, naming="suffix",
              watermark=None, verify=False, save_original=False):
        if self._thread and self._thread.is_alive():
            return False
        self._stop.clear(); self._pause.set(); self.results = []
        self._q = queue.Queue()
        total = len(files) * max(1, len(platforms))
        self._total = total
        self._done = 0
        self._t0 = time.time()

        self._thread = threading.Thread(
            target=self._worker,
            args=(list(files), list(platforms), level, Path(out_dir),
                  naming, watermark or {}, verify, save_original),
            daemon=True)
        self._thread.start()
        return True

    def pause(self):  self._pause.clear()
    def resume(self): self._pause.set()
    def stop(self):
        self._stop.set(); self._pause.set()

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    # ---- worker ----
    def _worker(self, files, platforms, level, out_dir, naming, watermark,
                verify, save_original):
        try:
            out_dir = Path(out_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            # koersi ke Path: GUI kirim str (path bisa backslash di Windows)
            files = [Path(f) for f in files]
            for i, f in enumerate(files):
                for p in platforms:
                    if self._stop.is_set():
                        self.on_event("stopped", {})
                        return
                    while not self._pause.is_set():
                        if self._stop.is_set():
                            self.on_event("stopped", {}); return
                        time.sleep(0.15)

                    self.on_event("file_start", dict(file=str(f), platform=p,
                                                     idx=i+1, nfiles=len(files)))
                    # nama output. Universal = 1 file nol suffix platform.
                    if p == "universal":
                        outp = out_dir / f"{f.stem}_universal_{level}{f.suffix}"
                    elif naming == "folder":
                        sub = out_dir / p
                        outp = sub / f"{f.stem}_{level}{f.suffix}"
                    else:
                        outp = out_dir / f"{f.stem}_{p}_{level}{f.suffix}"

                    def log(m, _f=f, _p=p):
                        self.on_event("log", dict(msg=m, file=str(_f), platform=_p))

                    try:
                        res = transform_one(f, outp, level, p,
                                            watermark=watermark, log=log)
                    except Exception as e:
                        res = dict(ok=False, msg=f"exception: {e}")

                    res["src"] = str(f)
                    if save_original and res.get("ok"):
                        res["orig_saved"] = str(f)
                    self.results.append(res)

                    self._done += 1
                    el = time.time() - self._t0
                    rate = self._done / el if el > 0 else 0
                    eta = (self._total - self._done) / rate if rate > 0 else 0
                    self.on_progress(self._done, self._total, el, eta)

                    if res.get("ok"):
                        self.on_event("file_done", dict(file=str(f), platform=p,
                                                        stats=res, verify=verify,
                                                        out_path=res.get("out_path")))
                        if verify:
                            def vlog(m, _f=f, _p=p):
                                self.on_event("log", dict(msg=m, file=str(_f), platform=_p))
                            from verify import verify_pair
                            vr = verify_pair(f, Path(res["out_path"]), vlog)
                            self.on_event("verify_done", dict(file=str(f), platform=p,
                                                              result=vr))
                    else:
                        self.on_event("file_fail", dict(file=str(f), platform=p,
                                                        msg=res.get("msg", "?")))
            self.on_event("all_done", dict(results=self.results,
                                           elapsed=time.time() - self._t0))
        except Exception as e:
            self.on_event("crash", dict(msg=str(e)))
