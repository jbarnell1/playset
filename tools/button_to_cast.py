# /// script
# requires-python = ">=3.10"
# dependencies = ["pyserial", "pychromecast"]
# ///
"""Play a per-button sound on a Google Cast speaker when a Playset button is pressed.

The hub (firmware/hub_esp32) prints a line like `press button=1 seq=... mv=... rssi=...`
on its USB serial for every button press (the wired red button on the pair JST fires
button 1; wireless buttons fire their own id, 1-5). This bridge watches that serial line
and casts the pressed button's clip to a Nest/Chromecast, so the hub needs no speaker.

Each button plays a clip from its own theme folder (themes/<theme>/button-N/). The
theme follows the hub's active theme by default; pass --theme to force one. If a button
has several clips, one is chosen at random per press. The receiver is pre-warmed with a
silent clip so presses land warm (~0.1-0.2 s) instead of paying the ~1.8 s cold-launch.

    uv run tools/button_to_cast.py --port COM5 --speaker "My speaker"

Stop with Ctrl+C.
"""
from __future__ import annotations

import argparse
import http.server
import json
import random
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
import urllib.request
import wave
from functools import partial
from pathlib import Path

import pychromecast
import serial  # pyserial

PRESS_RE = re.compile(r"press button=(\d+)")
THEMES_ROOT = Path(__file__).resolve().parents[1] / "themes"
BUTTONS = (1, 2, 3, 4, 5)


