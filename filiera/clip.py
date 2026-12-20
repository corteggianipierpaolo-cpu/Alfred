#!/usr/bin/env python3
"""Filiera clip automatica: fonte -> trascrizione -> momenti -> montaggio 9:16 -> copertina -> testi -> controllo -> DA-PROGRAMMARE.

    python3 clip.py stato                              # cosa c'è, cosa manca, posti liberi
    python3 clip.py trascrivi coda/ordine.json         # scarica + trascrive; scrive il testo con i tempi (per Claude)
    python3 clip.py scegli    coda/ordine.json         # l'AI locale propone le schede (solo file, niente video)
    python3 clip.py monta     coda/ordine.json [--schede schede.json]   # monta: schede di Claude o dell'AI locale
    python3 clip.py notte                              # tutti gli ordini in coda/ (lo lancia launchd)
    python3 clip.py collegamenti                       # YouTube, Instagram, TikTok Studio, Content Rewards: validi?
    python3 clip.py settimana [--davvero] [--da AAAA-MM-GG]   # il sabato: programma la settimana e scrive il resoconto
    python3 clip.py uscite [--davvero]                 # ogni 5 min: Instagram all'orario + coda invii CR

Opzione comune: --config percorso/config.json (default: config.json accanto a questo file).
Non pubblica mai nulla: mette i file in DA-PROGRAMMARE/<giorno>/ORA_canale_CODICE.*
"""
import argparse
import datetime as dt
import json
import shutil
import sys
import traceback
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from clipper.base import carica_config, controlla_strumenti, log  # noqa: E402
from clipper import fonti, uscite  # noqa: E402
from clipper.scheda import controlla  # noqa: E402


def leggi_ordine(c, path):
    o = json.loads(Path(path).read_text(encoding="utf-8"))
    if o.get("campagna") not in c["campagne"]:
        raise SystemExit(f"campagna «{o.get('campagna')}» non è in config.json")
    return o


def suggerimento(c, o):
    camp = c["campagne"][o["campagna"]]
    return ", ".join(x for x in (o.get("creator"), camp["nome"], camp.get("parole_chiave", "")) if x)


def lavora(c, ordine, schede=None, dal=None):
    """Una fonte -> fino a N clip pronte. Ritorna l'elenco dei risultati."""
    from clipper import copertina, monta, scegli
    camp = c["campagne"][ordine["campagna"]]
    canale_id = camp["canale"]
    canale = c["canali"][canale_id]
    video = fonti.procura(c, ordine)
    dati = fonti.correggi(fonti.trascrivi(c, video, suggerimento(c, ordine)), camp.get("correzioni"))
    quanti = min(int(ordine.get("max_clip", 3)), c.get("limiti", {}).get("per_episodio", 3))
    if schede is None:
        log(c, f"scelgo i momenti con l'AI locale ({c.get('ollama', {}).get('modello', 'qwen3.5:9b')})")
        schede = scegli.scegli(c, ordine, dati, quanti)
    risultati = []
    for s in schede[:quanti]:
        s.setdefault("canale", canale_id)
        s["_campagna"] = ordine["campagna"]
        if s.get("_s") is None:                       # scheda scritta a mano/da Claude: tempi sui confini delle parole
            scegli.aggiusta_tempi(s, dati["parole"], c.get("limiti", {}).get("durata_min", 22),
                                  c.get("limiti", {}).get("durata_max", 48))
        giorno, ora = uscite.prossimo_posto(c, ordine, canale_id, dal)
        if not giorno:
            log(c, f"{s['id']}: nessun posto libero o limiti raggiunti, mi fermo")
            break
        nome = f"{ora.replace(':', '')}_{canale.get('nome_file', canale_id)}_{s['id']}"
        lav = c["cartella_lavoro"] / "lavoro" / nome
        lav.mkdir(parents=True, exist_ok=True)
        (lav / "scheda.json").write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
        err = controlla({k: v for k, v in s.items() if not k.startswith("_")}, set(),
                        " ".join(p["w"] for p in dati["parole"]))
        info, formato = {}, ""
        if not err:
            try:
                info = monta.monta(c, video, s, dati, lav / f"{nome}.mp4", canale)
                formato = copertina.crea(c, video, s, lav / f"{nome}_copertina.jpg", info["volto_x"],
                                         canale.get("tema", "buildroom"), camp.get("logo"))
                uscite.scrivi_testi(lav / f"{nome}_testi.txt", s, giorno, ora, camp)
                err = uscite.controlla_video(lav / f"{nome}.mp4")
            except Exception as e:
                err = [f"errore: {e}"]
        if err:
            dest = c["cartella_lavoro"] / "da-rivedere" / nome
            shutil.rmtree(dest, ignore_errors=True)
            shutil.move(str(lav), dest)
            (dest / "PROBLEMI.txt").write_text("\n".join(err) + "\n", encoding="utf-8")
            log(c, f"{s['id']} DA RIVEDERE: {'; '.join(err)}")
            risultati.append({"id": s["id"], "esito": "da rivedere", "problemi": err})
            continue
        cart = c["da_programmare"] / giorno.isoformat()
        cart.mkdir(parents=True, exist_ok=True)
        for est in (".mp4", "_copertina.jpg", "_testi.txt"):
            if (cart / f"{nome}{est}").exists():
                raise SystemExit(f"esiste già {cart / (nome + est)}: non sovrascrivo")
            shutil.copy2(lav / f"{nome}{est}", cart / f"{nome}{est}")
        uscite.segna(c, ordine, s, giorno, ora, canale_id)
        n = uscite.registra(c, s, giorno, ora, camp, f"auto {info['durata']}s, copertina {formato}")
        log(c, f"{s['id']} PRONTA -> {cart.name}/{nome} ({info['durata']}s, {n} righe registro)")
        risultati.append({"id": s["id"], "esito": "pronta", "giorno": giorno.isoformat(), "ora": ora,
                          "file": str(cart / f"{nome}.mp4"), "durata": info["durata"]})
    return risultati


