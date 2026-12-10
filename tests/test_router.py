from cnc_remote.jog import jog_allowed
from cnc_remote.router import Router

def test_ok_goes_to_sender_in_fifo_order():
    r = Router()
    assert r.to_grbl("candle", b"G0 X1\r") == b"G0 X1\n"
    r.to_grbl("phone", b"$J=G91 X1 F100\n")
    assert r.from_grbl(b"ok\r\nok\r\n") == [("candle", b"ok\r\n"), ("phone", b"ok\r\n")]

def test_crlf_is_one_line_and_partial_lines_wait():
    r = Router()
    assert r.to_grbl("candle", b"G0") == b""
    assert r.to_grbl("candle", b" X1\r\n") == b"G0 X1\n"
    assert r.pending("candle") == 1

def test_realtime_passes_immediately_and_is_not_queued():
    r = Router()
    assert r.to_grbl("candle", b"G0?") == b"?"
    assert r.to_grbl("phone", b"\x85") == b"\x85"
    assert r.pending("candle") == 0 and r.pending("phone") == 0

def test_status_and_messages_go_to_all_and_update_state():
    r = Router()
    out = r.from_grbl(b"<Idle|MPos:0.000,0.000,0.000>\r\n[MSG:Caution]\r\n")
    assert [d for d, _ in out] == ["all", "all"]
    assert r.state == "Idle"

def test_error_routes_like_ok():
    r = Router(); r.to_grbl("phone", b"$J=bad\n")
    assert r.from_grbl(b"error:15\r\n") == [("phone", b"error:15\r\n")]

def test_reset_and_banner_clear_queue():
    r = Router(); r.to_grbl("candle", b"G0 X1\n"); r.to_grbl("candle", b"\x18")
    assert r.pending("candle") == 0
    r.to_grbl("candle", b"G0 X1\n"); r.from_grbl(b"Grbl 1.1h ['$' for help]\r\n")
    assert r.pending("candle") == 0

def test_ok_split_across_reads():
    r = Router(); r.to_grbl("candle", b"G0\n")
    assert r.from_grbl(b"o") == []
    assert r.from_grbl(b"k\r\n") == [("candle", b"ok\r\n")]

def test_unexpected_ok_goes_to_candle():
    assert Router().from_grbl(b"ok\r\n") == [("candle", b"ok\r\n")]

def test_reset_clears_partial_input_and_state_from_hold():
    r = Router(); r.to_grbl("phone", b"G0 X")
    assert r.to_grbl("candle", b"\x18") == b"\x18"
    assert r.to_grbl("phone", b"1\n") == b"1\n"
    r.from_grbl(b"<Hold:0|MPos:0,0,0>\r\n")
    assert r.state == "Hold:0"

def test_empty_line_is_forwarded_and_queued():
    r = Router()
    assert r.to_grbl("candle", b"\n") == b"\n"
    assert r.pending("candle") == 1

def test_crlf_empty_is_one_line():
    r = Router()
    assert r.to_grbl("candle", b"\r\n") == b"\n"
    assert r.pending("candle") == 1


def test_soft_reset_clears_state_and_cr():
    r = Router()
    r.from_grbl(b"<Idle|MPos:0,0,0>\n")
    r.to_grbl("candle", b"G0\r")  # leaves the \r flag set
    r.to_grbl("candle", b"\x18")
    assert r.state == "" and not jog_allowed(r)
    assert r.to_grbl("candle", b"\nG1\n") == b"\nG1\n"  # stale \r must not swallow this \n


def test_banner_clears_state():
    r = Router()
    r.from_grbl(b"<Idle|MPos:0,0,0>\n")
    r.from_grbl(b"Grbl 1.1h ['$' for help]\r\n")
    assert r.state == ""
