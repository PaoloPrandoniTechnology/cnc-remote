import base64

from cnc_remote.qr import qr_png


def test_qr_png_is_png():
    assert base64.b64decode(qr_png("http://192.168.0.23:8080/#pin=1234")).startswith(b"\x89PNG")