def cmd_stato(c, a):
    print(f"config: {c['_file']}\nlavoro: {c['cartella_lavoro']}\nda programmare: {c['da_programmare']}")
    for nome, mod in (("faster-whisper", "faster_whisper"), ("OpenCV (ritaglio sul volto)", "cv2")):
        try:
            __import__(mod); print(f"ok  {nome}")
        except ImportError:
            print(f"NO  {nome}")
    try:
        urllib.request.urlopen(c.get("ollama", {}).get("url", "http://localhost:11434") + "/api/tags", timeout=3)
        print("ok  Ollama")
    except Exception:
        print("NO  Ollama (serve solo per la scelta automatica)")
    coda = sorted((c["cartella_lavoro"] / "coda").glob("*.json"))
    print(f"ordini in coda: {len(coda)} " + " ".join(p.name for p in coda))
    for cid in c["canali"]:
        o = {"fonte": "-", "campagna": next((k for k, v in c["campagne"].items() if v["canale"] == cid), None)}
        if o["campagna"]:
            g, ora = uscite.prossimo_posto(c, o, cid)
            print(f"prossimo posto libero {cid}: {g} {ora}")


def cmd_trascrivi(c, a):
    o = leggi_ordine(c, a.ordine)
    v = fonti.procura(c, o)
    camp = c["campagne"][o["campagna"]]
    dati = fonti.correggi(fonti.trascrivi(c, v, suggerimento(c, o)), camp.get("correzioni"))
    out = Path(str(v).rsplit(".", 1)[0] + ".testo.txt")
    out.write_text(fonti.testo_con_tempi(dati), encoding="utf-8")
    print(out)


def cmd_scegli(c, a):
    from clipper import scegli
    o = leggi_ordine(c, a.ordine)
    camp = c["campagne"][o["campagna"]]
    dati = fonti.correggi(fonti.trascrivi(c, fonti.procura(c, o), suggerimento(c, o)), camp.get("correzioni"))
    s = scegli.scegli(c, o, dati, int(o.get("max_clip", 3)))
    out = c["cartella_lavoro"] / "lavoro" / (Path(a.ordine).stem + ".schede.json")
    out.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(s)} schede -> {out}")


def cmd_monta(c, a):
    o = leggi_ordine(c, a.ordine)
    schede = json.loads(Path(a.schede).read_text(encoding="utf-8")) if a.schede else o.get("schede")
    if isinstance(schede, dict):
        schede = [schede]
    dal = dt.date.fromisoformat(a.dal) if a.dal else None
    print(json.dumps(lavora(c, o, schede, dal), indent=1, ensure_ascii=False))


def cmd_notte(c, a):
    fatti = c["cartella_lavoro"] / "fatti" / "ordini"
    fatti.mkdir(parents=True, exist_ok=True)
    for p in sorted((c["cartella_lavoro"] / "coda").glob("*.json")):
        try:
            o = leggi_ordine(c, p)
            r = lavora(c, o, o.get("schede"))
            (fatti / f"{p.stem}.esito.json").write_text(json.dumps(r, indent=1, ensure_ascii=False))
            shutil.move(str(p), fatti / p.name)
        except Exception as e:
            log(c, f"ordine {p.name} fallito: {e}")
            (c["cartella_lavoro"] / "da-rivedere" / f"{p.stem}.errore.txt").write_text(traceback.format_exc())


def cmd_collegamenti(c, a):
    from clipper import collegamenti
    for r in collegamenti.controlla_tutto(c):
        print(f"{r['stato']:14} {r['canale']:10} {r['servizio']:16} {r['nota']}")


def cmd_settimana(c, a):
    from clipper import settimana
    if a.da:
        da = dt.date.fromisoformat(a.da)
        print(settimana.programma(c, da, da + dt.timedelta(days=6), a.davvero))
    else:
        print(settimana.programma(c, davvero=a.davvero))


def cmd_uscite(c, a):
    from clipper import settimana
    settimana.esci(c, a.davvero)


def cmd_analisi(c, a):
    from clipper import analisi
    print(analisi.analizza(c))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(Path(__file__).resolve().parent / "config.json"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("stato")
    for n in ("trascrivi", "scegli", "monta"):
        p = sub.add_parser(n)
        p.add_argument("ordine")
        if n == "monta":
            p.add_argument("--schede", help="schede scritte da Claude (JSON, una o una lista)")
            p.add_argument("--dal", help="primo giorno utile AAAA-MM-GG (default: domani)")
    sub.add_parser("notte")
    sub.add_parser("collegamenti")
    sub.add_parser("analisi", help="sabato: views per caratteristica e registro settimane")
    p = sub.add_parser("settimana")
    p.add_argument("--davvero", action="store_true", help="carica davvero (senza: solo prova e resoconto)")
    p.add_argument("--da", help="domenica di inizio AAAA-MM-GG")
    p = sub.add_parser("uscite")
    p.add_argument("--davvero", action="store_true")
    a = ap.parse_args()
    controlla_strumenti()
    c = carica_config(a.config)
    {"stato": cmd_stato, "trascrivi": cmd_trascrivi, "scegli": cmd_scegli, "monta": cmd_monta,
     "notte": cmd_notte, "collegamenti": cmd_collegamenti, "settimana": cmd_settimana,
     "uscite": cmd_uscite, "analisi": cmd_analisi}[a.cmd](c, a)


if __name__ == "__main__":
    main()
