import ctypes
import os
import platform
import sys
import tempfile
import time
from pathlib import Path

from serial.tools.list_ports import comports

PAIR_WAIT = 30  # seconds for Windows to publish the new ports after setupc succeeded
SETUPC_TIMEOUT = 600  # the user may sit on the UAC / driver-trust dialogs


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
    if platform.machine().upper() not in ("AMD64", "X86_64"):
        raise RuntimeError(f"Il driver com0com incluso funziona solo su Windows 64 bit (x64); "
                           f"questo PC è {platform.machine()}.")
    exe = vendor_dir() / "setupc.exe"
    if not exe.exists():  # checked before any UAC prompt
        raise FileNotFoundError(f"{exe} mancante: driver com0com non incluso in questa build (copia i file in vendor/com0com)")
    return exe


def _run_elevated(exe: Path, args: list[str]) -> int:
    """Run exe as administrator (UAC prompt), wait for it, return its exit code."""
    import subprocess
    from ctypes import wintypes

    class SEI(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
                    ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                    ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                    ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    sei = SEI(cbSize=ctypes.sizeof(SEI), fMask=0x40 | 0x100,  # NOCLOSEPROCESS | NOASYNC
              lpVerb="runas", lpFile=str(exe), lpParameters=subprocess.list2cmdline(args),
              lpDirectory=str(exe.parent), nShow=0)
    if not shell32.ShellExecuteExW(ctypes.byref(sei)):
        err = ctypes.get_last_error()
        if err == 1223:  # ERROR_CANCELLED
            raise RuntimeError("Richiesta di amministratore annullata: senza il permesso non posso creare le porte virtuali.")
        raise RuntimeError(f"Impossibile avviare {exe.name} come amministratore (errore Windows {err}).")
    try:
        if kernel32.WaitForSingleObject(sei.hProcess, SETUPC_TIMEOUT * 1000) != 0:
            raise RuntimeError(f"{exe.name} non ha finito entro {SETUPC_TIMEOUT} s.")
        code = wintypes.DWORD()
        kernel32.GetExitCodeProcess(sei.hProcess, ctypes.byref(code))
        return code.value
    finally:
        kernel32.CloseHandle(sei.hProcess)


FIREWALL_PS = r"""
$e = '{exe}'; $p = '{port}'
function blocking($r) {{ if (-not $r) {{ return }}; $r | Get-NetFirewallRule | ? {{ $_.Action -eq 'Block' -and $_.Direction -eq 'Inbound' -and $_.Enabled -eq 'True' }} }}
$exe = if ($e) {{ @(blocking (Get-NetFirewallApplicationFilter -Program $e -EA 0)).Count }} else {{ 0 }}
$port = @(blocking (Get-NetFirewallPortFilter -Protocol TCP -EA 0 | ? {{ $_.LocalPort -contains $p }})).Count
$shield = @(Get-NetFirewallProfile | ? {{ $_.Enabled -eq 'True' -and $_.AllowInboundRules -eq 'False' }}).Count
"$exe $port $shield"
@(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName FirewallProduct -EA 0).displayName -join ', '
"""


def firewall_status(name: str, exe: str | None, port: int) -> dict:
    """What could stop other devices reaching the web port; all readable without admin."""
    import subprocess
    rule = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={name}"],
                          capture_output=True, creationflags=0x08000000).returncode == 0  # NO_WINDOW
    r = subprocess.run(["powershell", "-NoProfile", "-Command", FIREWALL_PS.format(exe=(exe or "").replace("'", "''"), port=port)],
                       capture_output=True, text=True, creationflags=0x08000000)
    lines = (r.stdout or "").splitlines() + ["", ""]
    try:
        exe_blocks, port_blocks, shield = (int(x) for x in lines[0].split())
    except ValueError:  # PowerShell unavailable: rely on the rule check alone
        exe_blocks = port_blocks = shield = 0
    other = lines[1].strip()  # names of third-party firewalls, if any
    return {"rule": rule, "exe_blocks": exe_blocks, "port_blocks": port_blocks,
            "shield": shield, "other_firewall": other}


