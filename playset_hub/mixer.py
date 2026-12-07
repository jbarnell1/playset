"""Live mixing: every sound is layered into one continuous stream that the speaker plays.

A Cast speaker plays one stream at a time, so clips sent one by one cut each other off and
each takes about a second to start. Instead the app keeps a single stream open (`/live.wav`,
see web.py) and mixes into it: music loops underneath, voices and effects stack on top, and
the music dips while someone is talking. The speaker buffers a fixed number of bytes, so a
heavier stream means less delay: 96 kHz 16-bit plays about 0.75 s behind, 192 kHz 32-bit about 0.35 s.

Sounds live on named channels. A new sound replaces what is on its channel unless it is
layered; "voice" is the channel that ducks the others listed in DUCKED.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import subprocess
import time
import wave
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

RATE = 48000                 # mixing rate; the stream is this times `upsample`
DUCKED = ("music", "ambience")
DUCK_TO = 0.4
FADE_S = 0.12
LOOP_BLEND_S = 1.0
STALE_S = 1.5                # a sound that waited longer than this for the speaker is dropped


def decode(path: Path) -> np.ndarray:
    """A clip as float32 stereo at RATE. Plain 16-bit WAV is read directly, anything else by ffmpeg."""
    path = Path(path)
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as w:
                if w.getsampwidth() == 2 and w.getcomptype() == "NONE":
                    raw = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768
                    data = raw.reshape(-1, w.getnchannels())
                    data = data[:, :2] if data.shape[1] >= 2 else np.repeat(data, 2, axis=1)
                    if w.getframerate() != RATE and len(data):
                        n = int(len(data) * RATE / w.getframerate())
                        x = np.linspace(0, len(data) - 1, n)
                        data = np.stack([np.interp(x, np.arange(len(data)), data[:, c]) for c in (0, 1)], axis=1)
                    return np.ascontiguousarray(data, dtype=np.float32)
        except (wave.Error, EOFError, OSError):
            pass
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is needed to play " + path.suffix + " clips")
    out = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-f", "s16le", "-ac", "2",
                          "-ar", str(RATE), "-"], capture_output=True, check=True).stdout
    return (np.frombuffer(out, dtype="<i2").astype(np.float32) / 32768).reshape(-1, 2)


def seamless(data: np.ndarray) -> np.ndarray:
    """Blend the end of a clip into its start, so it loops without a click or a gap."""
    n = min(int(LOOP_BLEND_S * RATE), len(data) // 4)
    if n < 2:
        return data
    ramp = np.linspace(0, 1, n, dtype=np.float32)[:, None]
    out = data[:-n].copy()
    out[:n] = data[:n] * ramp + data[-n:] * (1 - ramp)
    return out


class SoundCache:
    """Decoded clips, least recently used dropped first."""

    def __init__(self, max_bytes: int = 300_000_000):
        self.max_bytes = max_bytes
        self._items: OrderedDict[tuple, np.ndarray] = OrderedDict()

    async def get(self, path: Path, loop: bool = False) -> np.ndarray:
        path = Path(path)
        key = (str(path), path.stat().st_mtime_ns, loop)
        if key in self._items:
            self._items.move_to_end(key)
            return self._items[key]
        data = await asyncio.get_running_loop().run_in_executor(None, decode, path)
        if loop:
            data = seamless(data)
        self._items[key] = data
        while len(self._items) > 1 and sum(d.nbytes for d in self._items.values()) > self.max_bytes:
            self._items.popitem(last=False)
        return data


@dataclass
class Voice:
    data: np.ndarray
    channel: str
    gain: float
    loop: bool
    pos: int = 0
    fade: int = -1           # frames left of a fade-out; -1 = not fading
    fade_total: int = 1
    born: float = 0.0


class Mixer:
    def __init__(self, upsample: int = 1, bits: int = 16, tap: Path | None = None):
        self.tap = open(tap, "wb") if tap else None   # what was sent, for comparing with what was heard
        self.skipped = 0                              # frames dropped because the speaker fell behind
        self.upsample = max(1, int(upsample))
        self.bits = bits if bits in (16, 24, 32) else 16
        self.voices: list[Voice] = []
        self.last_render = 0.0
        self.last_sound = 0.0
        self._duck = 1.0
        self.listener: object | None = None   # the request now streaming the mix
        self.stream_started = 0.0             # when that request began (time.monotonic())

    @property
    def rate(self) -> int:
        return RATE * self.upsample

    @property
    def attached(self) -> bool:
        """True while the speaker is pulling the stream."""
        return time.monotonic() - self.last_render < 1.0

    @property
    def needs_stream(self) -> bool:
        """True when the speaker has to be asked (again) to play the stream.

        A connected speaker that falls a second or two behind catches up by itself; asking it
        again then would cut the sound for longer than the hiccup did.
        """
        return self.listener is None or time.monotonic() - self.last_render > 5.0

    def play(self, data: np.ndarray, channel: str = "main", gain: float = 1.0, loop: bool = False,
             layer: bool = False) -> None:
        if not layer:
            self.stop(channel)
        if not self.attached:  # nothing is listening yet: don't let old sounds pile up
            now = time.monotonic()
            self.voices = [v for v in self.voices if v.loop or now - v.born < 8]
        self.voices.append(Voice(data, channel, gain, loop, born=time.monotonic()))
        self.last_sound = time.monotonic()

    def stop(self, channel: str | None = None, fade_s: float = FADE_S) -> None:
        for v in self.voices:
            if (channel is None or v.channel == channel) and v.fade < 0:
                v.fade = v.fade_total = max(1, int(fade_s * RATE))

    def active(self, channel: str | None = None) -> bool:
        return any(channel is None or v.channel == channel for v in self.voices)

    def render_base(self, frames: int) -> bytes:
        """The next `frames` of the mix as plain 16-bit stereo at RATE, whatever the stream's settings."""
        return self.render(frames, base=True)

    def render(self, frames: int, base: bool = False) -> bytes:
        """The next `frames` (at RATE) of the mix, as 16-bit stereo at the stream's rate."""
        now = time.monotonic()
        if now - self.last_render > 1.0:
            # The speaker has only just (re)connected. Sounds that have been waiting would all
            # play at once and long after their moment: keep the loops and anything fresh.
            self.voices = [v for v in self.voices if v.loop or now - v.born < STALE_S]
        self.last_render = now
        mix = np.zeros((frames, 2), dtype=np.float32)
        talking = any(v.channel == "voice" for v in self.voices)
        target = DUCK_TO if talking else 1.0
        step = frames / (0.25 * RATE)  # about a quarter of a second to dip or recover
        duck_end = self._duck + max(-step, min(step, target - self._duck))
        duck = np.linspace(self._duck, duck_end, frames, dtype=np.float32)[:, None]
        self._duck = duck_end
        keep = []
        for v in self.voices:
            n = len(v.data)
            if n == 0:
                continue
            if v.loop:
                idx = (v.pos + np.arange(frames)) % n
                seg = v.data[idx]
                v.pos = (v.pos + frames) % n
            else:
                seg = v.data[v.pos:v.pos + frames]
                v.pos += len(seg)
            seg = seg * v.gain
            if v.channel in DUCKED:
                seg = seg * duck[:len(seg)]
            if v.fade >= 0:
                ramp = np.clip((v.fade - np.arange(len(seg))) / v.fade_total, 0, 1).astype(np.float32)[:, None]
                seg = seg * ramp
                v.fade = max(0, v.fade - len(seg))
            mix[:len(seg)] += seg
            if (v.loop or v.pos < n) and v.fade != 0:
                keep.append(v)
        self.voices = keep
        if keep:
            self.last_sound = self.last_render
        mix = np.clip(mix, -1.0, 1.0)
        if self.tap is not None:
            import struct

            mono = (mix[::3, 0] * 32767).astype("<i2")
            self.tap.write(struct.pack("<dI", time.time(), len(mono)) + mono.tobytes())
            self.tap.flush()
        if base:
            return (mix * 32767).astype("<i2").tobytes()
        if self.upsample > 1:
            mix = np.repeat(mix, self.upsample, axis=0)
        if self.bits == 16:
            return (mix * 32767).astype("<i2").tobytes()
        wide = (mix.astype(np.float64) * 2147483647).astype("<i4")
        if self.bits == 32:
            return wide.tobytes()
        return wide.view(np.uint8).reshape(-1, 4)[:, 1:].tobytes()  # 24-bit: the top three bytes

    def wav_header(self) -> bytes:
        import struct

        rate, frame = self.rate, 2 * self.bits // 8
        if self.bits == 16:
            fmt = struct.pack("<HHIIHH", 1, 2, rate, rate * frame, frame, 16)
        else:  # more than 16 bits needs the extensible header
            fmt = (struct.pack("<HHIIHHHHIH", 0xFFFE, 2, rate, rate * frame, frame, self.bits, 22, self.bits, 3, 1)
                   + bytes.fromhex("000000001000800000aa00389b71"))
        return (b"RIFF" + struct.pack("<I", 0xFFFFFFFF) + b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt
                + b"data" + struct.pack("<I", 0xFFFFFF00))
