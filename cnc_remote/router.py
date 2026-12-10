from collections import deque

SOURCES = ("candle", "phone")


class Router:
    def __init__(self):
        self.state = ""
        self._q = deque()  # sources awaiting ok/error, FIFO
        self._buf = {s: bytearray() for s in SOURCES}
        self._cr = dict.fromkeys(SOURCES, False)  # last byte was \r: swallow following \n
        self._gbuf = bytearray()

    def _reset_inputs(self) -> None:
        self.state = ""
        for s in SOURCES:
            self._buf[s].clear()
            self._cr[s] = False

    def to_grbl(self, source: str, data: bytes) -> bytes:
        out = bytearray()
        buf = self._buf[source]
        for b in data:
            if b in b"?!~\x18" or b >= 0x80:
                out.append(b)
                if b == 0x18:
                    self._q.clear()
                    self._reset_inputs()
                continue
            if b == 10 and self._cr[source]:
                self._cr[source] = False
                continue
            self._cr[source] = b == 13
            if b in (10, 13):
                out += buf + b"\n"  # empty lines too: GRBL answers them with ok
                self._q.append(source)
                buf.clear()
            else:
                buf.append(b)
        return bytes(out)

    def from_grbl(self, data: bytes) -> list[tuple[str, bytes]]:
        self._gbuf += data
        *lines, self._gbuf = self._gbuf.split(b"\n")
        res = []
        for raw in lines:
            line = bytes(raw).rstrip(b"\r")
            if not line:
                continue
            if line.startswith((b"ok", b"error:")):
                dest = self._q.popleft() if self._q else "candle"
            else:
                dest = "all"
                if line.startswith(b"Grbl "):
                    self._q.clear()
                    self._reset_inputs()
                elif line.startswith(b"<"):
                    self.state = line[1:].split(b"|")[0].split(b">")[0].decode(errors="replace")
            res.append((dest, line + b"\r\n"))
        return res

    def pending(self, source: str) -> int:
        return self._q.count(source)
