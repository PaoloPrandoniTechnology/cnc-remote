from types import SimpleNamespace

import pytest

from cnc_remote import __main__ as cli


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
    assert cli.main([]) == 2
    out = capsys.readouterr().out
    assert "COM3" in out and "COM20" not in out


def test_install_driver(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "install_pair", lambda a, b: calls.append((a, b)))
    assert cli.main(["--install-driver", "COM20,COM21"]) == 0
    assert calls == [("COM20", "COM21")]


def test_uninstall_driver(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "uninstall_pair", lambda: calls.append(1))
    assert cli.main(["--uninstall-driver"]) == 0 and calls


def test_open_failure(monkeypatch, capsys):
    def boom(*a, **k):
        raise cli.serial.SerialException("nope")
    monkeypatch.setattr(cli.serial, "Serial", boom)
    monkeypatch.setattr(cli, "pair_present", lambda a, b: True)
    monkeypatch.setattr(cli.sys, "platform", "win32")
    assert cli.main(["--port", "COM3"]) == 1
    assert "COM3" in capsys.readouterr().out
