import pytest
from cnc_remote.jog import build_jog, jog_allowed, REALTIME
from cnc_remote.router import Router

def test_build_jog():
    assert build_jog(1, 0, -1, 0.1, 500) == b"$J=G91 G21 X0.100 Z-0.100 F500\n"

@pytest.mark.parametrize("args", [(0,0,0,1,100), (1,0,0,0,100), (1,0,0,101,100), (1,0,0,1,0), (2,0,0,1,100)])
def test_build_jog_rejects(args):
    with pytest.raises(ValueError): build_jog(*args)

def test_jog_allowed_only_idle_and_candle_queue_empty():
    r = Router(); assert not jog_allowed(r)          # stato sconosciuto
    r.from_grbl(b"<Idle|MPos:0,0,0>\r\n"); assert jog_allowed(r)
    r.to_grbl("candle", b"$$\r"); assert not jog_allowed(r)
    r.from_grbl(b"ok\r\n<Run|MPos:0,0,0>\r\n"); assert not jog_allowed(r)
    r.from_grbl(b"<Jog|MPos:0,0,0>\r\n"); assert jog_allowed(r)

def test_jog_allowed_bounds_phone_queue():
    r = Router(); r.from_grbl(b"<Idle|MPos:0,0,0>\r\n")
    r.to_grbl("phone", b"$J=G91 X1\n"); assert jog_allowed(r)
    r.to_grbl("phone", b"$J=G91 X1\n"); assert not jog_allowed(r)

def test_realtime_bytes():
    assert REALTIME == {"hold": b"!", "resume": b"~", "cancel": b"\x85"}
