"""Send a themes folder from this computer to the ESP32 hub.

    uv run python -m playset_hub.upload_esp32 http://playset.local themes
    uv run python -m playset_hub.upload_esp32 http://playset.local themes --theme spaceship --wipe

Every clip (mp3, m4a, wav, ogg, ... anything ffmpeg reads) is converted to the
format the hub plays: 16 kHz, mono, 16-bit WAV, loudness-normalised so recordings
and sound effects play at the same level. Layout on both sides:

    themes/<theme>/theme.json
    themes/<theme>/select.<ext>           (optional)
    themes/<theme>/button-N/<clip>.<ext>
    themes/_system/startup.<ext>          (optional)

Needs ffmpeg on PATH. Standard library only otherwise.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path

from .themes import AUDIO_EXTS

SAMPLE_RATE = 16000
MAX_PATH = 99  # the hub rejects longer paths
BUTTON_DIR = re.compile(r"^button-[1-5]$")


@dataclass(frozen=True)
class Item:
    local: Path
    remote: str        # path on the hub, under /themes/
    convert: bool      # audio that needs converting to WAV


def safe_name(stem: str) -> str:
    """Lowercase, a-z 0-9 - _ only, so hub paths stay short and predictable."""
    s = re.sub(r"[^a-z0-9_-]+", "-", stem.lower()).strip("-")
    return (s or "clip")[:40]


def plan(themes_dir: Path, only_theme: str | None = None) -> list[Item]:
    items: list[Item] = []
    for theme in sorted(p for p in themes_dir.iterdir() if p.is_dir() and not p.name.startswith(".")):
        if only_theme and theme.name != only_theme:
            continue
        tid = theme.name if theme.name == "_system" else safe_name(theme.name)
        base = f"/themes/{tid}"
        for f in sorted(theme.iterdir()):
            if f.is_file() and f.name == "theme.json":
                items.append(Item(f, f"{base}/theme.json", False))
            elif f.is_file() and f.suffix.lower() in AUDIO_EXTS and f.stem in ("select", "startup"):
                items.append(Item(f, f"{base}/{f.stem}.wav", True))
            elif f.is_dir() and BUTTON_DIR.match(f.name):
                for clip in sorted(f.iterdir()):
                    if clip.is_file() and clip.suffix.lower() in AUDIO_EXTS:
                        items.append(Item(clip, f"{base}/{f.name}/{safe_name(clip.stem)}.wav", True))
    too_long = [i.remote for i in items if len(i.remote) > MAX_PATH]
    if too_long:
        raise SystemExit(f"hub paths too long (max {MAX_PATH}): {too_long}")
    return items


def convert(src: Path, dst: Path, ffmpeg: str = "ffmpeg") -> None:
    subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
         "-af", "silenceremove=start_periods=1:start_threshold=-50dB,loudnorm=I=-16:TP=-1.5:LRA=11",
         "-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", "-f", "wav", str(dst)],
        check=True,
    )


def _multipart(field: str, filename: str, data: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


class Hub:
    def __init__(self, base_url: str, timeout: float = 30):
        self.base = base_url.rstrip("/")
        self.timeout = timeout

    def _req(self, method: str, path: str, data: bytes | None = None, ctype: str | None = None) -> bytes:
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if ctype:
            req.add_header("Content-Type", ctype)
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return resp.read()

    def upload(self, remote: str, data: bytes) -> None:
        body, ctype = _multipart("file", remote.rsplit("/", 1)[-1], data)
        self._req("POST", "/api/files?path=" + urllib.parse.quote(remote, safe="/"), body, ctype)

    def delete(self, remote: str) -> None:
        self._req("DELETE", "/api/files?path=" + urllib.parse.quote(remote, safe="/"))

    def files(self) -> dict:
        return json.loads(self._req("GET", "/api/files"))

    def reload(self) -> dict:
        return json.loads(self._req("POST", "/api/themes/reload", b"{}", "application/json"))


def sync(hub: Hub, themes_dir: Path, only_theme: str | None, wipe: bool, dry_run: bool,
         ffmpeg: str = "ffmpeg", log=print) -> list[Item]:
    items = plan(themes_dir, only_theme)
    if not items:
        raise SystemExit(f"nothing to upload in {themes_dir}")
    with tempfile.TemporaryDirectory() as tmp:
        for item in items:
            if dry_run:
                log(f"would upload {item.local} -> {item.remote}")
                continue
            if item.convert:
                out = Path(tmp) / "clip.wav"
                convert(item.local, out, ffmpeg)
                data = out.read_bytes()
            else:
                data = item.local.read_bytes()
            hub.upload(item.remote, data)
            log(f"uploaded {item.remote} ({len(data) // 1024} KB)")
    if wipe and not dry_run:
        wanted = {i.remote for i in items}
        prefixes = {"/".join(i.remote.split("/")[:3]) + "/" for i in items}  # /themes/<theme>/
        for f in hub.files().get("files", []):
            if any(f["path"].startswith(p) for p in prefixes) and f["path"] not in wanted:
                hub.delete(f["path"])
                log(f"deleted {f['path']}")
    if not dry_run:
        state = hub.reload()
        info = state.get("hub", {})
        if info:
            log(f"hub storage: {info['storage_used'] / 1048576:.1f} of {info['storage_total'] / 1048576:.1f} MB")
    return items


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="upload_esp32", description=__doc__.split("\n\n")[0])
    p.add_argument("hub", help="hub address, e.g. http://playset.local")
    p.add_argument("themes", type=Path, help="local themes folder")
    p.add_argument("--theme", help="only this theme folder")
    p.add_argument("--wipe", action="store_true", help="delete hub clips in these themes that aren't in the folder")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg and not args.dry_run:
        raise SystemExit("ffmpeg not found on PATH (https://ffmpeg.org/download.html)")
    hub = args.hub if args.hub.startswith("http") else "http://" + args.hub
    sync(Hub(hub), args.themes, args.theme, args.wipe, args.dry_run, ffmpeg or "ffmpeg")


if __name__ == "__main__":
    main(sys.argv[1:])
