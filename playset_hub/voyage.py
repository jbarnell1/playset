"""Voyages: a story game put together fresh each time from a theme's shuffled pieces.

A theme that can run voyages has `voyage/voyage.json` beside its button folders (written by
tools/build_voyage.py) and the clips it names:

    {"title": "Space voyage",
     "stations": {"1": {"name": "Thrusters", "call": ["call-1"], "sfx": ["sfx-1"]}, ...},
     "say": {"rollcall": ["rollcall-1", ...], "praise": [...], ...},      see SAY_KEYS
     "encounters": [{"id": "asteroids", "name": "Asteroid field", "kind": "follow",
                     "intro": ["asteroids-intro"], "win": ["asteroids-win"]}, ...],
     "visitors": [{"id": "space-cow", "name": "Space cow", "clip": "visitor-space-cow"}],
     "treasures": [{"id": "moon-cheese", "name": "Moon cheese", "icon": "🧀", "clip": "treasure-moon-cheese"}],
     "clips": {"call-1": {"file": "call-1.mp3", "dur": 1.2}, ...}}

Every list of clip ids is a set of variations; one is picked at random. Nobody can lose: a slow
crew gets a nudge, then help, and the only cost is a "wobbly" ending.

Optional, for a player that mixes sounds live (see mixer.py): "music" and "ambience" (clip ids,
looped under the whole voyage), "sfx" {"win", "treasure", "visitor", "launch", "arrive"}, and
per encounter "sfx" (played under its intro) and "loop" (played on each hit).

The speaker plays a little behind (up to a second), so lights are the cue to act and sounds
are the reward. Buttons only stay awake while the hub keeps telling them to, so the voyage
re-sends every light on a timer.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .events import ButtonEvent
from .modes import Mode
from .themes import Theme

if TYPE_CHECKING:
    from .hub import Hub

log = logging.getLogger(__name__)

OFF, ON, BLINK, FAST = 0, 1, 2, 3
LENGTHS = {"short": 3, "normal": 5, "long": 8}  # encounters before the finale: about 5, 10, 15 minutes
KINDS = ("follow", "pump", "chase", "echo", "freeze", "together", "choose", "hold")
NEEDS_TWO = ("chase", "together")
SAY_KEYS = (
    "rollcall", "rollcall_done", "launch", "travel", "praise", "nudge", "help", "oops", "go",
    "watch", "your_turn", "again", "hello", "treasure", "ending_great", "ending_good",
    "ending_wobbly", "cancel", "hold_on", "let_go",
)
GAIN = {"voice": 1.0, "sfx": 0.75, "music": 0.4, "ambience": 0.3, "hold": 0.6}
AWAKE_S = 120
KEEPALIVE_S = 45


@dataclass(frozen=True)
class Clip:
    path: Path
    dur: float


class VoyageContent:
    def __init__(self, folder: Path, data: dict):
        self.folder = folder
        self.data = data
        self.title = str(data.get("title") or "Voyage")
        self.stations = {int(k): v for k, v in (data.get("stations") or {}).items()}
        self.say = data.get("say") or {}
        self.encounters = [e for e in data.get("encounters") or [] if e.get("kind") in KINDS]
        self.visitors = data.get("visitors") or []
        self.treasures = data.get("treasures") or []
        self.music = data.get("music") or []
        self.ambience = data.get("ambience") or []
        self.sfx = data.get("sfx") or {}
        self._clips = data.get("clips") or {}

    @staticmethod
    def file_for(theme: Theme) -> Path:
        return theme.path / "voyage" / "voyage.json"

    @classmethod
    def load(cls, theme: Theme) -> "VoyageContent | None":
        path = cls.file_for(theme)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        content = cls(path.parent, data) if isinstance(data, dict) else None
        if content is None or not any(not e.get("finale") for e in content.encounters):
            return None
        return content

    def clip(self, clip_id: str | None) -> Clip | None:
        entry = self._clips.get(clip_id) if clip_id else None
        if not entry:
            return None
        return Clip(self.folder / entry["file"], float(entry.get("dur", 2.0)))

    def encounter(self, enc_id: str) -> dict | None:
        return next((e for e in self.encounters if e.get("id") == enc_id), None)


class Voyage:
    """One run. `speed` scales every wait; tests run it at a tiny fraction of real time."""

    def __init__(self, hub: "Hub", theme: Theme, content: VoyageContent, length: str = "normal",
                 rng: random.Random | None = None, speed: float = 1.0, lag_s: float = 0.8):
        self.hub = hub
        self.theme = theme
        self.content = content
        self.length = length if length in LENGTHS else "normal"
        self.rng = rng or random.Random()
        self.speed = speed
        self.lag_s = lag_s
        self.presses: asyncio.Queue[int] = asyncio.Queue()
        self.stations: list[int] = []
        self.lights: dict[int, int] = {}
        self.pace = 1.0          # under 1 = quick crew (shorter windows), over 1 = give them longer
        self.wobbles = 0         # times the narrator had to help
        self.stars = 0
        self.step = 0
        self.steps = LENGTHS[self.length] + 1
        self.now_playing = "Getting ready"
        self.treasure: dict | None = None
        self.finished = False
        self.holding: int | None = None   # the button a hold game is asking for, if any
        self._last: dict[str, str] = {}

    # ── Sound ────────────────────────────────────────────────────────
    def _pick(self, ids) -> str | None:
        ids = [ids] if isinstance(ids, str) else list(ids or [])
        ids = [i for i in ids if self.content.clip(i)]
        if not ids:
            return None
        key = "|".join(sorted(ids))
        fresh = [i for i in ids if i != self._last.get(key)] or ids
        self._last[key] = choice = self.rng.choice(fresh)
        return choice

    @property
    def layers(self) -> bool:
        return bool(getattr(self.hub.player, "layers", False))

    async def play(self, ids, wait: bool = True, channel: str = "voice", loop: bool = False,
                   wait_cap: float | None = None) -> None:
        """Play one of `ids` (a clip id or a list of variations). With `wait`, return when it has finished."""
        clip = self.content.clip(self._pick(ids))
        if clip is None:
            return
        if self.layers:
            # Voices take turns; effects pile up on top of each other and the music.
            await self.hub.player.play(clip.path, self.hub.effective_volume, True, channel=channel,
                                       gain=GAIN.get(channel, 1.0), loop=loop, layer=channel == "sfx")
            gap = 0.25
        else:
            await self.hub.player.play(clip.path, self.hub.effective_volume, True)
            gap = self.lag_s
        if wait:
            await self.sleep((clip.dur if wait_cap is None else min(clip.dur, wait_cap)) + gap)

    async def say(self, key: str, wait: bool = True) -> None:
        await self.play(self.content.say.get(key), wait)

    async def fx(self, ids, wait: bool = False, lead: float = 0.0) -> None:
        """An effect on top of everything else. Only with live mixing: otherwise it would cut the voice off.
        `lead` lets it sound alone for that long before the caller carries on."""
        if not self.layers:
            return
        await self.play(ids, wait, channel="sfx")
        if lead and not wait and self.content.clip(self._pick(ids)):
            await self.sleep(lead)

    async def station_sound(self, button: int, wait: bool = False) -> None:
        await self.play((self.content.stations.get(button) or {}).get("sfx"), wait, channel="sfx")

    async def background(self, on: bool) -> None:
        if not self.layers:
            return
        if on:
            await self.play(self.content.ambience, wait=False, channel="ambience", loop=True)
            await self.play(self.content.music, wait=False, channel="music", loop=True)
        else:
            await self.hub.player.stop_channel("music", 2.0)
            await self.hub.player.stop_channel("ambience", 2.0)

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(max(0.0, seconds) * self.speed)

    # ── Lights ───────────────────────────────────────────────────────
    def light(self, button: int, mode: int, ms: int = 0) -> None:
        self.lights[button] = OFF if ms else mode
        self.hub.set_light(button, mode, ms, AWAKE_S)

    def light_all(self, mode: int) -> None:
        for b in self.stations:
            self.light(b, mode)

    async def keep_awake(self) -> None:
        while True:
            await asyncio.sleep(KEEPALIVE_S * self.speed)
            for b in self.stations:
                self.hub.set_light(b, self.lights.get(b, OFF), 0, AWAKE_S)

    # ── Presses ──────────────────────────────────────────────────────
    def flush(self) -> None:
        while not self.presses.empty():
            self.presses.get_nowait()

    async def press(self, timeout: float, among=None) -> int | None:
        """Next press from one of `among` (default: any station) within `timeout` seconds, else None."""
        among = self.stations if among is None else among
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout * self.speed
        while True:
            left = deadline - loop.time()
            if left <= 0:
                return None
            try:
                button = await asyncio.wait_for(self.presses.get(), left)
            except asyncio.TimeoutError:
                return None
            if button in among:
                return button

    def reacted(self, seconds: float) -> None:
        """Adapt: a crew that answers in about 2 s gets faster rounds, a slow one gets longer."""
        target = max(0.7, min(1.5, seconds / self.speed / 3.0)) if self.speed else 1.0
        self.pace = round(0.7 * self.pace + 0.3 * target, 3)

    async def helped(self) -> None:
        self.wobbles += 1
        await self.say("help")

    # ── The run ──────────────────────────────────────────────────────
    async def run(self) -> None:
        keeper = asyncio.create_task(self.keep_awake())
        try:
            await self.background(True)
            await self.rollcall()
            await self.say("launch")
            await self.fx(self.content.sfx.get("launch"), wait=True)
            plan = self.plan()
            self.steps = len(plan)
            visitor_slots = set(self.rng.sample(range(1, len(plan)), k=min(len(plan) - 1, self.rng.choice((1, 2))))) \
                if len(plan) > 1 and self.content.visitors else set()
            visitors = self.rng.sample(self.content.visitors, k=min(len(self.content.visitors), len(visitor_slots)))
            i = 0
            while i < len(plan):
                enc = plan[i]
                self.step = i + 1
                if i:
                    await self.say("travel")
                if i in visitor_slots and visitors:
                    await self.visitor(visitors.pop())
                self.now_playing = str(enc.get("name") or enc.get("id") or "")
                follow_up = await self.encounter(enc)
                if follow_up is not None:
                    plan.insert(i + 1, follow_up)
                    self.steps = len(plan)
                i += 1
            await self.ending()
            self.finished = True
        finally:
            keeper.cancel()
            try:
                await asyncio.shield(self.background(False))
            except asyncio.CancelledError:
                pass
            self.lights.clear()
            self.hub.set_light(0, OFF, 0, 0)

    async def rollcall(self) -> None:
        """Every button blinks; each one pressed joins the crew. Sleeping buttons wake on that press."""
        self.now_playing = "Waking the crew"
        hub_button = self.hub.config.hub_button
        known = [int(b["id"]) for b in self.hub.config.buttons]
        self.hub.set_light(0, BLINK, 0, AWAKE_S)
        self.flush()
        await self.say("rollcall", wait=False)
        joined: list[int] = []
        loop = asyncio.get_running_loop()
        end = loop.time() + 25 * self.speed
        while loop.time() < end and len(joined) < len(known):
            # Once someone is in, stop waiting 6 seconds after the last new arrival.
            waiting = [b for b in known if b not in joined]
            button = await self.press(min(6.0 if joined else 25.0, (end - loop.time()) / self.speed), among=waiting)
            if button is None:
                break
            joined.append(button)
            self.stations = sorted(joined)
            self.light(button, ON)
            await self.station_sound(button, wait=True)
        if hub_button in known and hub_button not in joined:
            joined.append(hub_button)  # it is mains powered and always there
        self.stations = sorted(joined)
        self.hub.set_light(0, OFF, 0, AWAKE_S)
        self.lights = {b: OFF for b in self.stations}
        await self.say("rollcall_done")

    def plan(self) -> list[dict]:
        n = len(self.stations)

        def fits(e: dict) -> bool:
            if e["kind"] == "hold" and not any(b in self.hub.can_hold for b in self.stations):
                return False  # no button here can tell us when it is let go
            return n >= max(int(e.get("min_buttons", 1)), 2 if e["kind"] in NEEDS_TWO else 1)

        pool = [e for e in self.content.encounters
                if fits(e) and not e.get("finale") and not e.get("only_after_choice")]
        self.rng.shuffle(pool)
        chosen: list[dict] = []
        have_choice = False
        for e in pool:
            if len(chosen) >= LENGTHS[self.length]:
                break
            if e["kind"] == "choose":
                if have_choice:
                    continue
                have_choice = True
            chosen.append(e)
        # Don't run the same kind of game twice in a row when a swap avoids it.
        for i in range(1, len(chosen)):
            if chosen[i]["kind"] == chosen[i - 1]["kind"]:
                for j in range(i + 1, len(chosen)):
                    if chosen[j]["kind"] != chosen[i - 1]["kind"]:
                        chosen[i], chosen[j] = chosen[j], chosen[i]
                        break
        finales = [e for e in self.content.encounters if e.get("finale") and fits(e)]
        if finales:
            chosen.append(self.rng.choice(finales))
        return chosen

    async def visitor(self, visitor: dict) -> None:
        self.now_playing = str(visitor.get("name") or "A visitor")
        await self.fx(self.content.sfx.get("visitor"), lead=0.8)
        await self.play(visitor.get("clip"))
        self.flush()
        self.light_all(BLINK)
        await self.say("hello", wait=False)
        button = await self.press(12)
        self.light_all(OFF)
        if button is not None:
            await self.station_sound(button, wait=True)

    async def encounter(self, enc: dict) -> dict | None:
        await self.fx(enc.get("sfx"), lead=1.5)
        await self.play(enc.get("intro"))
        before = self.wobbles
        follow_up = await getattr(self, "play_" + enc["kind"])(enc)
        self.light_all(OFF)
        if self.wobbles == before:
            self.stars += 1
        await self.fx(self.content.sfx.get("win"), lead=0.6)
        await self.play(enc.get("win"))
        if self.wobbles == before and self.rng.random() < 0.5:
            await self.say("praise")
        return follow_up

    async def ending(self) -> None:
        self.now_playing = "Journey's end"
        found = self.hub.voyage_log.found(self.theme.id)
        fresh = [t for t in self.content.treasures if t.get("id") not in found]
        pool = fresh or self.content.treasures
        if pool:
            self.treasure = self.rng.choice(pool)
            await self.say("treasure")
            await self.fx(self.content.sfx.get("treasure"), lead=1.5)
            await self.play(self.treasure.get("clip"))
            self.hub.voyage_log.add(self.theme.id, str(self.treasure.get("id")))
        self.light_all(FAST)
        await self.fx(self.content.sfx.get("arrive"), lead=2.0)
        await self.say("ending_great" if self.wobbles == 0 else "ending_good" if self.wobbles <= 2 else "ending_wobbly")
        self.light_all(OFF)

    # ── The games ────────────────────────────────────────────────────
    def other_station(self, last: int | None) -> int:
        return self.rng.choice([b for b in self.stations if b != last] or self.stations)

    async def await_station(self, button: int, timeout: float) -> bool:
        """Wait for `button`, with one nudge. False if the narrator had to step in."""
        loop = asyncio.get_running_loop()
        for attempt in range(2):
            start = loop.time()
            if await self.press(timeout * self.pace, among=[button]) is not None:
                self.reacted(loop.time() - start)
                return True
            if attempt == 0:
                await self.say("nudge", wait=False)
        await self.helped()
        return False

    async def play_follow(self, enc: dict) -> None:
        """The narrator calls a station, its button blinks, press it."""
        last = None
        for _ in range(int(enc.get("steps", 4))):
            last = button = self.other_station(last)
            self.flush()
            self.light(button, BLINK)
            await self.play((self.content.stations.get(button) or {}).get("call"), wait=False)
            ok = await self.await_station(button, 10)
            self.light(button, OFF)
            if ok:
                await self.station_sound(button, wait=True)

    async def play_pump(self, enc: dict) -> None:
        """One button blinks fast: hammer it."""
        button = self.other_station(None)
        need = int(enc.get("presses", 8))
        self.flush()
        self.light(button, FAST)
        await self.say("go", wait=False)
        loop = asyncio.get_running_loop()
        end = loop.time() + 25 * self.pace * self.speed
        count = 0
        while count < need:
            left = (end - loop.time()) / self.speed if self.speed else 0
            if left <= 0 or await self.press(left, among=[button]) is None:
                await self.helped()
                return
            count += 1
            if count % 3 == 1:
                await self.play(enc.get("loop") or (self.content.stations.get(button) or {}).get("sfx"), wait=False,
                                channel="sfx")

    async def play_chase(self, enc: dict) -> None:
        """The light hops from button to button: catch it."""
        need, caught, last = int(enc.get("catches", 3)), 0, None
        loop = asyncio.get_running_loop()
        for _ in range(int(enc.get("hops", 9))):
            if caught >= need:
                return
            last = button = self.other_station(last)
            self.flush()
            self.light(button, ON)
            start = loop.time()
            hit = await self.press(4.0 * self.pace, among=[button])
            self.light(button, OFF)
            if hit is not None:
                caught += 1
                self.reacted(loop.time() - start)
                await self.play(enc.get("loop") or (self.content.stations.get(button) or {}).get("sfx"), wait=True,
                                channel="sfx", wait_cap=1.0)
            else:
                await self.sleep(0.4)
        if caught < need:
            await self.helped()

    async def play_echo(self, enc: dict) -> None:
        """Watch the lights, then press them in the same order."""
        length = 3 if len(self.stations) >= 3 and self.pace < 1.0 else 2
        length = int(enc.get("length", length))
        seq, last = [], None
        for _ in range(length):
            last = self.other_station(last) if len(self.stations) > 1 else self.stations[0]
            seq.append(last)
        for attempt in range(3):
            await self.say("again" if attempt else "watch")
            for button in seq:
                self.light(button, ON)
                await self.sleep(0.9)
                self.light(button, OFF)
                await self.sleep(0.4)
            self.flush()
            await self.say("your_turn", wait=False)
            for button in seq:
                got = await self.press(10 * self.pace)
                if got != button:
                    break
                self.light(button, ON, ms=400)
            else:
                return
        await self.helped()

    async def play_freeze(self, enc: dict) -> None:
        """Hands off until the lights come on."""
        self.light_all(OFF)
        for _ in range(3):
            self.flush()
            if await self.press(self.rng.uniform(4, 7)) is None:
                break
            await self.say("oops")
        self.flush()
        self.light_all(BLINK)
        await self.say("go", wait=False)
        if await self.press(15 * self.pace) is None:
            await self.helped()

    async def play_together(self, enc: dict) -> None:
        """Two buttons blink: press both at about the same time."""
        a, b = self.rng.sample(self.stations, 2)
        self.flush()
        self.light(a, BLINK)
        self.light(b, BLINK)
        await self.say("go", wait=False)
        loop = asyncio.get_running_loop()
        end = loop.time() + 30 * self.pace * self.speed
        while loop.time() < end:
            first = await self.press((end - loop.time()) / self.speed, among=[a, b])
            if first is None:
                break
            if await self.press(4, among=[b if first == a else a]) is not None:
                return
        await self.helped()

    async def play_hold(self, enc: dict) -> None:
        """One button blinks: press it and keep it down until the narrator says to let go."""
        able = [b for b in self.stations if b in self.hub.can_hold]
        if not able:
            return
        button = self.rng.choice(able)
        need = float(enc.get("seconds", 4))
        loop = asyncio.get_running_loop()
        self.holding = button
        try:
            for _ in range(3):
                self.flush()
                self.light(button, BLINK)
                if not await self.await_station(button, 10):
                    return
                self.light(button, ON)
                if self.layers:
                    await self.play(enc.get("loop"), wait=False, channel="hold", loop=True)
                end = loop.time() + need * self.speed
                while loop.time() < end and button in self.hub.down:
                    await asyncio.sleep(0.02 * min(1.0, self.speed * 20))
                held = button in self.hub.down
                if self.layers:
                    await self.hub.player.stop_channel("hold", 0.3)
                if held:
                    self.light(button, FAST)
                    await self.say("let_go")
                    return
                await self.say("hold_on")
            await self.helped()
        finally:
            self.holding = None

    async def play_choose(self, enc: dict) -> dict | None:
        """Two ways to go, one button each. The crew's pick decides what comes next."""
        options = list(enc.get("options") or [])[:2]
        if len(options) < 2:
            return None
        buttons = self.rng.sample(self.stations, 2) if len(self.stations) >= 2 else [self.stations[0]] * 2
        for button, option in zip(buttons, options):
            self.light(button, ON)
            await self.play(option.get("say"))
            self.light(button, OFF)
        self.flush()
        for button in set(buttons):
            self.light(button, BLINK)
        pressed = await self.press(20 * self.pace, among=buttons)
        if pressed is None or buttons[0] == buttons[1]:
            option = self.rng.choice(options)
        else:
            option = options[buttons.index(pressed)]
        await self.play(option.get("picked"))
        return self.content.encounter(str(option.get("next") or ""))

    def status(self) -> dict:
        return {
            "theme": self.theme.id,
            "title": self.content.title,
            "length": self.length,
            "step": self.step,
            "steps": self.steps,
            "now": self.now_playing,
            "stations": self.stations,
            "stars": self.stars,
        }


