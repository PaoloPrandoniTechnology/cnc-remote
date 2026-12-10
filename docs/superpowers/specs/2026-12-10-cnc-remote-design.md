# CNC Remote — Design

Data: 2026-12-10 · Stato: approvato dall'utente

## Intento

Comandare il jog di una CNC GRBL (USB, 115200 baud) dal telefono via web, **mentre Candle resta
collegato e funzionante** sulla stessa macchina. Un unico eseguibile, Windows (principale) e Linux.

## Obiettivi

- Candle non si accorge di nulla: apre una porta COM virtuale e lavora come sempre.
- Telefono: jog X±/Y±/Z±, passo 0.1/1/10 mm, feed regolabile, stato macchina in tempo reale,
  pausa (`!`), ripresa (`~`), stop jog (`0x85`).
- Un solo file eseguibile; al primo avvio su Windows installa da sé la coppia di porte virtuali.

## Non-obiettivi

- Streaming di G-code dal telefono, visualizzazione percorsi, editor, macro.
- Accesso da Internet (solo LAN).
- Supporto a controller non-GRBL.

## Anti-obiettivi (fallimento anche se "funziona")

- Candle perde il conteggio `ok` (character-counting) → job bloccato o corrotto.
- Il telefono riesce a far muovere la macchina durante un job.
- Chiunque sulla Wi-Fi può muovere la macchina.

## Vincoli

- Windows: una COM fisica è apribile da un solo processo → il demone la possiede.
- Candle parla solo seriale (nessun TCP).
- Installare un driver richiede UAC una volta: inevitabile.
- com0com è GPL: includere licenza + link ai sorgenti.
- La firma di com0com (2012) potrebbe essere rifiutata con Secure Boot + HVCI su Windows 11:
  **va verificata per prima**, prima di scrivere il resto.

## Approcci considerati

| | Approccio | Pro | Contro |
|---|---|---|---|
| A | com0com installato a mano + demone | semplice | passo manuale |
| B | demone prende la porta solo a Candle chiuso | zero driver | niente uso simultaneo |
| **C (scelto)** | com0com **incorporato** nel demone, installato al primo avvio con UAC | un solo file, uso simultaneo | rischio firma driver, UAC una volta |

Stack: **Python + pyserial + aiohttp + PyInstaller** (scelto rispetto a Node.js: pyserial è puro
Python e si impacchetta senza moduli nativi; le prestazioni sono irrilevanti a 115200 baud ≈ 11 KB/s).

## Architettura

```
Candle ──► COM20 ═(com0com)═ COM21 ◄── demone ──► COM fisica (GRBL)
                                          ▲
                                 telefono (HTTP + WebSocket, PIN)
```
Linux: il demone crea una pty e un symlink stabile (es. `/tmp/cnc-remote`) da dare a Candle.

### Moduli

1. **virtual_port** — Windows: rileva coppia com0com; se manca estrae i file incorporati
   (`sys._MEIPASS`), si rilancia elevato (`ShellExecuteW "runas"`) ed esegue
   `setupc install PortName=COM20 PortName=COM21`. `--uninstall-driver` rimuove tutto.
   Linux: `os.openpty()` + symlink.
2. **proxy (cuore)** — legge byte da Candle e dal telefono, scrive su GRBL; instrada le risposte.
   - Byte realtime (`?`, `!`, `~`, `0x18`, `0x84`–`0xA4`) passano subito, non sono righe, non
     generano `ok`.
   - Ogni riga terminata da `\n` va in coda FIFO con il mittente (`candle`/`phone`).
   - Risposta `ok` / `error:N` → toglie la testa della coda e va **solo** al mittente.
   - Report `<...>` → a tutti (Candle e telefono); il telefono ne ricava lo stato.
   - Altri messaggi (`[MSG:...]`, `ALARM:`, banner `Grbl ...`) → a tutti.
   - Reset (`0x18`) o banner `Grbl` → svuota la coda.
3. **jog policy** — una riga dal telefono è accettata solo se l'ultimo stato è `Idle` o `Jog`
   e nessuna riga di Candle è in coda; altrimenti rifiutata con messaggio al telefono.
   Pausa/ripresa/stop sono sempre ammessi.
4. **web** — aiohttp: `GET /` pagina mobile statica (HTML+JS, nessun framework),
   `GET /ws?pin=XXXX` WebSocket. Il demone invia `?` ogni 250 ms solo se Candle non lo fa già.
   PIN a 4 cifre casuale stampato all'avvio (o fisso via `--pin`).
5. **cli** — `cnc-remote --port COM3 [--baud 115200] [--http 8080] [--pin 1234]
   [--virtual COM20,COM21] [--uninstall-driver]`; senza `--port` elenca le porte e propone.

### Protocollo WebSocket

- telefono → demone: `{"jog":{"x":1,"y":0,"z":0,"step":1,"feed":1000}}`,
  `{"rt":"hold"|"resume"|"cancel"}`
- demone → telefono: `{"status":"<Idle|MPos:...>"}`, `{"line":"..."}`, `{"error":"..."}`

### Packaging

PyInstaller `--onefile`, con `--add-data` per la pagina web e (solo Windows) i file com0com
x64 firmati + `LICENSE` GPL. Build separate su Windows e su Linux (PyInstaller non fa cross-build).

## Test

- Unit test del router del proxy (coda, instradamento `ok`, realtime, reset) senza hardware.
- Test di policy jog.
- Prova manuale su macchina reale: Candle in esecuzione + jog dal telefono.

## Lasciato al costruttore

Layout esatto della pagina mobile; nomi COM di default se 20/21 sono occupati (scegliere i primi
liberi); intervallo di polling.
