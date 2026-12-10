from cnc_remote.router import Router

REALTIME = {"hold": b"!", "resume": b"~", "cancel": b"\x85"}


def build_jog(x: int, y: int, z: int, step: float, feed: float) -> bytes:
    dirs = (x, y, z)
    if any(d not in (-1, 0, 1) for d in dirs) or not any(dirs):
        raise ValueError("directions must be -1/0/1 and not all zero")
    if not 0 < step <= 100:
        raise ValueError("step must be in (0, 100]")
    if not 1 <= feed <= 10000:
        raise ValueError("feed must be in [1, 10000]")
    axes = "".join(f" {a}{d * step:.3f}" for a, d in zip("XYZ", dirs) if d)
    return f"$J=G91 G21{axes} F{feed:g}\n".encode()


def jog_allowed(router: Router) -> bool:
    # phone lines in GRBL's RX buffer are invisible to Candle's char counting: keep them few
    return (router.state in ("Idle", "Jog") and router.pending("candle") == 0
            and router.pending("phone") < 2)
