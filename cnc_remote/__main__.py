import argparse
import asyncio
import ctypes
import traceback
import re
import secrets
import socket
import sys

import serial
from aiohttp import web
from serial.tools.list_ports import comports

from .bridge import Bridge
from .router import Router
from .qr import show_qr
from .tray import start_tray
from .virtual_port import firewall_open, install_pair, open_pty, pair_present, uninstall_pair
from .web import make_app


def parse_args(argv):
    p = argparse.ArgumentParser(prog="cnc_remote", description="Proxy Candle <-> GRBL con jog da telefono")
    p.add_argument("--port", help="porta seriale della CNC (es. COM3)")
    p.add_argument("--baud", type=int, default=115200)
    p.add_argument("--http", type=int, default=80)
    p.add_argument("--pin", help="PIN a 4 cifre (default: casuale)")
    p.add_argument("--virtual", default="COM20,COM21", help="coppia com0com: lato Candle,lato daemon")
    p.add_argument("--link", default="/tmp/cnc-remote", help="Linux: symlink del pty per Candle")
    p.add_argument("--install-driver", metavar="A,B")
    p.add_argument("--uninstall-driver", action="store_true")
    a = p.parse_args(argv)
    if a.pin is not None and not re.fullmatch(r"\d{4}", a.pin):
        p.error("--pin deve essere di 4 cifre")
    for opt in ("virtual", "install_driver"):
        names = (getattr(a, opt) or "").split(",")
        # these names reach an elevated setupc: strict whitelist
        if sys.platform == "win32" and getattr(a, opt) and (
                len(names) != 2 or names[0] == names[1] or not all(re.fullmatch(r"COM\d+", n) for n in names)):
            p.error(f"--{opt.replace('_', '-')}: servono due nomi COMn diversi, es. COM20,COM21")
    return a


def lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # UDP connect sends nothing
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def all_ips() -> list[str]:
    """Every IPv4 of this PC: the guessed one can be a VPN/VirtualBox adapter."""
    try:
        ips = {i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        return []
    return sorted(ip for ip in ips if not ip.startswith(("127.", "169.254.")))


async def serve(bridge, router, pin, http):
    runner = web.AppRunner(make_app(bridge, router, pin))
    await runner.setup()
    try:
        await web.TCPSite(runner, "0.0.0.0", http).start()
        await bridge.run()
    finally:
        await runner.cleanup()


async def run(bridge, router, pin, http, info):
    loop, task = asyncio.get_running_loop(), asyncio.current_task()
    def qr():  # PIN in the #fragment: the phone logs in by itself, and it is never sent to the server
        show_qr(f"{info.split()[0]}/#pin={pin}", f"Inquadra con il telefono (stessa Wi-Fi)\n{info}")
    qr()
    # tray menu runs in its own thread: cancel the main task from there
    icon = start_tray("CNC Remote", info, lambda: loop.call_soon_threadsafe(task.cancel), qr)
    try:
        await serve(bridge, router, pin, http)
    finally:
        if icon:
            icon.stop()


def show_error(msg: str) -> None:
    """Print and, on Windows, show a message box: a double-clicked console closes before it can be read."""
    print(f"Errore: {msg}")
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, msg, "CNC Remote - errore", 0x10 | 0x40000)  # ICONERROR | TOPMOST


def check_args(argv) -> str | None:
    try:
        parse_args(argv)
    except SystemExit:
        return "Valori non validi: PIN di 4 cifre, porte virtuali tipo COM20,COM21, numeri per baud e porta web."
    return None


def main(argv=None) -> int:
    try:
        return _main(argv)
    except Exception as e:  # last resort: never close silently
        traceback.print_exc()
        show_error(f"Errore imprevisto: {e}")
        return 1


def _main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:  # double-click: ask settings in a window
        from .settings_ui import ask
        argv = ask(check_args)
        if argv is None:
            return 0
    a = parse_args(argv)
    if a.install_driver:
        install_pair(*a.install_driver.split(","))
        return 0
    if a.uninstall_driver:
        uninstall_pair()
        return 0
    if not a.port:
        virt = set(a.virtual.split(","))
        print("Porte seriali disponibili (usa --port <porta>):")
        for p in comports():
            if p.device not in virt:
                print(f"  {p.device}  {p.description}")
        return 2
    opened = []
    try:
        if sys.platform == "win32":
            cand, daemon = a.virtual.split(",")
            if not pair_present(cand, daemon):
                print(f"Creo le porte virtuali {cand}/{daemon}: conferma le richieste di Windows...")
                install_pair(cand, daemon)
            candle_side = serial.Serial(daemon, a.baud, timeout=0.05, write_timeout=0.5)
            where = cand
        else:
            candle_side, slave = open_pty(a.link)  # slave stays referenced for the process lifetime
            where = a.link
        opened.append(candle_side)
        grbl = serial.Serial(a.port, a.baud, timeout=0.05, write_timeout=0.5)
        opened.append(grbl)
    except (serial.SerialException, OSError, RuntimeError) as e:
        show_error(f"Impossibile avviare: {e}\n\nControlla la porta della CNC ({a.port}) "
                   f"e le porte virtuali ({a.virtual}).")
        for f in opened:
            f.close()
        return 1
    pin = a.pin or f"{secrets.randbelow(10000):04d}"
    port = "" if a.http == 80 else f":{a.http}"  # 80 is implied in http:// addresses
    info = f"http://{lan_ip()}{port}  PIN {pin}"
    print(f"Apri sul telefono: {info}")
    others = [ip for ip in all_ips() if ip != lan_ip()]
    if others:
        print("Se non si apre, prova: " + "  ".join(f"http://{ip}{port}" for ip in others))
    print(f"In Candle usa la porta: {where}")
    if sys.platform == "win32":
        try:
            warning = firewall_open(a.http)
        except RuntimeError as e:  # not fatal: the PC itself can still use the page
            warning = (f"{e}\n\nIl telefono non riuscirà a collegarsi finché la porta {a.http} "
                       "non è consentita nel firewall.")
        if warning:
            show_error(warning)
    router = Router()
    try:
        asyncio.run(run(Bridge(grbl, candle_side, router), router, pin, a.http, info))
    except OSError as e:  # HTTP bind failed
        show_error(f"porta HTTP {a.http} occupata o non disponibile: {e}")
        return 1
    except (KeyboardInterrupt, asyncio.CancelledError):  # Ctrl+C or tray "Esci"
        pass
    finally:
        for f in opened:
            f.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
