# Analisi del sabato (passo della filiera, prima di riprogrammare)

Quando: ogni sabato, **prima** di `clip.py settimana --davvero` (regola del sabato). Tempo: 10 minuti.
Niente attività pianificata nuova: si lancia a mano o dentro il giro del sabato già esistente (decide Pier).

1. **Dati freschi.** Sul Mac gli script aggiornano `dati/profili.json` (BR) e `canali/getaway/dati/profili.json` (PS).
   Controlla la data «aggiornato» di ciascuno. Se è più vecchia di 2 giorni, prima aggiorna i dati. Se una piattaforma
   non ha views (oggi: TikTok e IG di Prespawn), scrivi «da verificare» e chiedi a Pier 1 screenshot di TikTok Studio / IG Insights.
2. **Analisi.** `.venv/bin/python clip.py analisi` → scrive `filiera-dati/ANALISI-<data>.md` e aggiunge le righe al
   registro settimane (`analisi/REGISTRO-SETTIMANE.md`). Conta solo clip uscite da almeno 44 ore.
3. **Leggi solo 3 cose** per ogni piattaforma e canale: mediana dei 7 giorni, variabile più forte, gruppi «campione piccolo».
4. **Decidi UNA modifica** (una variabile alla volta) e falla in `config.json`:
   - orari o clip al giorno → `canali.<id>.piattaforme.<piattaforma>.orari / max_al_giorno / ore_min_tra_post`
   - troppe clip della stessa campagna → `max_campagna_7g` (YouTube) o `limiti.per_settimana_campagna`
   - durata → `limiti.durata_min / durata_max` (e la riga del prompt `prompt/scegli.md`)
   - testi per piattaforma → `prompt/scegli.md` (titolo YouTube, frase_ricerca TikTok, riga_condivisione IG)
   Scrivi la decisione nella colonna «decisione» del registro settimane, con il numero che la giustifica.
   Una modifica non si valuta prima di 5 clip per gruppo.
5. **Riprogramma.** `clip.py settimana` (prova) → controlla in `SETTIMANA-<domenica>.md` la sezione «Problemi»: le
   righe «niente youtube (…)» sono clip che escono solo su TikTok/IG per le regole. Poi `--davvero`.
6. **Il sabato dopo**: confronta la mediana dei 7 giorni con quella della riga precedente. Se è peggiorata, torna
   indietro (il config è nel repo: `git log -p config-esempio/config.json`).

Limiti noti: `profili.json` tiene solo gli ultimi 20 video YouTube e i post TikTok/IG senza data; il collegamento
post → clip passa dal `registro.csv` (colonna Link). Più link nel registro = analisi più precisa.
