# CNC Remote

Proxy tra Candle e una CNC GRBL: Candle continua a funzionare come sempre (tramite una porta COM virtuale) e in parallelo puoi fare il jog dal telefono, da una pagina web sulla rete locale.

## Avvio rapido (Windows)

1. `cnc-remote.exe --port COM3` (la porta della CNC).
2. Apri sul telefono l'URL stampato dal programma e inserisci il PIN mostrato.
3. In Candle seleziona la porta `COM20`.

Al primo avvio compare una sola richiesta UAC per installare la coppia di porte virtuali (COM20/COM21); dai avvii successivi non viene piu' richiesta.

## Opzioni

| Opzione | Default | Descrizione |
|---|---|---|
| `--port` | - | porta seriale della CNC (senza, elenca le porte ed esce con codice 2) |
| `--baud` | 115200 | velocita' seriale |
| `--http` | 8080 | porta HTTP della pagina web |
| `--pin` | casuale | PIN a 4 cifre |
| `--virtual` | COM20,COM21 | coppia com0com: lato Candle, lato daemon |
| `--link` | /tmp/cnc-remote | Linux: symlink del pty per Candle |
| `--install-driver A,B` | - | installa la coppia virtuale (usato internamente con UAC) |
| `--uninstall-driver` | - | rimuove la coppia virtuale |

## Linux

`python -m cnc_remote --port /dev/ttyUSB0` crea un pty e il link `/tmp/cnc-remote`: in Candle usa quel percorso come porta.

## Sicurezza

- Il jog dal telefono funziona solo quando GRBL e' in stato Idle.
- Se il telefono si disconnette viene inviato subito il jog-cancel.
- Solo rete locale (LAN): non esporre la porta HTTP su Internet. Il PIN e' l'unica protezione.

## Build

Servono i file firmati di com0com in `vendor/com0com/` (vedi `vendor/com0com/SOURCE.txt`).

```
uv venv; uv pip install --python .venv -e ".[dev]"
.\build.ps1            # Windows -> dist\cnc-remote.exe
.\build.ps1 -NoDriver  # senza com0com: l'exe non puo' installare il driver
./build.sh             # Linux
```

## Licenza

com0com e' GPL-2.0: https://sourceforge.net/projects/com0com/ (il sorgente e la licenza vanno distribuiti insieme ai binari inclusi nell'exe).
