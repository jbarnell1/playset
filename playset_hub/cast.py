"""Play clips on a Google Cast speaker (a Nest speaker, a Chromecast).

The speaker fetches each clip over HTTP from this app (`/clips/...`, see web.py), so the
app must be reachable from the speaker's network. The speaker is found by its name, so a
changed address doesn't matter, and it is looked for again with backoff whenever it goes
away. Only the named speaker is ever connected to.

With a mixer (see mixer.py) the speaker plays one continuous stream, `/live.wav`, and every
sound is layered into it. The stream is started by the first sound and stopped after
`warm_minutes` of silence, so the speaker is free again when nobody is playing.
"""

from __future__ import annotations

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .mixer import Mixer, SoundCache
from .net import lan_ip, shared_zeroconf
from .player import Player

log = logging.getLogger(__name__)

MEDIA_RECEIVER_APP = "CC1AD845"  # Google's default media receiver
MIME = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".opus": "audio/ogg",
        ".flac": "audio/flac", ".m4a": "audio/mp4"}
SILENCE_PATH = "/clips/_silence.wav"
STREAM_PATH = "/live.wav"
BACKOFF_S = (2, 5, 10, 30, 60)


def stop_browser(browser) -> None:
    """Stop a speaker search without closing the discovery service it used.

    pychromecast's own stop_discovery() closes that service, which here is shared with the
    hub link: after it, neither the speaker nor the hub could be found again.
    """
    try:
        zc_browser = getattr(browser, "_zc_browser", None)
        if zc_browser is not None:
            zc_browser.cancel()
        browser.host_browser.stop.set()
    except Exception:  # noqa: BLE001
        pass


class _PlayerWatch:
    """Logs what the speaker's own player is doing: its state, and how far behind the stream it plays."""

    def __init__(self, mixer):
        self.mixer, self.state, self.behind = mixer, None, None

    def new_media_status(self, status) -> None:
        try:
            state = f"{status.player_state}" + (f" ({status.idle_reason})" if status.idle_reason else "")
            behind = None
            if self.mixer is not None and self.mixer.listener is not None and status.player_state == "PLAYING":
                behind = round((time.monotonic() - self.mixer.stream_started) - (status.adjusted_current_time or 0), 1)
            if state != self.state or (behind is not None and (self.behind is None or abs(behind - self.behind) >= 0.3)):
                log.info("speaker player: %s%s", state, "" if behind is None else f", {behind} s behind the stream")
                self.state, self.behind = state, behind
        except Exception:  # noqa: BLE001 - only a measurement
            pass

    def load_media_failed(self, *args) -> None:
        log.warning("speaker player: could not load the stream %s", args)


