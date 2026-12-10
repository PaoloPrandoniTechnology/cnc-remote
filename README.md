# CNC Remote

Proxy tra Candle e una CNC GRBL: Candle continua a funzionare come sempre (tramite una porta COM virtuale) e in parallelo puoi fare il jog dal telefono, da una pagina web sulla rete locale.

## Avvio rapido (Windows)

1. `cnc-remote.exe --port COM3` (la porta della CNC).
2. Apri sul telefono l’URL stampato dal programma e inserisci il PIN mostrato.
3. In Candle seleziona la porta `COM20`.

Al primo avvio compare una sola richiesta UAC per installare la coppia di porte virtuali (COM20/COM21); dagli avvii successivi non viene più richiesta.

## Opzioni

| Opzione | Default | Descrizione |
|---|---|---|
| `--port` | - | porta seriale della CNC (senza, elenca le porte ed esce con codice 2) |
| `--baud` | 115200 | velocità seriale |
| `--http` | 8080 | porta HTTP della pagina web |
| `--pin` | casuale | PIN a 4 cifre |
| `--virtual` | COM20,COM21 | coppia com0com: lato Candle, lato daemon |
| `--link` | /tmp/cnc-remote | Linux: symlink del pty per Candle |
| `--install-driver A,B` | - | installa la coppia virtuale (usato internamente con UAC) |
| `--uninstall-driver` | - | rimuove TUTTE le coppie com0com presenti sul computer, non solo la nostra |

## Icona nella system tray

Mentre il programma è attivo compare un’icona nella system tray (tooltip «CNC Remote»). Il menu mostra URL e PIN, «Apri pagina» apre la pagina web e «Esci» chiude il programma (porte chiuse, come con Ctrl+C). La finestra della console resta aperta. Se la tray non è disponibile (es. Linux senza sessione grafica) il programma funziona comunque, senza icona.

## Firewall

Al primo avvio Windows Firewall chiede il permesso di rete: consenti l’accesso sulla rete **privata**.

## Linux

`python -m cnc_remote --port /dev/ttyUSB0` crea un pty e il link `/tmp/cnc-remote`: in Candle usa quel percorso come porta.

## Sicurezza

- Il jog dal telefono funziona solo quando GRBL è in stato Idle.
- Se il telefono si disconnette viene inviato subito il jog-cancel.
- Solo rete locale (LAN): non esporre la porta HTTP su Internet. Il PIN è l’unica protezione.

## Build

Servono i file firmati di com0com in `vendor/com0com/` (vedi `vendor/com0com/SOURCE.txt`).

```
uv venv; uv pip install --python .venv -e ".[dev]"
.\build.ps1            # Windows -> dist\cnc-remote.exe
.\build.ps1 -NoDriver  # senza com0com: l’exe non può installare il driver
./build.sh             # Linux
```

## Licenza

com0com è GPL-2.0: https://sourceforge.net/projects/com0com/ (il testo della GPL e un link al sorgente devono accompagnare ogni exe distribuito). `build.ps1` copia `SOURCE.txt` e i file di licenza presenti in `vendor/com0com` accanto a `dist\cnc-remote.exe`; senza file di licenza stampa un avviso.