class VoyageMode(Mode):
    id = "voyage"
    name = "Voyage"

    def __init__(self, voyage: Voyage):
        self.voyage = voyage
        self.task: asyncio.Task | None = None

    async def on_enter(self, hub: "Hub") -> None:
        self.task = asyncio.create_task(self._run(hub))

    async def _run(self, hub: "Hub") -> None:
        try:
            await self.voyage.run()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("voyage failed")
        await hub.voyage_over(self)

    async def on_exit(self, hub: "Hub") -> None:
        task, self.task = self.task, None
        if task and task is not asyncio.current_task() and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def on_press(self, hub: "Hub", event: ButtonEvent) -> None:
        self.voyage.presses.put_nowait(event.button)


class VoyageLog:
    """The sticker book: which treasures each theme's voyages have turned up."""

    def __init__(self, path: Path | None):
        self.path = Path(path) if path else None
        self.data: dict = {"found": {}, "voyages": 0}
        if self.path and self.path.is_file():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("found"), dict):
                    self.data = {"found": loaded["found"], "voyages": int(loaded.get("voyages", 0))}
            except (OSError, ValueError):
                pass

    def found(self, theme_id: str) -> list[str]:
        return list(self.data["found"].get(theme_id, []))

    def add(self, theme_id: str, treasure_id: str) -> None:
        got = self.data["found"].setdefault(theme_id, [])
        if treasure_id not in got:
            got.append(treasure_id)
        self.data["voyages"] += 1
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=1), encoding="utf-8")
            tmp.replace(self.path)
