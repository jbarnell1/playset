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

- `playset_hub/`: the service. Reads presses (serial dongle or typed on stdin), plays themed
  clips through a local player, serves the phone UI, keeps settings, quiet hours and a volume
  ceiling. Game logic plugs in through `modes.py`.
- `tools/button_to_cast.py`: a stopgap bridge that watches the hub's USB serial port and casts
  each button's clip to a Google Cast speaker.

Planned: Cast output and a Wi-Fi link to the hub inside the service, a container image,
lit-button games.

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
