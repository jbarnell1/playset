"""Build a theme's voyage from its script: voices, effects and music from ElevenLabs.

    uv run --with requests python tools/build_voyage.py <file holding ELEVENLABS_API_KEY=...> [theme ...]

Reads tools/voyages/<theme>.py and writes themes/<id>/: voyage/voyage.json with its clips,
button-N/ free-play sounds, theme.json and select.mp3. Raw downloads are kept in build/raw
(keyed by voice and words), so a rerun only pays for lines that changed. Needs ffmpeg.
"""
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "build" / "raw"
BASE = "https://api.elevenlabs.io"
KEY = next(l.split("=", 1)[1].strip().strip("\"'") for l in open(sys.argv[1], encoding="utf-8")
           if l.startswith("ELEVENLABS_API_KEY"))
H = {"xi-api-key": KEY, "Content-Type": "application/json"}
VOICES = {
    "Jessica": "cgSgspJ2msm6clMCkdW9", "Callum": "N2lVS1w4EtoT3dr4eOWO",
    "Hardscrabble": "zQzvQBubVkDWYuqJYMFn", "George": "JBFqnCBsd6RMkjVDRZzb",
}
MUSIC_MS = 120_000
GAP_S = 0.25                       # between two speakers in one clip
LEVEL = {"voice": -19.0, "sfx": -21.0, "music": -21.0}   # mean level in dB; the mixer sets the balance
jobs: dict[Path, tuple[str, dict]] = {}


def raw(kind: str, path: str, body: dict) -> Path:
    digest = hashlib.sha1(json.dumps([path, body], sort_keys=True).encode()).hexdigest()[:16]
    dest = RAW / f"{kind}-{digest}.mp3"
    if not (dest.exists() and dest.stat().st_size > 1000):
        jobs[dest] = (path, body)
    return dest


def speech(theme: dict, line: str) -> list[Path]:
    """One raw file per speaker turn in "N: ... | S: ..."."""
    parts = []
    for turn in line.split(" | "):
        who, text = turn.split(": ", 1)
        v = theme["voices"][who.strip()]
        parts.append(raw("tts", f"/v1/text-to-speech/{VOICES[v['voice']]}", dict(
            text=f"{v['style']} {text.strip()}", model_id="eleven_v4",
            voice_settings=dict(stability=0.5, similarity_boost=0.75))))
    return parts


def effect(spec) -> list[Path]:
    prompt, secs = spec
    return [raw("sfx", "/v1/sound-generation", dict(
        text=prompt, duration_seconds=float(secs), model_id="eleven_text_to_sound_v3"))]


def music(prompt: str) -> list[Path]:
    return [raw("music", "/v1/music", dict(
        prompt=prompt, music_length_ms=MUSIC_MS, force_instrumental=True, model_id="music_v2_5"))]


def fetch(dest: Path) -> str:
    path, body = jobs[dest]
    dest.parent.mkdir(parents=True, exist_ok=True)
    r = None
    for _ in range(4):
        r = requests.post(BASE + path, json=body, headers=H, params={"output_format": "mp3_44100_128"}, timeout=600)
        if r.status_code == 200:
            dest.write_bytes(r.content)
            return ""
        if r.status_code not in (429, 500, 502, 503):
            break
    return f"{dest.name}: {r.status_code} {r.text[:200]} :: {str(body)[:120]}"


def ff(*args: str) -> str:
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *args], capture_output=True, text=True).stderr


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout
    return round(float(out.strip()), 2)


