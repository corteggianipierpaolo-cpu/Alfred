# Architettura: programma clipping della settimana (19/12/2026)

Obiettivo: il sabato la settimana dopo è tutta pronta, programmata e tracciata, quasi senza mani.
Tutto gira sul Mac mini, gratis. Pensato per essere venduto: un `config.json` per cliente, codice uguale per tutti.

## I 7 moduli
| # | Modulo | Cosa fa | Stato |
|---|---|---|---|
| 1 | Fonti | scarica il pezzo utile, trascrive parola per parola | fatto (`fonti.py`) |
| 2 | Montaggio | momenti (AI locale o Claude), video 9:16, copertina, testi, controllo qualità | fatto (`clip.py`) |
| 3 | Settimana | il sabato riempie i posti liberi fino al sabato dopo; segnala i buchi | fatto (`settimana`: resoconto, posti vuoti) |
| 4 | Collegamenti | controlla ogni giorno che gli accessi (YouTube, Meta, TikTok Studio, Content Rewards) siano validi; avvisa se scadono | fatto (`collegamenti`, da provare sul Mac) |
| 5 | Programmazione | YouTube via API (orario di uscita), Instagram via API Meta, TikTok via TikTok Studio nel Chrome dedicato | YouTube e Instagram fatti (da provare sul Mac); TikTok = lista per TikTok Studio |
| 6 | Invii CR | manda il link a Content Rewards entro 30 min | esiste (`invia_cr.py`); la coda la riempie `settimana`/`uscite` |
| 7 | Cruscotto | un posto solo con tutta la settimana: registro Google Sheet (+ planner) | registro: «pronto» e «programmato» + link; «fatto» lo scrive invia_cr |

Ogni modulo legge e scrive solo file (cartella `DA-PROGRAMMARE/`, `filiera-dati/`, registro): si può lanciare
da solo, da launchd o da Claude, e si può sostituire senza toccare gli altri.

## Cosa gira dove
- **Mac mini (da solo, launchd):** fonti 22:30 · montaggio 23:30 · collegamenti 8:00 · programmazione sabato ·
  invii CR ogni 5 min · cruscotto a ogni passaggio. AI: Ollama qwen3.5:9b per scelta momenti e testi.
- **Claude (quando c'è):** sceglie i momenti delle fonti migliori, scrive le schede, corregge il codice,
  decide il lunedì sui numeri. Lancia gli stessi comandi.
- **Pier Paolo:** accessi, codici e account nuovi; un'occhiata alle clip pronte; prelievi.

## Regole fisse nel codice
Max 3 clip per episodio e 5 a settimana per campagna · fonte sempre citata · mai pubblicare senza i posti
decisi · controllo qualità prima di «pronta» · niente password nel codice o nel repo.

## Per venderlo (dopo)
Config per cliente separata · nessuna credenziale nel codice · comandi semplici e LEGGIMI · solo strumenti
open source (ffmpeg, faster-whisper, Ollama, font OFL). Da verificare prima della vendita: licenza del modello
AI scelto e condizioni d'uso delle API (YouTube, Meta, TikTok) per uso commerciale.
