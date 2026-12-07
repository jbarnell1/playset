import asyncio
import wave

import numpy as np

from playset_hub.mixer import RATE, Mixer, SoundCache, decode, seamless
from playset_hub.player import RecordingPlayer
from playset_hub.web import create_app


def tone(level, frames=RATE // 10):
    return np.full((frames, 2), level, dtype=np.float32)


def out(mixer, frames):
    return np.frombuffer(mixer.render(frames), dtype="<i2").reshape(-1, 2) / 32767


def test_sounds_on_different_channels_add_up():
    m = Mixer(upsample=1)
    m.play(tone(0.2), "a")
    m.play(tone(0.3), "b")
    assert abs(out(m, 100)[50, 0] - 0.5) < 0.01


def test_same_channel_replaces_unless_layered():
    m = Mixer(upsample=1)
    m.play(tone(0.2, RATE), "a")
    m.play(tone(0.3, RATE), "a")            # the first one fades out
    out(m, RATE // 2)
    assert abs(out(m, 100)[50, 0] - 0.3) < 0.01
    m.play(tone(0.1, RATE), "a", layer=True)
    assert abs(out(m, 100)[50, 0] - 0.4) < 0.01


def test_music_loops_and_dips_under_a_voice():
    m = Mixer(upsample=1)
    m.play(tone(0.5, 1000), "music", loop=True)
    assert abs(out(m, 5000)[4000, 0] - 0.5) < 0.01      # still going after 5 loops
    m.play(tone(0.0, RATE), "voice")
    out(m, RATE // 2)
    assert abs(out(m, 100)[50, 0] - 0.2) < 0.02         # ducked
    out(m, RATE)                                        # voice over: back up
    out(m, RATE // 2)
    assert abs(out(m, 100)[50, 0] - 0.5) < 0.02
    m.stop("music", 0.01)
    out(m, RATE // 10)
    assert not m.active()
    assert out(m, 100).max() == 0


def test_upsample_and_header():
    m = Mixer(upsample=2)
    assert m.rate == 96000 and len(m.render(480)) == 480 * 2 * 4
    assert m.wav_header()[:4] == b"RIFF" and len(m.wav_header()) == 44


def test_decode_wav_and_seamless(tmp_path):
    path = tmp_path / "a.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes((np.ones(24000) * 16384).astype("<i2").tobytes())
    data = decode(path)
    assert data.shape == (RATE, 2) and abs(data[100, 1] - 0.5) < 0.01
    assert len(seamless(data)) == RATE - RATE // 4
    assert asyncio.run(SoundCache().get(path)) is not None


async def test_live_stream_route(aiohttp_client, make_hub):
    hub = make_hub()
    hub.player = RecordingPlayer()
    client = await aiohttp_client(create_app(hub))
    assert (await client.get("/live.wav")).status == 404   # no mixer: no stream
    hub.player.mixer = Mixer(upsample=1)
    resp = await client.get("/live.wav")
    assert resp.status == 200
    assert (await resp.content.readexactly(44))[:4] == b"RIFF"
    await resp.content.readexactly(4 * 480)
    assert hub.player.mixer.attached
    resp.close()


def test_wider_samples():
    for bits in (24, 32):
        m = Mixer(upsample=1, bits=bits)
        m.play(tone(0.5), "a")
        raw = m.render(10)
        assert len(raw) == 10 * 2 * bits // 8 and len(m.wav_header()) == 68
        top = int.from_bytes(raw[-(bits // 8):], "little", signed=True)   # last sample
        assert abs(top / 2 ** (bits - 1) - 0.5) < 0.001


def test_sounds_that_waited_too_long_for_the_speaker_are_dropped():
    m = Mixer(upsample=1)
    m.play(tone(0.2, RATE), "old")
    m.play(tone(0.3, RATE), "music", loop=True)
    for v in m.voices:
        v.born -= 10                        # both have been waiting ten seconds
    m.play(tone(0.1, RATE), "fresh")
    assert abs(out(m, 100)[50, 0] - 0.4) < 0.01   # the loop and the fresh sound, not the old one


async def test_browser_speaker(aiohttp_client, make_hub):
    """A browser on /speaker gets the mix in pieces, at the app's volume, and frees the mix when it leaves."""
    hub = make_hub()
    hub.player = RecordingPlayer()
    hub.player.mixer = Mixer()
    hub.state.volume = 50
    client = await aiohttp_client(create_app(hub))
    assert (await client.get("/speaker")).status == 200
    ws = await client.ws_connect("/live.ws")
    assert (await ws.receive_json())["rate"] == RATE
    hub.player.mixer.play(np.full((RATE, 2), 0.5, dtype=np.float32))
    peak = 0
    for _ in range(5):
        peak = max(peak, int(np.abs(np.frombuffer(await ws.receive_bytes(), dtype="<i2")).max()))
    assert 3500 < peak < 4500          # 0.5 of full scale, at a quarter (50% volume, squared)
    assert hub.player.mixer.listener is not None
    await ws.close()
    for _ in range(50):
        if hub.player.mixer.listener is None:
            break
        await asyncio.sleep(0.02)
    assert hub.player.mixer.listener is None
