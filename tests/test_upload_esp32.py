"""The ESP32 upload tool: planning, conversion, and the HTTP calls it makes."""

import json
import shutil
import threading
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from playset_hub.upload_esp32 import Hub, plan, safe_name, sync


def make_wav(path: Path, rate=22050, seconds=0.3):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        import math, struct
        frames = b"".join(struct.pack("<hh", int(8000 * math.sin(i / 10)), 0) for i in range(int(rate * seconds)))
        w.writeframes(frames)


@pytest.fixture
def themes(tmp_path):
    root = tmp_path / "themes"
    (root / "Space Ship").mkdir(parents=True)
    (root / "Space Ship" / "theme.json").write_text('{"name": "Spaceship"}')
    make_wav(root / "Space Ship" / "select.wav")
    make_wav(root / "Space Ship" / "button-1" / "Blast Off!.wav")
    make_wav(root / "Space Ship" / "button-6" / "ignored.wav")      # only button-1..5
    (root / "Space Ship" / "button-1" / "notes.txt").write_text("x")  # not audio
    make_wav(root / "_system" / "startup.wav")
    return root


def test_safe_name():
    assert safe_name("Blast Off!") == "blast-off"
    assert safe_name("???") == "clip"
    assert len(safe_name("x" * 100)) == 40


def test_plan_maps_paths(themes):
    remote = sorted(i.remote for i in plan(themes))
    assert remote == sorted([
        "/themes/space-ship/button-1/blast-off.wav",
        "/themes/space-ship/select.wav",
        "/themes/space-ship/theme.json",
        "/themes/_system/startup.wav",
    ])
    assert [i.remote for i in plan(themes, "_system")] == ["/themes/_system/startup.wav"]


class FakeHub(BaseHTTPRequestHandler):
    files: dict = {}
    calls: list = []

    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        from urllib.parse import parse_qs, urlparse
        u = urlparse(self.path)
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        FakeHub.calls.append(("POST", u.path))
        if u.path == "/api/files":
            path = parse_qs(u.query)["path"][0]
            data = body.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n--", 1)[0]
            FakeHub.files[path] = data
            return self._send(200, {"ok": True})
        if u.path == "/api/themes/reload":
            return self._send(200, {"hub": {"storage_used": 1048576, "storage_total": 13 * 1048576}})
        self._send(404, {})

    def do_GET(self):
        FakeHub.calls.append(("GET", self.path))
        self._send(200, {"files": [{"path": p, "size": len(d)} for p, d in FakeHub.files.items()]})

    def do_DELETE(self):
        from urllib.parse import parse_qs, urlparse
        path = parse_qs(urlparse(self.path).query)["path"][0]
        FakeHub.calls.append(("DELETE", path))
        FakeHub.files.pop(path, None)
        self._send(200, {"ok": True})


@pytest.fixture
def fake_hub():
    FakeHub.files = {"/themes/space-ship/button-2/old.wav": b"x", "/themes/other/button-1/keep.wav": b"y"}
    FakeHub.calls = []
    srv = HTTPServer(("127.0.0.1", 0), FakeHub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield Hub(f"http://127.0.0.1:{srv.server_port}")
    srv.shutdown()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_sync_converts_uploads_wipes_and_reloads(themes, fake_hub):
    logs = []
    sync(fake_hub, themes, "Space Ship", wipe=True, dry_run=False, ffmpeg=shutil.which("ffmpeg"), log=logs.append)
    clip = FakeHub.files["/themes/space-ship/button-1/blast-off.wav"]
    # Converted to what the hub firmware accepts: RIFF/WAVE, PCM, mono, 16 kHz, 16-bit.
    assert clip[:4] == b"RIFF" and clip[8:12] == b"WAVE"
    fmt = clip.index(b"fmt ") + 8
    assert int.from_bytes(clip[fmt:fmt + 2], "little") == 1        # PCM
    assert int.from_bytes(clip[fmt + 2:fmt + 4], "little") == 1    # mono
    assert int.from_bytes(clip[fmt + 4:fmt + 8], "little") == 16000
    assert int.from_bytes(clip[fmt + 14:fmt + 16], "little") == 16
    assert FakeHub.files["/themes/space-ship/theme.json"] == b'{"name": "Spaceship"}'
    # --wipe removes stale clips in the uploaded theme only.
    assert "/themes/space-ship/button-2/old.wav" not in FakeHub.files
    assert "/themes/other/button-1/keep.wav" in FakeHub.files
    assert ("POST", "/api/themes/reload") in FakeHub.calls
    assert any("hub storage" in line for line in logs)


def test_dry_run_touches_nothing(themes, fake_hub):
    sync(fake_hub, themes, None, wipe=True, dry_run=True, log=lambda *_: None)
    assert FakeHub.calls == []
