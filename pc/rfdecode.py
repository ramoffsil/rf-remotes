"""RF Studio decoding engine (pure Python, no dependencies).

Reads a raw rtl_433 recording (.cu8: interleaved unsigned I/Q bytes),
finds the radio bursts, detects the modulation (FSK or OOK), measures the bit
duration, extracts the frames and builds the pulse sequence to replay
(positive = high level / high tone, negative = low level / low tone).

Command line:
    python rfdecode.py recording.cu8 [frequency_MHz] [sample_rate_Hz]
"""
from __future__ import annotations

import math
import sys
from array import array
from dataclasses import dataclass, field

DEFAULT_FS = 1024000.0


# --------------------------------------------------------------------------
# Structures
# --------------------------------------------------------------------------
@dataclass
class Burst:
    start_s: float
    length_ms: float
    modulation: str = "?"          # "FSK" or "OOK"
    center_khz: float = 0.0        # offset from the listening frequency
    dev_khz: float = 0.0           # FSK deviation (half the gap between the 2 tones)
    power: float = 0.0
    bit_us: float = 0.0
    runs: list = field(default_factory=list)     # [(high_level: bool, duration_us)]
    frames: list = field(default_factory=list)   # bit strings
    pulses: list = field(default_factory=list)   # signed durations to replay (us)
    signature: str = ""                           # most frequent frame

    def summary(self) -> str:
        return (f"t={self.start_s:7.3f}s  {self.length_ms:6.1f} ms  {self.modulation}  "
                f"center {self.center_khz:+.1f} kHz  dev {self.dev_khz:.1f} kHz  "
                f"bit {self.bit_us:.1f} us  frames {len(self.frames)}")


@dataclass
class Command:
    """A group of identical bursts = one remote-control key."""
    bursts: list
    modulation: str
    center_khz: float
    dev_khz: float
    bit_us: float
    frame: str
    pulses: list
    presses: int
    consistent: bool

    @property
    def duration_ms(self) -> float:
        return sum(abs(p) for p in self.pulses) / 1000.0


# --------------------------------------------------------------------------
# Reading and burst detection
# --------------------------------------------------------------------------
def load_cu8(path: str) -> array:
    raw = array('B')
    with open(path, 'rb') as f:
        raw.frombytes(f.read())
    return raw


