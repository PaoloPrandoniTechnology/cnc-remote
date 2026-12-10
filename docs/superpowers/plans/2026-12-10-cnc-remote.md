# CNC Remote Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Demone a file singolo che fa da proxy tra Candle e una CNC GRBL e offre jog da telefono via web.

**Architecture:** Il demone possiede la COM fisica; Candle parla con una porta virtuale (com0com su Windows, pty su Linux). Un `Router` puro (senza I/O) decide dove va ogni byte e instrada ogni `ok`/`error` al mittente della riga. aiohttp serve pagina mobile + WebSocket protetto da PIN.

**Tech Stack:** Python 3.12, pyserial 3.5, aiohttp 3.x, pytest, PyInstaller 6.x.

**Spec:** `docs/superpowers/specs/2026-12-10-cnc-remote-design.md`

## Global Constraints

- Baud di default 115200.
- Porte virtuali di default `COM20` (Candle) ↔ `COM21` (demone); Linux symlink `/tmp/cnc-remote`.
- Byte realtime GRBL: `?` `!` `~` `0x18` e l'intervallo `0x80`–`0xFF` (include `0x85` jog cancel) — mai accodati.
- Jog solo con stato `Idle` o `Jog` e nessuna riga di Candle in coda.
- PIN 4 cifre, obbligatorio su `/ws`.
- Solo dipendenze: `pyserial`, `aiohttp` (runtime); `pytest`, `pyinstaller` (dev).
- com0com: includere `LICENSE` GPL e link ai sorgenti nel pacchetto.

## Review Focus

1. Candle termina le righe con `\r` (non `\n`): ogni `\r`, `\n` o `\r\n` conta come **una** riga → test in Task 1.
2. Jog dal telefono mentre Candle ha righe in attesa (`$$`, G-code a macchina Idle) → rifiutato → test in Task 2.
3. Soft reset (`0x18`) o banner `Grbl` a metà coda → coda svuotata, nessun `ok` mal instradato → test in Task 1.
4. Candle chiude e riapre la porta virtuale → il demone non muore (Linux: tenere aperto lo slave della pty) → test in Task 3.
5. Telefono si disconnette durante un jog → il demone invia `0x85` → test in Task 5.

---

### Task 0: Spike driver com0com su Windows 11 (manuale, PRIMA di tutto)

Nessun codice. Scopo: verificare che il driver firmato si carichi sul PC dell'utente.

