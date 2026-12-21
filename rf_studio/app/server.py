"""RF Studio add-on: web page (ingress) to learn remotes and add them to RF Remotes."""
from __future__ import annotations

import json
import os
import signal
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import studio_core
from studio_core import HAError, HomeAssistant

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", "8099"))
HA = HomeAssistant(os.environ.get("HA_URL", "http://supervisor/core"),
                   os.environ.get("SUPERVISOR_TOKEN", os.environ.get("HA_TOKEN", "")))
RTL = studio_core.find_rtl433(HERE)

lock = threading.Lock()
state = dict(sdr=False, sdr_msg="Checking the RTL-SDR dongle…",
             job=dict(state="idle", progress=0.0, message="", result=None))


def set_job(**kw):
    with lock:
        state["job"].update(kw)


def probe():
    ok, msg = studio_core.probe_sdr(RTL)
    with lock:
        state.update(sdr=ok, sdr_msg=msg)


def record_job(freq: float, seconds: int, gain: str):
    fd, out = tempfile.mkstemp(suffix=".cu8")
    os.close(fd)
    try:
        set_job(state="recording", progress=0.0, result=None,
                message=f"Recording {seconds} s on {freq:.3f} MHz: press a key of the remote now, 2 or 3 times…")
        t0 = time.time()
        done = threading.Event()

        def tick():
            while not done.is_set():
                set_job(progress=min(0.99, (time.time() - t0) / seconds))
                time.sleep(0.3)
        threading.Thread(target=tick, daemon=True).start()
        try:
            _code, log = studio_core.run(studio_core.record_cmd(RTL, freq, seconds, out, gain), timeout=seconds + 30)
        finally:
            done.set()
        err = studio_core.sdr_error(log)
        if err or os.path.getsize(out) == 0:
            with lock:
                state.update(sdr=False, sdr_msg=err or "Nothing recorded.")
            set_job(state="error", message=err or ("Nothing recorded: " + log[-300:]))
            return
        set_job(state="decoding", progress=0.0, message="Decoding…")
        res = studio_core.find_remotes(out, freq, progress=lambda f: set_job(progress=f))
        n = len(res["remotes"])
        msg = ("No LoraTap remote heard. Check the frequency and press the key closer to the dongle."
               if not n else "Remote code found." if n == 1 else f"{n} remotes heard: pick yours.")
        set_job(state="done", progress=1.0, message=msg, result=res)
    except Exception as e:  # report anything to the page
        set_job(state="error", message=f"Error: {e}")
    finally:
        try:
            os.remove(out)
        except OSError:
            pass


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return {}

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if path == "/api/status":
            with lock:
                return self._send(200, dict(sdr=state["sdr"], sdr_msg=state["sdr_msg"], job=state["job"],
                                            presets=studio_core.PRESETS))
        if path == "/api/ha":
            try:
                return self._send(200, dict(transmitters=HA.transmitters(), remotes=HA.remotes()))
            except HAError as e:
                return self._send(200, dict(error=str(e), transmitters=[], remotes=[]))
        self._send(404, dict(error="not found"))

    def do_POST(self):
        path = self.path.split("?")[0]
        body = self._body()
        if path == "/api/probe":
            with lock:
                busy = state["job"]["state"] in ("recording", "decoding")
            if not busy:
                probe()
            with lock:
                return self._send(200, dict(sdr=state["sdr"], sdr_msg=state["sdr_msg"]))
        if path == "/api/record":
            with lock:
                if state["job"]["state"] in ("recording", "decoding"):
                    return self._send(409, dict(error="A recording is already running."))
                state["job"].update(state="recording", progress=0.0, message="Starting…", result=None)
            try:
                freq = float(body.get("freq", 868.36))
                seconds = max(3, min(60, int(body.get("seconds", 8))))
            except (TypeError, ValueError):
                set_job(state="error", message="Invalid frequency or duration.")
                return self._send(400, dict(error="Invalid frequency or duration."))
            threading.Thread(target=record_job, args=(freq, seconds, str(body.get("gain", "20"))),
                             daemon=True).start()
            return self._send(200, dict(ok=True))
        if path == "/api/check_code":
            try:
                return self._send(200, dict(ok=True, code=studio_core.normalise_code(body.get("code", ""))))
            except ValueError as e:
                return self._send(200, dict(ok=False, error=str(e)))
        if path == "/api/add":
            try:
                code = studio_core.normalise_code(body.get("code", ""))
            except ValueError as e:
                return self._send(200, dict(ok=False, error=f"Invalid remote code: {e}"))
            name = str(body.get("name", "")).strip()
            chans = [int(c) for c in body.get("channels", []) if str(c) in ("1", "2", "3", "4")]
            if not name or not chans:
                return self._send(200, dict(ok=False, error="Give a name and select at least one channel."))
            try:
                msg = HA.add_remote(name, code, chans, str(body.get("transmitter", "")))
                return self._send(200, dict(ok=True, message=msg))
            except HAError as e:
                return self._send(200, dict(ok=False, error=str(e)))
        self._send(404, dict(error="not found"))


if __name__ == "__main__":
    # The server runs as PID 1 in the container, where SIGTERM is ignored by default:
    # without this, stopping the add-on waits for the timeout and ends in an error state.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    threading.Thread(target=probe, daemon=True).start()
    print(f"RF Studio add-on listening on port {PORT} (rtl_433: {RTL or 'not found'})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
