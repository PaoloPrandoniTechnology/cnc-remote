# CNC Remote

**Muovi la tua CNC dal telefono, mentre Candle resta collegato.**

CNC Remote è un piccolo programma per Windows (e Linux) che si mette "in mezzo" tra il computer e la CNC.
Candle continua a funzionare esattamente come prima, e in più puoi spostare gli assi (fare il *jog*)
dal telefono, con una pagina web sulla rete di casa o del laboratorio. Non serve installare app sul telefono.

<p align="center">
  <img src="docs/screenshots/telefono-idle.jpg" width="260" alt="Pagina sul telefono con la macchina ferma">
  &nbsp;&nbsp;
  <img src="docs/screenshots/telefono-lavorazione.jpg" width="260" alt="Pagina sul telefono durante una lavorazione: jog bloccato">
</p>
<p align="center"><em>A sinistra: macchina ferma, i pulsanti di jog sono attivi.
A destra: lavorazione in corso, il jog è bloccato per sicurezza.</em></p>

> ⚠️ **Stato del progetto:** versione iniziale. Il software è stato provato con test automatici ma
> **non ancora su una macchina reale**. Le prime volte usalo con la mano vicina al pulsante di emergenza.

---

## Come funziona, in breve

Normalmente Candle parla direttamente con la CNC attraverso il cavo USB. Una porta USB però può essere
usata da un solo programma alla volta. CNC Remote prende lui la porta USB e crea per Candle una
**porta "finta"** (virtuale), `COM20`: Candle si collega lì e non si accorge di nulla.

```
Candle ──► COM20 (porta virtuale) ──► CNC Remote ──► cavo USB ──► CNC (GRBL)
                                          ▲
                                   telefono (Wi-Fi)
```

CNC Remote smista i messaggi in modo che le risposte della CNC tornino sempre al programma giusto,
così Candle non perde mai il conto durante una lavorazione.

## Cosa ti serve

- Un PC con **Windows 10 o 11** (64 bit) collegato alla CNC via USB.
- Una CNC con firmware **GRBL** (quasi tutte le CNC hobbistiche e le incisori laser economici).
- **Candle** (o un altro programma che usa una porta seriale).
- Un telefono collegato alla **stessa rete Wi-Fi** del PC.

## Installazione

1. Vai nella sezione [**Releases**](../../releases) di questa pagina e scarica `cnc-remote.exe`.
2. Mettilo in una cartella a tua scelta (per esempio sul Desktop). Non c'è nient'altro da installare.

## Primo avvio, passo per passo

1. **Collega la CNC** al PC con il cavo USB e accendila.
2. **Chiudi Candle** (se è aperto e collegato, tiene occupata la porta USB).
3. **Fai doppio clic su `cnc-remote.exe`.** Si apre questa finestra:

   <img src="docs/screenshots/impostazioni.png" width="360" alt="Finestra impostazioni">

   - **Porta CNC:** scegli la porta della tua macchina (di solito `COM3`, `COM4`…).
     Se non sai qual è, è quella che usavi prima in Candle.
   - Gli altri campi vanno bene così. Il **PIN** vuoto significa "inventane uno nuovo a ogni avvio".
   - Premi **Avvia**. Le scelte vengono ricordate per la volta successiva.
