import asyncio
import json
import random
from datetime import datetime

from playset_hub.events import EVENT_LONG, ButtonEvent
from playset_hub.voyage import KINDS, Voyage, VoyageContent


def add_voyage(themes_dir, theme="spaceship", kinds=KINDS + ("choose",)):
    clips = {}

    def clip(name):
        clips[name] = {"file": name + ".mp3", "dur": 1.0}
        return [name]

    encounters = [{"id": k, "name": k.title(), "kind": k, "intro": clip(k + "-intro"), "win": clip(k + "-win")}
                  for k in kinds if k != "choose"]
    if "choose" in kinds:
        encounters.append({"id": "fork", "name": "Fork", "kind": "choose", "intro": clip("fork-intro"), "options": [
            {"say": clip("fork-a"), "picked": clip("fork-a-picked"), "next": "side-a"},
            {"say": clip("fork-b"), "picked": clip("fork-b-picked"), "next": "side-b"}]})
        for side in ("side-a", "side-b"):
            encounters.append({"id": side, "name": side, "kind": "follow", "only_after_choice": True,
                               "steps": 1, "intro": clip(side + "-intro")})
    encounters.append({"id": "finale", "name": "Finale", "kind": "pump", "finale": True, "intro": clip("finale-intro")})
    data = {
        "title": "Test voyage",
        "stations": {str(b): {"name": f"S{b}", "call": clip(f"call-{b}"), "sfx": clip(f"sfx-{b}")} for b in range(1, 7)},
        "say": {k: clip("say-" + k) for k in (
            "rollcall", "rollcall_done", "launch", "travel", "praise", "nudge", "help", "oops", "go", "watch",
            "your_turn", "again", "hello", "treasure", "ending_great", "ending_good", "ending_wobbly", "cancel",
            "hold_on", "let_go", "crew_1", "crew_2", "crew_3")},
        "encounters": encounters,
        "visitors": [{"id": "cow", "name": "Space cow", "clip": clip("visitor-cow")[0]}],
        "treasures": [{"id": t, "name": t, "icon": "⭐", "clip": clip("treasure-" + t)[0]} for t in ("a", "b")],
        "clips": clips,
    }
    folder = themes_dir / theme / "voyage"
    folder.mkdir(parents=True)
    (folder / "voyage.json").write_text(json.dumps(data), encoding="utf-8")


class FakeLink:
    """Records light commands; `lit` is what each button currently shows."""

    def __init__(self):
        self.sent, self.lit = [], {}

    def send_light(self, button, light, ms=0, awake_s=0):
        self.sent.append((button, light, ms, awake_s))
        for b in (range(1, 7) if button == 0 else [button]):
            self.lit[b] = 0 if ms else light
        return True

    def status(self):
        return {"connected": True}


async def crew(hub, buttons, stop):
    """Kids who press whichever of their buttons is lit."""
    seq = 0
    while not stop.is_set():
        for b in buttons:
            if hub.link.lit.get(b):
                seq += 1
                await hub.handle_event(ButtonEvent(b, seq))
        await asyncio.sleep(0.001)


async def run_voyage(hub, buttons, timeout=20):
    stop = asyncio.Event()
    bot = asyncio.create_task(crew(hub, buttons, stop))
    try:
        async with asyncio.timeout(timeout):
            while hub.voyage:
                await asyncio.sleep(0.005)
    finally:
        stop.set()
        await bot


def voyage_hub(make_hub, themes_dir, tmp_path, kinds=None, **kw):
    add_voyage(themes_dir, **({"kinds": kinds} if kinds else {}))
    hub = make_hub(**kw)
    hub.link = FakeLink()
    hub.voyage_speed = 0.002
    hub.voyage_log.path = tmp_path / "data" / "voyages.json"
    return hub


async def test_full_voyage_runs_to_the_end(make_hub, themes_dir, tmp_path):
    hub = voyage_hub(make_hub, themes_dir, tmp_path)
    assert hub.voyage_themes() == ["spaceship"]
    assert await hub.start_voyage("spaceship", "long")
    assert hub.snapshot()["mode"]["id"] == "voyage"
    await run_voyage(hub, [1, 2, 6])
    assert hub.mode.id == "free-play"
    played = [p[0].stem for p in hub.player.played]
    assert "say-rollcall" in played and "say-launch" in played and "finale-intro" in played
    # The crew is counted out loud after roll call, so a button that did not join is noticed.
    assert played.index("say-rollcall") < played.index("say-crew_3") < played.index("say-rollcall_done")
    assert "say-crew_2" not in played
    assert any(p.startswith("say-ending_") for p in played)
    assert hub.last_voyage["treasure"]["id"] in ("a", "b")
    assert hub.voyage_log.found("spaceship") == [hub.last_voyage["treasure"]["id"]]
    assert json.loads((tmp_path / "data" / "voyages.json").read_text())["voyages"] == 1
    assert hub.link.sent[-1] == (0, 0, 0, 0)  # every light off, buttons allowed to sleep
    snap = hub.snapshot()["voyage"]
    assert snap["running"] is None and sum(t["found"] for t in snap["themes"][0]["treasures"]) == 1


