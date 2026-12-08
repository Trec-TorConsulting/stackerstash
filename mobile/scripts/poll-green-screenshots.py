#!/usr/bin/env python3
"""Poll CoreDevice screenshots until Capture guide corners turn #22C55E green."""
from __future__ import annotations

import os
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("STACKERS_SCREENSHOT_DIR", ROOT / "docs/device-verify/ios-4x"))
UDID = os.environ.get("STACKERS_IOS_UDID", "00008120-001831A621EB401E")
UIDN = os.getuid()
MINUTES = float(os.environ.get("STACKERS_POLL_MINUTES", "45"))
# Tuned for sips -Z 640 downsamples (full-res would need ~80+).
MIN_GREEN = int(os.environ.get("STACKERS_MIN_GREEN_PX", "10"))
GUIDE_RGB = (0x22, 0xC5, 0x5E)
ORANGE_RGB = (0xF5, 0x9E, 0x0B)


def try_launch_scan() -> None:
    cmd = [
        "launchctl",
        "asuser",
        str(UIDN),
        "/usr/bin/xcrun",
        "devicectl",
        "device",
        "process",
        "launch",
        "--device",
        UDID,
        "--activate",
        "--payload-url",
        "stackerstash://scan/capture",
        "com.stackerstash.mobile",
    ]
    try:
        subprocess.run(cmd, capture_output=True, text=True, timeout=12)
    except Exception as exc:
        print(f"LAUNCH_ERR {exc}", flush=True)


