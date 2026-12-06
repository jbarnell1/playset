# Playset

Wireless arcade buttons on a kids' indoor playset. Press a button, hear a sound from the
active theme; pick themes and change settings from a phone. Games with lit buttons are next.

```
Buttons (ESP32-C3, battery) ⇄ ESP-NOW ⇄ Hub (ESP32-S3) ⇄ this app ⇄ speaker
                                                            ▲
                                                     phone browser
```

This repo is the app: it receives button presses, decides what to play, and serves the phone
page. The button and hub firmware live elsewhere for now.

## Status

Early. What works today:

- Presses arrive from the hub over Wi-Fi (`sources.HubLink`), from a serial dongle, or typed
  on stdin. The Wi-Fi link reconnects by itself and finds the hub by name (`playset.local`).
- Sound goes to a Google Cast speaker (`cast.py`), found by its name and reconnected when it
  comes back, or to a local player command.
- The phone page picks themes and settings, and shows battery levels and anything that is
  unreachable. Quiet hours and a volume ceiling apply to every press.
- Lights: `hub.set_light()` lights a button and keeps it awake, for games (`modes.py`).

Planned: lit-button games, recording clips from the phone.

## Run it at home

```bash
uv run python -m playset_hub --hub playset.local --cast "Speaker name"
```

Or as a container: see [`deploy/`](deploy/) (compose file, `env.example`, health check). The
image is built by GitHub Actions on every push to `main`.

## Try it without hardware

```bash
uv run python scripts/make_placeholder_themes.py themes   # placeholder beeps
uv run python -m playset_hub --stdin --no-audio           # type 1-5 + Enter to "press"
```

Open http://localhost:8080.

## Tests

```bash
uv run pytest
```

## Files

| Path | What |
|---|---|
| `config.json` | Optional, hand-edited. `max_volume` lives only here; the phone UI cannot raise it. Defaults in `config.example.json`. |
| `data/` | Written by the app: state and a press log. |
| `themes/<id>/button-N/*.wav` | Clips. Several per button = random pick. |
| `themes/<id>/theme.json` | Optional `{"name": "...", "icon": "🚀"}`. |

## Voyages

A voyage is a 5 to 15 minute story game for the lit buttons, assembled fresh each run from a
theme's pools. A scene is a story beat with a pool of tasks it can be played with (follow the
light, pump, chase, echo, freeze, press together, hold, everybody press, press any). Each run
draws the scenes, then one to three tasks for each, in a random order; the chains grow as the
voyage goes on. A surprise can interrupt a scene, a fork lets the crew choose the way, a crew
doing well earns a bonus scene and one that needs it gets a rest. It ends with a finale and a
treasure for the sticker book. Nobody can lose; a slow crew gets a nudge, then help.

Start one from the Voyage tab (pick the theme and length), or hold the hub's own button for
3 seconds for a surprise theme. The same hold stops a voyage that is running. A theme can run
voyages once it has `voyage/voyage.json`; the format is described at the top of
`playset_hub/voyage.py`.

The scripts live in `tools/voyages/` (one file per theme: the words, and a description of every
sound effect and the music). `tools/build_voyage.py` turns a script into clips with ElevenLabs
and writes the theme folder; the audio itself is not in this repository.

## Live mixing

On a Cast speaker the app plays one continuous stream (`/live.wav`) and mixes every sound into
it: music and background loops underneath, voices and effects on top, the music dipping while
someone talks, buttons sounding together. A Cast speaker buffers a fixed number of bytes, so the
stream is sent at 96 kHz to keep it about 0.75 s behind (`cast_stream_upsample`: 4 gives about
0.5 s). The stream opens with the first sound and closes after `cast_warm_minutes` of silence.
`"cast_stream": false` in `config.json` goes back to one clip at a time. Clips other than WAV
are decoded with ffmpeg, which the image includes.
