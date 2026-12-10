import asyncio
import logging
import threading
import time

log = logging.getLogger(__name__)


class Bridge:
    RETRY = 0.5  # seconds to wait after a port error
    POLL = 0.25
    SILENCE = 0.5

    def __init__(self, grbl, candle, router):
        self.grbl, self.candle, self.router = grbl, candle, router
        self.listeners = []
        self.last_candle_status = float("-inf")

    @staticmethod
    def _try(fn, *args) -> None:
        # a failing port or listener must never end the bridge or starve the others
        try:
            fn(*args)
        except Exception as e:
            log.warning("%s failed: %s", getattr(fn, "__qualname__", fn), e)

    def send_phone(self, data: bytes) -> None:
        out = self.router.to_grbl("phone", data)
        if out:
            self._try(self.grbl.write, out)

    def _on_grbl(self, data: bytes) -> None:
        for dest, line in self.router.from_grbl(data):
            if dest in ("candle", "all"):
                self._try(self.candle.write, line)
            if dest in ("phone", "all"):
                for cb in self.listeners:
                    self._try(cb, line)

    def _on_candle(self, data: bytes) -> None:
        if b"?" in data:
            self.last_candle_status = time.monotonic()
        out = self.router.to_grbl("candle", data)
        if out:
            self._try(self.grbl.write, out)

    def _reader(self, port, handler, loop, stop):
        while not stop.is_set():
            try:
                data = port.read(256)
            except Exception as e:  # OSError / serial.SerialException: never end the bridge
                log.warning("read error: %s", e)
                time.sleep(self.RETRY)
                continue
            if data:
                try:
                    loop.call_soon_threadsafe(handler, data)
                except RuntimeError:  # loop closed at shutdown
                    return

    async def _poll(self):
        while True:
            if time.monotonic() - self.last_candle_status > self.SILENCE:
                self.send_phone(b"?")
            await asyncio.sleep(self.POLL)

    async def run(self) -> None:
        loop, stop = asyncio.get_running_loop(), threading.Event()
        for port, handler in ((self.grbl, self._on_grbl), (self.candle, self._on_candle)):
            threading.Thread(target=self._reader, args=(port, handler, loop, stop), daemon=True).start()
        try:
            await self._poll()
        finally:
            stop.set()
