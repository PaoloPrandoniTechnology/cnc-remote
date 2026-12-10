from types import SimpleNamespace

import pytest

from cnc_remote import __main__ as cli


@pytest.fixture(autouse=True)
def boxes(monkeypatch):
    """Record error windows instead of opening real ones; never touch the real firewall."""
    monkeypatch.setattr(cli, "firewall_open", lambda port: None)
    monkeypatch.setattr(cli, "show_qr", lambda url, text: None)
    shown = []
    monkeypatch.setattr(cli, "ctypes", SimpleNamespace(windll=SimpleNamespace(
        user32=SimpleNamespace(MessageBoxW=lambda h, msg, title, flags: shown.append(msg)))))
    return shown


def test_unexpected_error_shows_window(monkeypatch, boxes):
    monkeypatch.setattr(cli.sys, "platform", "win32")

    def boom(*a):
        raise ValueError("kaboom")
    monkeypatch.setattr(cli, "pair_present", boom)
    assert cli.main(["--port", "COM3"]) == 1
    assert boxes and "kaboom" in boxes[0]


def test_defaults():
    a = cli.parse_args([])
    assert (a.port, a.baud, a.http, a.pin, a.virtual) == (None, 115200, 8080, None, "COM20,COM21")
    assert a.link == "/tmp/cnc-remote"


@pytest.mark.parametrize("argv", [
    ["--virtual", "COM20;calc"], ["--virtual", "COM20,COM20"], ["--virtual", "COM20"],
    ["--install-driver", "COM20,x y"], ["--pin", "12a4"], ["--pin", "123"]])
def test_invalid(argv, monkeypatch):
    monkeypatch.setattr(cli.sys, "platform", "win32")
    with pytest.raises(SystemExit):
        cli.parse_args(argv)


def test_list_ports(monkeypatch, capsys):
    ports = [SimpleNamespace(device=d, description="x") for d in ("COM3", "COM20", "COM21")]
    monkeypatch.setattr(cli, "comports", lambda: ports)
    assert cli.main(["--baud", "115200"]) == 2
    out = capsys.readouterr().out
    assert "COM3" in out and "COM20" not in out


def test_no_args_opens_settings(monkeypatch, capsys):
    from cnc_remote import settings_ui
    monkeypatch.setattr(settings_ui, "ask", lambda check: None)
    assert cli.main([]) == 0  # cancelled
    monkeypatch.setattr(cli, "comports", lambda: [])
    monkeypatch.setattr(settings_ui, "ask", lambda check: ["--http", "9000"])
    assert cli.main([]) == 2  # window argv is used (no --port -> listing)


def test_check_args():
    assert cli.check_args(["--port", "COM3", "--pin", "1234"]) is None
    assert cli.check_args(["--pin", "12"])


def test_install_driver(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "install_pair", lambda a, b: calls.append((a, b)))
    assert cli.main(["--install-driver", "COM20,COM21"]) == 0
    assert calls == [("COM20", "COM21")]


def test_uninstall_driver(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "uninstall_pair", lambda: calls.append(1))
    assert cli.main(["--uninstall-driver"]) == 0 and calls


def test_open_failure(monkeypatch, capsys, boxes):
    def boom(*a, **k):
        raise cli.serial.SerialException("nope")
    monkeypatch.setattr(cli.serial, "Serial", boom)
    monkeypatch.setattr(cli, "pair_present", lambda a, b: True)
    monkeypatch.setattr(cli.sys, "platform", "win32")
    assert cli.main(["--port", "COM3"]) == 1
    assert "COM3" in capsys.readouterr().out and "COM3" in boxes[0]


def test_http_bind_failure(monkeypatch, capsys):
    monkeypatch.setattr(cli.serial, "Serial", lambda *a, **k: SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(cli, "pair_present", lambda a, b: True)
    monkeypatch.setattr(cli.sys, "platform", "win32")

    async def bad_serve(*a):
        raise OSError("in uso")
    monkeypatch.setattr(cli, "serve", bad_serve)
    monkeypatch.setattr(cli, "start_tray", lambda *a: None)
    assert cli.main(["--port", "COM3", "--pin", "1234"]) == 1
    assert "porta HTTP 8080 occupata o non disponibile: in uso" in capsys.readouterr().out
