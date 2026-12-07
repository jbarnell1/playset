"""Phone UI and JSON API served by the hub."""

from __future__ import annotations

import io
import itertools
import logging
import time
import wave
from pathlib import Path

from aiohttp import web

from .events import ButtonEvent
from .hub import Hub

log = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"
HUB_KEY = web.AppKey("hub", Hub)

_sim_seq = itertools.count(1_000_000_000)


def create_app(hub: Hub) -> web.Application:
    app = web.Application()
    app[HUB_KEY] = hub
    app.add_routes([
        web.get("/", index),
        web.get("/manifest.webmanifest", manifest),
        web.get("/api/state", get_state),
        web.get("/healthz", healthz),
        web.post("/api/theme", set_theme),
        web.post("/api/themes/reload", reload_themes),
        web.post("/api/settings", update_settings),
        web.post("/api/buttons/{id}/preview", preview_button),
        web.post("/api/buttons/{id}/press", simulate_press),
        web.post("/api/stop", stop_audio),
        web.post("/api/voyage/start", start_voyage),
        web.post("/api/voyage/stop", stop_voyage),
        web.post("/api/buttons/{id}/light", set_light),
        web.get("/live.wav", live_stream),
        web.get("/live.ws", live_socket),
        web.get("/speaker", speaker_page),
        web.get("/clips/_silence.wav", silence),
        web.get("/clips/{path:.+}", clip),
    ])
    return app


async def index(request: web.Request) -> web.FileResponse:
    return web.FileResponse(STATIC_DIR / "index.html")


async def manifest(request: web.Request) -> web.Response:
    return web.json_response({
        "name": "Playset",
        "short_name": "Playset",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#0f1222",
        "theme_color": "#0f1222",
    }, content_type="application/manifest+json")


async def get_state(request: web.Request) -> web.Response:
    return web.json_response(request.app[HUB_KEY].snapshot())


async def _json_body(request: web.Request) -> dict:
    try:
        data = await request.json()
    except ValueError:
        raise web.HTTPBadRequest(text="expected JSON body")
    if not isinstance(data, dict):
        raise web.HTTPBadRequest(text="expected JSON object")
    return data


def _button_id(request: web.Request) -> int:
    try:
        return int(request.match_info["id"])
    except ValueError:
        raise web.HTTPBadRequest(text="bad button id")


async def set_theme(request: web.Request) -> web.Response:
    hub = request.app[HUB_KEY]
    data = await _json_body(request)
    if not await hub.set_theme(str(data.get("id", ""))):
        raise web.HTTPNotFound(text="no such theme")
    return web.json_response(hub.snapshot())


async def reload_themes(request: web.Request) -> web.Response:
    hub = request.app[HUB_KEY]
    hub.reload_themes()
    return web.json_response(hub.snapshot())


async def update_settings(request: web.Request) -> web.Response:
    hub = request.app[HUB_KEY]
    data = await _json_body(request)
    try:
        hub.update_settings(data)
    except (TypeError, ValueError) as exc:
        raise web.HTTPBadRequest(text=f"bad settings: {exc}")
    return web.json_response(hub.snapshot())


async def preview_button(request: web.Request) -> web.Response:
    """Parent taps a button card: hear one of its clips, even during quiet hours."""
    hub = request.app[HUB_KEY]
    clip = await hub.play_button_clip(_button_id(request), force=True)
    return web.json_response({"clip": clip.name if clip else None})


async def simulate_press(request: web.Request) -> web.Response:
    """Same path as a real press (dedupe, quiet hours, mode). For testing without hardware."""
    hub = request.app[HUB_KEY]
    accepted = await hub.handle_event(ButtonEvent(button=_button_id(request), seq=next(_sim_seq)))
    return web.json_response({"accepted": accepted})


async def stop_audio(request: web.Request) -> web.Response:
    await request.app[HUB_KEY].player.stop()
    return web.json_response({"ok": True})


async def start_voyage(request: web.Request) -> web.Response:
    """{"theme": "spaceship" (omit for a random one), "length": "short" | "normal" | "long"}"""
    hub = request.app[HUB_KEY]
    data = await _json_body(request)
    theme = data.get("theme") or None
    if theme is not None and theme not in hub.voyage_themes():
        raise web.HTTPBadRequest(text="no voyage for that theme")
    if hub.voyage:
        await hub.stop_voyage()
    if not await hub.start_voyage(data.get("theme") or None, data.get("length"), force=True):
        raise web.HTTPBadRequest(text="no voyage for that theme")
    return web.json_response(hub.snapshot())


async def stop_voyage(request: web.Request) -> web.Response:
    hub = request.app[HUB_KEY]
    await hub.stop_voyage()
    return web.json_response(hub.snapshot())


async def set_light(request: web.Request) -> web.Response:
    """Light a button and keep it awake: {"light": 0-3, "ms": 0, "awake": 30}. Button 0 = all."""
    hub = request.app[HUB_KEY]
    data = await _json_body(request)
    try:
        light, ms, awake = int(data.get("light", 1)), int(data.get("ms", 0)), int(data.get("awake", 30))
    except (TypeError, ValueError):
        raise web.HTTPBadRequest(text="light, ms and awake must be numbers")
    return web.json_response({"sent": hub.set_light(_button_id(request), light, ms, awake)})


