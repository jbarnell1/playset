"""Run the hub: `uv run python -m playset_hub --themes themes --serial /dev/ttyACM0`."""

from __future__ import annotations

import argparse
import asyncio
import logging
from pathlib import Path

from aiohttp import web

from .config import Config
from .hub import Hub
from .player import RecordingPlayer, SubprocessPlayer
from .sources import HubLink, run_serial, run_stdin
from .themes import ThemeLibrary
from .web import create_app

log = logging.getLogger("playset_hub")


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="playset_hub", description="Playset Buttons hub")
    p.add_argument("--themes", type=Path, default=Path("themes"), help="themes folder")
    p.add_argument("--config", type=Path, default=Path("config.json"), help="hand-edited config (optional)")
    p.add_argument("--data", type=Path, default=Path("data"), help="where state.json and presses.csv go")
    src = p.add_mutually_exclusive_group()
    src.add_argument("--serial", help="dongle serial port, e.g. /dev/ttyACM0 or COM5")
    src.add_argument("--stdin", action="store_true", help="type 1-5 + Enter to simulate presses")
    p.add_argument("--hub", help="ESP32 hub address on the network (overrides hub_host in config)")
    p.add_argument("--cast", help="Cast speaker name to play on (overrides cast_speaker in config)")
    p.add_argument("--no-audio", action="store_true", help="log clips instead of playing them")
    p.add_argument("--host", help="override bind address from config")
    p.add_argument("--port", type=int, help="override port from config")
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args(argv)


async def main_async(args: argparse.Namespace) -> None:
    config = Config.load(args.config)
    library = ThemeLibrary(args.themes, button_count=len(config.buttons))
    host, port = args.host or config.host, args.port or config.port
    hub_host = args.hub or config.hub_host
    cast_speaker = args.cast or config.cast_speaker
    tasks: list[asyncio.Task] = []
    if args.no_audio:
        player = RecordingPlayer()
    elif cast_speaker:
        from .cast import CastPlayer

        from .mixer import Mixer

        player = CastPlayer(cast_speaker, args.themes, port, max_level=config.cast_max_level,
                            base_url=config.cast_base_url, warm_minutes=config.cast_warm_minutes,
                            mixer=Mixer(config.cast_stream_upsample, config.cast_stream_bits,
                                        tap=args.data / "stream-tap.bin" if config.cast_stream_tap else None)
                            if config.cast_stream else None)
        tasks.append(asyncio.create_task(player.run()))
    else:
        player = SubprocessPlayer(config.player_cmd, config.queue_limit)
    hub = Hub(config, library, player, state_path=args.data / "state.json", press_log_path=args.data / "presses.csv",
              voyage_log_path=args.data / "voyages.json")
    log.info("themes: %s (active: %s)", ", ".join(library.themes) or "none", hub.state.active_theme)

    runner = web.AppRunner(create_app(hub))
    await runner.setup()
    await web.TCPSite(runner, host, port).start()
    log.info("phone UI on http://%s:%d", host, port)

    if hub_host:
        hub.link = HubLink(hub_host, config.hub_port, hub.handle_event)
        tasks.append(asyncio.create_task(hub.link.run()))

    await hub.startup()

    try:
        if args.serial:
            await run_serial(args.serial, hub.handle_event)
        elif args.stdin:
            await run_stdin(hub.handle_event)
        await asyncio.Event().wait()  # web-only, or stdin closed: keep serving
    finally:
        for task in tasks:
            task.cancel()
        await runner.cleanup()


def main(argv=None) -> None:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        asyncio.run(main_async(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
