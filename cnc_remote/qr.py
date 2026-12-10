import base64
import io
import logging
import threading

import segno

log = logging.getLogger(__name__)


def qr_png(url: str) -> str:
    """QR code of url as base64 PNG (the format tkinter.PhotoImage accepts)."""
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="png", scale=8, border=3)
    return base64.b64encode(buf.getvalue()).decode()


def show_qr(url: str, text: str) -> None:
    """Show the QR window in its own thread so the daemon keeps running."""
    def run():
        try:
            import tkinter as tk
            root = tk.Tk()
            root.title("CNC Remote - inquadra con il telefono")
            root.attributes("-topmost", True)
            img = tk.PhotoImage(data=qr_png(url))
            tk.Label(root, image=img).pack(padx=10, pady=10)
            tk.Label(root, text=text, font=("Segoe UI", 11), justify="center").pack(padx=10)
            tk.Button(root, text="Chiudi", width=12, command=root.destroy).pack(pady=10)
            root.mainloop()
        except Exception as e:  # no display: the address is still printed in the console
            log.warning("finestra QR non disponibile: %s", e)
    threading.Thread(target=run, daemon=True).start()