- [ ] **Step 1:** L'utente scarica `com0com-2.2.2.0-x64-fre-signed.zip` da SourceForge (progetto com0com) ed estrae in `vendor/com0com/`.
- [ ] **Step 2:** Da prompt amministratore, in `vendor/com0com/`: `setupc.exe --silent install PortName=COM20 PortName=COM21`
- [ ] **Step 3:** Verifica: `python -c "import serial.tools.list_ports as l; print([p.device for p in l.comports()])"` → contiene `COM20` e `COM21`; Gestione dispositivi senza triangolo giallo.
- [ ] **Step 4:** Se bloccato (Secure Boot/HVCI): fermarsi e riportare all'utente. Il resto del piano dipende da questo esito.
- [ ] **Step 5:** Disinstallare: `setupc.exe --silent uninstall` (servirà provare l'installazione automatica in Task 4).

### Task 1: Router (cuore del proxy)

**Files:**
- Create: `pyproject.toml`, `cnc_remote/__init__.py`, `cnc_remote/router.py`
- Test: `tests/test_router.py`

**Interfaces:**
- Produces:
  - `class Router` in `cnc_remote/router.py`
  - `Router.to_grbl(source: str, data: bytes) -> bytes` — `source` ∈ `{"candle","phone"}`; ritorna i byte da scrivere subito su GRBL (realtime immediati, righe solo quando complete, terminatore normalizzato a `\n`).
  - `Router.from_grbl(data: bytes) -> list[tuple[str, bytes]]` — `(dest, riga_con_\r\n)`, `dest` ∈ `{"candle","phone","all"}`.
  - `Router.pending(source: str) -> int`
  - `Router.state: str` — prima parola dell'ultimo report `<...>` (es. `"Idle"`, `"Run"`, `"Hold:0"`), `""` all'inizio.

- [ ] **Step 1: Setup** — `git init`; `pyproject.toml` con dipendenze sopra; `python -m venv .venv` e `pip install -e .[dev]`.
- [ ] **Step 2: Test che falliscono**

```python
from cnc_remote.router import Router

def test_ok_goes_to_sender_in_fifo_order():
    r = Router()
    assert r.to_grbl("candle", b"G0 X1\r") == b"G0 X1\n"
    r.to_grbl("phone", b"$J=G91 X1 F100\n")
    assert r.from_grbl(b"ok\r\nok\r\n") == [("candle", b"ok\r\n"), ("phone", b"ok\r\n")]

def test_crlf_is_one_line_and_partial_lines_wait():
    r = Router()
    assert r.to_grbl("candle", b"G0") == b""
    assert r.to_grbl("candle", b" X1\r\n") == b"G0 X1\n"
    assert r.pending("candle") == 1

def test_realtime_passes_immediately_and_is_not_queued():
    r = Router()
    assert r.to_grbl("candle", b"G0?") == b"?"
    assert r.to_grbl("phone", b"\x85") == b"\x85"
    assert r.pending("candle") == 0 and r.pending("phone") == 0

def test_status_and_messages_go_to_all_and_update_state():
    r = Router()
    out = r.from_grbl(b"<Idle|MPos:0.000,0.000,0.000>\r\n[MSG:Caution]\r\n")
    assert [d for d, _ in out] == ["all", "all"]
    assert r.state == "Idle"

def test_error_routes_like_ok():
    r = Router(); r.to_grbl("phone", b"$J=bad\n")
    assert r.from_grbl(b"error:15\r\n") == [("phone", b"error:15\r\n")]

def test_reset_and_banner_clear_queue():
    r = Router(); r.to_grbl("candle", b"G0 X1\n"); r.to_grbl("candle", b"\x18")
    assert r.pending("candle") == 0
    r.to_grbl("candle", b"G0 X1\n"); r.from_grbl(b"Grbl 1.1h ['$' for help]\r\n")
    assert r.pending("candle") == 0

def test_ok_split_across_reads():
    r = Router(); r.to_grbl("candle", b"G0\n")
    assert r.from_grbl(b"o") == []
    assert r.from_grbl(b"k\r\n") == [("candle", b"ok\r\n")]

def test_unexpected_ok_goes_to_candle():
    assert Router().from_grbl(b"ok\r\n") == [("candle", b"ok\r\n")]
```

- [ ] **Step 3:** `pytest tests/test_router.py -v` → FAIL (modulo inesistente).
- [ ] **Step 4: Implementa `Router`** — un buffer in ingresso per sorgente e uno per GRBL; `collections.deque` di sorgenti; `\r\n` = un terminatore (ricordare se l'ultimo byte era `\r` per ignorare il `\n` successivo). Un `ok` senza coda va a `"candle"` (Candle è il proprietario storico della macchina).
- [ ] **Step 5:** `pytest -v` → PASS.
- [ ] **Step 6:** Commit `feat: router del proxy`.

### Task 2: Jog e policy

**Files:**
- Create: `cnc_remote/jog.py`
- Test: `tests/test_jog.py`

**Interfaces:**
- Consumes: `Router.state`, `Router.pending`
- Produces:
  - `build_jog(x: int, y: int, z: int, step: float, feed: float) -> bytes` — direzioni in `{-1,0,1}`; solleva `ValueError` se tutte zero, `step` non in `(0, 100]`, `feed` non in `[1, 10000]`.
  - `jog_allowed(router: Router) -> bool`
  - `REALTIME: dict[str, bytes] = {"hold": b"!", "resume": b"~", "cancel": b"\x85"}`

- [ ] **Step 1: Test**

```python
import pytest
from cnc_remote.jog import build_jog, jog_allowed
from cnc_remote.router import Router

def test_build_jog():
    assert build_jog(1, 0, -1, 0.1, 500) == b"$J=G91 G21 X0.100 Z-0.100 F500\n"

@pytest.mark.parametrize("args", [(0,0,0,1,100), (1,0,0,0,100), (1,0,0,101,100), (1,0,0,1,0), (2,0,0,1,100)])
def test_build_jog_rejects(args):
    with pytest.raises(ValueError): build_jog(*args)

def test_jog_allowed_only_idle_and_candle_queue_empty():
    r = Router(); assert not jog_allowed(r)          # stato sconosciuto
    r.from_grbl(b"<Idle|MPos:0,0,0>\r\n"); assert jog_allowed(r)
    r.to_grbl("candle", b"$$\r"); assert not jog_allowed(r)
    r.from_grbl(b"ok\r\n<Run|MPos:0,0,0>\r\n"); assert not jog_allowed(r)
    r.from_grbl(b"<Jog|MPos:0,0,0>\r\n"); assert jog_allowed(r)
```

- [ ] **Step 2:** `pytest tests/test_jog.py -v` → FAIL.
- [ ] **Step 3:** Implementa.
- [ ] **Step 4:** `pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: jog e policy`.

### Task 3: Bridge seriale (I/O)

**Files:**
- Create: `cnc_remote/bridge.py`
- Test: `tests/test_bridge.py`

**Interfaces:**
- Consumes: `Router`
- Produces: `class Bridge(grbl, candle, router)` dove `grbl`/`candle` hanno `.read(n) -> bytes` e `.write(b)`.
  - `async Bridge.run() -> None` — avvia 2 thread lettori (`grbl`, `candle`) che consegnano al loop con `loop.call_soon_threadsafe`.
  - `Bridge.send_phone(data: bytes) -> None`
  - `Bridge.listeners: list[Callable[[bytes], None]]` — chiamati con ogni riga destinata a `"phone"` o `"all"`.
  - `Bridge.last_candle_status: float` — `time.monotonic()` dell'ultimo `?` da Candle.
  - Polling: task asyncio che invia `?` ogni 0.25 s se `monotonic() - last_candle_status > 0.5`.

- [ ] **Step 1: Test** con due finti endpoint (`FakePort` con `queue.Queue` in lettura e `bytearray` in scrittura):
  - `test_candle_line_reaches_grbl_and_ok_returns_to_candle_only`
  - `test_phone_line_ok_goes_to_listener_not_candle`
  - `test_candle_read_error_does_not_stop_bridge` — `FakePort.read` solleva `OSError` una volta, poi i dati successivi arrivano comunque a GRBL (Review Focus 4).
  - `test_polls_status_when_candle_silent` — dopo 0.6 s GRBL ha ricevuto `?`.
- [ ] **Step 2:** `pytest tests/test_bridge.py -v` → FAIL.
- [ ] **Step 3:** Implementa; sul lato Candle un `OSError`/`SerialException` → log, `sleep(0.5)`, riprova (non chiudere il bridge).
- [ ] **Step 4:** `pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: bridge seriale`.

### Task 4: Porta virtuale

**Files:**
- Create: `cnc_remote/virtual_port.py`, `vendor/com0com/` (file del Task 0 + `LICENSE`, `SOURCE.txt` con URL sorgenti)
- Test: `tests/test_virtual_port.py`

**Interfaces:**
- Produces:
  - `pair_present(a: str, b: str) -> bool` — via `serial.tools.list_ports.comports()`.
  - `install_pair(a: str, b: str) -> None` — esegue `setupc.exe --silent install PortName=a PortName=b` con `cwd` = `vendor_dir()`; se non admin (`ctypes.windll.shell32.IsUserAnAdmin()`), rilancia `sys.executable` con argomenti `--install-driver a,b` via `ShellExecuteW(None, "runas", ...)` e attende che `pair_present` diventi vero (timeout 60 s, poi `RuntimeError`).
  - `uninstall_pair() -> None` — `setupc.exe --silent uninstall`, stessa elevazione.
  - `vendor_dir() -> Path` — `Path(sys._MEIPASS)/"com0com"` se frozen, altrimenti `vendor/com0com`.
  - `open_pty(link: str) -> tuple[BinaryIO, int]` (solo Linux) — `os.openpty()`, `tty.setraw` sullo slave, symlink `link` → `os.ttyname(slave)` (sostituisce symlink esistente); ritorna master come file unbuffered e lo slave fd **tenuto aperto** (Review Focus 4).

- [ ] **Step 1: Test** — `test_pair_present` con `comports` monkeypatchato; `test_open_pty_roundtrip` (skip su Windows): scrivere sullo slave via symlink, leggere dal master; chiudere e riaprire il symlink, il master legge ancora.
- [ ] **Step 2:** `pytest tests/test_virtual_port.py -v` → FAIL.
- [ ] **Step 3:** Implementa.
- [ ] **Step 4:** `pytest -v` → PASS. Manuale su Windows: `python -m cnc_remote.virtual_port install` → prompt UAC → `COM20`/`COM21` presenti.
- [ ] **Step 5:** Commit `feat: porta virtuale com0com/pty`.

### Task 5: Server web e pagina mobile

**Files:**
- Create: `cnc_remote/web.py`, `cnc_remote/static/index.html`
- Test: `tests/test_web.py` (con `aiohttp.test_utils` / `pytest-aiohttp`, aggiungere a dev deps)

**Interfaces:**
- Consumes: `Bridge.send_phone`, `Bridge.listeners`, `Router`, `build_jog`, `jog_allowed`, `REALTIME`
- Produces: `make_app(bridge: Bridge, router: Router, pin: str) -> web.Application` — `GET /` → `index.html`; `GET /ws?pin=XXXX`.
  - In ingresso: `{"jog":{"x":1,"y":0,"z":0,"step":1,"feed":1000}}`, `{"rt":"hold"|"resume"|"cancel"}`
  - In uscita: `{"status":"<...>"}` per righe che iniziano con `<`, `{"line":"..."}` per le altre, `{"error":"..."}` per jog rifiutato/JSON invalido.

- [ ] **Step 1: Test**
  - `test_wrong_pin_rejected` → status 403.
  - `test_jog_sent_when_idle` → dopo `router.from_grbl(b"<Idle|...>\r\n")`, il fake bridge riceve `b"$J=G91 G21 X1.000 F1000\n"`.
  - `test_jog_refused_when_running` → riceve `{"error": ...}`, nulla inviato.
  - `test_rt_hold_always_sent` anche con stato `Run`.
  - `test_disconnect_during_jog_sends_cancel` → stato `Jog`, chiusura ws → inviato `b"\x85"` (Review Focus 5).
  - `test_bad_json_returns_error_and_keeps_socket`.
- [ ] **Step 2:** `pytest tests/test_web.py -v` → FAIL.
- [ ] **Step 3:** Implementa `web.py`; `index.html` HTML+JS senza framework: riga stato/posizione, griglia X±/Y±/Z±, selettore passo 0.1/1/10, slider feed, pulsanti Pausa/Riprendi/Stop; PIN chiesto al primo accesso e salvato in `localStorage`; pulsanti ≥48 px, etichette leggibili.
- [ ] **Step 4:** `pytest -v` → PASS.
- [ ] **Step 5:** Commit `feat: server web e UI mobile`.

### Task 6: CLI e avvio

**Files:**
- Create: `cnc_remote/__main__.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: tutto quanto sopra.
- Produces: `parse_args(argv: list[str]) -> argparse.Namespace` con `--port`, `--baud 115200`, `--http 8080`, `--pin`, `--virtual COM20,COM21`, `--link /tmp/cnc-remote`, `--install-driver A,B`, `--uninstall-driver`; `main(argv) -> int`.
  - Senza `--port`: stampa le porte (escluse le virtuali) e termina con codice 2.
  - PIN casuale `f"{secrets.randbelow(10000):04d}"` se assente; stampa `http://<ip-lan>:8080  PIN 1234` e quale porta aprire in Candle.

- [ ] **Step 1: Test** — default di `parse_args`; `--virtual` malformato → `SystemExit`; `main([])` con `comports` finto → ritorna 2 e stampa la lista.
- [ ] **Step 2:** `pytest tests/test_cli.py -v` → FAIL.
- [ ] **Step 3:** Implementa.
- [ ] **Step 4:** `pytest -v` → PASS. Manuale: `python -m cnc_remote --port COM3` con CNC reale, Candle su `COM20`, jog dal telefono.
- [ ] **Step 5:** Commit `feat: cli`.

### Task 7: Packaging

**Files:**
- Create: `build.ps1`, `build.sh`, `README.md`

- [ ] **Step 1:** `build.ps1`: `pyinstaller --onefile --name cnc-remote --add-data "cnc_remote/static;cnc_remote/static" --add-data "vendor/com0com;com0com" cnc_remote/__main__.py`
- [ ] **Step 2:** `build.sh`: idem con separatore `:` e senza com0com.
- [ ] **Step 3:** Verifica su Windows pulito (com0com disinstallato): `dist\cnc-remote.exe --port COM3` → UAC una volta → Candle si connette a `COM20`, jog dal telefono funziona; secondo avvio senza UAC.
- [ ] **Step 4:** `README.md`: uso, primo avvio UAC, `--uninstall-driver`, licenza GPL com0com.
- [ ] **Step 5:** Commit `build: eseguibile unico`.

### Task 8: Icona nella system tray (richiesta utente 2026-12-10)

Mentre il demone è attivo compare un'icona nella system tray; dal suo menu si può chiudere l'applicazione.

**Files:**
- Create: `cnc_remote/tray.py`
- Modify: `cnc_remote/__main__.py`, `pyproject.toml`, `build.ps1`, `build.sh`, `README.md`
- Test: `tests/test_tray.py`

**Interfaces:**
- Consumes: `main()` in `__main__.py` (asyncio.run di web + bridge).
- Produces:
  - `make_icon_image() -> PIL.Image.Image` — 64×64 disegnata a runtime con Pillow (nessun file di asset).
  - `start_tray(title: str, info: str, on_quit: Callable[[], None]) -> object | None` — crea `pystray.Icon("cnc-remote", make_icon_image(), title, menu)`; menu: voce disabilitata con `info` (es. `http://192.168.1.10:8080  PIN 1234`), voce `Apri pagina` (apre l'URL con `webbrowser.open`), separatore, `Esci` → `on_quit()` poi `icon.stop()`. Avvia `icon.run` in un thread daemon. Se pystray/Pillow non sono importabili o il backend fallisce (es. Linux senza sessione grafica) logga un warning e ritorna `None`: il demone continua senza icona.
  - In `main`: `on_quit` = `loop.call_soon_threadsafe(main_task.cancel)`; uscita dall'icona → stesso percorso pulito di Ctrl+C (porte chiuse, return 0); alla chiusura per altre cause, `icon.stop()`.

- [ ] **Step 1: Test** — `test_make_icon_image_size` (64×64, modo RGBA); `test_start_tray_returns_none_when_pystray_missing` (monkeypatch import → `None`, nessuna eccezione); `test_quit_menu_calls_on_quit` (pystray.Icon finto: invocare la voce `Esci` chiama `on_quit` e `stop`); `test_main_quits_cleanly_via_tray` (con bridge/web/serial finti: `on_quit` cancella il task e `main` ritorna 0).
- [ ] **Step 2:** `pytest tests/test_tray.py -v` → FAIL.
- [ ] **Step 3:** Implementa; aggiungi `pystray>=0.19`, `Pillow>=10` alle dipendenze runtime; in `build.ps1`/`build.sh` aggiungi `--hidden-import pystray._win32` (Windows) / `pystray._xorg` e `pystray._appindicator` (Linux).
- [ ] **Step 4:** `pytest -v` → PASS; ricostruisci l'exe e verifica che parta (`--help`).
- [ ] **Step 5:** README: sezione icona tray. Commit `feat: icona system tray`.