async def test_one_button_crew_skips_games_that_need_two(make_hub, themes_dir, tmp_path):
    hub = voyage_hub(make_hub, themes_dir, tmp_path)
    assert await hub.start_voyage("spaceship", "long")
    await run_voyage(hub, [6])
    intros = {p[0].stem for p in hub.player.played}
    assert "chase-intro" not in intros and "together-intro" not in intros
    assert hub.last_voyage is not None


async def test_nobody_playing_still_ends_with_a_wobbly_landing(make_hub, themes_dir, tmp_path):
    hub = voyage_hub(make_hub, themes_dir, tmp_path)
    assert await hub.start_voyage("spaceship", "short")
    await run_voyage(hub, [])
    assert "say-ending_wobbly" in [p[0].stem for p in hub.player.played]


async def test_choice_adds_the_chosen_side_trip(make_hub, themes_dir, tmp_path):
    hub = voyage_hub(make_hub, themes_dir, tmp_path)
    content = VoyageContent.load(hub.library.get("spaceship"))
    voyage = Voyage(hub, hub.library.get("spaceship"), content, rng=random.Random(3), speed=0.002)
    voyage.stations = [1, 2]
    stop = asyncio.Event()
    bot = asyncio.create_task(crew(hub, [1, 2], stop))
    from playset_hub.voyage import VoyageMode
    hub.mode = VoyageMode(voyage)
    follow_up = await voyage.choose(content.scene("fork"))
    stop.set()
    await bot
    assert follow_up["id"] in ("side-a", "side-b")
    picked = [p[0].stem for p in hub.player.played if p[0].stem.endswith("-picked")]
    assert picked == ["fork-" + follow_up["id"][-1] + "-picked"]


async def test_long_press_starts_then_stops(make_hub, themes_dir, tmp_path):
    hub = voyage_hub(make_hub, themes_dir, tmp_path)
    await hub.handle_event(ButtonEvent(6, 1, event=EVENT_LONG))
    assert hub.voyage is not None and hub.voyage.theme.id == "spaceship"
    await asyncio.sleep(0.01)
    await hub.handle_event(ButtonEvent(6, 2, event=EVENT_LONG))
    assert hub.voyage is None and hub.mode.id == "free-play"
    assert hub.player.played[-1][0].stem == "say-cancel"
    assert hub.link.sent[-1] == (0, 0, 0, 0)
    assert hub.buttons[6].presses == 0  # a long press is not a press


async def test_quiet_hours_block_the_hub_button_but_not_the_phone(make_hub, themes_dir, tmp_path):
    hub = voyage_hub(make_hub, themes_dir, tmp_path, now=datetime(2026, 11, 16, 21, 0))
    hub.update_settings({"quiet_hours": {"enabled": True, "start": "19:30", "end": "07:00"}})
    await hub.handle_event(ButtonEvent(6, 1, event=EVENT_LONG))
    assert hub.voyage is None and hub.player.played == []
    assert await hub.start_voyage("spaceship", force=True)
    await hub.stop_voyage()


async def test_theme_without_a_voyage_cannot_start(make_hub, themes_dir, tmp_path):
    hub = voyage_hub(make_hub, themes_dir, tmp_path)
    assert not await hub.start_voyage("pirate-ship")
    assert hub.mode.id == "free-play"


async def test_voyage_api(make_hub, themes_dir, tmp_path, aiohttp_client):
    from playset_hub.web import create_app
    hub = voyage_hub(make_hub, themes_dir, tmp_path)
    client = await aiohttp_client(create_app(hub))
    r = await client.post("/api/voyage/start", json={"theme": "spaceship", "length": "short"})
    body = await r.json()
    assert r.status == 200 and body["voyage"]["running"]["theme"] == "spaceship"
    assert body["voyage"]["length"] == "short"
    assert (await client.post("/api/voyage/start", json={"theme": "nope"})).status == 400
    r = await client.post("/api/voyage/stop", json={})
    assert (await r.json())["voyage"]["running"] is None


