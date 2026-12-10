import logging
import threading
import webbrowser

log = logging.getLogger(__name__)


def make_icon_image():
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, 61, 61), fill=(30, 110, 200, 255))
    d.line((32, 12, 32, 52), fill="white", width=4)
    d.line((12, 32, 52, 32), fill="white", width=4)
    return img


def start_tray(title, info, on_quit, on_qr=None):
    """Show a tray icon in a daemon thread; None if unavailable (daemon keeps running)."""
    try:
        import pystray
        url = info.split()[0]

        def quit_(icon, item):
            on_quit()
            icon.stop()

        icon = pystray.Icon("cnc-remote", make_icon_image(), title, pystray.Menu(
            pystray.MenuItem(info, None, enabled=False),
            pystray.MenuItem("Mostra QR code", lambda icon, item: on_qr and on_qr(), visible=on_qr is not None),
            pystray.MenuItem("Apri pagina", lambda icon, item: webbrowser.open(url)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Esci", quit_)))
    except Exception as e:  # ImportError, or a backend that cannot initialise
        log.warning("icona tray non disponibile: %s", e)
        return None

    def run():
        try:
            icon.run()
        except Exception as e:  # e.g. no display
            log.warning("icona tray non disponibile: %s", e)

    threading.Thread(target=run, daemon=True).start()
    return icon
