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


async def test_a_light_that_did_not_arrive_is_sent_again_a_few_times():
    received = []

    async def serve(reader, writer):
        while line := await reader.readline():
            received.append(json.loads(line))
            writer.write(b'{"t":"lit","b":1,"ok":false}\n')   # this button never hears it
            await writer.drain()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]

    async def handler(event):
        pass

    link = HubLink("127.0.0.1", port, handler)
    task = asyncio.create_task(link.run())
    try:
        await _until(lambda: link.connected)
        assert link.send_light(1, 0, 0, 120)
        await _until(lambda: len(received) == 4)        # the first try and three more
        await asyncio.sleep(0.4)
        assert len(received) == 4 and link.last_lit == {1: False}
        assert all(m == {"t": "light", "b": 1, "light": 0, "ms": 0, "awake": 120} for m in received)
    finally:
        task.cancel()
        server.close()


def test_a_command_for_every_button_replaces_what_each_was_told_before():
    async def handler(event):
        pass

    link = HubLink("127.0.0.1", 1, handler)
    link.send_light(1, 1, 0, 120)           # button 1: on
    link.send_light(0, 0, 0, 120)           # everybody: off
    assert link._wanted[1] == {"t": "light", "b": 1, "light": 0, "ms": 0, "awake": 120}


def test_light_comes_first_in_the_line():
    """Hub firmware 0.4 reads the first "light" it finds, so the value must come before "t":"light"."""
    import json

    link = HubLink("127.0.0.1", 1, lambda event: None)
    link.send_light(6, 0, 0, 120)
    line = json.dumps(link._wanted[6])
    assert line.index('"light"') < line.index('"b"') < line.index('"t"')
    assert line.startswith('{"light": 0')