def render(parts: list[Path], dest: Path, kind: str) -> float:
    """Join the parts, bring them to the level for their kind, write an mp3. Returns seconds."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    inputs = [a for p in parts for a in ("-i", str(p))]
    n = len(parts)
    chain = "".join(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,apad=pad_dur={GAP_S if i < n - 1 else 0}[p{i}];"
                    for i in range(n))
    chain += "".join(f"[p{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[j]"
    stats = ff(*inputs, "-filter_complex", chain + ";[j]volumedetect[o]", "-map", "[o]", "-f", "null", "-")
    mean = float(re.search(r"mean_volume: (-?[\d.]+)", stats).group(1))
    peak = float(re.search(r"max_volume: (-?[\d.]+)", stats).group(1))
    gain = min(LEVEL[kind] - mean, -1.0 - peak)
    tail = ",afade=t=in:d=0.01" if kind != "music" else ""
    ff(*inputs, "-filter_complex", f"{chain};[j]volume={gain:.2f}dB{tail}[o]", "-map", "[o]",
       "-ar", "48000", "-ac", "2", "-b:a", "128k", str(dest))
    return duration(dest)


def build(theme: dict, out: Path) -> dict:
    """Plan every clip (queueing downloads), then return a function-free description to render."""
    plan: dict[str, tuple[list[Path], str]] = {}   # clip id -> (raw parts, kind)

    def lines(prefix: str, items) -> list[str]:
        ids = []
        for i, line in enumerate(items or [], 1):
            plan[f"{prefix}-{i}"] = (speech(theme, line), "voice")
            ids.append(f"{prefix}-{i}")
        return ids

    def fx(cid: str, spec) -> list[str]:
        if not spec:
            return []
        plan[cid] = (effect(spec), "sfx")
        return [cid]

    data = {"title": theme["title"], "stations": {}, "say": {}, "encounters": [], "visitors": [], "treasures": []}
    for b, st in enumerate(theme["stations"], 1):
        sfx = [i for n, spec in enumerate(st["sfx"], 1) for i in fx(f"sfx-{b}-{n}", spec)]
        data["stations"][str(b)] = {"name": st["name"], "call": lines(f"call-{b}", st["call"]), "sfx": sfx}
    for key, items in theme["say"].items():
        data["say"][key] = lines(f"say-{key}", items)
    def task(prefix: str, t: dict) -> dict:
        out = {k: v for k, v in t.items() if k not in ("say", "win", "sfx", "loop")}
        out["say"] = lines(f"{prefix}-say", t.get("say"))
        loop = t.get("loop") or (theme["sfx"].get("hold") if t["kind"] == "hold" else None)
        out["loop"] = fx(f"{prefix}-loop", loop)
        if "win" in t:
            out["win"] = lines(f"{prefix}-win", t["win"])
        if t.get("sfx"):
            out["sfx"] = fx(f"{prefix}-sfx", t["sfx"])
        return out

    if "scenes" in theme:
        data["scenes"], data["surprises"] = [], []
        data.pop("encounters")
    for sc in theme.get("scenes", []):
        sid = sc["id"]
        scene = {k: v for k, v in sc.items() if k not in ("intro", "win", "sfx", "tasks", "choose")}
        scene["intro"], scene["win"] = lines(f"{sid}-intro", sc.get("intro")), lines(f"{sid}-win", sc.get("win"))
        scene["sfx"] = fx(f"{sid}-sfx", sc.get("sfx"))
        scene["tasks"] = [task(f"{sid}-t{k}", t) for k, t in enumerate(sc.get("tasks", []), 1)]
        if sc.get("choose"):
            scene["choose"] = [{"say": lines(f"{sid}-opt{k}-say", o["say"]),
                                "picked": lines(f"{sid}-opt{k}-picked", o["picked"]), "next": o["next"]}
                               for k, o in enumerate(sc["choose"], 1)]
        data["scenes"].append(scene)
    for su in theme.get("surprises", []):
        data["surprises"].append({"id": su["id"], "name": su["name"], **task(f"sur-{su['id']}", su)})
    for e in theme.get("encounters", []):
        eid = e["id"]
        enc = {k: v for k, v in e.items() if k not in ("intro", "win", "sfx", "loop", "options")}
        enc["intro"], enc["win"] = lines(f"{eid}-intro", e.get("intro")), lines(f"{eid}-win", e.get("win"))
        enc["sfx"], enc["loop"] = fx(f"{eid}-sfx", e.get("sfx")), fx(f"{eid}-loop", e.get("loop"))
        if e.get("options"):
            enc["options"] = [{"say": lines(f"{eid}-opt{k}-say", o["say"]), "picked": lines(f"{eid}-opt{k}-picked", o["picked"]),
                               "next": o["next"]} for k, o in enumerate(e["options"], 1)]
        data["encounters"].append(enc)
    for v in theme["visitors"]:
        data["visitors"].append({"id": v["id"], "name": v["name"], "clip": lines(f"visitor-{v['id']}", [v["line"]])[0]})
    for t in theme["treasures"]:
        data["treasures"].append({"id": t["id"], "name": t["name"], "icon": t["icon"],
                                  "clip": lines(f"treasure-{t['id']}", [t["line"]])[0]})
    data["sfx"] = {key: fx(f"fx-{key}", spec) for key, spec in theme["sfx"].items()}
    data["music"] = []
    for i, prompt in enumerate(theme["music"], 1):
        plan[f"music-{i}"] = (music(prompt), "music")
        data["music"].append(f"music-{i}")
    data["ambience"] = fx("ambience", theme.get("ambience"))
    plan["_select"] = (speech(theme, theme["select"]), "voice")
    return {"data": data, "plan": plan}


def write(theme: dict, built: dict, out: Path) -> None:
    folder = out / theme["id"]
    voyage = folder / "voyage"
    if voyage.exists():
        shutil.rmtree(voyage)
    data, plan, clips = built["data"], built["plan"], {}
    select = plan.pop("_select")

    def one(item):
        cid, (parts, kind) = item
        return cid, render(parts, voyage / f"{cid}.mp3", "music" if cid == "ambience" else kind)

    with ThreadPoolExecutor(6) as ex:
        for cid, dur in ex.map(one, plan.items()):
            clips[cid] = {"file": f"{cid}.mp3", "dur": dur}
    data["clips"] = clips
    (voyage / "voyage.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")

    # Free play: each button gets its station's sounds.
    (folder / "theme.json").write_text(json.dumps({"name": theme["name"], "icon": theme["icon"]}, ensure_ascii=False),
                                       encoding="utf-8")
    for old in folder.glob("select.*"):
        old.unlink()
    render(select[0], folder / "select.mp3", "voice")
    for b, st in data["stations"].items():
        bdir = folder / f"button-{b}"
        if bdir.exists():
            shutil.rmtree(bdir)
        bdir.mkdir(parents=True)
        for cid in st["sfx"]:
            shutil.copy(voyage / f"{cid}.mp3", bdir / f"{cid}.mp3")
    total = sum(c["dur"] for c in clips.values())
    print(f"{theme['id']}: {len(clips)} clips, {total / 60:.1f} min of audio, "
          f"{sum(f.stat().st_size for f in folder.rglob('*.mp3')) / 1e6:.1f} MB")


def used() -> int:
    return requests.get(BASE + "/v1/user/subscription", headers=H, timeout=30).json()["character_count"]


def main() -> int:
    names = sys.argv[2:] or sorted(p.stem for p in (ROOT / "tools" / "voyages").glob("*.py"))
    themes = []
    for name in names:
        spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / "voyages" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        themes.append((mod.THEME, build(mod.THEME, ROOT / "themes")))
    before = used()
    print(f"{len(jobs)} clips to fetch")
    with ThreadPoolExecutor(2) as ex:
        failures = [f for f in ex.map(fetch, list(jobs)) if f]
    for f in failures:
        print("FAILED", f)
    print(f"credits used: {used() - before}")
    if failures:
        return 1
    for theme, built in themes:
        write(theme, built, ROOT / "themes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
