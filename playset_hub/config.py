"""Hub settings.

Two files:
  config.json  hand-edited. Volume ceiling, buttons, player command, network.
               The phone UI can never change these.
  state.json   written by the hub. Active theme and the settings the phone UI can change.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import time as dtime
from pathlib import Path

DEFAULT_BUTTONS = [
    {"id": 1, "name": "Red", "color": "#e5484d"},
    {"id": 2, "name": "Blue", "color": "#3e63dd"},
    {"id": 3, "name": "Green", "color": "#30a46c"},
    {"id": 4, "name": "Yellow", "color": "#f5d90a"},
    {"id": 5, "name": "White", "color": "#f2f2f2"},
    # The arcade button wired to the hub itself. Themes made for five buttons have no
    # folder for it, so it borrows another button's clips.
    {"id": 6, "name": "Hub", "color": "#e93d82", "clips_from": 1},
]

# One mpv process per clip. {volume} is 0-100, {path} the clip file.
DEFAULT_PLAYER_CMD = ["mpv", "--no-video", "--really-quiet", "--volume={volume}", "{path}"]

PLAY_MODES = ("interrupt", "queue")

ENV_OVERRIDES = {
    "port": "PLAYSET_PORT",
    "hub_host": "PLAYSET_HUB_HOST",
    "cast_speaker": "PLAYSET_CAST_SPEAKER",
    "cast_base_url": "PLAYSET_CAST_BASE_URL",
    "cast_max_level": "PLAYSET_CAST_MAX_LEVEL",
}


@dataclass
class Config:
    max_volume: int = 70
    buttons: list[dict] = field(default_factory=lambda: [dict(b) for b in DEFAULT_BUTTONS])
    player_cmd: list[str] = field(default_factory=lambda: list(DEFAULT_PLAYER_CMD))
    low_battery_mv: int = 3700  # buttons stop answering at 3500
    dedupe_window_s: float = 2.0
    queue_limit: int = 3
    host: str = "0.0.0.0"
    port: int = 8080
    # ESP32 hub on the network (address or name). Empty = no Wi-Fi link to a hub.
    hub_host: str = ""
    hub_button: int = 6  # the button wired to the hub: mains powered, so always in a voyage's crew
    voyage_audio_lag_s: float = 0.8  # how long the speaker takes to start a clip
    hub_port: int = 8377
    # Google Cast speaker to play on, by its name in the Google Home app. Empty = local player_cmd.
    cast_speaker: str = ""
    # Speaker volume when the app's volume is 100, 0.0-1.0. A second ceiling under max_volume.
    cast_max_level: float = 0.25
    # How the speaker reaches this app, e.g. "http://192.0.2.10:8080". Empty = work it out.
    cast_base_url: str = ""
    # Keep the speaker ready for this long after the last sound, so presses start fast.
    cast_warm_minutes: float = 10.0
    # Mix every sound live into one stream (music under voices, sounds that overlap). False =
    # send clips one at a time. The stream is 48 kHz times cast_stream_upsample: the speaker
    # buffers about 200 kB, so a heavier stream plays sooner: upsample 2 at 16 bits is about
    # 0.75 s behind, 4 at 16 bits 0.5 s, 4 at 32 bits 0.35 s (12 Mbit/s over Wi-Fi).
    # The default is the plain 48 kHz stream, about 1.3 s behind. Heavier settings start sooner but
    # a Nest Audio stops reading them after 20 to 60 seconds, so they are only for experiments.
    cast_stream: bool = True
    cast_stream_upsample: int = 1
    # For testing: record what is sent to the speaker (16 kHz mono, with times) into the data folder.
    cast_stream_tap: bool = False
    cast_stream_bits: int = 16  # 16, 24 or 32

    @classmethod
    def load(cls, path: Path | None) -> "Config":
        cfg = cls()
        if path and Path(path).is_file():
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            for key, value in data.items():
                if hasattr(cfg, key):
                    setattr(cfg, key, value)
        # Machine-specific settings can also come from the environment (a container's .env).
        for key, env in ENV_OVERRIDES.items():
            if os.environ.get(env):
                setattr(cfg, key, type(getattr(cfg, key))(os.environ[env]))
        cfg.max_volume = max(0, min(100, int(cfg.max_volume)))
        return cfg

    def button(self, button_id: int) -> dict:
        for b in self.buttons:
            if int(b["id"]) == button_id:
                return b
        return {"id": button_id, "name": f"Button {button_id}", "color": "#888888"}


@dataclass
class QuietHours:
    enabled: bool = False
    start: str = "19:30"  # HH:MM, local time
    end: str = "07:00"

    def validate(self) -> None:
        """Raises ValueError unless start and end are HH:MM."""
        _parse_hhmm(self.start)
        _parse_hhmm(self.end)

    def active_at(self, now: dtime) -> bool:
        if not self.enabled:
            return False
        start, end = _parse_hhmm(self.start), _parse_hhmm(self.end)
        if start == end:
            return False
        if start < end:
            return start <= now < end
        return now >= start or now < end  # window crosses midnight


def _parse_hhmm(value: str) -> dtime:
    hours, minutes = value.split(":")
    return dtime(int(hours), int(minutes))


@dataclass
class State:
    active_theme: str | None = None
    volume: int = 50
    play_mode: str = "interrupt"
    voyage_length: str = "normal"
    quiet_hours: QuietHours = field(default_factory=QuietHours)

    @classmethod
    def load(cls, path: Path) -> "State":
        state = cls()
        if Path(path).is_file():
            try:
                data = json.loads(Path(path).read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                return state
            state.active_theme = data.get("active_theme")
            state.volume = int(data.get("volume", state.volume))
            if data.get("play_mode") in PLAY_MODES:
                state.play_mode = data["play_mode"]
            if data.get("voyage_length") in ("short", "normal", "long"):
                state.voyage_length = data["voyage_length"]
            qh = data.get("quiet_hours") or {}
            state.quiet_hours = QuietHours(
                enabled=bool(qh.get("enabled", False)),
                start=str(qh.get("start", "19:30")),
                end=str(qh.get("end", "07:00")),
            )
        return state

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        os.replace(tmp, path)