async def test_voyage_layers_music_and_effects_when_the_player_can_mix(make_hub, themes_dir, tmp_path):
    from playset_hub.player import RecordingPlayer

    hub = voyage_hub(make_hub, themes_dir, tmp_path, kinds=("follow", "pump", "chase"))
    path = themes_dir / "spaceship" / "voyage" / "voyage.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for cid in ("music-1", "ambience", "fx-win", "fx-launch", "follow-sfx"):
        data["clips"][cid] = {"file": cid + ".mp3", "dur": 1.0}
    data.update(music=["music-1"], ambience=["ambience"], sfx={"win": ["fx-win"], "launch": ["fx-launch"]})
    next(e for e in data["encounters"] if e["id"] == "follow")["sfx"] = ["follow-sfx"]
    path.write_text(json.dumps(data), encoding="utf-8")
    hub.player = RecordingPlayer(layers=True)
    assert await hub.start_voyage("spaceship", "long")
    await run_voyage(hub, [1, 2, 6])
    mixed = dict(hub.player.mixed)
    assert mixed["music-1.mp3"]["loop"] and mixed["music-1.mp3"]["channel"] == "music"
    assert mixed["ambience.mp3"]["channel"] == "ambience"
    assert mixed["say-launch.mp3"]["channel"] == "voice" and not mixed["say-launch.mp3"]["layer"]
    assert mixed["fx-win.mp3"]["channel"] == "sfx" and mixed["fx-win.mp3"]["layer"]
    assert "fx-launch.mp3" in mixed and "follow-sfx.mp3" in mixed and mixed["sfx-1.mp3"]["channel"] == "sfx"
    assert hub.player.stopped_channels[-2:] == ["music", "ambience"]


async def test_hold_game_needs_a_button_that_reports_release(make_hub, themes_dir, tmp_path):
    from playset_hub.events import EVENT_RELEASE

    hub = voyage_hub(make_hub, themes_dir, tmp_path, kinds=("follow", "hold", "pump"))
    assert await hub.start_voyage("spaceship", "long")
    await run_voyage(hub, [1, 6])           # nobody has ever sent a release: no hold game
    assert "hold-intro" not in {p[0].stem for p in hub.player.played}

    await hub.handle_event(ButtonEvent(6, 50_001))
    await hub.handle_event(ButtonEvent(6, 50_002, event=EVENT_RELEASE))
    assert hub.can_hold == {6} and 6 not in hub.down
    hub.player.played.clear()
    assert await hub.start_voyage("spaceship", "long")

    async def holder():                     # presses a lit button and keeps it down for a while
        seq = 60_000
        while hub.voyage:
            for b in (1, 6):
                hub.down.discard(1)         # button 1 never reports release
                if hub.link.lit.get(b) and b not in hub.down:
                    seq += 2
                    await hub.handle_event(ButtonEvent(b, seq))
                    await asyncio.sleep(0.03)
                    await hub.handle_event(ButtonEvent(b, seq + 1, event=EVENT_RELEASE))
            await asyncio.sleep(0.001)

    async with asyncio.timeout(30):
        await holder()
    played = [p[0].stem for p in hub.player.played]
    assert "hold-intro" in played and "say-let_go" in played


async def test_stopping_from_the_hub_button_takes_a_longer_hold(make_hub, themes_dir, tmp_path):
    from playset_hub.events import EVENT_RELEASE

    hub = voyage_hub(make_hub, themes_dir, tmp_path)
    hub.stop_hold_s = 0.05
    hub.voyage_speed = 1.0   # real time: the voyage must still be running at the end
    await hub.handle_event(ButtonEvent(6, 1))
    await hub.handle_event(ButtonEvent(6, 2, event=EVENT_RELEASE))
    assert await hub.start_voyage("spaceship", "long")
    await hub.handle_event(ButtonEvent(6, 3))                      # down...
    await hub.handle_event(ButtonEvent(6, 4, event=EVENT_LONG))    # ...3 s later, still down...
    await hub.handle_event(ButtonEvent(6, 5, event=EVENT_RELEASE)) # ...but let go before the stop point
    await asyncio.sleep(0.1)
    assert hub.voyage is not None
    await hub.handle_event(ButtonEvent(6, 6))
    await hub.handle_event(ButtonEvent(6, 7, event=EVENT_LONG))
    await asyncio.sleep(0.1)                                       # kept down: stops
    assert hub.voyage is None


