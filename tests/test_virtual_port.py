import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from cnc_remote import virtual_port as vp


def test_pair_present(monkeypatch):
    ports = [SimpleNamespace(device="COM20"), SimpleNamespace(device="COM21")]
    monkeypatch.setattr(vp, "comports", lambda: ports)
    assert vp.pair_present("COM20", "COM21")
    assert not vp.pair_present("COM20", "COM22")


def _fake_ctypes(monkeypatch, admin, shell):
    windll = SimpleNamespace(
        shell32=SimpleNamespace(IsUserAnAdmin=lambda: admin, ShellExecuteW=shell))
    monkeypatch.setattr(vp.ctypes, "windll", windll, raising=False)


def test_install_admin_runs_setupc(monkeypatch, tmp_path):
    (tmp_path / "setupc.exe").touch()
    monkeypatch.setattr(vp, "vendor_dir", lambda: tmp_path)
    _fake_ctypes(monkeypatch, True, None)
    calls = []
    monkeypatch.setattr(vp.subprocess, "run", lambda *a, **k: (
        calls.append((a, k)), SimpleNamespace(returncode=0, stdout="ok", stderr=""))[1])
    vp.install_pair("COM20", "COM21")
    args, kw = calls[0]
    assert args[0] == [str(tmp_path / "setupc.exe"), "--silent", "install",
                       "PortName=COM20,EmuOverrun=yes", "PortName=COM21,EmuOverrun=yes"]
    assert kw["cwd"] == tmp_path


def test_install_failure_and_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(vp, "vendor_dir", lambda: tmp_path)
    _fake_ctypes(monkeypatch, True, None)
    with pytest.raises(FileNotFoundError):
        vp.install_pair("COM20", "COM21")
    (tmp_path / "setupc.exe").touch()
    monkeypatch.setattr(vp.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=1, stdout="boom", stderr=""))
    with pytest.raises(RuntimeError, match="boom"):
        vp.install_pair("COM20", "COM21")


def test_install_not_admin_relaunches(monkeypatch, tmp_path):
    (tmp_path / "setupc.exe").touch()
    monkeypatch.setattr(vp, "vendor_dir", lambda: tmp_path)
    seen = []
    _fake_ctypes(monkeypatch, False, lambda *a: (seen.append(a), 42)[1])
    monkeypatch.setattr(vp, "pair_present", lambda a, b: True)
    monkeypatch.setattr(vp.subprocess, "run", lambda *a, **k: pytest.fail("no setupc"))
    vp.install_pair("COM20", "COM21")
    _, verb, exe, params, _, _ = seen[0]
    assert verb == "runas" and exe == sys.executable
    assert params == '-I -m cnc_remote --install-driver COM20,COM21'
    assert seen[0][4] == str(Path(vp.__file__).resolve().parent.parent)


def test_uninstall_not_admin_relaunches(monkeypatch, tmp_path):
    (tmp_path / "setupc.exe").touch()
    monkeypatch.setattr(vp, "vendor_dir", lambda: tmp_path)
    seen = []
    _fake_ctypes(monkeypatch, False, lambda *a: (seen.append(a), 42)[1])
    vp.uninstall_pair()
    assert seen[0][3] == "-I -m cnc_remote --uninstall-driver"


def test_not_admin_missing_setupc_no_uac(monkeypatch, tmp_path):
    monkeypatch.setattr(vp, "vendor_dir", lambda: tmp_path)
    _fake_ctypes(monkeypatch, False, lambda *a: pytest.fail("UAC must not be prompted"))
    with pytest.raises(FileNotFoundError):
        vp.install_pair("COM20", "COM21")
    with pytest.raises(FileNotFoundError):
        vp.uninstall_pair()


def test_relaunch_timeout(monkeypatch, tmp_path):
    (tmp_path / "setupc.exe").touch()
    monkeypatch.setattr(vp, "vendor_dir", lambda: tmp_path)
    _fake_ctypes(monkeypatch, False, lambda *a: 42)
    monkeypatch.setattr(vp, "pair_present", lambda a, b: False)
    monkeypatch.setattr(vp, "RELAUNCH_TIMEOUT", 0.05)
    with pytest.raises(RuntimeError):
        vp.install_pair("COM20", "COM21")


@pytest.mark.skipif(sys.platform == "win32", reason="pty is Linux only")
def test_open_pty_roundtrip(tmp_path):
    link = str(tmp_path / "port")
    master, slave = vp.open_pty(link)
    fd = os.open(link, os.O_RDWR | os.O_NOCTTY)
    os.write(fd, b"hello\n")
    assert master.read(6) == b"hello\n"
    os.close(fd)
    fd = os.open(link, os.O_RDWR | os.O_NOCTTY)  # reopen: master must survive
    os.write(fd, b"again\n")
    assert master.read(6) == b"again\n"
    os.close(fd)
    os.close(slave)


@pytest.mark.skipif(sys.platform == "win32", reason="pty is Linux only")
def test_open_pty_write_never_blocks(tmp_path):
    import time
    master, slave = vp.open_pty(str(tmp_path / "port"))
    t = time.monotonic()
    master.write(b"x" * 1_000_000)
    assert time.monotonic() - t < 1
    assert master.read(10) == b""
    master.close()
    os.close(slave)


def test_pair_present_via_registry(monkeypatch):
    monkeypatch.setattr(vp, "comports", lambda: [])
    monkeypatch.setattr(vp, "_serialcomm_ports", lambda: {"COM20", "COM21"})
    assert vp.pair_present("COM20", "COM21")
    assert not vp.pair_present("COM20", "COM22")