def lan_ip(toward: str) -> str:
    """This PC's address on the same subnet as the speaker (so the URL is reachable)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((toward, 9))
        return s.getsockname()[0]
    finally:
        s.close()


def write_silence(path: Path, seconds: float = 0.25, rate: int = 16000) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))


def hub_active_theme(hub_url: str) -> str | None:
    try:
        with urllib.request.urlopen(f"{hub_url.rstrip('/')}/api/state", timeout=4) as r:
            return json.load(r).get("active_theme")
    except Exception as e:  # noqa: BLE001
        print(f"could not read hub theme ({e}); will pick a theme with clips")
        return None


def theme_clip_count(theme_dir: Path) -> int:
    return sum(len(list((theme_dir / f"button-{n}").glob("*.wav"))) for n in BUTTONS)


def choose_theme(preferred: str | None) -> Path:
    """Preferred theme if it has clips, else the theme under hub/themes with the most clips."""
    if preferred:
        d = THEMES_ROOT / preferred
        if d.is_dir() and theme_clip_count(d) > 0:
            return d
        print(f"theme {preferred!r} has no clips; falling back")
    candidates = [d for d in THEMES_ROOT.iterdir() if d.is_dir() and theme_clip_count(d) > 0]
    if not candidates:
        raise SystemExit(f"No theme under {THEMES_ROOT} has any .wav clips.")
    return max(candidates, key=theme_clip_count)


def build_clips(theme_dir: Path, serve_dir: Path, fallback_clip: Path) -> dict[int, list[str]]:
    """Copy each button's clips into serve_dir (unique names) and map button id -> URLs' filenames."""
    clips: dict[int, list[str]] = {}
    for n in BUTTONS:
        names: list[str] = []
        for wav in sorted((theme_dir / f"button-{n}").glob("*.wav")):
            dest = f"b{n}_{wav.name}"
            shutil.copy(wav, serve_dir / dest)
            names.append(dest)
        clips[n] = names
    # a shared fallback for any empty button
    fb = f"_fallback_{fallback_clip.name}"
    shutil.copy(fallback_clip, serve_dir / fb)
    for n in BUTTONS:
        if not clips[n]:
            clips[n] = [fb]
    return clips


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):  # keep the console clean
        pass


def serve(folder: Path) -> int:
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", 0), partial(QuietHandler, directory=str(folder)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def connect(speaker: str, timeout: float):
    casts, browser = pychromecast.get_chromecasts(timeout=timeout)
    match = [c for c in casts if c.cast_info.friendly_name.lower() == speaker.lower()
             or c.cast_info.host == speaker]
    if not match:
        names = [c.cast_info.friendly_name for c in casts]
        raise SystemExit(f"No Cast device {speaker!r}. Found: {names}")
    cast = match[0]
    cast.wait()
    browser.stop_discovery()
    return cast


def open_serial(port: str, baud: int) -> serial.Serial:
    # Do not assert DTR/RTS: avoids hard-resetting the ESP32-S3 when we attach.
    ser = serial.Serial()
    ser.port = port
    ser.baudrate = baud
    ser.timeout = 0.3
    ser.dtr = False
    ser.rts = False
    ser.open()
    return ser


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default="COM5", help="hub USB serial port")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--speaker", required=True, help="Cast friendly name or IP")
    ap.add_argument("--volume", type=float, default=0.12, help="speaker volume 0.0-1.0")
    ap.add_argument("--hub", default="http://playset.local", help="hub web UI, to read the active theme")
    ap.add_argument("--theme", help="force a theme (folder name under themes); default follows the hub")
    ap.add_argument("--discover-timeout", type=float, default=8.0)
    args = ap.parse_args()
    sys.stdout.reconfigure(line_buffering=True)  # so press lines show live when run in background

    preferred = args.theme or hub_active_theme(args.hub)
    theme_dir = choose_theme(preferred)
    serve_dir = Path(tempfile.mkdtemp(prefix="button_cast_"))
    fallback = next(iter(sorted(theme_dir.glob("button-*/*.wav"))), None)
    if fallback is None:
        raise SystemExit(f"theme {theme_dir.name} unexpectedly has no clips")
    clips = build_clips(theme_dir, serve_dir, fallback)
    silence = serve_dir / "_silence.wav"
    write_silence(silence)
    print(f"theme: {theme_dir.name}  clips per button: " + ", ".join(f"{n}:{len(clips[n])}" for n in BUTTONS))

    port_num = serve(serve_dir)
    print(f"connecting to {args.speaker!r} ...")
    cast = connect(args.speaker, args.discover_timeout)
    host = cast.cast_info.host
    base = f"http://{lan_ip(host)}:{port_num}"
    print(f"connected: {cast.cast_info.friendly_name!r} ({cast.cast_info.model_name}) at {host}")

    cast.set_volume(max(0.0, min(1.0, args.volume)))
    mc = cast.media_controller
    mc.play_media(f"{base}/{silence.name}", "audio/wav")  # pre-warm
    mc.block_until_active(timeout=10)
    print(f"pre-warmed. volume {args.volume:.2f}. listening on {args.port} - press a button (Ctrl+C to quit)")

    def url_for(button: int) -> str:
        choices = clips.get(button) or clips[BUTTONS[0]]
        return f"{base}/{random.choice(choices)}"

    ser = open_serial(args.port, args.baud)
    try:
        while True:
            try:
                raw = ser.readline()
            except serial.SerialException as e:
                print(f"serial error: {e}; reopening...")
                time.sleep(1)
                ser = open_serial(args.port, args.baud)
                continue
            if not raw:
                continue
            m = PRESS_RE.search(raw.decode(errors="replace").strip())
            if not m:
                continue
            button = int(m.group(1))
            url = url_for(button)
            t0 = time.monotonic()
            try:
                mc.play_media(url, "audio/wav")
                print(f"button {button} -> {url.rsplit('/', 1)[-1]} in {(time.monotonic() - t0) * 1000:.0f} ms")
            except Exception as e:  # noqa: BLE001 - keep the bridge alive
                print(f"button {button}: cast failed ({e}); reconnecting...")
                try:
                    cast = connect(args.speaker, args.discover_timeout)
                    cast.set_volume(max(0.0, min(1.0, args.volume)))
                    mc = cast.media_controller
                except SystemExit as e2:
                    print(e2)
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        ser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
