"""Scelta dei momenti con l'AI locale (Ollama) e costruzione della scheda completa.

Le parti «certe» della scheda (fonte, creator, riga Source, hashtag del canale) le scrive il codice,
non l'AI: così non può sbagliarle. L'AI sceglie solo momento e testi; poi la scheda passa il controllo fisso.
"""
import json
import urllib.request

from .base import RADICE, log, mmss, secondi
from .fonti import testo_con_tempi
from .scheda import controlla


def chiedi_ollama(c, prompt):
    o = c.get("ollama", {})
    corpo = {"model": o.get("modello", "qwen3.5:9b"), "stream": False, "format": "json", "think": False,
             "messages": [{"role": "user", "content": prompt}],
             "options": {"temperature": o.get("temperatura", 0.4), "num_ctx": o.get("contesto", 16384)}}
    req = urllib.request.Request(o.get("url", "http://localhost:11434") + "/api/chat",
                                 data=json.dumps(corpo).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=o.get("timeout", 600)) as r:
        testo = json.loads(r.read())["message"]["content"]
    try:
        return json.loads(testo).get("momenti", [])
    except (ValueError, AttributeError):
        return []


def aggiusta_tempi(m, parole, min_s=22, max_s=48):
    """Porta inizio/fine sui confini delle parole e la durata tra min_s e max_s."""
    a, b = secondi(m["inizio"]), secondi(m["fine"])
    dentro = [p for p in parole if p["s"] >= a - 0.3 and p["e"] <= b + 0.6]
    if dentro:
        a, b = dentro[0]["s"], dentro[-1]["e"]
    if b - a > max_s:                                   # taglia sull'ultima fine frase prima di max_s
        fini = [p["e"] for p in dentro if p["e"] - a <= max_s and p["w"][-1:] in ".!?"]
        b = fini[-1] if fini else a + max_s
    if b - a < min_s:                                   # allunga con le parole dopo
        dopo = [p for p in parole if p["e"] > b and p["e"] - a <= max_s]
        fini = [p["e"] for p in dopo if p["w"][-1:] in ".!?" and p["e"] - a >= min_s]
        b = fini[0] if fini else (dopo[-1]["e"] if dopo else a + min_s)
    m["inizio"], m["fine"] = mmss(a), mmss(b)
    m["_s"], m["_e"] = round(a, 2), round(b, 2)
    return m


def completa(c, ordine, m, n):
    """Momento dell'AI -> scheda nel formato FORMATO-SCHEDA (stesso controllo dell'AI locale)."""
    camp = c["campagne"][ordine["campagna"]]
    tag = list(dict.fromkeys(camp.get("hashtag", []) + (m.get("hashtag") or [])[:3]))[:5]   # quelli della campagna sempre
    link = ordine.get("fonte_link") or ordine["fonte"]
    return {
        "id": ordine.get("codice_base", camp.get("sigla", "X")) + str(n),
        "canale": camp["canale"], "campagna": camp["nome"], "creator": ordine.get("creator", ""),
        "fonte_link": link, "inizio": m["inizio"], "fine": m["fine"], "concept": m.get("concept", ""),
        "gancio": m.get("gancio", "").strip(), "titolo_tiktok_ig": m.get("titolo_tiktok_ig", "").strip(),
        "titolo_youtube": m.get("titolo_youtube", "").strip(),
        "caption": f"{m.get('caption_frase', '').strip()}\n\nSource: {ordine.get('creator', '')} - {link}",
        "caption_tiktok": (f"{m.get('frase_ricerca', '').strip()}\n\nSource: {ordine.get('creator', '')} - {link}"
                           if m.get("frase_ricerca") else ""),
        "caption_instagram": (f"{m.get('caption_frase', '').strip()}\n{m.get('riga_condivisione', '').strip()}"
                              f"\n\nSource: {ordine.get('creator', '')} - {link}" if m.get("riga_condivisione") else ""),
        "hashtag": tag, "copertina_testo": m.get("copertina_testo", "").strip(),
        "copertina_formato": m.get("copertina_formato", "TITOLO"), "senza_firma": bool(camp.get("senza_firma")),
        "controlli": {"permesso": "ok" if camp.get("permesso") else "da verificare",
                      "numeri_veri": "controllo automatico", "regole_campagna": "ok"},
        "manca": [], "tipo": m.get("tipo", ""), "punteggio": m.get("punteggio", 0), "motivo": m.get("motivo", ""),
        "_s": m.get("_s"), "_e": m.get("_e"),
    }


def scegli(c, ordine, dati, quanti=3):
    camp = c["campagne"][ordine["campagna"]]
    canale = c["canali"][camp["canale"]]
    modello = (RADICE / "prompt" / "scegli.md").read_text(encoding="utf-8")
    durata = dati["frasi"][-1]["e"] if dati["frasi"] else 0
    finestra = c.get("finestra_minuti", 8) * 60
    candidati, t = [], 0.0
    while t < durata:
        testo = testo_con_tempi(dati, t, t + finestra + 60)
        if len(testo) > 200:
            prompt = modello.format(canale_nome=canale.get("nome", camp["canale"]), creator=ordine.get("creator", ""),
                                    campagna=camp["nome"], quanti=2, trascrizione=testo,
                                    note_campagna=("- Campaign rules: " + camp["regole"]) if camp.get("regole") else "")
            lim = c.get("limiti", {})
            for m in chiedi_ollama(c, prompt):
                try:
                    candidati.append(aggiusta_tempi(m, dati["parole"], lim.get("durata_min", 22),
                                                    lim.get("durata_max", 48)))
                except (KeyError, ValueError, IndexError):
                    pass
        t += finestra
    candidati.sort(key=lambda m: -float(m.get("punteggio") or 0))
    schede, usati = [], []
    for m in candidati:
        if any(not (m["_e"] <= a or m["_s"] >= b) for a, b in usati):      # niente momenti sovrapposti
            continue
        s = completa(c, ordine, m, len(schede) + 1)
        tr = " ".join(p["w"] for p in dati["parole"] if m["_s"] <= p["s"] <= m["_e"])
        err = controlla(s, set(), tr)
        if err:
            log(c, f"scartato {m['inizio']}-{m['fine']}: {'; '.join(err)}")
            continue
        schede.append(s)
        usati.append((m["_s"], m["_e"]))
        if len(schede) >= quanti:
            break
    return schede