def firewall_open(port: int) -> str | None:
    """Unblock everything Windows Firewall does to the web port, in one UAC prompt.

    Returns a warning for what cannot be fixed from here (a third-party firewall), else None."""
    name = f"CNC Remote web {port}"
    exe = sys.executable if getattr(sys, "frozen", False) else None  # never open python.exe itself
    st = firewall_status(name, exe, port)
    if st["rule"] and not (st["exe_blocks"] or st["port_blocks"] or st["shield"]):
        return _other_firewall_warning(st, port)
    fw = "netsh advfirewall firewall"
    lines = ["@echo off",
             f'{fw} delete rule name="CNC Remote {port}" >nul',  # old private-only rule
             f'{fw} delete rule name="{name}" >nul']
    if st["port_blocks"]:  # Block rules on our port beat any Allow
        lines.append(f"{fw} delete rule name=all dir=in protocol=tcp localport={port} >nul")
    if st["shield"]:  # "Block all incoming connections" ignores every Allow rule
        lines.append("netsh advfirewall set allprofiles firewallpolicy blockinbound,allowoutbound >nul")
    if exe:  # removes Block rules left by "Cancel" on Windows' popup, and stops the popup
        lines += [f'{fw} delete rule name=all dir=in program="{exe}" >nul',
                  f'{fw} add rule name="{name}" dir=in action=allow program="{exe}" profile=any >nul']
    lines += [f'{fw} add rule name="{name}" dir=in action=allow protocol=TCP localport={port} profile=any',
              "exit /b %errorlevel%"]
    script = Path(tempfile.gettempdir()) / f"cnc-remote-firewall-{os.getpid()}.cmd"
    script.write_text("\n".join(lines) + "\n", encoding="mbcs" if os.name == "nt" else "utf-8")
    try:
        cmd = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "cmd.exe"
        if _run_elevated(cmd, ["/c", str(script)]):
            raise RuntimeError(f"Non sono riuscito ad aprire la porta {port} nel firewall di Windows.")
    finally:
        script.unlink(missing_ok=True)
    return _other_firewall_warning(st, port)


def _other_firewall_warning(st: dict, port: int) -> str | None:
    if not st["other_firewall"]:
        return None
    return (f"Sul PC c'è anche il firewall di: {st['other_firewall']}.\n\n"
            f"Il programma non può modificarlo da solo. Se il telefono non apre la pagina, apri {st['other_firewall']} "
            f"e consenti cnc-remote.exe (oppure la porta TCP {port} in ingresso).")


def _setupc(*args: str) -> str:
    """Run com0com setupc elevated (its manifest requires admin anyway); return its output."""
    exe = _require_setupc()
    out = Path(tempfile.gettempdir()) / f"cnc-remote-setupc-{os.getpid()}.log"
    out.unlink(missing_ok=True)
    code = _run_elevated(exe, ["--output", str(out), *args])
    try:
        text = out.read_text(errors="replace").strip()
        out.unlink()
    except OSError:
        text = "(nessun output da setupc)"
    if code:
        raise RuntimeError(f"Installazione delle porte virtuali non riuscita (setupc codice {code}).\n\n{text}")
    return text


def install_pair(a: str, b: str) -> None:
    # no --silent: Windows may need to ask the user to trust the driver publisher
    # EmuOverrun: writes to the Candle side while Candle is closed are dropped, not blocked
    _setupc("--wait", "60", "install", f"PortName={a},EmuOverrun=yes", f"PortName={b},EmuOverrun=yes")
    deadline = time.monotonic() + PAIR_WAIT
    while not pair_present(a, b):
        if time.monotonic() > deadline:
            raise RuntimeError(
                f"Il driver è stato installato ma le porte {a}/{b} non sono comparse.\n"
                "Probabilmente Windows ha bloccato il driver com0com: apri Gestione dispositivi e controlla "
                "\"com0com - serial port emulators\". Se c'è un errore di firma o di \"Integrità della memoria\" "
                "(Sicurezza di Windows > Sicurezza dispositivi > Isolamento core), disattivala e riavvia il PC.")
        time.sleep(0.5)


def uninstall_pair() -> None:
    _setupc("--silent", "uninstall")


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

