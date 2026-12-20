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
Avvio automatico: vedi «La settimana» qui sotto (4 lavori launchd: notte 23:30, collegamenti 8:00,
settimana sabato 10:00, uscite ogni 5 min).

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

## La settimana (regola del sabato) e i collegamenti
- `clip.py collegamenti` (ogni giorno alle 8:00): controlla YouTube (token e canale giusto), Instagram (token Meta,
  scadenza entro 7 giorni), TikTok Studio e Content Rewards (profilo Chrome dedicato: rimanda al login?).
  Scrive `filiera-dati/COLLEGAMENTI.md` e manda una notifica sul Mac se qualcosa va rifatto.
- `clip.py settimana` (prova) / `--davvero` (sabato alle 10:00): legge `DA-PROGRAMMARE` da domenica a sabato,
  segna i posti vuoti, programma YouTube con l'API (privato fino all'orario), mette Instagram in uscita automatica,
  prepara la lista TikTok Studio, riempie la coda di `invia_cr.py` (YouTube subito, Instagram all'uscita) e
  aggiorna il registro (stato «programmato» + link). Resoconto unico: `filiera-dati/SETTIMANA-<domenica>.md`.
- `clip.py uscite --davvero` (ogni 5 min): pubblica su Instagram le clip arrivate all'orario.
- Accessi una volta (li fa Pier): token YouTube per canale, token Meta in un file JSON `{access_token, ig_user_id}`,
  login nei profili Chrome `~/Claude/chrome-tiktok/<canale>` e `~/Claude/chrome-cr/<canale>`. Percorsi in `config.json`
  alla voce `account` di ogni canale; `cr_id` di ogni campagna per gli invii.
- TikTok: senza app approvata non c'è un'API gratuita per programmare. Per ora resta la lista per TikTok Studio.

```bash
for j in notte collegamenti settimana uscite; do
  sed "s#UTENTE#$USER#g" launchd/it.filiera.$j.plist > ~/Library/LaunchAgents/it.filiera.$j.plist
  launchctl load ~/Library/LaunchAgents/it.filiera.$j.plist
done
```

## Analisi del sabato
`clip.py analisi`: views per caratteristica (ora, ordine nel giorno, campagna, durata…) per piattaforma e canale,
più una riga per gruppo in `analisi/REGISTRO-SETTIMANE.md`. Procedura: `analisi/PROCEDURA-SABATO.md`.
Prima analisi e motivi delle regole: `analisi/ANALISI-2026-12-20.md`.

## Regole per piattaforma (config `canali.<id>.piattaforme`)
- YouTube: orari ammessi, max clip al giorno, ore minime tra due post, max clip della stessa campagna in 7 giorni.
  Le clip fuori regola escono solo su TikTok e Instagram (`settimana` lo scrive nei Problemi). Senza questa voce
  in config non cambia niente rispetto a prima.
- Testi per piattaforma: il `_testi.txt` ha anche CAPTION TIKTOK (frase di ricerca) e CAPTION INSTAGRAM (riga da
  condividere) quando la scheda li ha; `settimana`/`uscite` li usano al posto della caption comune.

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
