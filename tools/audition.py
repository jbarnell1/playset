"""Audition clips for the Voyages game: candidate voices, sample effects, sample music.

    uv run --with requests python tools/audition.py <file holding ELEVENLABS_API_KEY=...>

Writes audition/<kind>/<id>.mp3 and audition/manifest.json. Skips files that already exist.
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent.parent / "audition"
BASE = "https://api.elevenlabs.io"
KEY = next(l.split("=", 1)[1].strip().strip("\"'") for l in open(sys.argv[1], encoding="utf-8")
           if l.startswith("ELEVENLABS_API_KEY"))
H = {"xi-api-key": KEY, "Content-Type": "application/json"}

V = {  # name -> voice id
    "Bella": "hpp4J3VqNfWAUOO0d1Us", "Jessica": "cgSgspJ2msm6clMCkdW9", "Alice": "Xb7hH8MSUJpSbSDYk0k2",
    "Callum": "N2lVS1w4EtoT3dr4eOWO", "Laura": "FGY2WhTYpPnrIDTdsKH5", "Liam": "TX3LPaxmHKxFdv7VOQHJ",
    "Hardscrabble": "zQzvQBubVkDWYuqJYMFn", "George": "JBFqnCBsd6RMkjVDRZzb",
    "Brian": "nPczCjzI2devNBz1zQrb", "Sarah": "EXAVITQu4vr4xnSDxMaL", "Will": "bIHbv24MWmeRgasZH58o",
}

CHARACTERS = [
    dict(id="ship-computer", theme="Spaceship", name="Ship's computer (narrator)", voices=["Bella", "Jessica", "Alice"], lines=[
        "[Bright, warm, friendly ship computer] Good morning, crew! All systems are go. [excited] Press the big button to blast off!",
        "[playful, a little surprised] Uh oh... a space cow is floating past the window! [giggles] Quick, flash the scanner to say hello!"]),
    dict(id="robot", theme="Spaceship", name="Bolt the robot (sidekick)", voices=["Callum", "Laura", "Liam"], lines=[
        "[Cute, chirpy little robot voice, quick] Beep boop! Bolt reporting for duty! I polished ALL the buttons.",
        "[cute chirpy robot voice, giggling] Whee! Do it again, do it again!"]),
    dict(id="captain", theme="Pirate ship", name="The captain (narrator)", voices=["Callum", "Hardscrabble", "George"], lines=[
        "[Jolly, hearty pirate captain, big smile] Ahoy, me hearties! The wind is up and the treasure is waiting. [excited] Raise the sails!",
        "[jolly pirate captain, laughing] Arrr! That silly ship is after our cookies! [laughs] Fire the bubble cannon!"]),
    dict(id="parrot", theme="Pirate ship", name="Pickles the parrot (sidekick)", voices=["Laura", "Callum", "Jessica"], lines=[
        "[Squawky, high, funny parrot voice] Land ho! Land ho! Pickles sees an island!",
        "[squawky funny parrot voice, cheeky] Pickles wants a cracker! [short pause] TWO crackers!"]),
    dict(id="commander", theme="Submarine", name="The commander (narrator)", voices=["George", "Brian", "Sarah"], lines=[
        "[Calm, kind submarine commander, gentle smile] Welcome aboard, explorers. Hatches closed. [short pause] Press the dive button, and down we go.",
        "[delighted, full of wonder] Look at that... a big friendly octopus is waving at us! [excited] Ping the sonar to wave back!"]),
    dict(id="dolphin", theme="Submarine", name="Splash the dolphin (sidekick)", voices=["Jessica", "Laura", "Will"], lines=[
        "[Bubbly, giggly, fast-talking young dolphin character] Hi hi hi! I'm Splash! [giggles] Follow me, I know where the shiny shells are!",
        "[bubbly, cheering] You did it! [giggles] You're the best crew in the whole ocean!"]),
]

SFX = [  # id, theme, label, prompt, seconds
    ("thrusters", "Spaceship", "Thrusters", "Cartoon rocket thrusters firing, a friendly rising whoosh", 2.5),
    ("laser", "Spaceship", "Laser", "Playful cartoon laser zap, pew pew, bright and bouncy", 1.5),
    ("shields", "Spaceship", "Shields", "Soft shimmering force field powering up, sparkly hum", 2.5),
    ("robot-beeps", "Spaceship", "Robot helper", "Cute happy little robot beeps and boops", 2.0),
    ("launch", "Spaceship", "Big launch button", "Big rocket launch, deep rumble with a rising whoosh, exciting and cheerful", 4.0),
    ("win-chime", "Spaceship", "Well done! chime", "Short happy sparkle chime, a bright success jingle", 2.0),
    ("cannon", "Pirate ship", "Cannon", "Cartoon cannon boom with a comical pop, light-hearted", 2.0),
    ("sails", "Pirate ship", "Sails", "Rope and pulley creaking, then a big canvas sail flapping open in the wind", 3.0),
    ("anchor", "Pirate ship", "Anchor", "Heavy anchor chain rattling down, then a big splash", 3.0),
    ("bell", "Pirate ship", "Ship's bell", "Bright brass ship's bell ringing twice", 2.5),
    ("parrot", "Pirate ship", "Parrot", "Funny cartoon parrot squawk", 1.5),
    ("treasure", "Pirate ship", "Treasure found", "Wooden treasure chest creaking open, magical sparkling shimmer and jingling coins", 3.0),
    ("sonar", "Submarine", "Sonar", "Classic submarine sonar ping with a gentle underwater echo", 2.5),
    ("dive", "Submarine", "Dive tanks", "Submarine diving, a rush of bubbles underwater", 3.0),
    ("ahooga", "Submarine", "Ahooga horn", "Old-fashioned ahooga klaxon horn, comical", 2.0),
    ("propeller", "Submarine", "Propeller", "Underwater propeller whirring up, soft churning water", 3.0),
    ("whale", "Submarine", "Whale song", "Gentle, friendly whale song, calm and sweet", 4.0),
    ("octopus", "Submarine", "Octopus", "Silly cartoon squishy bloops and suction cup pops", 2.0),
]

MUSIC = [  # id, theme, label, prompt
    ("space-a", "Spaceship", "A: bouncy", "Playful bouncy children's space adventure music, light synth arpeggios, pizzicato strings, glockenspiel, gentle and upbeat, full of wonder"),
    ("space-b", "Spaceship", "B: floaty", "Gentle floating cosmic adventure music for young children, warm soft synth pads, marimba, twinkling bells, calm and curious"),
    ("pirate-a", "Pirate ship", "A: sea shanty", "Jolly instrumental sea shanty for young children, accordion, fiddle, tin whistle, bouncy and cheerful"),
    ("pirate-b", "Pirate ship", "B: swashbuckling", "Light-hearted swashbuckling adventure music for children, pizzicato strings, playful clarinet, tambourine, gentle and fun"),
    ("sub-a", "Submarine", "A: bubbly", "Playful underwater exploring music for young children, bubbly marimba, harp, soft bass clarinet, curious and cheerful"),
    ("sub-b", "Submarine", "B: dreamy", "Calm dreamy underwater music for young children, vibraphone, gentle ukulele, soft pads, peaceful and happy"),
]


def post(path, body, dest: Path):
    if dest.exists() and dest.stat().st_size > 1000:
        return "cached"
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        r = requests.post(BASE + path, json=body, headers=H, params={"output_format": "mp3_44100_128"}, timeout=300)
        if r.status_code == 200:
            dest.write_bytes(r.content)
            return f"ok {len(r.content) // 1024} KB"
        if r.status_code not in (429, 500, 502, 503):
            break
    return f"FAILED {r.status_code}: {r.text[:300]}"


def used():
    s = requests.get(BASE + "/v1/user/subscription", headers=H, timeout=30).json()
    return s["character_count"], s["character_limit"]


jobs, manifest = [], {"characters": [], "sfx": [], "music": []}
for c in CHARACTERS:
    entry = dict(id=c["id"], theme=c["theme"], name=c["name"], lines=[l for l in c["lines"]], voices=[])
    for vn in c["voices"]:
        files = []
        for i, line in enumerate(c["lines"], 1):
            rel = f"voices/{c['id']}-{vn.lower()}-{i}.mp3"
            files.append(rel)
            jobs.append((rel, f"/v1/text-to-speech/{V[vn]}", dict(
                text=line, model_id="eleven_v4", voice_settings=dict(stability=0.35, similarity_boost=0.75))))
        entry["voices"].append(dict(name=vn, files=files))
    manifest["characters"].append(entry)
for sid, theme, label, prompt, secs in SFX:
    rel = f"sfx/{sid}.mp3"
    manifest["sfx"].append(dict(id=sid, theme=theme, label=label, file=rel))
    jobs.append((rel, "/v1/sound-generation", dict(text=prompt, duration_seconds=secs, model_id="eleven_text_to_sound_v3")))
for mid, theme, label, prompt in MUSIC:
    rel = f"music/{mid}.mp3"
    manifest["music"].append(dict(id=mid, theme=theme, label=label, file=rel))
    jobs.append((rel, "/v1/music", dict(prompt=prompt, music_length_ms=30000, force_instrumental=True, model_id="music_v2_5")))

before = used()
with ThreadPoolExecutor(2) as ex:
    for (rel, _, _), res in zip(jobs, ex.map(lambda j: post(j[1], j[2], OUT / j[0]), jobs)):
        print(rel, res)
(OUT / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
after = used()
print(f"credits used: {after[0] - before[0]} (now {after[0]} of {after[1]})")