4. **Solo la prima volta** Windows mostra due richieste:
   - *"Consentire a questa app di apportare modifiche?"* → **Sì**. Serve per creare le porte virtuali
     (usa il driver gratuito [com0com](https://sourceforge.net/projects/com0com/), già incluso).
   - Una seconda richiesta di amministratore per **aprire la porta web nel firewall** → **Sì**.
     Serve perché il telefono possa collegarsi. A ogni avvio il programma controlla il firewall di Windows
     e, se serve, con questa sola richiesta:
     - apre la porta 80 su qualsiasi rete (privata o pubblica);
     - toglie i blocchi su `cnc-remote.exe` (anche quelli creati premendo *Annulla* sull'avviso del firewall);
     - toglie le regole che bloccano la porta 80;
     - disattiva l'opzione *"Blocca tutte le connessioni in ingresso"* se è attiva.

     Se trova il firewall di un antivirus (Norton, Kaspersky…), che non può modificare, te lo dice in una finestra.
5. Nella finestra nera (la console) compare qualcosa come:
   ```
   Apri sul telefono: http://192.168.1.10  PIN 4821
   In Candle usa la porta: COM20
   ```
6. **Apri Candle** e collegalo alla porta **`COM20`** (non più a quella USB).
7. **Sul telefono** inquadra il **QR code** che compare sullo schermo del PC con la fotocamera:
   la pagina si apre ed entra da sola, senza scrivere il PIN. Il telefono deve essere sulla
   **stessa Wi-Fi** del PC.

   <img src="docs/screenshots/qr.png" width="240" alt="Finestra con il QR code">

   In alternativa scrivi nel browser l'indirizzo mostrato (es. `http://192.168.1.10`) e inserisci il PIN.

Fatto! In basso a destra, vicino all'orologio, compare l'icona di CNC Remote.

## Usare la pagina sul telefono

| Elemento | A cosa serve |
|---|---|
| **Connesso** (in alto a destra) | Verde se il telefono è collegato al programma |
| Riquadro dello stato | Stato della macchina (`Idle` = ferma, `Run` = in lavorazione, `Jog` = in movimento) e posizione degli assi |
| **X- X+ Y- Y+ Z+ Z-** | Spostano l'asse della distanza scelta (diventano grigi quando il jog non è permesso) |
| **0.1 / 1 / 5 / 10 mm** | Di quanto si sposta a ogni tocco (quello blu è il passo scelto) |
| **Velocità** | Velocità dello spostamento in mm/min |
| **Pausa** | Mette in pausa la macchina (come il pulsante "pausa" di Candle) |
| **Riprendi** | Riprende dopo una pausa |
| **STOP / ANNULLA** | Ferma subito uno spostamento in corso |

Il PIN viene ricordato dal telefono; se riavvii il programma con un PIN nuovo, inquadra di nuovo il QR code.

## Chiudere il programma

Clic destro sull'icona vicino all'orologio → **Esci**. Dallo stesso menu puoi rivedere il **QR code**, l'indirizzo e il PIN
e aprire la pagina nel browser del PC. Chiudendo, la porta USB viene liberata e Candle può tornare
a collegarsi direttamente alla CNC.

## Sicurezza

- **Il jog dal telefono funziona solo a macchina ferma.** Durante una lavorazione i pulsanti degli assi
  sono disattivati (vedi la seconda immagine in alto).
- Se il telefono perde la connessione mentre la macchina si sta spostando, lo spostamento viene fermato.
- Ogni tocco sposta la macchina al massimo della distanza scelta (mai più di 100 mm).
- **Il PIN è l'unica protezione:** usa il programma solo sulla tua rete di casa o del laboratorio.
  Il programma apre la porta web nel firewall su qualsiasi rete: se il PC è collegato a una Wi-Fi
  pubblica (bar, hotel…), **chiudi CNC Remote**. Dopo 20 PIN sbagliati il programma rifiuta tutti fino al riavvio.
- **Riprendi** dal telefono fa ripartire anche una lavorazione messa in pausa da Candle: usalo con attenzione.
- Il telefono non sostituisce il pulsante di emergenza della macchina.

## Problemi comuni

**Nella finestra non vedo la porta della CNC.**
La CNC non è collegata o accesa, oppure manca il driver del cavo USB (molte schede usano il chip CH340:
cerca "driver CH340"). Puoi anche scrivere il nome della porta a mano.

**"Impossibile aprire la porta".**
Un altro programma sta usando la porta USB: chiudi Candle (o scollegalo) e riavvia CNC Remote.

**Il telefono non apre la pagina.**
- Funziona solo in casa/laboratorio: da un'altra rete (fuori casa, dati mobili) non si può raggiungere.
- Telefono e PC devono essere sulla **stessa rete Wi-Fi** (non la rete "ospiti").
- Nella finestra nera, sotto l'indirizzo, possono comparire **altri indirizzi** del PC: prova anche quelli
  (succede se il PC ha VPN, VirtualBox o più schede di rete).
- Se anche un altro PC della stessa rete non apre la pagina e il firewall è a posto, il router potrebbe
  isolare i dispositivi tra loro ("isolamento client" / "AP isolation", spesso attivo sulle reti ospiti).
- Se all'avvio hai risposto *No* alla richiesta per il firewall, riavvia il programma e rispondi *Sì*.
- Se all'avvio compare l'avviso *"Sul PC c'è anche il firewall di: …"*, apri quell'antivirus e consenti
  `cnc-remote.exe` (oppure la porta TCP 80 in ingresso): il programma non può farlo da solo.

**"Porta HTTP 80 occupata".**
Un altro programma (per esempio un server web come IIS) usa già la porta 80. Nella finestra delle
impostazioni scrivi un'altra **Porta web**, per esempio `8080`: l'indirizzo diventerà `http://…:8080`.

**Windows rifiuta il driver delle porte virtuali.**
In caso di problemi compare una finestra con l'errore e il messaggio di com0com. Il driver com0com è
firmato ma è datato: su alcuni PC con "Integrità della memoria" attiva
(Sicurezza di Windows → Sicurezza dispositivi → Isolamento core) viene bloccato.

**Ho staccato il cavo USB.**
Riavvia CNC Remote: non si ricollega da solo.

**Voglio togliere le porte virtuali.**
Apri il Prompt dei comandi nella cartella dell'exe e scrivi `cnc-remote.exe --uninstall-driver`.
Attenzione: rimuove **tutte** le porte com0com presenti sul PC, anche quelle di altri programmi.

---

## Per utenti esperti

### Opzioni da riga di comando

Se lanci l'exe con delle opzioni, la finestra delle impostazioni non compare.

| Opzione | Predefinito | Descrizione |
|---|---|---|
| `--port` | – | porta seriale della CNC (senza, elenca le porte disponibili) |
| `--baud` | 115200 | velocità seriale |
| `--http` | 80 | porta della pagina web (80 = indirizzo senza numero) |
| `--pin` | casuale | PIN a 4 cifre |
| `--virtual` | COM20,COM21 | coppia di porte virtuali: lato Candle, lato programma |
| `--link` | /tmp/cnc-remote | solo Linux: percorso della porta virtuale per Candle |
| `--uninstall-driver` | – | rimuove tutte le coppie com0com |

Esempio: `cnc-remote.exe --port COM3 --pin 1234`

Le impostazioni della finestra sono salvate in `%APPDATA%\cnc-remote\settings.json`.

### Linux

```
python -m cnc_remote --port /dev/ttyUSB0
```
Il programma crea una porta virtuale e il collegamento `/tmp/cnc-remote`: in Candle (o bCNC, UGS…)
usa quel percorso come porta. Non servono driver.

### Compilare dal codice sorgente

Serve [uv](https://docs.astral.sh/uv/).

```
uv venv --python 3.12
uv pip install --python .venv -e ".[dev]"
.venv\Scripts\python -m pytest      # test
.\build.ps1                          # Windows -> dist\cnc-remote.exe
./build.sh                           # Linux
```

I file del driver com0com sono in `vendor/com0com/` (vedi `SOURCE.txt`).

### Come è fatto

| File | Cosa fa |
|---|---|
| `cnc_remote/router.py` | smista righe e risposte (`ok`/`error`) tra Candle, telefono e GRBL |
| `cnc_remote/bridge.py` | legge e scrive sulle porte seriali |
| `cnc_remote/jog.py` | costruisce i comandi di jog e decide quando sono permessi |
| `cnc_remote/web.py` + `static/index.html` | server web e pagina per il telefono |
| `cnc_remote/virtual_port.py` | porte virtuali (com0com su Windows, pty su Linux) e firewall di Windows |
| `cnc_remote/settings_ui.py` | finestra delle impostazioni |
| `cnc_remote/tray.py` | icona vicino all'orologio |
| `cnc_remote/qr.py` | finestra con il QR code per il telefono |

Il progetto e le decisioni di design sono descritti in `docs/superpowers/specs/`.

## Licenze

- Il driver **com0com** incluso è software libero con licenza **GPL-2.0**
  (testo in [`vendor/com0com/COPYING`](vendor/com0com/COPYING), sorgenti su
  <https://sourceforge.net/projects/com0com/>).
- Le altre librerie incluse nell'exe sono elencate in [`THIRD_PARTY_NOTICES.txt`](THIRD_PARTY_NOTICES.txt).
