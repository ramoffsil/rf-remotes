"""RF Studio core, shared by the Windows app and the Home Assistant add-on.

- record():      capture raw IQ with rtl_433 (RTL-SDR dongle)
- find_remotes(): decode a capture and return the LoraTap remotes heard,
                  each with the remote code to give to Home Assistant
- HomeAssistant: list / add remotes of the RF Remotes integration through
                  the Home Assistant REST API (config flow)
Pure standard library.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

import loratap
import rfdecode

FS = 1024000
PRESETS = {
    "868.36 MHz (LoraTap)": 868.36,
    "868.30 MHz": 868.30,
    "433.92 MHz": 433.92,
}


# --------------------------------------------------------------------------
# Capture
# --------------------------------------------------------------------------
def find_rtl433(app_dir: str) -> str:
    """rtl_433 next to the app (Windows) or on the PATH (add-on)."""
    for p in (os.path.join(app_dir, "rtl_433", "rtl_433.exe"),
              os.path.join(app_dir, "rtl_433.exe")):
        if os.path.isfile(p):
            return p
    for d in os.environ.get("PATH", "").split(os.pathsep):
        p = os.path.join(d, "rtl_433")
        if os.path.isfile(p):
            return p
    return ""


def record_cmd(exe: str, freq_mhz: float, seconds: int, out: str, gain: str = "20") -> list:
    args = [exe, "-f", f"{freq_mhz}M", "-s", str(FS), "-R", "0", "-w", out, "-T", str(int(seconds))]
    if gain and gain != "0":
        args[1:1] = ["-g", gain]
    return args


def run(args: list, timeout: float):
    """Run rtl_433; returns (returncode, last lines of its output)."""
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       errors="replace", timeout=timeout, creationflags=flags,
                       cwd=os.path.dirname(args[0]) or None)
    return p.returncode, "\n".join(p.stdout.splitlines()[-15:])


def sdr_error(log: str) -> str:
    """Readable reason when rtl_433 could not use the dongle, else ''."""
    low = log.lower()
    if "no supported devices" in low or "no matching devices" in low:
        return "No RTL-SDR dongle found."
    if "usb_claim_interface" in low or "busy" in low or "failed to open" in low:
        return "The RTL-SDR dongle is busy (another program is using it)."
    return ""


def probe_sdr(exe: str) -> tuple[bool, str]:
    """Is a dongle usable? Opens it for one second without writing anything."""
    if not exe:
        return False, "rtl_433 not found."
    try:
        code, log = run([exe, "-R", "0", "-T", "1"], timeout=20)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"rtl_433 could not start: {e}"
    err = sdr_error(log)
    if err:
        return False, err
    if "found" in log.lower() or "tuned to" in log.lower() or code == 0:
        return True, "RTL-SDR dongle ready."
    return False, log[-300:]


# --------------------------------------------------------------------------
# Decoding
# --------------------------------------------------------------------------
def find_remotes(path: str, listen_mhz: float, progress=None) -> dict:
    """Decode a capture. Returns {"remotes": [...], "other": n}.
    Each remote: code, id, frequency, heard = [{channel, command, presses}]."""
    _bursts, cmds = rfdecode.decode_file(path, FS, progress=progress)
    remotes: dict[str, dict] = {}
    other = 0
    for c in cmds:
        p = loratap.parse(c.frame) if c.frame else None
        if not p:
            other += 1
            continue
        code = loratap.remote_code(p["block"])
        r = remotes.setdefault(code, dict(code=code, id=p["remote_id"], heard=[],
                                          frequency_mhz=round(listen_mhz + c.center_khz / 1000, 3)))
        h = next((h for h in r["heard"] if (h["channel"], h["command"]) == (p["channel"], p["command"])), None)
        if h:
            h["presses"] += c.presses
        else:
            r["heard"].append(dict(channel=p["channel"], command=p["command"], presses=c.presses))
    for r in remotes.values():
        r["heard"].sort(key=lambda h: (h["channel"], loratap.ORDER.index(h["command"])))
        r["channels"] = sorted({h["channel"] for h in r["heard"]})
    return dict(remotes=list(remotes.values()), other=other)


def normalise_code(text: str) -> str:
    """Check a typed code; returns its canonical spelling (ValueError if wrong)."""
    return loratap.remote_code(loratap.block_from_code(text))


# --------------------------------------------------------------------------
# Home Assistant (RF Remotes integration)
# --------------------------------------------------------------------------
class HAError(Exception):
    pass


class HomeAssistant:
    """base: http://host:8123 (token: long-lived access token)
    or http://supervisor/core inside an add-on (token: SUPERVISOR_TOKEN)."""

    DOMAIN = "rf_remotes"

    def __init__(self, base: str, token: str, timeout: float = 15):
        self.base = base.rstrip("/")
        self.token = token.strip()
        self.timeout = timeout

    def _req(self, method: str, path: str, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                txt = r.read().decode()
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise HAError("Home Assistant refused the access token (401).") from None
            raise HAError(f"Home Assistant error {e.code}: {e.read().decode(errors='replace')[:200]}") from None
        except (urllib.error.URLError, OSError) as e:
            raise HAError(f"Cannot reach Home Assistant at {self.base}: {getattr(e, 'reason', e)}") from None
        return json.loads(txt) if txt else None

    def check(self) -> str:
        cfg = self._req("GET", "/api/config")
        return f"Connected to {cfg.get('location_name', 'Home Assistant')} ({cfg.get('version', '?')})"

    def transmitters(self) -> list:
        services = self._req("GET", "/api/services")
        esphome = next((d for d in services if d["domain"] == "esphome"), {"services": {}})
        return sorted(s for s in esphome["services"] if s.endswith("rf_send"))

    def remotes(self) -> list:
        entries = self._req("GET", f"/api/config/config_entries/entry?domain={self.DOMAIN}")
        return [dict(title=e["title"], entry_id=e["entry_id"], state=e.get("state")) for e in entries]

    def add_remote(self, name: str, code: str, channels: list, transmitter: str = "") -> str:
        flow = self._req("POST", "/api/config/config_entries/flow",
                         {"handler": self.DOMAIN, "show_advanced_options": False})
        if flow.get("type") == "abort":
            raise HAError(_ABORTS.get(flow.get("reason"), f"Aborted: {flow.get('reason')}"))
        if not transmitter:
            options = self.transmitters()
            if not options:
                raise HAError(_ABORTS["no_transmitter"])
            transmitter = options[0]
        res = self._req("POST", f"/api/config/config_entries/flow/{flow['flow_id']}", {
            "name": name, "remote_code": code, "transmitter": transmitter,
            "channels": [str(c) for c in channels]})
        if res.get("type") == "create_entry":
            return f"Remote \"{res.get('title', name)}\" added to Home Assistant."
        if res.get("type") == "abort":
            self._cancel(flow)
            raise HAError(_ABORTS.get(res.get("reason"), f"Aborted: {res.get('reason')}"))
        self._cancel(flow)
        errors = res.get("errors") or {}
        raise HAError("; ".join(_ERRORS.get(v, v) for v in errors.values()) or "Not accepted by Home Assistant.")

    def _cancel(self, flow):
        try:
            self._req("DELETE", f"/api/config/config_entries/flow/{flow['flow_id']}")
        except HAError:
            pass


_ABORTS = {
    "no_transmitter": "No ESPHome node with the rf_send action is online in Home Assistant.",
    "already_configured": "This remote is already in Home Assistant.",
}
_ERRORS = {
    "invalid_code": "Invalid remote code.",
    "no_channel": "Select at least one channel.",
}
