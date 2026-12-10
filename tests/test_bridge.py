import asyncio
import queue

from cnc_remote.bridge import Bridge
from cnc_remote.router import Router


class FakePort:
    def __init__(self):
        self.q = queue.Queue()
        self.written = bytearray()

    def feed(self, data):
        self.q.put(data)

    def read(self, n):
        try:
            item = self.q.get(timeout=0.02)
        except queue.Empty:
            return b""
        if isinstance(item, Exception):
            raise item
        return item

    def write(self, b):
        self.written += b


def run_bridge(script, duration=0.3):
    grbl, candle = FakePort(), FakePort()
    bridge = Bridge(grbl, candle, Router())
    bridge.RETRY = 0.01
    got = []
    bridge.listeners.append(got.append)

    async def main():
        task = asyncio.create_task(bridge.run())
        await script(bridge, grbl, candle)
        await asyncio.sleep(duration)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(main())
    return bridge, grbl, candle, got


def test_candle_line_reaches_grbl_and_ok_returns_to_candle_only():
    async def script(b, grbl, candle):
        candle.feed(b"G0 X1\n")
        await asyncio.sleep(0.1)
        grbl.feed(b"ok\r\n")

    _, grbl, candle, got = run_bridge(script)
    assert b"G0 X1\n" in grbl.written
    assert bytes(candle.written) == b"ok\r\n"
    assert got == []


def test_phone_line_ok_goes_to_listener_not_candle():
    async def script(b, grbl, candle):
        b.send_phone(b"G91\n")
        await asyncio.sleep(0.1)
        grbl.feed(b"ok\r\n")

    _, grbl, candle, got = run_bridge(script)
    assert b"G91\n" in grbl.written
    assert got == [b"ok\r\n"]
    assert bytes(candle.written) == b""


def test_candle_read_error_does_not_stop_bridge():
    async def script(b, grbl, candle):
        candle.feed(OSError("boom"))
        candle.feed(b"G1 X2\n")

    _, grbl, _, _ = run_bridge(script)
    assert b"G1 X2\n" in grbl.written


def test_polls_status_when_candle_silent():
    _, grbl, _, _ = run_bridge(lambda *a: asyncio.sleep(0), duration=0.6)
    assert b"?" in grbl.written


class FailOnceWrite(FakePort):
    def write(self, b):
        if not getattr(self, "failed", False):
            self.failed = True
            raise OSError("unplugged")
        super().write(b)


class AlwaysFailWrite(FakePort):
    def write(self, b):
        raise OSError("candle gone")


def test_grbl_write_error_does_not_stop_bridge():
    grbl, candle = FailOnceWrite(), FakePort()
    bridge = Bridge(grbl, candle, Router())

    async def main():
        task = asyncio.create_task(bridge.run())  # first poll '?' write raises
        await asyncio.sleep(0.1)
        candle.feed(b"G1 X3\n")
        await asyncio.sleep(0.3)
        assert not task.done()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(main())
    assert b"G1 X3\n" in grbl.written


def test_candle_write_error_still_reaches_phone_listener():
    grbl, candle = FakePort(), AlwaysFailWrite()
    bridge = Bridge(grbl, candle, Router())
    got = []
    bridge.listeners += [lambda l: 1 / 0, got.append]  # raising listener must not starve the next

    async def main():
        task = asyncio.create_task(bridge.run())
        grbl.feed(b"<Idle|MPos:0,0,0>\r\nok\r\n")
        await asyncio.sleep(0.2)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(main())
    assert got[0] == b"<Idle|MPos:0,0,0>\r\n"