async def clip(request: web.Request) -> web.FileResponse:
    """Clip files, for a Cast speaker to fetch. Only audio under the themes folder."""
    from .themes import AUDIO_EXTS

    root = request.app[HUB_KEY].library.root.resolve()
    path = (root / request.match_info["path"]).resolve()
    if root not in path.parents or path.suffix.lower() not in AUDIO_EXTS or not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path)


async def live_stream(request: web.Request) -> web.StreamResponse:
    """The live mix, for the Cast speaker: an endless WAV, sent at the speed it plays."""
    import asyncio

    mixer = getattr(request.app[HUB_KEY].player, "mixer", None)
    if mixer is None:
        raise web.HTTPNotFound()
    resp = web.StreamResponse(headers={"Content-Type": "audio/wav", "Cache-Control": "no-store"})
    await resp.prepare(request)
    from .mixer import RATE

    loop = asyncio.get_running_loop()
    why = "it could not start"
    mine = mixer.listener = object()  # a newer listener takes over from an older one
    start = loop.time()
    log.info("live stream opened by %s at %d Hz, %d bits", request.remote, mixer.rate, mixer.bits)
    try:
        await resp.write(mixer.wav_header())
        start, sent = loop.time(), 0
        mixer.stream_started = time.monotonic()
        while mixer.listener is mine:
            due = int((loop.time() - start) * RATE) - sent
            if due > RATE // 3:
                # The network held us up. Sending the backlog would leave the speaker that much
                # further behind for good, so skip it: a short gap now, no extra delay after.
                mixer.skipped += due - RATE // 50
                log.warning("live stream: skipped %.2f s of audio to stay in step (%.1f s in all)",
                            (due - RATE // 50) / RATE, mixer.skipped / RATE)
                sent += due - RATE // 50
                due = RATE // 50
            if due >= RATE // 100:
                before = loop.time()
                await resp.write(mixer.render(due))
                sent += due
                if loop.time() - before > 0.5:
                    log.warning("live stream: the speaker took %.1f s to accept audio", loop.time() - before)
            before = loop.time()
            await asyncio.sleep(0.005)
            if loop.time() - before > 0.5:
                log.warning("live stream: the app was busy for %.1f s", loop.time() - before)
        why = "replaced by a new stream"
    except (ConnectionError, asyncio.CancelledError):
        why = "the speaker hung up"
    if mixer.listener is mine:
        mixer.listener = None
    log.info("live stream closed after %.0f s: %s", loop.time() - start, why)
    return resp


async def speaker_page(request: web.Request) -> web.FileResponse:
    return web.FileResponse(STATIC_DIR / "speaker.html")


async def live_socket(request: web.Request) -> web.WebSocketResponse:
    """The live mix for a browser (the /speaker page): 16-bit stereo in small pieces, as it is made.

    A phone or tablet on this page is the speaker, about a tenth of a second behind. While it
    listens it has the mix to itself; when it leaves, the usual speaker takes over again.
    """
    import asyncio

    import numpy as np

    hub = request.app[HUB_KEY]
    mixer = getattr(hub.player, "mixer", None)
    if mixer is None:
        raise web.HTTPNotFound()
    from .mixer import RATE

    ws = web.WebSocketResponse(heartbeat=10)
    await ws.prepare(request)
    loop = asyncio.get_running_loop()
    mine = mixer.listener = object()
    log.info("browser speaker connected from %s", request.remote)
    await ws.send_json({"rate": RATE, "channels": 2})

    async def watch() -> None:      # nothing is expected from the browser; this notices it leaving
        async for _ in ws:
            pass

    watcher = asyncio.create_task(watch())
    start, sent = loop.time(), 0
    mixer.stream_started = time.monotonic()
    why = "replaced by a new stream"
    try:
        while mixer.listener is mine and not ws.closed and not watcher.done():
            due = int((loop.time() - start) * RATE) - sent
            if due > RATE // 3:      # held up: skip the backlog instead of falling behind for good
                mixer.skipped += due - RATE // 50
                log.warning("browser speaker: skipped %.2f s of audio to stay in step", (due - RATE // 50) / RATE)
                sent += due - RATE // 50
                due = RATE // 50
            if due >= RATE // 50:
                # The mix is full scale: a Cast speaker applies the volume itself, here we do.
                pcm = np.frombuffer(mixer.render_base(due), dtype="<i2")
                gain = (hub.effective_volume / 100) ** 2
                await ws.send_bytes((pcm * gain).astype("<i2").tobytes())
                sent += due
            await asyncio.sleep(0.005)
    except (ConnectionError, asyncio.CancelledError, RuntimeError):
        why = "the browser left"
    if ws.closed or watcher.done():
        why = "the browser left"
    watcher.cancel()
    if mixer.listener is mine:
        mixer.listener = None
    log.info("browser speaker closed after %.0f s: %s", loop.time() - start, why)
    return ws


def _silence_wav(seconds: float = 0.25, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))
    return buf.getvalue()


async def silence(request: web.Request) -> web.Response:
    return web.Response(body=_silence_wav(), content_type="audio/wav")


async def healthz(request: web.Request) -> web.Response:
    """For monitoring: the app is up, and whether it can reach the hub and the speaker."""
    hub = request.app[HUB_KEY]
    snap = hub.snapshot()
    return web.json_response({
        "ok": True,
        "hub": snap["link"]["connected"] if snap["link"] else None,
        "speaker": snap["speaker"]["connected"] if snap["speaker"] else None,
        "low_battery": [b["id"] for b in snap["buttons"] if b["battery_low"]],
    })
