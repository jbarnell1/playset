import asyncio
import json

from playset_hub.sources import HubLink


async def test_link_receives_events_sends_lights_and_reconnects():
    events, received, connections = [], [], []

    async def serve(reader, writer):
        connections.append(writer)
        writer.write(b'{"t":"hello","fw":"hub-esp32-0.2","ch":1,"buttons":6}\n')
        writer.write(b'boot noise\n{"t":"btn","v":1,"b":3,"e":1,"seq":7,"mv":3900,"rssi":-50,"src":null}\n')
        writer.write(b'{"t":"lit","b":3,"ok":true}\n')
        await writer.drain()
        while line := await reader.readline():
            received.append(json.loads(line))

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]

    async def handler(event):
        events.append(event)

    link = HubLink("127.0.0.1", port, handler)
    assert link.send_light(1, 1) is False  # not connected yet
    task = asyncio.create_task(link.run())
    try:
        await _until(lambda: events and link.last_lit)
        assert link.connected and link.info["buttons"] == 6
        assert (events[0].button, events[0].seq, events[0].battery_mv) == (3, 7, 3900)
        assert link.last_lit == {3: True}

        assert link.send_light(3, 2, 500, 60)
        await _until(lambda: received)
        assert received[0] == {"t": "light", "b": 3, "light": 2, "ms": 500, "awake": 60}

        connections[0].close()  # hub unplugged: the link comes back by itself
        await _until(lambda: len(connections) == 2 and link.connected)
        assert len(events) == 2
    finally:
        task.cancel()
        server.close()


async def _until(cond, timeout=5.0):
    async with asyncio.timeout(timeout):
        while not cond():
            await asyncio.sleep(0.02)
