"""Finestra impostazioni mostrata quando l'exe parte senza argomenti (doppio clic)."""
import json
import os
from pathlib import Path

from serial.tools.list_ports import comports

FILE = Path(os.environ.get("APPDATA") or Path.home()) / "cnc-remote" / "settings.json"
DEFAULTS = {"port": "", "baud": "115200", "http": "80", "pin": "", "virtual": "COM20,COM21"}


def load() -> dict:
    try:
        s = {**DEFAULTS, **json.loads(FILE.read_text(encoding="utf-8"))}
        if s["http"] == "8080":  # old default: move to the standard web port
            s["http"] = "80"
        return s
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save(s: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(s), encoding="utf-8")


def to_argv(s: dict) -> list[str]:
    argv = ["--port", s["port"], "--baud", s["baud"], "--http", s["http"], "--virtual", s["virtual"]]
    return argv + (["--pin", s["pin"]] if s["pin"] else [])


def ask(check) -> list[str] | None:
    """Mostra la finestra; `check(argv)` ritorna un messaggio d'errore o None. None = annullato."""
    import tkinter as tk
    from tkinter import messagebox, ttk

    s = load()
    virtual = set(s["virtual"].split(","))
    ports = [p.device for p in comports() if p.device not in virtual]
    root = tk.Tk()
    root.title("CNC Remote - Impostazioni")
    root.resizable(False, False)
    fields = [("port", "Porta CNC", ports), ("baud", "Baud", ["115200", "250000", "57600", "9600"]),
              ("http", "Porta web", None), ("pin", "PIN (vuoto = casuale)", None),
              ("virtual", "Porte virtuali (Candle,demone)", None)]
    vars_ = {}
    for row, (key, label, values) in enumerate(fields):
        ttk.Label(root, text=label).grid(row=row, column=0, sticky="w", padx=8, pady=4)
        vars_[key] = tk.StringVar(value=s[key] or (ports[0] if key == "port" and ports else ""))
        w = ttk.Combobox(root, textvariable=vars_[key], values=values) if values is not None \
            else ttk.Entry(root, textvariable=vars_[key])
        w.grid(row=row, column=1, sticky="ew", padx=8, pady=4)
    result = []

    def start():
        new = {k: v.get().strip() for k, v in vars_.items()}
        err = "Scegli la porta della CNC." if not new["port"] else check(to_argv(new))
        if err:
            messagebox.showerror("CNC Remote", err, parent=root)
            return
        save(new)
        result.append(to_argv(new))
        root.destroy()

    bar = ttk.Frame(root)
    bar.grid(row=len(fields), column=0, columnspan=2, pady=8)
    ttk.Button(bar, text="Avvia", command=start).pack(side="left", padx=4)
    ttk.Button(bar, text="Annulla", command=root.destroy).pack(side="left", padx=4)
    root.bind("<Return>", lambda _: start())
    root.mainloop()
    return result[0] if result else None
