# Filiera clip automatica (gratis, gira sul Mac)

Da un video lungo a clip 9:16 pronte da programmare, senza servizi a pagamento:
fonte → trascrizione (faster-whisper) → scelta dei momenti (AI locale Ollama, oppure Claude) →
montaggio 1080x1920 a schermo intero (pause tagliate, ritaglio sul volto, zoom max 1,1x, gancio, sottotitoli
grandi parola per parola) → copertina v4 → testi (titoli, caption con fonte, hashtag) → controllo qualità →
`DA-PROGRAMMARE/<giorno>/ORA_canale_CODICE.mp4 | _copertina.jpg | _testi.txt` + riga nel registro.

Non pubblica mai nulla. Le clip che non passano il controllo vanno in `da-rivedere/` con `PROBLEMI.txt`.

## Installazione sul Mac mini (una volta)
```bash
brew install ffmpeg                       # se manca
cd ~/Claude && git clone https://github.com/corteggianipierpaolo-cpu/alfred && ln -s ~/Claude/alfred/filiera ~/Claude/filiera
cd ~/Claude/filiera && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp config-esempio/config.json config.json # poi controllare percorsi, canali, campagne
.venv/bin/python clip.py stato            # dice cosa c'è e cosa manca
```
Avvio automatico ogni notte alle 23:30 (dopo le fonti della sera):
```bash
sed "s#UTENTE#$USER#g" launchd/it.filiera.notte.plist > ~/Library/LaunchAgents/it.filiera.notte.plist
launchctl load ~/Library/LaunchAgents/it.filiera.notte.plist
```

## Come si usa
Un **ordine** = una fonte. È un file JSON in `~/Claude/filiera-dati/coda/` (esempio in `esempi/`):
`fonte` (file o link), `fonte_link` (link da citare), `creator`, `campagna` (chiave di config.json),
`codice_base` (es. "T"), `max_clip` (max 3), facoltativi `da`/`a` per scaricare solo un pezzo.

**Da solo (Claude assente):** metti l'ordine in `coda/`. Di notte `clip.py notte` trascrive, fa scegliere i
momenti all'AI locale, monta, controlla e mette le clip nel primo posto libero della settimana.

**Con Claude (meno token, più qualità):**
1. `clip.py trascrivi coda/ordine.json` → scrive `<fonte>.testo.txt` con i tempi.
2. Claude legge il testo e scrive le schede (formato `ai-locale/FORMATO-SCHEDA.md`) in un file JSON.
3. `clip.py monta coda/ordine.json --schede schede.json [--dal 2026-12-21]`.

**Misto:** `clip.py scegli coda/ordine.json` → l'AI locale propone, Claude corregge il file, poi `monta --schede`.

## Regole già nel codice
- Max 3 clip per episodio, max 5 a settimana per campagna (`limiti` in config).
- Riga «Source: creator - link» e hashtag della campagna scritti dal codice, non dall'AI.
- Scheda controllata (`clipper/scheda.py`, lo stesso controllo dell'AI locale): durata, titoli ≤60, inglese,
  niente numeri che non sono nella trascrizione, niente copie dagli esempi.
- Video controllato: 1080x1920, 20–50 s, audio presente, nessuna banda nera. Mai sovrascrive un file esistente.
- Parolacce nei sottotitoli coperte (`censura`), parole che whisper sbaglia corrette (`correzioni` per campagna).

## Configurazione (vendibile: un file per cliente)
Tutto ciò che cambia tra canali o clienti sta in `config.json`: cartelle, orari, colori e font dei sottotitoli,
tema copertina, campagne (hashtag, piattaforme, permesso, regole, correzioni). Nessuna password nel codice:
il token del Google Sheet è un file fuori dal repo (`google_sheet.token`). Senza token il registro resta in
`filiera-dati/registro.csv`.

Struttura: `clip.py` (comandi) · `clipper/` (fonti, scegli, monta, copertina, uscite, scheda) ·
`prompt/scegli.md` (istruzioni dell'AI locale, modificabili) · `brand/` (copertine v4 e font OFL).
