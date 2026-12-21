"""LoraTap shutter remote protocol (868 MHz, FSK, ~4750 bit/s).

Structure decoded from real captures:
- one key press = a 319-bit frame, sent twice (followed by 3.3 ms and 20 ms of high tone);
- the frame = a 160-bit block repeated twice (the last bit of the second copy is missing);
- inside the block:
    bits   0 to 72  : fixed start (sync), identical for every remote;
    bits  73 to 133 : remote identifier;
    bits 140, 141   : channel number (1 = 10, 2 = 01, 3 = 11, 4 = 00);
    bits 143, 146, 149 : command, exactly one set to 1 (Down, Stop, Up).
- there is no checksum: every code of a remote can be computed from a single one.
"""
from __future__ import annotations

import hashlib
import zlib

BLOCK = 160
FRAME = 319
BIT_US = 210.5
GAP_US = 3335
TAIL_US = 20000

CHANNEL_BITS = (140, 141)
CHANNELS = {1: "10", 2: "01", 3: "11", 4: "00"}
COMMAND_BITS = (143, 146, 149)
COMMANDS = {"Down": "100", "Stop": "010", "Up": "001"}
ORDER = ("Up", "Stop", "Down")

# fixed start shared by every known remote
SYNC = "010101010101010011010100110101101011001010110000001000101010"


def parse(frame: str):
    """Recognise a LoraTap frame. Returns dict(block, remote_id, channel, command),
    or None when the frame does not have the expected shape."""
    if len(frame) != FRAME or set(frame) - {"0", "1"}:
        return None
    block = frame[:BLOCK]
    if frame[BLOCK:] != block[:FRAME - BLOCK]:
        return None
    if not block.startswith(SYNC):
        return None
    ch_bits = "".join(block[i] for i in CHANNEL_BITS)
    cmd_bits = "".join(block[i] for i in COMMAND_BITS)
    channel = next((k for k, v in CHANNELS.items() if v == ch_bits), None)
    command = next((k for k, v in COMMANDS.items() if v == cmd_bits), None)
    if channel is None or command is None:
        return None
    return dict(block=block, remote_id=remote_id(block), channel=channel, command=command)


def remote_id(block: str) -> str:
    """Short readable identifier of the remote (from bits 73 to 139)."""
    return hashlib.sha1(block[73:140].encode()).hexdigest()[:6].upper()


def remote_code(block: str) -> str:
    """Remote code to type into Home Assistant: the 100 bits that follow the
    fixed start (normalised to channel 1 / Stop) in hex, plus a 3-digit check,
    grouped by 4. Example: LT-A218-...-7EA0."""
    norm = build_frame(block, 1, "Stop")[:BLOCK]
    body = f"{int(norm[len(SYNC):], 2):025X}"
    check = f"{zlib.crc32(body.encode()) & 0xFFF:03X}"
    raw = body + check
    return "LT-" + "-".join(raw[i:i + 4] for i in range(0, len(raw), 4))


def block_from_code(code: str) -> str:
    """Inverse of remote_code(). Raises ValueError for a mistyped code."""
    # "L" and "T" are not hex digits, so the prefix and dashes simply drop out
    raw = "".join(c for c in code.upper() if c in "0123456789ABCDEF")
    if len(raw) != 28:
        raise ValueError("a LoraTap remote code has 28 hex digits")
    body, check = raw[:25], raw[25:]
    if f"{zlib.crc32(body.encode()) & 0xFFF:03X}" != check:
        raise ValueError("check digits do not match: the code is mistyped")
    bits = f"{int(body, 16):0100b}"
    if len(bits) != BLOCK - len(SYNC):
        raise ValueError("invalid LoraTap remote code")
    return SYNC + bits


def build_frame(block: str, channel: int, command: str) -> str:
    b = list(block)
    for i, v in zip(CHANNEL_BITS, CHANNELS[channel]):
        b[i] = v
    for i, v in zip(COMMAND_BITS, COMMANDS[command]):
        b[i] = v
    blk = "".join(b)
    return blk + blk[:FRAME - BLOCK]


def _runs(bits: str):
    out, cur, n = [], bits[0], 0
    for c in bits:
        if c == cur:
            n += 1
        else:
            out.append((cur, n))
            cur, n = c, 1
    out.append((cur, n))
    return out


def pulses(frame: str) -> list:
    """send_raw() sequence, identical to the one validated on the shutters."""
    seq = []
    for tail in (GAP_US, TAIL_US):
        for c, n in _runs(frame):
            d = round(n * BIT_US)
            seq.append(d if c == "1" else -d)
        seq.append(tail)
    return seq
