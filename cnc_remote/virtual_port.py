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


def _serialcomm_ports() -> set[str]:
    """com0com ports may be missing from comports(); SERIALCOMM lists them."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as k:
            return {str(winreg.EnumValue(k, i)[1]) for i in range(winreg.QueryInfoKey(k)[1])}
    except (ImportError, OSError):
        return set()


def pair_present(a: str, b: str) -> bool:
    return {a, b} <= {p.device for p in comports()} | _serialcomm_ports()


def _require_setupc() -> Path:
    exe = vendor_dir() / "setupc.exe"
    if not exe.exists():  # checked before any UAC prompt
        raise FileNotFoundError(f"{exe} mancante: driver com0com non incluso in questa build (copia i file in vendor/com0com)")
    return exe


def _setupc(*args: str) -> None:
    exe = _require_setupc()
    r = subprocess.run([str(exe), *args], cwd=vendor_dir(), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"setupc {' '.join(args)} failed ({r.returncode}): {r.stdout}{r.stderr}")


def _relaunch_elevated(flag: str) -> None:
    frozen = getattr(sys, "frozen", False)
    cmd = [sys.executable] + ([] if frozen else ["-I", "-m", "cnc_remote"]) + flag.split()
    # -I + project-root cwd: a module planted in the caller's cwd must not run elevated
    cwd = None if frozen else str(Path(__file__).resolve().parent.parent)
    # ShellExecuteW returns <= 32 on failure (e.g. UAC refused)
    if ctypes.windll.shell32.ShellExecuteW(
            None, "runas", cmd[0], subprocess.list2cmdline(cmd[1:]), cwd, 0) <= 32:
        raise RuntimeError("elevation refused or failed")


def _is_admin() -> bool:
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def install_pair(a: str, b: str) -> None:
    _require_setupc()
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
    _require_setupc()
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
    os.set_blocking(master, False)
    return _PtyMaster(master), slave


class _PtyMaster:
    def __init__(self, fd: int):
        self.fd = fd

    def write(self, data: bytes) -> None:
        try:
            os.write(self.fd, data)
        except BlockingIOError:  # Candle not attached: drop, like com0com EmuOverrun
            pass

    def read(self, n: int) -> bytes:
        import select
        if not select.select([self.fd], [], [], 0.05)[0]:
            return b""
        try:
            return os.read(self.fd, n)
        except BlockingIOError:
            return b""

    def close(self) -> None:
        os.close(self.fd)

