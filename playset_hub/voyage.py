"""Voyages: a story game assembled fresh each time from a theme's pools.

A theme that can run voyages has `voyage/voyage.json` beside its button folders (written by
tools/build_voyage.py) and the clips it names:

    {"title": "Space voyage",
     "stations": {"1": {"name": "Thrusters", "call": ["call-1"], "sfx": ["sfx-1"]}, ...},
     "say": {"rollcall": ["rollcall-1", ...], "praise": [...], ...},      see SAY_KEYS
     "scenes": [{"id": "asteroids", "name": "Asteroid field",
                 "intro": ["asteroids-intro-1"],           the story beat, no instructions
                 "tasks": [{"kind": "follow", "say": ["asteroids-t1-1"]},
                           {"kind": "hold", "say": ["asteroids-t2-1"], "station": 2}, ...],
                 "win": ["asteroids-win-1"]}, ...],
     "surprises": [{"id": "comet", "name": "A comet!", "kind": "chase", "say": [...], "win": [...]}],
     "visitors": [{"id": "space-cow", "name": "Space cow", "clip": "visitor-space-cow"}],
     "treasures": [{"id": "moon-cheese", "name": "Moon cheese", "icon": "🧀", "clip": "treasure-moon-cheese"}],
     "clips": {"call-1": {"file": "call-1.mp3", "dur": 1.2}, ...}}

A scene is a story beat with a pool of tasks it can be played with; a task is one mechanic
(see KINDS) and the line that explains it. Each run draws the scenes, then for every scene draws
one to three tasks from its pool, in a random order. The chains get longer and the tasks a
little harder as the voyage goes on. A surprise can interrupt a scene, a crew that is flying
well earns a "bonus" scene, a crew that needs a breather gets a "rest" scene, and a "choose"
scene lets the crew pick what comes next. Scene flags: finale, bonus, rest, only_after_choice.

Every list of clip ids is a set of variations; one is picked at random. Nobody can lose: a slow
crew gets a nudge, then help, and the only cost is a "wobbly" ending.

Older files have "encounters" instead of "scenes": one fixed mechanic each, explained in the
intro. They are read as scenes with a single task.

Optional, for a player that mixes sounds live (see mixer.py): "music" and "ambience" (clip ids,
looped under the whole voyage), "sfx" {"win", "treasure", "visitor", "launch", "arrive",
"step"}, per scene "sfx" (played under its intro) and per task "loop" (played on each hit, or
while a button is held).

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
trace = logging.getLogger("playset_hub.trace")   # what happened during a voyage, step by step

OFF, ON, BLINK, FAST = 0, 1, 2, 3
LENGTHS = {"short": 3, "normal": 5, "long": 8}  # scenes before the finale: about 5, 10, 15 minutes
# What a task can ask for:
#   follow    the narrator calls stations one by one; press the one that blinks
#   pump      one button blinks fast; press it lots of times
#   chase     a light hops from button to button; press it before it moves
#   echo      watch the lights, then press them in the same order
#   freeze    hands off until the lights come on, then press
#   together  two buttons blink; press both at the same time
#   hold      one button blinks; press it and keep it down until told to let go
#   all       every button blinks; each one has to be pressed once
#   any       every button blinks; press any one
KINDS = ("follow", "pump", "chase", "echo", "freeze", "together", "hold", "all", "any")
NEEDS_TWO = ("chase", "together")
SAY_KEYS = (
    "rollcall", "rollcall_done", "launch", "travel", "praise", "nudge", "help", "oops", "go",
    "watch", "your_turn", "again", "hello", "treasure", "ending_great", "ending_good",
    "ending_wobbly", "cancel", "hold_on", "let_go", "next", "bonus", "rest",
)
GAIN = {"voice": 1.0, "sfx": 0.75, "music": 0.4, "ambience": 0.3, "hold": 0.6}
AWAKE_S = 120
KEEPALIVE_S = 45


@dataclass(frozen=True)
class Clip:
    path: Path
    dur: float


def _scene_from_encounter(e: dict) -> dict:
    """An old-style encounter as a scene: one task, already explained by the intro."""
    scene = {k: e[k] for k in ("id", "name", "intro", "win", "sfx", "finale", "only_after_choice", "min_buttons")
             if k in e}
    if e.get("kind") == "choose":
        scene["choose"] = e.get("options") or []
    else:
        scene["tasks"] = [{k: v for k, v in e.items() if k in ("kind", "loop", "steps", "presses", "catches",
                                                                "hops", "length", "seconds")}]
    return scene


class VoyageContent:
    def __init__(self, folder: Path, data: dict):
        self.folder = folder
        self.data = data
        self.title = str(data.get("title") or "Voyage")
        self.stations = {int(k): v for k, v in (data.get("stations") or {}).items()}
        self.say = data.get("say") or {}
        scenes = data.get("scenes")
        if scenes is None:
            scenes = [_scene_from_encounter(e) for e in data.get("encounters") or []]
        self.scenes = []
        for s in scenes:
            s = dict(s)
            s["tasks"] = [t for t in s.get("tasks") or [] if t.get("kind") in KINDS]
            if s["tasks"] or len(s.get("choose") or []) >= 2:
                self.scenes.append(s)
        self.surprises = [s for s in data.get("surprises") or [] if s.get("kind") in KINDS]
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
        if content is None or not any(cls.ordinary(s) for s in content.scenes):
            return None
        return content

    @staticmethod
    def ordinary(scene: dict) -> bool:
        return not any(scene.get(flag) for flag in ("finale", "bonus", "rest", "only_after_choice"))

    def clip(self, clip_id: str | None) -> Clip | None:
        entry = self._clips.get(clip_id) if clip_id else None
        if not entry:
            return None
        return Clip(self.folder / entry["file"], float(entry.get("dur", 2.0)))

    def scene(self, scene_id: str) -> dict | None:
        return next((s for s in self.scenes if s.get("id") == scene_id), None)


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
        self.late: list[int] = []        # pressed after roll call; they join at the next task
        self.crew_set = False            # roll call is over
        self.pace = 1.0          # under 1 = quick crew (shorter windows), over 1 = give them longer
        self.level = 0.0         # 0 at the start of the voyage, 1 at the finale: longer chains, harder tasks
        self.wobbles = 0         # times the narrator had to help
        self.stars = 0
        self.step = 0
        self.steps = LENGTHS[self.length] + 1
        self.now_playing = "Getting ready"
        self.treasure: dict | None = None
        self.finished = False
        self.holding: int | None = None   # the button a hold task is asking for, if any
        self.history: list[tuple[str, list[str]]] = []   # (scene id, task kinds played), for the log and tests
        self._last: dict[str, str] = {}
        self._last_kind: str | None = None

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
                   wait_cap: float | None = None) -> bool:
        """Play one of `ids` (a clip id or a list of variations). With `wait`, return when it has finished."""
        clip = self.content.clip(self._pick(ids))
        if clip is None:
            return False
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
        return True

    async def say(self, key: str, wait: bool = True) -> None:
        trace.info("say %s", key)
        await self.play(self.content.say.get(key), wait)

    async def fx(self, ids, wait: bool = False, lead: float = 0.0) -> None:
        """An effect on top of everything else. Only with live mixing: otherwise it would cut the voice off.
        `lead` lets it sound alone for that long before the caller carries on."""
        if not self.layers:
            return
        if await self.play(ids, wait, channel="sfx") and lead and not wait:
            await self.sleep(lead)

    def station_sfx(self, button: int):
        return (self.content.stations.get(button) or {}).get("sfx")

    async def station_sound(self, button: int, wait: bool = False) -> None:
        await self.play(self.station_sfx(button), wait, channel="sfx")

    async def hit(self, task: dict, button: int, wait: bool = False) -> None:
        """The sound of one good press in a task: the task's own, or the station's."""
        await self.play(task.get("loop") or self.station_sfx(button), wait, channel="sfx", wait_cap=1.0)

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
        trace.info("light %d %s%s", button, ("off", "on", "blink", "fast")[mode], f" for {ms} ms" if ms else "")

    def light_all(self, mode: int) -> None:
        for b in self.stations:
            self.light(b, mode)

    async def keep_awake(self) -> None:
        while True:
            await asyncio.sleep(KEEPALIVE_S * self.speed)
            for b in self.stations:
                self.hub.set_light(b, self.lights.get(b, OFF), 0, AWAKE_S)

    # ── Presses ──────────────────────────────────────────────────────
    def late_press(self, button: int) -> None:
        """A button that missed roll call and is pressed later joins the crew at the next task."""
        known = [int(b["id"]) for b in self.hub.config.buttons]
        if self.crew_set and button in known and button not in self.stations and button not in self.late:
            self.late.append(button)
            self.hub.set_light(button, FAST, 1500, AWAKE_S)   # the same flutter as at roll call: you are in

    def welcome(self) -> None:
        if not self.late:
            return
        for button in self.late:
            if button not in self.stations:
                log.info("voyage: button %d joined late", button)
                self.stations = sorted([*self.stations, button])
                self.lights.setdefault(button, OFF)
        self.late = []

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
        trace.info("crew needed help")
        await self.say("help")

    def amount(self, task: dict, key: str, easy: float, hard: float) -> int:
        """How much of something a task asks for: its own number, or more as the voyage goes on."""
        if key in task:
            return int(task[key])
        return int(round(easy + (hard - easy) * self.level))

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
            surprises = self.surprise_scenes(plan)
            detour_at = len(plan) // 2 if len(plan) >= 3 else -1   # where a bonus or a rest can be added
            i = 0
            while i < len(plan):
                scene = plan[i]
                self.step = i + 1
                self.level = 1.0 if scene.get("finale") else min(1.0, i / max(1, len(plan) - 1))
                if i == detour_at:
                    detour_at = -1
                    extra = self.detour()
                    if extra is not None:
                        plan.insert(i, extra)
                        self.steps = len(plan)
                        scene = extra
                if i:
                    await self.say("bonus" if scene.get("bonus") else "rest" if scene.get("rest") else "travel")
                if i in visitor_slots and visitors:
                    await self.visitor(visitors.pop())
                self.now_playing = str(scene.get("name") or scene.get("id") or "")
                follow_up = await self.scene(scene, surprises.pop(scene.get("id"), None))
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
            # Once someone is in, stop waiting 12 seconds after the last new arrival.
            waiting = [b for b in known if b not in joined]
            button = await self.press(min(12.0 if joined else 25.0, (end - loop.time()) / self.speed), among=waiting)
            if button is None:
                break
            joined.append(button)
            self.stations = sorted(joined)
            self.light(button, FAST)                 # a quick flutter: "you are in the game"...
            await self.station_sound(button, wait=True)
            self.light(button, ON)                   # ...then solid until the voyage starts
        if hub_button in known and hub_button not in joined:
            joined.append(hub_button)  # it is mains powered and always there
        self.stations = sorted(joined)
        self.hub.set_light(0, OFF, 0, AWAKE_S)
        self.lights = {b: OFF for b in self.stations}
        self.crew_set = True
        await self.say(f"crew_{len(self.stations)}")   # "I count three crew members": a missing button shows here
        await self.say("rollcall_done")

    # ── Putting a voyage together ────────────────────────────────────
    def can_do(self, task: dict) -> bool:
        """Whether this crew can play a task."""
        kind = task["kind"]
        if len(self.stations) < (2 if kind in NEEDS_TWO else 1):
            return False
        if kind == "hold" and not any(b in self.hub.can_hold for b in self.stations):
            return False  # no button here can tell us when it is let go
        return True

    def fits(self, scene: dict) -> bool:
        if len(self.stations) < int(scene.get("min_buttons", 1)):
            return False
        return bool(scene.get("choose")) or any(self.can_do(t) for t in scene.get("tasks") or [])

    def plan(self) -> list[dict]:
        pool = [s for s in self.content.scenes if VoyageContent.ordinary(s) and self.fits(s)]
        self.rng.shuffle(pool)
        chosen: list[dict] = []
        have_choice = False
        for s in pool:
            if len(chosen) >= LENGTHS[self.length]:
                break
            if s.get("choose"):
                if have_choice:
                    continue
                have_choice = True
            chosen.append(s)
        if chosen and chosen[0].get("choose") and len(chosen) > 1:   # a fork is better once the story is moving
            chosen[0], chosen[1] = chosen[1], chosen[0]
        finales = [s for s in self.content.scenes if s.get("finale") and self.fits(s)]
        if finales:
            chosen.append(self.rng.choice(finales))
        return chosen

    def surprise_scenes(self, plan: list[dict]) -> dict:
        """Which scenes get interrupted, and by what: one surprise, two on a long voyage."""
        able = [s for s in self.content.surprises if self.can_do(s)]
        hosts = [s for s in plan[1:] if not s.get("choose") and not s.get("finale")]
        count = min(len(able), len(hosts), 2 if self.length == "long" else 1)
        return {h.get("id"): s for h, s in zip(self.rng.sample(hosts, count), self.rng.sample(able, count))}

    def detour(self) -> dict | None:
        """Half way: a crew that has needed no help earns a bonus scene, one that has struggled gets a rest."""
        flag = "bonus" if self.wobbles == 0 else "rest" if self.wobbles >= 2 else None
        options = [s for s in self.content.scenes if flag and s.get(flag) and self.fits(s)]
        return self.rng.choice(options) if options else None

    def draw_tasks(self, scene: dict) -> list[dict]:
        """This run's tasks for a scene: more of them later in the voyage, in a random order."""
        pool = [t for t in scene["tasks"] if self.can_do(t)]
        if scene.get("finale"):
            want = 3
        elif scene.get("rest") or len(scene["tasks"]) == 1:
            want = 1
        else:
            want = 1 + int(self.level * 2 + 0.5)          # 1 early, 2 in the middle, 3 near the end
        want = max(1, min(want, len(pool), int(scene.get("max_tasks", 3))))
        # Prefer kinds we have not just played, then fill up at random.
        self.rng.shuffle(pool)
        pool.sort(key=lambda t: t["kind"] == self._last_kind)
        picked: list[dict] = []
        for t in pool:
            if len(picked) < want and t["kind"] not in [p["kind"] for p in picked]:
                picked.append(t)
        for t in pool:
            if len(picked) < want and t not in picked:
                picked.append(t)
        return picked

    # ── Scenes ───────────────────────────────────────────────────────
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

    async def scene(self, scene: dict, surprise: dict | None = None) -> dict | None:
        await self.fx(scene.get("sfx"), lead=1.5)
        await self.play(scene.get("intro"))
        before = self.wobbles
        if scene.get("choose"):
            self.history.append((str(scene.get("id")), ["choose"]))
            return await self.choose(scene)
        tasks = self.draw_tasks(scene)
        self.history.append((str(scene.get("id")), [t["kind"] for t in tasks]))
        for n, task in enumerate(tasks):
            if surprise is not None and n == len(tasks) - 1:   # just before the scene's last task
                await self.surprise(surprise)
                surprise = None
            elif n and self.rng.random() < 0.6:
                await self.say("next")
            await self.task(task)
            if n < len(tasks) - 1:
                await self.fx(self.content.sfx.get("step"), lead=0.5)
        self.light_all(OFF)
        if self.wobbles == before:
            self.stars += 1
        await self.fx(self.content.sfx.get("win"), lead=0.6)
        await self.play(scene.get("win"))
        if self.wobbles == before and self.rng.random() < 0.5:
            await self.say("praise")
        return None

    async def task(self, task: dict) -> None:
        self.welcome()
        if not self.can_do(task):        # drawn before the crew changed; never the case in practice
            return
        self._last_kind = task["kind"]
        trace.info("task %s in %s, crew %s, down %s", task["kind"], self.now_playing, self.stations, sorted(self.hub.down))
        await self.play(task.get("say"))
        await getattr(self, "play_" + task["kind"])(task)
        self.light_all(OFF)

    async def surprise(self, surprise: dict) -> None:
        """Something friendly turns up in the middle of a scene and has to be dealt with first."""
        was = self.now_playing
        self.now_playing = str(surprise.get("name") or "A surprise")
        self.history.append((str(surprise.get("id")), [surprise["kind"]]))
        await self.fx(surprise.get("sfx") or self.content.sfx.get("visitor"), lead=0.8)
        await self.task(surprise)
        await self.play(surprise.get("win"))
        self.now_playing = was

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

    # ── The tasks ────────────────────────────────────────────────────
    def other_station(self, last: int | None) -> int:
        return self.rng.choice([b for b in self.stations if b != last] or self.stations)

    def one_station(self, task: dict, among: list[int] | None = None) -> int:
        """The button for a one-button task: the station the task names if it is in the crew, else any."""
        among = self.stations if among is None else among
        named = task.get("station")
        return int(named) if named in among else self.rng.choice(among)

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

    async def play_follow(self, task: dict) -> None:
        """The narrator calls a station, its button blinks, press it."""
        last = None
        for _ in range(self.amount(task, "steps", 2, 4)):
            last = button = self.other_station(last)
            self.flush()
            self.light(button, BLINK)
            await self.play((self.content.stations.get(button) or {}).get("call"), wait=False)
            ok = await self.await_station(button, 10)
            self.light(button, OFF)
            if ok:
                await self.station_sound(button, wait=True)

    async def play_pump(self, task: dict) -> None:
        """One button blinks fast: hammer it."""
        button = self.one_station(task)
        need = self.amount(task, "presses", 6, 10)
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
                await self.hit(task, button)

    async def play_chase(self, task: dict) -> None:
        """The light hops from button to button: catch it."""
        need, caught, last = self.amount(task, "catches", 2, 4), 0, None
        window = 4.0 - self.level        # the light moves on a little sooner late in the voyage
        loop = asyncio.get_running_loop()
        for _ in range(int(task.get("hops", need * 3))):
            if caught >= need:
                return
            last = button = self.other_station(last)
            self.flush()
            self.light(button, ON)
            start = loop.time()
            got = await self.press(window * self.pace, among=[button])
            self.light(button, OFF)
            if got is not None:
                caught += 1
                self.reacted(loop.time() - start)
                await self.hit(task, button, wait=True)
            else:
                await self.sleep(0.4)
        if caught < need:
            await self.helped()

    async def play_echo(self, task: dict) -> None:
        """Watch the lights, then press them in the same order."""
        length = 3 if len(self.stations) >= 3 and self.pace < 1.0 and self.level >= 0.5 else 2
        length = int(task.get("length", length))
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

    async def play_freeze(self, task: dict) -> None:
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

    async def play_together(self, task: dict) -> None:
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
                await self.hit(task, first)
                return
        await self.helped()

    async def play_hold(self, task: dict) -> None:
        """One button blinks: press it and keep it down until the narrator says to let go."""
        able = [b for b in self.stations if b in self.hub.can_hold]
        if not able:
            return
        button = self.one_station(task, able)
        need = float(self.amount(task, "seconds", 3, 5))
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
                    await self.play(task.get("loop") or self.content.sfx.get("hold"), wait=False, channel="hold", loop=True)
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

    async def play_all(self, task: dict) -> None:
        """Every button blinks: each one has to be pressed once."""
        left = list(self.stations)
        self.flush()
        self.light_all(BLINK)
        nudged = False
        while left:
            button = await self.press(12 * self.pace, among=left)
            if button is None:
                if nudged:
                    await self.helped()
                    return
                nudged = True
                await self.say("nudge", wait=False)
                continue
            left.remove(button)
            self.light(button, ON)
            await self.station_sound(button)
        await self.sleep(0.8)

    async def play_any(self, task: dict) -> None:
        """Every button blinks: press any one. As easy as it gets."""
        self.flush()
        self.light_all(BLINK)
        for _ in range(self.amount(task, "presses", 1, 1)):
            button = await self.press(15 * self.pace)
            if button is None:
                return                      # nobody has to: no help, no wobble
            await self.hit(task, button, wait=True)

    async def choose(self, scene: dict) -> dict | None:
        """Two ways to go, one button each. The crew's pick decides what comes next."""
        options = list(scene.get("choose") or [])[:2]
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
        self.light_all(OFF)
        await self.play(option.get("picked"))
        nxt = self.content.scene(str(option.get("next") or ""))
        return nxt if nxt is not None and self.fits(nxt) else None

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
        self.voyage.late_press(event.button)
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