def capture_pair(dest_small: Path) -> Path | None:
    """Capture full screenshot, write 640px analysis copy; return full path."""
    raw = OUT / f"_full-{int(time.time() * 1000)}.png"
    cmd = [
        "launchctl",
        "asuser",
        str(UIDN),
        "/usr/bin/xcrun",
        "devicectl",
        "device",
        "capture",
        "screenshot",
        "--device",
        UDID,
        "--destination",
        str(raw),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
    if r.returncode != 0 or not raw.exists() or raw.stat().st_size < 10_000:
        try:
            raw.unlink()
        except OSError:
            pass
        return None
    subprocess.run(
        ["sips", "-Z", "640", str(raw), "--out", str(dest_small)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if not dest_small.exists() or dest_small.stat().st_size < 1000:
        try:
            raw.unlink()
        except OSError:
            pass
        return None
    return raw


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def decode_png(path: Path):
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    i = 8
    width = height = color_type = None
    idat: list[bytes] = []
    while i + 8 <= len(data):
        length = struct.unpack(">I", data[i : i + 4])[0]
        ctype = data[i + 4 : i + 8]
        chunk = data[i + 8 : i + 8 + length]
        i += 12 + length
        if ctype == b"IHDR":
            width, height = struct.unpack(">II", chunk[:8])
            bit_depth, color_type = chunk[8], chunk[9]
            if bit_depth != 8 or color_type not in (2, 6):
                return None
        elif ctype == b"IDAT":
            idat.append(chunk)
        elif ctype == b"IEND":
            break
    if not width or not idat or color_type is None:
        return None
    raw = zlib.decompress(b"".join(idat))
    bpp = 3 if color_type == 2 else 4
    stride = width * bpp
    out = bytearray(height * stride)
    prev = bytearray(stride)
    pos = 0
    for y in range(height):
        filt = raw[pos]
        pos += 1
        row = bytearray(raw[pos : pos + stride])
        pos += stride
        if filt == 1:
            for x in range(stride):
                left = row[x - bpp] if x >= bpp else 0
                row[x] = (row[x] + left) & 255
        elif filt == 2:
            for x in range(stride):
                row[x] = (row[x] + prev[x]) & 255
        elif filt == 3:
            for x in range(stride):
                left = row[x - bpp] if x >= bpp else 0
                row[x] = (row[x] + ((left + prev[x]) >> 1)) & 255
        elif filt == 4:
            for x in range(stride):
                left = row[x - bpp] if x >= bpp else 0
                up = prev[x]
                ul = prev[x - bpp] if x >= bpp else 0
                row[x] = (row[x] + _paeth(left, up, ul)) & 255
        elif filt != 0:
            return None
        out[y * stride : (y + 1) * stride] = row
        prev = row
    return width, height, bpp, bytes(out)


def _near(r: int, g: int, b: int, target: tuple[int, int, int], tol: int = 28) -> bool:
    tr, tg, tb = target
    return abs(r - tr) <= tol and abs(g - tg) <= tol and abs(b - tb) <= tol


def _center_luma_stats(width: int, height: int, bpp: int, pix: bytes) -> tuple[float, float]:
    """Mean/variance of luma in the central viewfinder (detect empty-wall false greens)."""
    ys, ye = int(height * 0.28), int(height * 0.55)
    xs, xe = int(width * 0.25), int(width * 0.75)
    n = 0
    total = 0.0
    for y in range(ys, ye, 3):
        for x in range(xs, xe, 3):
            o = (y * width + x) * bpp
            total += 0.299 * pix[o] + 0.587 * pix[o + 1] + 0.114 * pix[o + 2]
            n += 1
    if n < 8:
        return 0.0, 0.0
    mean = total / n
    var = 0.0
    for y in range(ys, ye, 3):
        for x in range(xs, xe, 3):
            o = (y * width + x) * bpp
            luma = 0.299 * pix[o] + 0.587 * pix[o + 1] + 0.114 * pix[o + 2]
            d = luma - mean
            var += d * d
    return mean, var / n


def analyze(path: Path) -> tuple[bool, int, int, bool]:
    """Return (is_scan_ui, guide_green_count, guide_orange_count, has_subject_texture)."""
    decoded = decode_png(path)
    if not decoded:
        return False, 0, 0, False
    width, height, bpp, pix = decoded
    y0, y1 = int(height * 0.76), int(height * 0.88)
    x0, x1 = int(width * 0.42), int(width * 0.58)
    bright = 0
    for y in range(y0, y1, 2):
        for x in range(x0, x1, 2):
            o = (y * width + x) * bpp
            r, g, b = pix[o], pix[o + 1], pix[o + 2]
            if r > 210 and g > 210 and b > 210:
                bright += 1
    # Count guide colors only in the viewfinder body — exclude top Auto chip and
    # bottom zoom/shutter chrome (active 2x pill is #F59E0B and drowned green locks).
    orange = green = 0
    for y in range(int(height * 0.18), int(height * 0.58), 2):
        for x in range(int(width * 0.06), int(width * 0.94), 2):
            o = (y * width + x) * bpp
            r, g, b = pix[o], pix[o + 1], pix[o + 2]
            if _near(r, g, b, ORANGE_RGB, tol=22):
                orange += 1
            elif _near(r, g, b, GUIDE_RGB, tol=22):
                green += 1
    # Shutter whites (lower) + any guide color in the body → Scan Capture.
    on_scan = (bright >= 4 and (orange + green) >= 20) or green >= 10
    _mean, variance = _center_luma_stats(width, height, bpp, pix)
    # Empty beige walls are low-variance; desk items add texture.
    has_subject_texture = variance >= 180.0
    return on_scan, green, orange, has_subject_texture


def cleanup_temps(keep: Path | None = None) -> None:
    for pattern in ("_poll-*.png", "_full-*.png", "*.fullpath"):
        for old in OUT.glob(pattern):
            if keep is not None and old == keep:
                continue
            try:
                old.unlink()
            except OSError:
                pass


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + MINUTES * 60
    saved_green = 0
    last_green = False
    n = 0
    # Only open Capture once at start (and after repeated screenshot failures).
    # Periodic stackerstash://scan relaunches wipe ScanReview mid-identify and
    # bounce the user back to Capture before they can save to Vault.
    launched_once = False
    fail_streak = 0
    print(f"POLL_START out={OUT} minutes={MINUTES}", flush=True)
    while time.time() < deadline:
        n += 1
        if not launched_once:
            try_launch_scan()
            launched_once = True
        elif fail_streak >= 6:
            print("RELAUNCH after screenshot failures", flush=True)
            try_launch_scan()
            fail_streak = 0
        ts = time.strftime("%Y%m%d-%H%M%S")
        tmp = OUT / f"_poll-{ts}.png"
        try:
            full = capture_pair(tmp)
            if full is None:
                fail_streak += 1
                print(f"FAIL n={n}", flush=True)
                time.sleep(2)
                continue
            fail_streak = 0
            on_scan, g, o, has_subject = analyze(tmp)
            # Prefer clear green-dominant brackets over a real desk subject
            # (reject empty-room / cable false locks).
            is_green = on_scan and g >= MIN_GREEN and g > o and has_subject
            print(
                f"n={n} scan={on_scan} guide_green={g} guide_orange={o} "
                f"subject={has_subject} green={is_green}",
                flush=True,
            )
            if is_green and not last_green:
                saved_green += 1
                dest = OUT / f"auto-green-{saved_green}-{ts}.png"
                full.rename(dest)
                try:
                    tmp.unlink()
                except OSError:
                    pass
                print(f"SAVED_GREEN {dest}", flush=True)
                last_green = True
                cleanup_temps()
            else:
                if not is_green:
                    last_green = False
                try:
                    full.unlink()
                except OSError:
                    pass
                pending = OUT / "poll-pending.png"
                try:
                    if pending.exists():
                        pending.unlink()
                except OSError:
                    pass
                tmp.rename(pending)
                cleanup_temps(keep=pending)
        except Exception as exc:
            print(f"LOOP_ERR {exc}", flush=True)
            cleanup_temps()
            time.sleep(1)
            continue
        time.sleep(1.0)
    print(f"POLL_DONE saved_green={saved_green}", flush=True)
    return 0 if saved_green else 1


if __name__ == "__main__":
    sys.exit(main())
