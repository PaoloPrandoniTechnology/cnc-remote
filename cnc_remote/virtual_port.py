import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

from serial.tools.list_ports import comports

RELAUNCH_TIMEOUT = 60  # seconds to wait for the elevated child to create the pair


def vendor_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "com0com"
    return Path(__file__).resolve().parent.parent / "vendor" / "com0com"


def pair_present(a: str, b: str) -> bool:
    return {a, b} <= {p.device for p in comports()}


def _setupc(*args: str) -> None:
    exe = vendor_dir() / "setupc.exe"
    if not exe.exists():
        raise FileNotFoundError(f"{exe} missing: copy the com0com files into vendor/com0com")
    r = subprocess.run([str(exe), *args], cwd=vendor_dir(), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"setupc {' '.join(args)} failed ({r.returncode}): {r.stdout}{r.stderr}")


def _relaunch_elevated(flag: str) -> None:
    cmd = [sys.executable] + ([] if getattr(sys, "frozen", False) else ["-m", "cnc_remote"]) + flag.split()
    # ShellExecuteW returns <= 32 on failure (e.g. UAC refused)
    if ctypes.windll.shell32.ShellExecuteW(
            None, "runas", cmd[0], subprocess.list2cmdline(cmd[1:]), None, 0) <= 32:
        raise RuntimeError("elevation refused or failed")


def _is_admin() -> bool:
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def install_pair(a: str, b: str) -> None:
    if _is_admin():
        # EmuOverrun: writes to the Candle side while Candle is closed are dropped, not blocked
        _setupc("--silent", "install", f"PortName={a},EmuOverrun=yes", f"PortName={b},EmuOverrun=yes")
        return
    _relaunch_elevated(f"--install-driver {a},{b}")
    deadline = time.monotonic() + RELAUNCH_TIMEOUT
    while not pair_present(a, b):
        if time.monotonic() > deadline:
            raise RuntimeError(f"{a}/{b} did not appear within {RELAUNCH_TIMEOUT}s")
        time.sleep(0.5)


def uninstall_pair() -> None:
    if _is_admin():
        _setupc("--silent", "uninstall")
    else:
        _relaunch_elevated("--uninstall-driver")


def open_pty(link: str):
    """Linux only. Returns (master file, slave fd); keep the slave open so the master never sees EIO/HUP."""
    import tty
    master, slave = os.openpty()
    tty.setraw(slave)
    if os.path.lexists(link):
        os.unlink(link)
    os.symlink(os.ttyname(slave), link)
    return open(master, "r+b", buffering=0), slave


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "install":
        install_pair("COM20", "COM21")
    elif cmd == "uninstall":
        uninstall_pair()
    else:
        sys.exit("usage: python -m cnc_remote.virtual_port install|uninstall")