def add_scene_voyage(themes_dir, theme="spaceship"):
    """A voyage in the scene format: every scene has a pool of tasks to draw from."""
    clips = {}

    def clip(name):
        clips[name] = {"file": name + ".mp3", "dur": 1.0}
        return [name]

    def scene(sid, kinds=("follow", "pump", "echo", "all"), **flags):
        return {"id": sid, "name": sid, "intro": clip(sid + "-intro"), "win": clip(sid + "-win"), **flags,
                "tasks": [{"kind": k, "say": clip(f"{sid}-{k}")} for k in kinds]}

    data = {
        "title": "Scenes",
        "stations": {str(b): {"name": f"S{b}", "call": clip(f"call-{b}"), "sfx": clip(f"sfx-{b}")} for b in range(1, 7)},
        "say": {k: clip("say-" + k) for k in ("rollcall", "launch", "travel", "help", "go", "bonus", "rest", "next",
                                              "ending_great", "ending_wobbly")},
        "scenes": [scene(f"s{i}") for i in range(1, 9)] + [
            scene("treat", ("any",), bonus=True), scene("breather", ("any",), rest=True), scene("end", finale=True)],
        "surprises": [{"id": "pop", "name": "Pop", "kind": "any", "say": clip("pop-say"), "win": clip("pop-win")}],
        "treasures": [{"id": "a", "name": "a", "icon": "⭐", "clip": clip("treasure-a")[0]}],
        "clips": clips,
    }
    folder = themes_dir / theme / "voyage"
    folder.mkdir(parents=True)
    (folder / "voyage.json").write_text(json.dumps(data), encoding="utf-8")


async def scene_voyage(make_hub, themes_dir, tmp_path, buttons):
    add_scene_voyage(themes_dir)
    hub = make_hub()
    hub.link = FakeLink()
    hub.voyage_speed = 0.002
    hub.voyage_log.path = tmp_path / "data" / "voyages.json"
    assert await hub.start_voyage("spaceship", "long")
    voyage = hub.voyage
    await run_voyage(hub, buttons)
    return hub, voyage


async def test_scenes_draw_longer_chains_as_the_voyage_goes_on(make_hub, themes_dir, tmp_path):
    hub, voyage = await scene_voyage(make_hub, themes_dir, tmp_path, [1, 2, 6])
    drawn = dict(voyage.history)
    ordinary = [kinds for sid, kinds in voyage.history if sid.startswith("s")]
    assert len(ordinary) == 8
    assert len(ordinary[0]) == 1 and len(ordinary[-1]) == 3     # one task at first, three near the end
    assert len(drawn["end"]) == 3 and voyage.history[-1][0] == "end"
    assert all(len(set(kinds)) == len(kinds) for kinds in drawn.values())   # no task twice in a scene
    assert "pop" in drawn                                        # the surprise turned up
    played = [p[0].stem for p in hub.player.played]
    assert played.index("pop-say") > 0 and "say-next" in played
    # every task that was drawn had its own instruction spoken
    for sid, kinds in voyage.history:
        if sid != "pop":
            assert all(f"{sid}-{k}" in played for k in kinds)


async def test_a_crew_doing_well_earns_the_bonus_scene(make_hub, themes_dir, tmp_path):
    hub, voyage = await scene_voyage(make_hub, themes_dir, tmp_path, [1, 2, 3, 4, 5, 6])
    ids = [sid for sid, _ in voyage.history]
    if voyage.wobbles == 0:
        assert "treat" in ids and "breather" not in ids
        assert "say-bonus" in [p[0].stem for p in hub.player.played]
    assert ids.count("treat") <= 1


async def test_a_crew_that_needs_help_gets_a_rest_scene(make_hub, themes_dir, tmp_path):
    hub, voyage = await scene_voyage(make_hub, themes_dir, tmp_path, [])
    ids = [sid for sid, _ in voyage.history]
    assert "breather" in ids and "treat" not in ids
    assert "say-rest" in [p[0].stem for p in hub.player.played]
    assert hub.last_voyage is not None                           # and still gets home


async def test_a_button_that_missed_roll_call_joins_when_it_is_pressed(make_hub, themes_dir, tmp_path):
    hub = voyage_hub(make_hub, themes_dir, tmp_path)
    assert await hub.start_voyage("spaceship", "short")
    voyage = hub.voyage
    voyage.stations, voyage.crew_set = [6], True
    voyage.late_press(1)
    voyage.late_press(1)
    voyage.late_press(9)                    # not one of ours
    assert voyage.late == [1] and voyage.stations == [6]   # not until the next task starts
    voyage.welcome()
    assert voyage.stations == [1, 6] and voyage.late == []
    await hub.stop_voyage()


def test_a_short_stall_does_not_restart_the_stream():
    import time

    from playset_hub.mixer import Mixer

    m = Mixer()
    assert m.needs_stream                   # nobody is listening yet
    m.listener = object()
    m.last_render = time.monotonic() - 2
    assert not m.needs_stream               # connected and only a little behind
    m.last_render = time.monotonic() - 9
    assert m.needs_stream