class CastPlayer(Player):
    def __init__(self, speaker: str, themes_root: Path, port: int, *, max_level: float = 0.25,
                 base_url: str = "", warm_minutes: float = 10.0, discover_timeout: float = 8.0,
                 mixer: Mixer | None = None):
        self.speaker = speaker
        self.themes_root = Path(themes_root).resolve()
        self.port = port
        self.max_level = max(0.0, min(1.0, float(max_level)))
        self.base_url = base_url.rstrip("/")
        self.warm_s = warm_minutes * 60
        self.discover_timeout = discover_timeout
        self.mixer = mixer
        self.layers = mixer is not None
        self.cache = SoundCache()
        self._stream_asked = 0.0
        self._cast = None
        self._browser = None
        self._level: float | None = None
        self._last_play = 0.0
        self._last_touch = 0.0
        self.error: str | None = "not connected yet"
        # One worker thread: pychromecast calls block, and clips must go out in press order.
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cast")

    # ── Status ───────────────────────────────────────────────────────
    def connected(self) -> bool:
        cast = self._cast
        return bool(cast and cast.socket_client.is_connected)

    def status(self) -> dict:
        return {"name": self.speaker, "connected": self.connected(), "error": None if self.connected() else self.error,
                "stream": self.mixer.attached if self.mixer is not None else None}

    # ── Player interface ─────────────────────────────────────────────
    async def play(self, path: Path, volume: int, interrupt: bool, *, channel: str = "main", gain: float = 1.0,
                   loop: bool = False, layer: bool | None = None) -> None:
        if self.mixer is not None:
            try:
                data = await self.cache.get(Path(path), loop)
            except Exception as exc:  # noqa: BLE001 - a bad clip must not stop the game
                log.warning("could not read clip %s: %s", path, exc)
                return
            self.mixer.play(data, channel, gain, loop, layer=(not interrupt) if layer is None else layer)
            await self._ensure_stream(volume)
            return
        try:
            rel = Path(path).resolve().relative_to(self.themes_root).as_posix()
        except ValueError:
            log.error("clip %s is outside the themes folder; can't cast it", path)
            return
        mime = MIME.get(Path(path).suffix.lower(), "audio/mpeg")
        await self._run(self._play_blocking, f"/clips/{rel}", mime, volume, not interrupt)

    async def stop(self) -> None:
        if self.mixer is not None:
            self.mixer.stop()  # the stream itself stays up, ready for the next sound
            return
        await self._run(self._stop_blocking)

    async def stop_channel(self, channel: str, fade_s: float = 0.5) -> None:
        if self.mixer is not None:
            self.mixer.stop(channel, fade_s)

    async def _ensure_stream(self, volume: int) -> None:
        now = time.monotonic()
        if self.mixer.needs_stream and now - self._stream_asked > 4:
            self._stream_asked = now
            log.info("asking the speaker to play the stream (%s)", "it is not connected" if self.mixer.listener is None
                     else f"nothing sent for {now - self.mixer.last_render:.1f} s")
            await self._run(self._play_blocking, f"{STREAM_PATH}?t={int(time.time())}", "audio/wav", volume, False, "LIVE")
        elif round(max(0, min(100, volume)) / 100 * self.max_level, 3) != self._level:
            await self._run(self._level_blocking, volume)

    async def run(self) -> None:
        """Keeps the speaker connected, and warm for a while after each sound."""
        attempt = 0
        while True:
            if not self.connected():
                ok = await self._run(self._connect_blocking)
                if not ok:
                    await asyncio.sleep(BACKOFF_S[min(attempt, len(BACKOFF_S) - 1)])
                    attempt += 1
                    continue
                attempt = 0
            elif self.mixer is not None:
                if self.mixer.listener is not None:
                    await self._run(self._ask_status_blocking)   # the reply is logged by _PlayerWatch
                if self.mixer.attached and time.monotonic() - self.mixer.last_sound > self.warm_s:
                    log.info("no sound for a while: closing the stream to the speaker")
                    await self._run(self._stop_blocking)
            elif self._last_play and time.monotonic() - self._last_play < self.warm_s \
                    and time.monotonic() - self._last_touch > 240:
                await self._run(self._warm_blocking)
            await asyncio.sleep(5)

    async def _run(self, fn, *args):
        return await asyncio.get_running_loop().run_in_executor(self._pool, fn, *args)

    # ── Blocking work, on the cast thread ────────────────────────────
    def _ask_status_blocking(self) -> None:
        try:
            if self.connected():
                self._cast.media_controller.update_status()
        except Exception:  # noqa: BLE001 - only a measurement
            pass

    def _connect_blocking(self) -> bool:
        import pychromecast

        if self._browser is not None:
            stop_browser(self._browser)
            self._browser = None
        if self._cast is not None:      # or its thread keeps trying to reconnect behind our back
            try:
                self._cast.disconnect(timeout=2)
            except Exception:  # noqa: BLE001
                pass
        self._cast = None
        try:
            casts, browser = pychromecast.get_listed_chromecasts(
                friendly_names=[self.speaker], discovery_timeout=self.discover_timeout,
                zeroconf_instance=shared_zeroconf())
        except Exception as exc:  # noqa: BLE001 - network trouble of any kind: try again later
            self.error = f"search failed: {exc}"
            return False
        self._browser = browser  # left running, so a changed address is picked up
        if not casts:
            if self.error != "speaker not found":
                log.warning("cast speaker %r not found on the network; will keep looking", self.speaker)
            self.error = "speaker not found"
            return False
        cast = casts[0]
        try:
            cast.wait(timeout=10)
        except Exception as exc:  # noqa: BLE001
            self.error = f"could not connect: {exc}"
            return False
        self._cast, self._level, self.error = cast, None, None
        cast.media_controller.register_status_listener(_PlayerWatch(self.mixer))
        log.info("cast speaker %r connected (%s)", self.speaker, cast.cast_info.model_name)
        return True

    def _url(self, path: str) -> str:
        base = self.base_url or f"http://{lan_ip(self._cast.cast_info.host)}:{self.port}"
        return base + path

    def _set_level(self, volume: int) -> None:
        level = round(max(0, min(100, volume)) / 100 * self.max_level, 3)
        if level != self._level:
            self._cast.set_volume(level)
            self._level = level

    def _level_blocking(self, volume: int) -> None:
        try:
            if self.connected():
                self._set_level(volume)
        except Exception as exc:  # noqa: BLE001
            log.debug("cast volume failed: %s", exc)

    def _play_blocking(self, path: str, mime: str, volume: int, enqueue: bool, stream_type: str = "BUFFERED") -> None:
        if not self.connected():
            log.warning("cast speaker not connected; dropped %s", path)
            return
        try:
            self._set_level(volume)
            self._cast.media_controller.play_media(self._url(path), mime, enqueue=enqueue, stream_type=stream_type)
            self._last_play = self._last_touch = time.monotonic()
        except Exception as exc:  # noqa: BLE001 - a dead speaker must not take the app down
            self.error = f"play failed: {exc}"
            log.warning("cast %s", self.error)
            self._cast = None  # run() reconnects

    def _warm_blocking(self) -> None:
        """Replays silence so the speaker keeps our receiver loaded. Skipped if something else is on it."""
        try:
            if self._cast.app_id != MEDIA_RECEIVER_APP or self._cast.media_controller.status.player_is_playing:
                self._last_play = 0.0  # someone else is using the speaker: stop keeping it warm
                return
            self._cast.media_controller.play_media(self._url(SILENCE_PATH), "audio/wav")
            self._last_touch = time.monotonic()
        except Exception as exc:  # noqa: BLE001
            log.debug("cast keep-warm failed: %s", exc)

    def _stop_blocking(self) -> None:
        try:
            if self.connected() and self._cast.app_id == MEDIA_RECEIVER_APP:
                self._cast.media_controller.stop()
        except Exception as exc:  # noqa: BLE001
            log.debug("cast stop failed: %s", exc)
