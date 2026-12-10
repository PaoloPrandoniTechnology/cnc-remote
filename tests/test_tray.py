import sys
import threading
from types import SimpleNamespace

from cnc_remote import __main__ as cli
from cnc_remote import tray


class FakeIcon:
    def __init__(self, name, image, title, menu):
        self.menu, self.stopped = menu, False

    def run(self):
        pass

    def stop(self):
        self.stopped = True


def fake_pystray(monkeypatch):
    items = []
    mod = SimpleNamespace(
        Icon=FakeIcon, Menu=lambda *i: list(i), Menu_SEPARATOR=object(),
        MenuItem=lambda text, action, **kw: items.append(SimpleNamespace(text=text, action=action)) or items[-1])
    mod.Menu.SEPARATOR = mod.Menu_SEPARATOR
    monkeypatch.setitem(sys.modules, "pystray", mod)


def test_make_icon_image_size():
    img = tray.make_icon_image()
    assert img.size == (64, 64) and img.mode == "RGBA"


def test_start_tray_returns_none_when_pystray_missing(monkeypatch):
    monkeypatch.setitem(sys.modules, "pystray", None)
    assert tray.start_tray("CNC Remote", "http://x  PIN 1", lambda: None) is None


def test_quit_menu_calls_on_quit(monkeypatch):
    fake_pystray(monkeypatch)
    calls = []
    icon = tray.start_tray("CNC Remote", "http://x  PIN 1", lambda: calls.append(1))
    esci = next(i for i in icon.menu if getattr(i, "text", None) == "Esci")
    esci.action(icon, esci)
    assert calls == [1] and icon.stopped


def test_main_quits_cleanly_via_tray(monkeypatch, capsys):
    closed = []
    fake = SimpleNamespace(close=lambda: closed.append(1))
    monkeypatch.setattr(cli.serial, "Serial", lambda *a, **k: fake)
    monkeypatch.setattr(cli, "pair_present", lambda a, b: True)
    monkeypatch.setattr(cli.sys, "platform", "win32")

    async def forever(*a):
        await __import__("asyncio").sleep(60)
    monkeypatch.setattr(cli, "serve", forever)
    icons = []

    def fake_start(title, info, on_quit, on_qr=None):
        threading.Timer(0.1, on_quit).start()  # like the tray thread
        icons.append(SimpleNamespace(stop=lambda: icons.append("stopped")))
        return icons[0]
    monkeypatch.setattr(cli, "start_tray", fake_start)
    monkeypatch.setattr(cli, "show_qr", lambda url, text: qrs.append(url))
    qrs = []
    assert cli.main(["--port", "COM3", "--pin", "1234"]) == 0
    assert len(closed) == 2 and "stopped" in icons
    assert qrs and qrs[0].endswith("/#pin=1234") and ":80" not in qrs[0]
    assert "Traceback" not in capsys.readouterr().err
