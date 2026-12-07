"""Where button events come from: the USB dongle, or the keyboard for bench testing."""

from __future__ import annotations

import asyncio
import itertools
import json
import logging
import sys
import threading
import time
from typing import Awaitable, Callable

from .events import ButtonEvent, parse_line

LIGHT_RESENDS = 3

log = logging.getLogger(__name__)

EventHandler = Callable[[ButtonEvent], Awaitable[object]]


async def run_serial(port: str, handler: EventHandler, baud: int = 115200) -> None:
    """Read JSON lines from the dongle forever, reconnecting if it is unplugged."""
    import serial  # pyserial

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[ButtonEvent] = asyncio.Queue()

    def reader() -> None:
        while True:
            try:
                with serial.Serial(port, baud, timeout=1) as ser:
                    log.info("dongle connected on %s", port)
                    ser.write(b"?\n")
                    while True:
                        raw = ser.readline()
                        if not raw:
                            continue
                        line = raw.decode("utf-8", errors="replace")
                        event = parse_line(line)
                        if event is not None:
                            loop.call_soon_threadsafe(queue.put_nowait, event)
                        elif line.startswith('{"t":"hello"'):
                            try:
                                log.info("dongle: %s", json.loads(line))
                            except json.JSONDecodeError:
                                pass
            except (serial.SerialException, OSError) as exc:
                log.warning("dongle on %s unavailable (%s); retrying in 2s", port, exc)
                time.sleep(2)

    threading.Thread(target=reader, name="dongle-reader", daemon=True).start()
    while True:
        await handler(await queue.get())


async def run_stdin(handler: EventHandler) -> None:
    """Bench mode: type a button number (1-5) and Enter to simulate a press."""
    loop = asyncio.get_running_loop()
    seq = itertools.count(1)
    print("stdin mode: type 1-5 and Enter to press a button", flush=True)
    while True:
        line = await loop.run_in_executor(None, sys.stdin.readline)
        if not line:
            return
        for token in line.split():
            if token.isdigit():
                await handler(ButtonEvent(button=int(token), seq=next(seq)))


class HubLink:
    """Wi-Fi link to the ESP32 hub: button events in, light commands out.

    The hub listens on a TCP port and speaks newline-delimited JSON. This side connects
    and keeps reconnecting with backoff, so the hub can be unplugged or moved without anyone
    restarting anything. A host ending in ".local" (the hub announces "playset.local") is
    looked up again on every attempt, so the router can hand the hub a new address too.
    """

    PING_S = 10.0     # ask the hub for a hello this often...
    SILENT_S = 25.0   # ...and reconnect if it has said nothing for this long
    BACKOFF_S = (1, 2, 4, 8, 15)

    def __init__(self, host: str, port: int, handler: EventHandler):
        self.host = host
        self.port = port
        self._handler = handler
        self._writer: asyncio.StreamWriter | None = None
        self.connected = False
        self.info: dict = {}
        self.last_lit: dict[int, bool] = {}
        self._wanted: dict[int, dict] = {}
        self._resends: dict[int, int] = {}
        self.error: str | None = None
        self.address: str | None = None

    def status(self) -> dict:
        return {"host": self.host, "address": self.address, "connected": self.connected,
                "info": self.info, "error": self.error}

    async def _resolve(self) -> str:
        if not self.host.lower().rstrip(".").endswith(".local"):
            return self.host
        from zeroconf import AddressResolver, IPVersion

        from .net import shared_zeroconf

        resolver = AddressResolver(self.host.rstrip(".") + ".")
        if not await resolver.async_request(shared_zeroconf(), 3000):
            raise OSError(f"{self.host} not found on the network")
        return str(resolver.ip_addresses_by_version(IPVersion.V4Only)[0])

    def send_light(self, button: int, light: int, ms: int = 0, awake_s: int = 0) -> bool:
        # "light" goes first on purpose. Hub firmware up to 0.4 looks for the first "light" in the
        # line, and with "t":"light" in front it found that one and read the button number as the
        # light: button 1 was always on, the hub's button always blinking fast.
        msg = {"light": int(light), "b": int(button), "ms": int(ms), "awake": int(awake_s), "t": "light"}
        if int(button) == 0:                # every button: what each was told before no longer holds
            self._wanted = {b: {**msg, "b": b} for b in self._wanted}
            self._resends = {}
        else:
            self._wanted[int(button)] = msg  # what this button should be showing now
            self._resends[int(button)] = 0
        return self._send(msg)

    def _light_result(self, button: int, ok: bool) -> None:
        """The hub says whether a button got its light. One that did not is told again, a few times."""
        self.last_lit[button] = ok
        msg = self._wanted.get(button)
        if ok or msg is None:
            return
        tries = self._resends.get(button, 0)
        if tries >= LIGHT_RESENDS:
            log.warning("button %d did not get its light command after %d tries", button, tries + 1)
            return
        self._resends[button] = tries + 1
        asyncio.get_running_loop().call_later(0.12, self._resend, button, msg)

    def _resend(self, button: int, msg: dict) -> None:
        if self._wanted.get(button) is msg:  # nothing newer has been asked for since
            self._send(msg)

    def _send(self, msg: dict) -> bool:
        if not self._writer or self._writer.is_closing():
            return False
        self._writer.write((json.dumps(msg, separators=(",", ":")) + "\n").encode())
        return True

    async def run(self) -> None:
        attempt = 0
        while True:
            try:
                self.address = await self._resolve()
                reader, writer = await asyncio.wait_for(asyncio.open_connection(self.address, self.port), timeout=6)
            except (OSError, asyncio.TimeoutError) as exc:
                self.error = str(exc) or type(exc).__name__
                delay = self.BACKOFF_S[min(attempt, len(self.BACKOFF_S) - 1)]
                if attempt in (0, len(self.BACKOFF_S)):
                    log.warning("hub %s:%d unreachable (%s); retrying", self.host, self.port, self.error)
                attempt += 1
                await asyncio.sleep(delay)
                continue
            attempt = 0
            self._writer, self.connected, self.error = writer, True, None
            log.info("hub connected at %s:%d", self.address, self.port)
            pinger = asyncio.create_task(self._ping())
            try:
                await self._read(reader)
            except (OSError, asyncio.TimeoutError) as exc:
                self.error = str(exc) or "hub went silent"
            finally:
                pinger.cancel()
                self.connected, self._writer = False, None
                writer.close()
                log.warning("hub link lost (%s); reconnecting", self.error or "closed")
            await asyncio.sleep(1)

    async def _ping(self) -> None:
        while True:
            await asyncio.sleep(self.PING_S)
            self._send({"t": "hello"})

    async def _read(self, reader: asyncio.StreamReader) -> None:
        while True:
            raw = await asyncio.wait_for(reader.readline(), timeout=self.SILENT_S)
            if not raw:
                self.error = "hub closed the connection"
                return
            line = raw.decode("utf-8", errors="replace")
            event = parse_line(line)
            if event is not None:
                await self._handler(event)
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(msg, dict):
                continue
            if msg.get("t") == "hello":
                if msg != self.info:
                    log.info("hub: %s", msg)
                self.info = msg
            elif msg.get("t") == "lit":
                try:
                    self._light_result(int(msg["b"]), bool(msg.get("ok")))
                except (KeyError, TypeError, ValueError):
                    pass