def find_bursts(raw: array, fs: float = DEFAULT_FS, min_ms: float = 2.0,
                merge_ms: float = 20.0, progress=None) -> list:
    n = len(raw) // 2
    blk = max(16, int(fs * 0.0005))           # 0.5 ms blocks
    pw = []
    nblocks = (n - blk) // blk
    for bi, b in enumerate(range(0, n - blk, blk)):
        s = 0.0
        for k in range(b, b + blk, 4):
            i = raw[2 * k] - 127.5
            q = raw[2 * k + 1] - 127.5
            s += i * i + q * q
        pw.append(s / (blk / 4))
        if progress and bi % 4000 == 0:
            progress(bi / max(1, nblocks))
    if not pw:
        return []
    srt = sorted(pw)
    noise = srt[len(srt) // 2]
    peak = srt[-1]
    thr = max(noise * 10.0 + 1.0, noise + (peak - noise) * 0.002)

    found = []
    on = None
    for idx, p in enumerate(pw):
        if p > thr and on is None:
            on = idx
        elif p <= thr and on is not None:
            if (idx - on) * blk >= fs * min_ms / 1000:
                found.append([on * blk, idx * blk])
            on = None
    merged = []
    for a, b in found:
        if merged and a - merged[-1][1] < fs * merge_ms / 1000:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    bursts = []
    for a, b in merged:
        m = max(0, a // blk), min(len(pw), b // blk)
        bp = sum(pw[m[0]:m[1]]) / max(1, m[1] - m[0])
        bursts.append((a, b, bp))
    return bursts


# --------------------------------------------------------------------------
# Demodulation
# --------------------------------------------------------------------------
def _moving_average(x: list, w: int) -> list:
    if w <= 1 or len(x) <= w:
        return list(x)
    out = []
    acc = sum(x[:w])
    for k in range(w, len(x)):
        out.append(acc / w)
        acc += x[k] - x[k - w]
    return out


def _amplitude(raw, a, b):
    return [math.hypot(raw[2 * k] - 127.5, raw[2 * k + 1] - 127.5) for k in range(a, b)]


def _inst_freq(raw, a, b, fs):
    out = []
    pi = raw[2 * a] - 127.5
    pq = raw[2 * a + 1] - 127.5
    k2 = fs / (2 * math.pi)
    for k in range(a + 1, b):
        i = raw[2 * k] - 127.5
        q = raw[2 * k + 1] - 127.5
        out.append(math.atan2(q * pi - i * pq, i * pi + q * pq) * k2)
        pi, pq = i, q
    return out


def _runs(levels: list, fs: float) -> list:
    if not levels:
        return []
    runs = []
    cur = levels[0]
    cnt = 0
    for v in levels:
        if v == cur:
            cnt += 1
        else:
            runs.append((cur, cnt / fs * 1e6))
            cur, cnt = v, 1
    runs.append((cur, cnt / fs * 1e6))
    return runs


def _clean(runs: list, min_us: float) -> list:
    """Merge glitches shorter than min_us into the previous run."""
    out = []
    for lvl, d in runs:
        if out and d < min_us:
            out[-1] = (out[-1][0], out[-1][1] + d)
        elif out and out[-1][0] == lvl:
            out[-1] = (lvl, out[-1][1] + d)
        else:
            out.append((lvl, d))
    # second pass to join runs that became neighbours
    out2 = []
    for lvl, d in out:
        if out2 and out2[-1][0] == lvl:
            out2[-1] = (lvl, out2[-1][1] + d)
        else:
            out2.append((lvl, d))
    return out2


def estimate_bit(runs: list) -> float:
    """Elementary duration: the most frequent short run, refined so that
    every run is an integer multiple of it."""
    ds = sorted(d for _, d in runs if 40 <= d <= 5000)
    if len(ds) < 4:
        return 0.0
    p10 = ds[max(0, len(ds) // 10)]
    short = [d for d in ds if d <= p10 * 1.5]
    t0 = sorted(short)[len(short) // 2]
    best = None
    lo, hi = int(t0 * 0.8 * 10), int(t0 * 1.2 * 10)
    usable = [d for d in ds if d <= t0 * 12]
    for t10 in range(lo, hi + 1):
        t = t10 / 10.0
        err = 0.0
        for d in usable:
            m = max(1, round(d / t))
            err += (d / t - m) ** 2
        if best is None or err < best[0]:
            best = (err, t)
    return best[1]


def _frames(runs: list, T: float) -> list:
    frames, cur = [], []
    for lvl, d in runs:
        m = round(d / T)
        if m > 10:
            if cur:
                frames.append(''.join(cur))
            cur = []
            continue
        cur.extend(['1' if lvl else '0'] * max(1, m))
    if cur:
        frames.append(''.join(cur))
    return [f for f in frames if len(f) >= 16]


def _pulses(runs: list, T: float, quantize: bool) -> list:
    out = []
    for lvl, d in runs:
        m = round(d / T) if T else 0
        if quantize and 1 <= m <= 10:
            v = round(m * T)
        else:
            v = round(d / 10.0) * 10          # long runs: measured duration
        v = min(v, 30000)
        out.append(v if lvl else -v)
    # neither start nor end with a useless low level
    while out and out[0] < 0:
        out.pop(0)
    while out and out[-1] < 0:
        out.pop()
    return out


def analyse_burst(raw: array, a: int, b: int, power: float, fs: float = DEFAULT_FS) -> Burst:
    bu = Burst(start_s=a / fs, length_ms=(b - a) / fs * 1000, power=power)
    if b - a < 200:
        return bu
    amp = _moving_average(_amplitude(raw, a, b), max(1, int(fs * 5e-6)))
    srt = sorted(amp)
    amax = srt[int(len(srt) * 0.95)]
    low_frac = sum(1 for v in amp if v < amax * 0.3) / len(amp)

    if low_frac < 0.15:
        # continuous carrier -> FSK
        bu.modulation = "FSK"
        f = _moving_average(_inst_freq(raw, a, b, fs), max(1, int(fs * 10e-6)))
        fs_sorted = sorted(f)
        lo = fs_sorted[len(f) // 10]
        hi = fs_sorted[len(f) * 9 // 10]
        mid = (lo + hi) / 2
        bu.center_khz = mid / 1000
        bu.dev_khz = (hi - lo) / 2000
        runs = _runs([v > mid for v in f], fs)
        quantize = True
    else:
        bu.modulation = "OOK"
        thr = amax * 0.5
        runs = _runs([v > thr for v in amp], fs)
        quantize = False

    runs = _clean(runs, 30.0)
    T = estimate_bit(runs)
    if T:
        runs = _clean(runs, T / 3)
        T = estimate_bit(runs) or T
    bu.bit_us = T
    bu.runs = runs
    if T:
        bu.frames = _frames(runs, T)
        if bu.modulation == "FSK":
            # the first bits (carrier ramp-up) vary from press to press:
            # align every frame on the start of the preamble
            bu.frames = [f.lstrip('1') for f in bu.frames if len(f.lstrip('1')) >= 16]
        bu.pulses = _pulses(runs, T, quantize)
        if bu.frames:
            counts = {}
            for fr in bu.frames:
                counts[fr] = counts.get(fr, 0) + 1
            bu.signature = max(counts.items(), key=lambda kv: (kv[1], len(kv[0])))[0]
    return bu


# --------------------------------------------------------------------------
# Grouping into commands
# --------------------------------------------------------------------------
def _same_frame(a: str, b: str) -> bool:
    """Compare two frames from their end (a burst cut at its start keeps
    an intact end). No tolerance: two keys of the same remote often
    differ by only 2 bits."""
    k = min(len(a), len(b))
    if k < 16 or k < 0.4 * max(len(a), len(b)):
        return False
    return a[-k:] == b[-k:]


def group_commands(bursts: list) -> list:
    """Group the bursts that carry the same frame."""
    groups = []
    for bu in bursts:
        if not bu.signature:
            continue
        placed = False
        for g in groups:
            ref = g[0].signature
            if (g[0].modulation == bu.modulation
                    and abs(g[0].center_khz - bu.center_khz) < 30
                    and _same_frame(ref, bu.signature)):
                g.append(bu)
                placed = True
                break
        if not placed:
            groups.append([bu])
    cmds = []
    for g in groups:
        # reference burst: the longest (complete burst), then the strongest
        ref = max(g, key=lambda x: (round(x.length_ms), x.power))
        ok = all(x.signature[-len(ref.signature):] == ref.signature[-len(x.signature):]
                 for x in g)
        cmds.append(Command(
            bursts=g, modulation=ref.modulation, center_khz=ref.center_khz,
            dev_khz=ref.dev_khz, bit_us=ref.bit_us, frame=ref.signature,
            pulses=ref.pulses, presses=len(g), consistent=ok))
    # first what is close to the listening frequency, then the most presses
    cmds.sort(key=lambda c: (abs(c.center_khz) > 150, -c.presses, -c.duration_ms))
    return cmds


def decode_file(path: str, fs: float = DEFAULT_FS, progress=None):
    raw = load_cu8(path)
    found = find_bursts(raw, fs, progress=progress)
    bursts = [analyse_burst(raw, a, b, p, fs) for a, b, p in found]
    return bursts, group_commands(bursts)


# --------------------------------------------------------------------------
# ESPHome YAML generation
# --------------------------------------------------------------------------
def yaml_button(name: str, cmd: Command, freq_mhz: float) -> str:
    seq = "{" + ", ".join(str(p) for p in cmd.pulses) + "}"
    real = freq_mhz + cmd.center_khz / 1000
    if cmd.modulation == "FSK":
        info = (f"FSK ~{real:.3f} MHz, dev {cmd.dev_khz:.0f} kHz, "
                f"bit {cmd.bit_us:.1f} us ({1e6 / cmd.bit_us:.0f} bit/s)")
        return (f'  - platform: template\n'
                f'    name: "{name}"\n'
                f'    on_press:\n'
                f'      - lambda: |-\n'
                f'          // {info}\n'
                f'          id(rfm69)->send_raw({seq}, 1, 0);\n')
    info = f"OOK ~{real:.3f} MHz, base pulse {cmd.bit_us:.0f} us"
    code = "[" + ", ".join(str(p) for p in cmd.pulses) + "]"
    return (f'  - platform: template\n'
            f'    name: "{name}"\n'
            f'    on_press:\n'
            f'      # {info}\n'
            f'      - remote_transmitter.transmit_raw:\n'
            f'          code: {code}\n'
            f'          repeat:\n'
            f'            times: 3\n'
            f'            wait_time: 10ms\n')


def describe(cmd: Command, freq_mhz: float) -> str:
    real = freq_mhz + cmd.center_khz / 1000
    lines = []
    if abs(cmd.center_khz) > 150:
        lines.append("(far from the listening frequency: probably another device)")
    lines += [
        f"Modulation: {cmd.modulation}",
        f"Estimated real frequency: {real:.3f} MHz (offset {cmd.center_khz:+.1f} kHz)",
    ]
    if cmd.modulation == "FSK":
        lines.append(f"Deviation: +/-{cmd.dev_khz:.1f} kHz")
    lines += [
        f"Bit duration: {cmd.bit_us:.1f} us ({1e6 / cmd.bit_us:.0f} bit/s)" if cmd.bit_us else "Bit duration: ?",
        f"Presses captured: {cmd.presses}",
        "Fixed code (identical on every press)" if cmd.consistent and cmd.presses > 1
        else ("Only one press captured: press a second time to check" if cmd.presses == 1
              else "WARNING: the presses differ (rolling code?)"),
        f"Frame ({len(cmd.frame)} bits): {cmd.frame}",
        f"Sequence to replay: {len(cmd.pulses)} durations, {cmd.duration_ms:.1f} ms",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    path = sys.argv[1]
    freq = float(sys.argv[2]) if len(sys.argv) > 2 else 868.36
    fs = float(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_FS
    bursts, cmds = decode_file(path, fs)
    print(f"{len(bursts)} burst(s):")
    for bu in bursts:
        print("  " + bu.summary())
    for i, c in enumerate(cmds):
        print(f"\n=== Command {i + 1} ===")
        print(describe(c, freq))
