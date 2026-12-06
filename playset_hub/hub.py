"""Hub core: takes button events, applies dedupe and quiet hours, hands presses to the active mode."""

from __future__ import annotations

import asyncio
import csv
import logging
import random
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .config import PLAY_MODES, Config, QuietHours, State
from .events import EVENT_CHECKIN, EVENT_LONG, EVENT_PRESS, EVENT_RELEASE, ButtonEvent, Deduper
from .modes import FreePlayMode, Mode
from .player import Player
from .themes import ClipPicker, ThemeLibrary
from .voyage import LENGTHS, Voyage, VoyageContent, VoyageLog, VoyageMode

log = logging.getLogger(__name__)
trace = logging.getLogger("playset_hub.trace")   # what happened during a voyage, step by step


@dataclass
class ButtonStatus:
    id: int
    battery_mv: int = 0
    last_press: float | None = None
    last_seen: float | None = None  # last press or check-in
    rssi: int = 0
    presses: int = 0


class Hub:
    def __init__(
        self,
        config: Config,
        library: ThemeLibrary,
        player: Player,
        state_path: Path,
        press_log_path: Path | None = None,
        picker: ClipPicker | None = None,
        voyage_log_path: Path | None = None,
        voyage_speed: float = 1.0,
        clock=time.monotonic,
        now=datetime.now,
    ):
        self.config = config
        self.library = library
        self.player = player
        self.state_path = Path(state_path)
        self.press_log_path = Path(press_log_path) if press_log_path else None
        self.picker = picker or ClipPicker()
        self.deduper = Deduper(config.dedupe_window_s, clock=clock)
        self.down: set[int] = set()       # buttons pressed and not yet let go (as far as we know)
        self.can_hold: set[int] = set()   # buttons that report being let go
        self.stop_hold_s = 3.0            # extra hold, after the 3 s long press, that stops a voyage
        self._stop_hold: asyncio.Task | None = None
        self._now = now
        self.state = State.load(self.state_path)
        self.mode: Mode = FreePlayMode()
        self.link = None  # sources.HubLink when the hub is reached over Wi-Fi
        self.voyage_log = VoyageLog(voyage_log_path)
        self.voyage_speed = voyage_speed
        self.last_voyage: dict | None = None
        self._mode_lock = asyncio.Lock()
        self.buttons = {int(b["id"]): ButtonStatus(int(b["id"])) for b in config.buttons}
        if self.library.get(self.state.active_theme) is None:
            self.state.active_theme = next(iter(self.library.themes), None)

    # ── Volume and quiet hours ───────────────────────────────────────
    @property
    def effective_volume(self) -> int:
        return max(0, min(self.state.volume, self.config.max_volume))

    def is_quiet(self) -> bool:
        return self.state.quiet_hours.active_at(self._now().time())

    async def _play(self, path: Path | None, *, interrupt: bool | None = None, force: bool = False,
                    channel: str = "main") -> bool:
        if path is None:
            return False
        if self.is_quiet() and not force:
            return False
        if interrupt is None:
            interrupt = self.state.play_mode == "interrupt"
        if getattr(self.player, "layers", False):
            await self.player.play(path, self.effective_volume, interrupt, channel=channel)
        else:
            await self.player.play(path, self.effective_volume, interrupt)
        return True

    # ── Events ───────────────────────────────────────────────────────
    async def handle_event(self, event: ButtonEvent) -> bool:
        """Returns True if the event was accepted (not a duplicate)."""
        if self.deduper.is_duplicate(event):
            log.debug("dropped duplicate button=%d seq=%d", event.button, event.seq)
            return False
        status = self.buttons.setdefault(event.button, ButtonStatus(event.button))
        status.last_seen = event.received_at
        status.rssi = event.rssi
        if event.battery_mv:
            status.battery_mv = event.battery_mv
        if self.is_battery_low(status):
            log.warning("button %d battery low: %d mV", event.button, status.battery_mv)
        if self.voyage is not None and event.event != EVENT_CHECKIN:
            trace.info("button %d %s (seq %d)", event.button,
                       {EVENT_PRESS: "press", EVENT_RELEASE: "release", EVENT_LONG: "long"}.get(event.event, event.event),
                       event.seq)
        if event.event == EVENT_CHECKIN:
            log.info("button %d checked in: %d mV", event.button, event.battery_mv)
            return True
        if event.event == EVENT_RELEASE:
            self.down.discard(event.button)
            self.can_hold.add(event.button)  # this button's firmware tells us when it is let go
            return True
        if event.event == EVENT_LONG:
            # Holding the hub's button for 3 s starts a voyage in a random theme. Stopping one takes
            # twice as long, so a hand resting on the button mid-game doesn't end it, and a game
            # that asks for that button to be held is left alone.
            voyage = self.voyage
            if voyage is None:
                await self.start_voyage()
            elif voyage.holding == event.button:
                pass
            elif event.button in self.can_hold:
                self._stop_hold = asyncio.create_task(self._stop_if_still_held(event.button))
            else:
                await self.stop_voyage()
            return True
        if event.event != EVENT_PRESS:
            return True
        self.down.add(event.button)
        status.last_press = event.received_at
        status.presses += 1
        self._log_press(event)
        await self.mode.on_press(self, event)
        return True

    async def _stop_if_still_held(self, button: int) -> None:
        await asyncio.sleep(self.stop_hold_s)
        voyage = self.voyage
        if voyage is not None and button in self.down and voyage.holding != button:
            await self.stop_voyage()

    def set_light(self, button: int, light: int, ms: int = 0, awake_s: int = 0) -> bool:
        """Light a button (0 off, 1 on, 2 blink, 3 fast blink) and keep it awake. 0 = every button.

        Returns False when there is no hub link to send it over.
        """
        return bool(self.link and self.link.send_light(button, light, ms, awake_s))

    def is_battery_low(self, status: ButtonStatus) -> bool:
        return 0 < status.battery_mv < self.config.low_battery_mv

    def _log_press(self, event: ButtonEvent) -> None:
        if not self.press_log_path:
            return
        new_file = not self.press_log_path.exists()
        self.press_log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.press_log_path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if new_file:
                writer.writerow(["time", "button", "seq", "event", "battery_mv", "rssi"])
            writer.writerow([
                datetime.fromtimestamp(event.received_at).isoformat(timespec="seconds"),
                event.button, event.seq, event.event, event.battery_mv, event.rssi,
            ])

    # ── Voyages ──────────────────────────────────────────────────────
    @property
    def voyage(self) -> Voyage | None:
        return self.mode.voyage if isinstance(self.mode, VoyageMode) else None

    def voyage_themes(self) -> list[str]:
        return [t.id for t in self.library.themes.values() if VoyageContent.file_for(t).is_file()]

    async def start_voyage(self, theme_id: str | None = None, length: str | None = None,
                           *, force: bool = False) -> bool:
        """Start a voyage. No theme = a random one that has a voyage. `force` = the parent asked from
        the phone, so quiet hours don't apply. Returns False if nothing could start."""
        if self.is_quiet() and not force:
            return False
        choices = self.voyage_themes()
        if theme_id is None and choices:
            theme_id = random.choice(choices)
        theme = self.library.get(theme_id)
        content = VoyageContent.load(theme) if theme else None
        if content is None:
            return False
        if length in LENGTHS:
            self.state.voyage_length = length
            self.state.save(self.state_path)
        voyage = Voyage(self, theme, content, self.state.voyage_length, speed=self.voyage_speed,
                        lag_s=self.config.voyage_audio_lag_s)
        await self._set_mode(VoyageMode(voyage))
        log.info("voyage started: %s (%s)", theme.id, voyage.length)
        return True

    async def stop_voyage(self) -> bool:
        voyage = self.voyage
        if voyage is None:
            return False
        await self._set_mode(FreePlayMode())
        await voyage.say("cancel", wait=False)
        log.info("voyage stopped at step %d of %d", voyage.step, voyage.steps)
        return True

    async def voyage_over(self, mode: VoyageMode) -> None:
        """Called by a voyage when it ends on its own."""
        v = mode.voyage
        if v.finished:
            self.last_voyage = {"theme": v.theme.id, "stars": v.stars, "steps": v.steps, "treasure": v.treasure}
        if self.mode is mode:
            await self._set_mode(FreePlayMode())

    async def _set_mode(self, mode: Mode) -> None:
        async with self._mode_lock:
            old, self.mode = self.mode, mode
            await old.on_exit(self)
            await mode.on_enter(self)

    def _voyage_snapshot(self) -> dict:
        themes = []
        for theme in self.library.themes.values():
            content = VoyageContent.load(theme)
            if content is None:
                continue
            found = self.voyage_log.found(theme.id)
            themes.append({
                "id": theme.id,
                "title": content.title,
                "treasures": [{"id": t.get("id"), "name": t.get("name"), "icon": t.get("icon") or "⭐",
                               "found": t.get("id") in found} for t in content.treasures],
            })
        return {
            "themes": themes,
            "running": self.voyage.status() if self.voyage else None,
            "last": self.last_voyage,
            "length": self.state.voyage_length,
            "lengths": list(LENGTHS),
            "count": self.voyage_log.data["voyages"],
        }

    # ── Actions used by modes and the web UI ─────────────────────────
    async def play_button_clip(self, button: int, *, force: bool = False) -> Path | None:
        theme = self.library.get(self.state.active_theme)
        if theme is None:
            return None
        clip = self.picker.pick(theme, button)
        if clip is None:
            borrow = self.config.button(button).get("clips_from")
            if borrow:
                clip = self.picker.pick(theme, int(borrow))
        # With live mixing each button has its own channel, so buttons sound together.
        played = await self._play(clip, force=force, channel=f"button-{button}")
        return clip if played else None

    async def startup(self) -> None:
        await self._play(self.library.system_sound("startup"), interrupt=True)

    async def set_theme(self, theme_id: str) -> bool:
        theme = self.library.get(theme_id)
        if theme is None:
            return False
        self.state.active_theme = theme_id
        self.state.save(self.state_path)
        sound = theme.select_sound or self.library.system_sound("select")
        # The parent is holding the phone and just asked for this: play it even in quiet hours.
        await self._play(sound, interrupt=True, force=True)
        return True

    def update_settings(self, data: dict) -> None:
        """Applies all changes or none. Raises ValueError/TypeError on bad input."""
        volume = self.state.volume
        if "volume" in data:
            volume = max(0, min(100, int(data["volume"])))
        quiet = self.state.quiet_hours
        if isinstance(data.get("quiet_hours"), dict):
            qh = data["quiet_hours"]
            quiet = QuietHours(
                enabled=bool(qh.get("enabled", quiet.enabled)),
                start=str(qh.get("start", quiet.start)),
                end=str(qh.get("end", quiet.end)),
            )
            quiet.validate()
        self.state.volume = volume
        self.state.quiet_hours = quiet
        if data.get("play_mode") in PLAY_MODES:
            self.state.play_mode = data["play_mode"]
        self.state.save(self.state_path)

    def reload_themes(self) -> None:
        self.library.reload()
        if self.library.get(self.state.active_theme) is None:
            self.state.active_theme = next(iter(self.library.themes), None)

    # ── Snapshot for the phone UI ────────────────────────────────────
    def snapshot(self) -> dict:
        buttons = []
        for b in self.config.buttons:
            status = self.buttons.get(int(b["id"]), ButtonStatus(int(b["id"])))
            buttons.append({
                "id": status.id,
                "name": b.get("name"),
                "color": b.get("color"),
                "battery_mv": status.battery_mv or None,
                "battery_low": self.is_battery_low(status),
                "last_press": status.last_press,
                "last_seen": status.last_seen,
                "presses": status.presses,
            })
        return {
            "themes": [t.to_dict() for t in self.library.themes.values()],
            "active_theme": self.state.active_theme,
            "buttons": buttons,
            "mode": {"id": self.mode.id, "name": self.mode.name},
            "voyage": self._voyage_snapshot(),
            "quiet_now": self.is_quiet(),
            "link": self.link.status() if self.link else None,
            "speaker": self.player.status() if hasattr(self.player, "status") else None,
            "settings": {
                "volume": self.state.volume,
                "max_volume": self.config.max_volume,
                "play_mode": self.state.play_mode,
                "quiet_hours": {
                    "enabled": self.state.quiet_hours.enabled,
                    "start": self.state.quiet_hours.start,
                    "end": self.state.quiet_hours.end,
                },
            },
        }
