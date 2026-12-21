"""RF Studio: find the code of a LoraTap remote, to paste into Home Assistant.

1. Click RECORD.
2. Press PAUSE on the remote 3 times, 3 seconds apart (the window guides you).
3. Copy the remote code shown in the big yellow box.
4. Paste it into Home Assistant > RF Studio > "2. Remote code".
"""
from __future__ import annotations

import json
import math
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import studio_core

APP_DIR = os.path.dirname(os.path.abspath(__file__))
REC_DIR = os.path.join(APP_DIR, "enregistrements")
CFG_FILE = os.path.join(APP_DIR, "reglages.json")
HELP_IMG = os.path.join(APP_DIR, "where_to_paste.png")

PRESSES = 3          # presses asked to the user
INTERVAL = 3         # seconds between presses
LEAD_IN = 1.5        # seconds before the first press
RECORD_S = int(LEAD_IN + (PRESSES - 1) * INTERVAL + 3)   # 10 s

YELLOW = "#fff3b0"
RED = "#c62828"
GREEN = "#1a7f37"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("RF Studio - find your remote code")
        self.geometry("1000x900")
        self.minsize(900, 780)
        os.makedirs(REC_DIR, exist_ok=True)
        self.cfg = self._load_cfg()
        self.q: queue.Queue = queue.Queue()
        self.busy = False
        self.found: list = []
        self.rtl = studio_core.find_rtl433(APP_DIR)

        style = ttk.Style(self)
        style.configure("Rec.TButton", font=("Segoe UI", 16, "bold"), padding=(24, 10))
        style.configure("Copy.TButton", font=("Segoe UI", 14, "bold"), padding=(18, 8))
        style.configure("Step.TLabel", font=("Segoe UI", 12))
        style.configure("Head.TLabel", font=("Segoe UI", 13, "bold"))

        # ---- how-to
        how = ttk.LabelFrame(self, text=" How to get the code of your remote ", padding=(14, 8))
        how.pack(fill="x", padx=12, pady=(12, 6))
        steps = [
            "1.  Plug the RTL-SDR dongle into this PC, then click RECORD.",
            f"2.  Press PAUSE (stop) on your remote {PRESSES} times, waiting {INTERVAL} seconds between presses.\n"
            "      This window tells you when to press.",
            "3.  Copy the remote code that appears in the big yellow box.",
            "4.  Paste it into Home Assistant: RF Studio page, box \"2. Remote code\" (see the picture below).",
        ]
        for s in steps:
            ttk.Label(how, text=s, style="Step.TLabel", justify="left").pack(anchor="w", pady=2)

        # ---- record
        rec = ttk.Frame(self, padding=(12, 6))
        rec.pack(fill="x")
        self.rec_btn = ttk.Button(rec, text="●  RECORD", style="Rec.TButton", command=self.record)
        self.rec_btn.pack(side="left")
        self.prompt = tk.Label(rec, text="", font=("Segoe UI", 20, "bold"), anchor="w")
        self.prompt.pack(side="left", fill="x", expand=True, padx=20)
        self.prog = ttk.Progressbar(self, maximum=1.0)
        self.prog.pack(fill="x", padx=12)

        # ---- the code
        box = tk.LabelFrame(self, text="  YOUR REMOTE CODE  ", font=("Segoe UI", 13, "bold"), fg=RED,
                            bd=3, relief="groove", padx=14, pady=10)
        box.pack(fill="x", padx=12, pady=10)
        self.code_var = tk.StringVar(value="")
        self.code_entry = tk.Entry(box, textvariable=self.code_var, font=("Consolas", 24, "bold"),
                                   readonlybackground=YELLOW, fg="#000", state="readonly", justify="center",
                                   relief="solid", bd=1)
        self.code_entry.pack(side="left", fill="x", expand=True, ipady=8)
        self.copy_btn = ttk.Button(box, text="Copy", style="Copy.TButton", command=self.copy_code)
        self.copy_btn.pack(side="left", padx=(12, 0))
        self.code_info = ttk.Label(self, text="", style="Step.TLabel")
        self.code_info.pack(anchor="w", padx=14)
        pick = ttk.Frame(self, padding=(12, 0))
        pick.pack(fill="x")
        self.pick_lbl = ttk.Label(pick, text="Several remotes were heard, choose yours:")
        self.pick_var = tk.StringVar()
        self.pick_cb = ttk.Combobox(pick, textvariable=self.pick_var, state="readonly", width=80)
        self.pick_cb.bind("<<ComboboxSelected>>", lambda e: self._use(self.pick_cb.current()))

        # ---- where to paste
        where = ttk.LabelFrame(self, text=" 4. Where to paste it in Home Assistant (click the picture to enlarge) ",
                               padding=8)
        where.pack(fill="both", expand=True, padx=12, pady=6)
        self.full_img = self.thumb = None
        if os.path.isfile(HELP_IMG):
            self.full_img = tk.PhotoImage(file=HELP_IMG)
            self.thumb = self.full_img.subsample(2, 2)
            pic = tk.Label(where, image=self.thumb, cursor="hand2", bd=1, relief="solid")
            pic.pack(side="left", anchor="n")
            pic.bind("<Button-1>", lambda e: self.show_help())
        ttk.Label(where, style="Step.TLabel", justify="left", wraplength=400, text=(
            "In Home Assistant:\n\n"
            "1.  Click RF Studio in the left sidebar.\n\n"
            "2.  Click in the box \"2. Remote code\" and paste (Ctrl+V).\n"
            "     It shows \"✔ valid code\".\n\n"
            "3.  Give a name (e.g. \"Upstairs shutters\"), tick the channels used on this remote, "
            "then click \"Add to Home Assistant\".\n\n"
            "Each channel becomes a shutter (Up / Stop / Down) in Home Assistant."
        )).pack(side="left", anchor="n", padx=14)

        # ---- advanced
        adv = ttk.Frame(self, padding=(12, 4))
        adv.pack(fill="x")
        ttk.Label(adv, text="Advanced:  frequency").pack(side="left")
        self.freq_var = tk.StringVar(value=self.cfg.get("preset", next(iter(studio_core.PRESETS))))
        ttk.Combobox(adv, textvariable=self.freq_var, values=list(studio_core.PRESETS), width=22).pack(side="left", padx=5)
        ttk.Label(adv, text="gain").pack(side="left", padx=(10, 0))
        self.gain_var = tk.StringVar(value=self.cfg.get("gain", "20"))
        ttk.Combobox(adv, textvariable=self.gain_var, values=["0 (auto)", "10", "20", "30", "40"], width=8).pack(
            side="left", padx=5)
        ttk.Button(adv, text="Open a recording…", command=self.open_file).pack(side="left", padx=10)

        self.status = tk.StringVar(value="Ready. Click RECORD." if self.rtl
                                   else "rtl_433 not found next to RF Studio (rtl_433 folder missing).")
        ttk.Label(self, textvariable=self.status, relief="sunken", anchor="w", padding=4).pack(fill="x", side="bottom")
        self._set_prompt("Click RECORD to start.", "#555")
        self.after(100, self._poll)

    # ------------------------------------------------------------ settings
    def _load_cfg(self):
        try:
            with open(CFG_FILE, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save_cfg(self):
        self.cfg.update(preset=self.freq_var.get(), gain=self.gain_var.get())
        try:
            with open(CFG_FILE, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, indent=2)
        except OSError:
            pass

    def _freq(self) -> float:
        v = self.freq_var.get().strip()
        if v in studio_core.PRESETS:
            return studio_core.PRESETS[v]
        try:
            return float(v.lower().replace("mhz", "").replace(",", ".").strip())
        except ValueError:
            raise ValueError("Frequency: choose a preset or type a value in MHz (e.g. 868.36).")

    def _set_prompt(self, text, color):
        self.prompt.config(text=text, fg=color)

    # ------------------------------------------------------------ recording
    def record(self):
        if self.busy:
            return
        if not self.rtl:
            messagebox.showerror("RF Studio", "rtl_433 not found next to RF Studio.")
            return
        try:
            freq = self._freq()
        except ValueError as e:
            messagebox.showerror("RF Studio", str(e))
            return
        self._save_cfg()
        self._clear_code()
        out = os.path.join(REC_DIR, time.strftime("%Y%m%d-%H%M%S") + ".cu8")
        args = studio_core.record_cmd(self.rtl, freq, RECORD_S, out, self.gain_var.get().split()[0])
        self._busy(True)
        self.status.set(f"Recording {RECORD_S} s on {freq:.3f} MHz…")

        def work():
            t0 = time.time()
            threading.Thread(target=self._guide, args=(t0,), daemon=True).start()
            try:
                _code, log = studio_core.run(args, timeout=RECORD_S + 30)
            except Exception as e:
                self.q.put(("error", f"rtl_433 could not start: {e}"))
                return
            err = studio_core.sdr_error(log)
            if err or not os.path.isfile(out) or os.path.getsize(out) == 0:
                self.q.put(("error", (err or "Nothing recorded.") + "\n\nIs the RTL-SDR dongle plugged in, "
                            "and closed in every other program (SDR++…)?"))
                return
            self._decode_worker(out, freq)
        threading.Thread(target=work, daemon=True).start()

    def _guide(self, t0):
        """Tell the user when to press PAUSE, while rtl_433 records."""
        while self.busy:
            t = time.time() - t0
            if t >= RECORD_S:
                break
            self.q.put(("prog", t / RECORD_S))
            k = (t - LEAD_IN) / INTERVAL          # press number (float)
            if t < LEAD_IN:
                self.q.put(("prompt", "Get ready… press PAUSE in a moment", "#555"))
            elif k < PRESSES and (k - int(k)) * INTERVAL < 1.0:
                self.q.put(("prompt", f"▶ PRESS PAUSE NOW  ({int(k) + 1}/{PRESSES})", RED))
            elif k < PRESSES - 1:
                wait = max(1, math.ceil(INTERVAL - (k - int(k)) * INTERVAL))
                self.q.put(("prompt", f"wait… next press in {wait} s", "#555"))
            else:
                self.q.put(("prompt", "Done, keep still… (finishing the recording)", "#555"))
            time.sleep(0.1)

    def open_file(self):
        if self.busy:
            return
        p = filedialog.askopenfilename(title="rtl_433 recording", initialdir=REC_DIR,
                                       filetypes=[("rtl_433 IQ", "*.cu8"), ("All", "*.*")])
        if not p:
            return
        try:
            freq = self._freq()
        except ValueError as e:
            messagebox.showerror("RF Studio", str(e))
            return
        self._clear_code()
        self._busy(True)
        threading.Thread(target=self._decode_worker, args=(p, freq), daemon=True).start()

    def _decode_worker(self, path, freq):
        self.q.put(("prompt", "Looking for the remote code…", "#555"))
        try:
            res = studio_core.find_remotes(path, freq, progress=lambda f: self.q.put(("prog", f)))
            self.q.put(("found", res))
        except Exception as e:
            self.q.put(("error", f"Decoding error: {e}"))

    def _busy(self, on):
        self.busy = on
        self.rec_btn.state(["disabled"] if on else ["!disabled"])
        if on:
            self.prog["value"] = 0

    def _poll(self):
        try:
            while True:
                kind, *a = self.q.get_nowait()
                if kind == "prog":
                    if self.busy:
                        self.prog["value"] = a[0]
                elif kind == "prompt":
                    if self.busy:
                        self._set_prompt(a[0], a[1])
                elif kind == "error":
                    self._busy(False)
                    self._set_prompt("Recording failed, see the message.", RED)
                    self.status.set("Error.")
                    messagebox.showerror("RF Studio", a[0])
                elif kind == "found":
                    self._busy(False)
                    self.prog["value"] = 1
                    self._show(a[0])
        except queue.Empty:
            pass
        self.after(100, self._poll)

    # ------------------------------------------------------------ result
    def _clear_code(self):
        self.found = []
        self.code_var.set("")
        self.code_info.config(text="")
        self.pick_lbl.pack_forget()
        self.pick_cb.pack_forget()

    def _show(self, res):
        self.found = res["remotes"]
        if not self.found:
            self._set_prompt("No remote heard. Try again, closer to the dongle.", RED)
            self.status.set("No LoraTap remote heard" + (f" ({res['other']} other signals)." if res["other"] else ".")
                            + " Check that the dongle antenna is plugged in, and press the remote near it.")
            return
        if len(self.found) > 1:
            # most presses first: that is most likely the remote you were pressing
            self.found.sort(key=lambda r: -sum(h["presses"] for h in r["heard"]))
            self.pick_cb["values"] = [f"{r['code']}   ({self._heard(r)})" for r in self.found]
            self.pick_lbl.pack(side="left")
            self.pick_cb.pack(side="left", padx=8)
            self.pick_cb.current(0)
        self._use(0)
        self._set_prompt("✔ Code found! Click Copy, then paste it into Home Assistant.", GREEN)
        self.status.set("Remote code found.")

    @staticmethod
    def _heard(r):
        return ", ".join(f"channel {h['channel']} {h['command']} ×{h['presses']}" for h in r["heard"])

    def _use(self, i):
        r = self.found[i]
        self.code_var.set(r["code"])
        self.code_info.config(text=f"Heard: {self._heard(r)}   ·   {r['frequency_mhz']:.3f} MHz   ·   "
                                   "this one code covers all the channels of the remote.")

    def copy_code(self):
        code = self.code_var.get()
        if not code:
            messagebox.showinfo("RF Studio", "No code yet: click RECORD first.")
            return
        self.clipboard_clear()
        self.clipboard_append(code)
        self._set_prompt("✔ Copied! Now paste it into Home Assistant (Ctrl+V).", GREEN)
        self.status.set(f"{code} copied to the clipboard.")

    def show_help(self):
        if not self.full_img:
            return
        win = tk.Toplevel(self)
        win.title("Where to paste the code in Home Assistant")
        tk.Label(win, image=self.full_img).pack()
        ttk.Button(win, text="Close", command=win.destroy).pack(pady=6)


if __name__ == "__main__":
    App().mainloop()
