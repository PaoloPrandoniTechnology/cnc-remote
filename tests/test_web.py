import asyncio

import pytest

from cnc_remote.router import Router
from cnc_remote.web import make_app


class FakeBridge:
    def __init__(self):
        self.sent, self.listeners = [], []

    def send_phone(self, data):
        self.sent.append(data)


@pytest.fixture
def env(aiohttp_client):
    async def make():
        b, r = FakeBridge(), Router()
        return b, r, await aiohttp_client(make_app(b, r, "1234"))
    return make


async def test_wrong_pin_rejected(env):
    _, _, c = await env()
    assert (await c.get("/ws?pin=0000")).status == 403
    assert (await c.get("/ws")).status == 403


async def test_index_served(env):
    _, _, c = await env()
    assert "viewport" in await (await c.get("/")).text()


JOG = {"jog": {"x": 1, "y": 0, "z": 0, "step": 1, "feed": 1000}}


async def test_jog_sent_when_idle(env):
    b, r, c = await env()
    r.from_grbl(b"<Idle|MPos:0,0,0>\r\n")
    ws = await c.ws_connect("/ws?pin=1234")
    await ws.send_json(JOG)
    await ws.send_json({"rt": "hold"})  # round trip barrier
    await asyncio.sleep(0.05)
    assert b.sent == [b"$J=G91 G21 X1.000 F1000\n", b"!"]


async def test_jog_refused_when_running(env):
    b, r, c = await env()
    r.from_grbl(b"<Run|MPos:0,0,0>\r\n")
    ws = await c.ws_connect("/ws?pin=1234")
    await ws.send_json(JOG)
    assert "error" in await ws.receive_json()
    assert b.sent == []


async def test_rt_hold_always_sent(env):
    b, r, c = await env()
    r.from_grbl(b"<Run|MPos:0,0,0>\r\n")
    ws = await c.ws_connect("/ws?pin=1234")
    await wait_listener(b)
    await ws.send_json({"rt": "hold"})
    await asyncio.sleep(0.05)
    assert b.sent == [b"!"]


async def wait_listener(b):
    for _ in range(100):
        if b.listeners:
            return
        await asyncio.sleep(0.01)
    assert b.listeners, "listener never registered"


async def test_disconnect_with_idle_state_still_cancels(env):
    b, r, c = await env()
    r.from_grbl(b"<Idle|MPos:0,0,0>\r\n")
    ws = await c.ws_connect("/ws?pin=1234")
    await wait_listener(b)
    await ws.close()
    await asyncio.sleep(0.05)
    assert b.sent == [b"\x85"]


async def test_disconnect_during_jog_sends_cancel(env):
    b, r, c = await env()
    r.from_grbl(b"<Jog|MPos:0,0,0>\r\n")
    ws = await c.ws_connect("/ws?pin=1234")
    await wait_listener(b)
    await ws.close()
    await asyncio.sleep(0.05)
    assert b.sent == [b"\x85"] and b.listeners == []


async def test_bad_input_returns_error_and_keeps_socket(env):
    b, r, c = await env()
    ws = await c.ws_connect("/ws?pin=1234")
    for bad in ("{nope", "[1]", '{"x":1}', '{"rt":"zap"}', '{"jog":{"x":1}}', '{"jog":{"x":2,"y":0,"z":0,"step":1,"feed":9}}'):
        await ws.send_str(bad)
        assert "error" in await ws.receive_json()
    assert not ws.closed and b.sent == []


async def test_grbl_lines_forwarded(env):
    b, r, c = await env()
    ws = await c.ws_connect("/ws?pin=1234")
    await wait_listener(b)
    b.listeners[0](b"<Idle|MPos:1,2,3>\r\n")
    b.listeners[0](b"ok\r\n")
    assert await ws.receive_json() == {"status": "<Idle|MPos:1,2,3>"}
    assert await ws.receive_json() == {"line": "ok"}


async def test_pin_lockout(env, monkeypatch):
    async def instant(_):
        pass
    monkeypatch.setattr("cnc_remote.web.asyncio.sleep", instant)
    _, _, c = await env()
    for _ in range(20):
        assert (await c.get("/ws?pin=0000")).status == 403
    async with c.session.get(c.make_url("/ws?pin=1234")) as r:  # right PIN, but locked
        assert r.status == 403
