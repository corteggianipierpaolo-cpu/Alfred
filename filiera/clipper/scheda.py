#!/usr/bin/env python3
"""Controllo fisso delle schede clip scritte dall'AI locale (nessuna AI qui).

Uso:  python3 controlla_scheda.py scheda.json [--esempi ESEMPI-SCHEDE.md] [--trascrizione file.txt]
Esce con codice 0 se la scheda passa, 1 se ha errori. Stampa gli errori uno per riga.
"""
import argparse, json, re, sys
from pathlib import Path

CAMPI = ["id", "canale", "campagna", "creator", "fonte_link", "inizio", "fine", "concept",
         "gancio", "titolo_tiktok_ig", "titolo_youtube", "caption", "hashtag",
         "copertina_testo", "copertina_formato", "senza_firma", "controlli", "manca"]
FORMATI = {"TITOLO", "NUMERO", "CITAZIONE", "ETICHETTA"}
GANCI_VIETATI = ["hi guys", "have you ever wondered", "okay so", "let me tell you"]
PAROLE_IT = {" il ", " che ", " della ", " per ", " non ", " sono ", " questo ", " come ", " una "}


def secondi(t):
    p = [int(x) for x in str(t).strip().split(":")]
    s = 0
    for x in p:
        s = s * 60 + x
    return s


def sembra_italiano(testo):
    t = f" {testo.lower()} "
    return sum(1 for w in PAROLE_IT if w in t) >= 2


def frasi_esempi(path):
    if not path or not Path(path).exists():
        return set()
    testo = Path(path).read_text(encoding="utf-8")
    out = set()
    for k in ("gancio", "titolo_tiktok_ig", "titolo_youtube", "caption"):
        out.update(v.strip().lower() for v in re.findall(rf'"{k}":\s*"([^"]+)"', testo))
    return out


UNITA = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                     "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
DECINE = {w: (i + 2) * 10 for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
SCALE = {"hundred": 100, "thousand": 1000, "million": 1000000, "billion": 1000000000}


def numeri_a_parole(testo):
    """Numeri detti a parole nella trascrizione («three», «twenty five», «two million») -> cifre."""
    out, parole = set(), re.findall(r"[a-z]+", testo.lower())
    for i, w in enumerate(parole):
        if w in UNITA or w in DECINE:
            v = UNITA.get(w, DECINE.get(w))
            if w in DECINE and i + 1 < len(parole) and parole[i + 1] in UNITA and UNITA[parole[i + 1]] < 10:
                v += UNITA[parole[i + 1]]
                out.add(str(v))
                nxt = parole[i + 2] if i + 2 < len(parole) else ""
            else:
                out.add(str(v))
                nxt = parole[i + 1] if i + 1 < len(parole) else ""
            if nxt in SCALE:
                out.add(str(v * SCALE[nxt]))
    return out


def numeri(testo):
    return set(re.findall(r"\d+(?:[.,]\d+)?", testo))


def controlla(s, esempi=set(), trascrizione=None, min_s=20, max_s=50):
    err = []
    for c in CAMPI:
        if c not in s:
            err.append(f"manca il campo {c}")
    if err:
        return err
    manca = s.get("manca") or []
    vuota = any("trascrizione" in str(m).lower() for m in manca)
    if not vuota:
        try:
            d = secondi(s["fine"]) - secondi(s["inizio"])
            if not (min_s <= d <= max_s):
                err.append(f"durata {d}s fuori da {min_s}-{max_s}s")
        except Exception:
            err.append("inizio/fine non in minuti:secondi")
        for k in ("titolo_tiktok_ig", "titolo_youtube"):
            if len(s[k]) > 60:
                err.append(f"{k} lungo {len(s[k])} caratteri (max 60)")
            if not s[k].strip():
                err.append(f"{k} vuoto")
        if s["titolo_tiktok_ig"].strip().lower() == s["titolo_youtube"].strip().lower():
            err.append("titolo YouTube uguale a TikTok/IG")
        n = len(s["gancio"].split())
        if not 4 <= n <= 9:
            err.append(f"gancio di {n} parole (servono 4-9)")
        g = s["gancio"].lower()
        if any(g.startswith(v) for v in GANCI_VIETATI):
            err.append("gancio con inizio vietato")
        for k in ("gancio", "titolo_tiktok_ig", "titolo_youtube", "caption", "copertina_testo"):
            if sembra_italiano(s[k]):
                err.append(f"{k} sembra in italiano")
            if s[k].strip().lower() in esempi:
                err.append(f"{k} copiato dagli esempi")
        if not s["caption"].lower().split("source:")[0].strip():
            err.append("caption vuota (c'è solo la riga Source)")
        if "source:" not in s["caption"].lower():
            err.append("caption senza riga Source")
        if "paid partnership" in s["caption"].lower():
            err.append("caption con 'Paid partnership'")
        h = s["hashtag"]
        if not isinstance(h, list) or not 3 <= len(h) <= 5:
            err.append("hashtag: servono 3-5")
        cw = len(s["copertina_testo"].replace("*", "").split())
        if s["copertina_formato"] not in FORMATI:
            err.append("copertina_formato non valido")
        elif not 2 <= cw <= (7 if s["copertina_formato"] == "CITAZIONE" else 5):
            err.append(f"copertina di {cw} parole")
        if s["copertina_formato"] == "NUMERO" and not numeri(s["copertina_testo"]):
            err.append("formato NUMERO senza numero")
        if trascrizione is not None:
            tn = numeri(trascrizione) | numeri_a_parole(trascrizione)
            for k in ("gancio", "titolo_tiktok_ig", "titolo_youtube", "copertina_testo"):
                extra = numeri(s[k]) - tn
                if extra:
                    err.append(f"{k}: numeri non presenti nella trascrizione {sorted(extra)}")
    return err


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scheda")
    ap.add_argument("--esempi")
    ap.add_argument("--trascrizione")
    a = ap.parse_args()
    testo = Path(a.scheda).read_text(encoding="utf-8")
    testo = re.sub(r"^```(?:json)?|```$", "", testo.strip(), flags=re.M).strip()
    try:
        s = json.loads(testo)
    except json.JSONDecodeError as e:
        print(f"JSON non valido: {e}")
        sys.exit(1)
    tr = Path(a.trascrizione).read_text(encoding="utf-8") if a.trascrizione else None
    err = controlla(s, frasi_esempi(a.esempi), tr)
    if err:
        print("\n".join(err))
        sys.exit(1)
    print("OK")


if __name__ == "__main__":
    main()
