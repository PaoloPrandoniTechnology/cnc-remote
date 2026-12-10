import os
import subprocess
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


def _setup(monkeypatch, tmp_path, code=0, output="", present=True):
    (tmp_path / "setupc.exe").touch()
    monkeypatch.setattr(vp, "vendor_dir", lambda: tmp_path)
    monkeypatch.setattr(vp.platform, "machine", lambda: "AMD64")
    monkeypatch.setattr(vp, "pair_present", lambda a, b: present)
    calls = []

    def run(exe, args):
        calls.append((exe, args))
        Path(args[1]).write_text(output)  # setupc --output <file>
        return code
    monkeypatch.setattr(vp, "_run_elevated", run)
    return calls


def test_install_runs_setupc_elevated(monkeypatch, tmp_path):
    calls = _setup(monkeypatch, tmp_path)
    vp.install_pair("COM20", "COM21")
    exe, args = calls[0]
    assert exe == tmp_path / "setupc.exe"
    assert args[0] == "--output" and args[2:] == [
        "--wait", "60", "install", "PortName=COM20,EmuOverrun=yes", "PortName=COM21,EmuOverrun=yes"]
    assert not Path(args[1]).exists()  # output file cleaned up


def test_install_failure_reports_setupc_output(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, code=1, output="Install not completed!")
    with pytest.raises(RuntimeError, match="Install not completed!"):
        vp.install_pair("COM20", "COM21")


def test_install_ports_never_appear(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, present=False)
    monkeypatch.setattr(vp, "PAIR_WAIT", 0.05)
    with pytest.raises(RuntimeError, match="Gestione dispositivi"):
        vp.install_pair("COM20", "COM21")


def test_uninstall_runs_setupc(monkeypatch, tmp_path):
    calls = _setup(monkeypatch, tmp_path)
    vp.uninstall_pair()
    assert calls[0][1][2:] == ["--silent", "uninstall"]


def test_missing_setupc_no_uac(monkeypatch, tmp_path):
    monkeypatch.setattr(vp, "vendor_dir", lambda: tmp_path)
    monkeypatch.setattr(vp, "_run_elevated", lambda *a: pytest.fail("UAC must not be prompted"))
    with pytest.raises(FileNotFoundError):
        vp.install_pair("COM20", "COM21")
    with pytest.raises(FileNotFoundError):
        vp.uninstall_pair()


def test_non_x64_windows_refused_before_uac(monkeypatch, tmp_path):
    calls = _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(vp.platform, "machine", lambda: "ARM64")
    with pytest.raises(RuntimeError, match="64 bit"):
        vp.install_pair("COM20", "COM21")
    assert not calls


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


EXE = r"C:\app\cnc-remote.exe"
OK = {"rule": True, "exe_blocks": 0, "port_blocks": 0, "shield": 0, "other_firewall": ""}


def _fw(monkeypatch, **status):
    scripts = []
    monkeypatch.setattr(vp, "_run_elevated", lambda exe, args: (scripts.append(Path(args[1]).read_text()), 0)[1])
    monkeypatch.setattr(vp.sys, "frozen", True, raising=False)
    monkeypatch.setattr(vp.sys, "executable", EXE)
    monkeypatch.setattr(vp, "firewall_status", lambda name, exe, port: dict(OK, **status))
    return scripts


def test_firewall_all_good_no_uac(monkeypatch):
    scripts = _fw(monkeypatch)
    assert vp.firewall_open(8080) is None and scripts == []


def test_firewall_missing_rule_added_for_any_network(monkeypatch):
    scripts = _fw(monkeypatch, rule=False)
    vp.firewall_open(8080)
    s = scripts[0]
    assert f'delete rule name=all dir=in program="{EXE}"' in s  # clears Block rules on the exe
    assert "localport=8080 profile=any" in s and f'program="{EXE}" profile=any' in s
    assert "localport=8080 >nul" not in s and "firewallpolicy" not in s  # nothing else touched


def test_firewall_clears_port_blocks_and_block_all(monkeypatch):
    scripts = _fw(monkeypatch, port_blocks=1, shield=2)
    vp.firewall_open(8080)
    assert "delete rule name=all dir=in protocol=tcp localport=8080" in scripts[0]
    assert "firewallpolicy blockinbound,allowoutbound" in scripts[0]


def test_firewall_third_party_warning(monkeypatch):
    _fw(monkeypatch, other_firewall="Norton 360")
    w = vp.firewall_open(8080)
    assert "Norton 360" in w and "TCP 8080" in w


def test_firewall_status_parses(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda args, **k: SimpleNamespace(returncode=0, stdout="2 0 1\nESET Firewall\n"))
    assert vp.firewall_status("n", EXE, 8080) == dict(OK, exe_blocks=2, shield=1, other_firewall="ESET Firewall")
