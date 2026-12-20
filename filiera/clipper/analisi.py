"""Analisi del sabato: come reagiscono le views alle caratteristiche delle clip, per piattaforma e canale.

Legge (sola lettura): i file views dei profili (config analisi.profili_views, scritti dal Mac: YouTube via API,
TikTok/Instagram da Chrome), il registro.csv della filiera (link -> clip, campagna, ora) e i _testi.txt di
DA-PROGRAMMARE (titolo YouTube -> clip). Conta solo le clip uscite da almeno 44 ore.
Scrive filiera-dati/ANALISI-<data>.md e aggiunge una riga per gruppo a REGISTRO-SETTIMANE.md.
Mai numeri inventati: quello che non si legge resta «da verificare».
"""
import csv
import datetime as dt
import json
import re
import statistics as st
from collections import defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

from .base import ffprobe, log

TZ = ZoneInfo("Europe/Rome")


def _ora(q):
    t = dt.datetime.fromisoformat(q.replace("Z", "+00:00"))
    return (t if t.tzinfo else t.replace(tzinfo=TZ)).astimezone(TZ)


def _id_yt(url):
    m = re.search(r"shorts/([\w-]{6,})", url or "")
    return m.group(1) if m else None


def _durata(mp4):
    try:
        return float(ffprobe(mp4)["format"]["duration"])
    except Exception:
        return None


def raccogli(c, adesso=None):
    """Una riga per post: piattaforma, canale, campagna, codice, quando, views, durata."""
    from .settimana import leggi_clip
    adesso = adesso or dt.datetime.now(TZ)
    cfg = c.get("analisi", {})
    per_titolo, per_link = {}, {}
    for mp4 in sorted(c["da_programmare"].glob("*/*.mp4")):          # titolo YouTube -> clip
        x = leggi_clip(c, mp4)
        if x and x["titolo_yt"]:
            per_titolo[x["titolo_yt"].strip().lower()] = x
    reg = c["cartella_lavoro"] / "registro.csv"
    if reg.exists():                                                  # link -> riga del registro
        for r in csv.DictReader(open(reg, encoding="utf-8")):
            if r.get("Link"):
                per_link[_id_yt(r["Link"]) or r["Link"].rstrip("/")] = r
    righe = []
    for canale, f in (cfg.get("profili_views") or {}).items():
        f = Path(f).expanduser()
        if not f.exists():
            log(c, f"analisi: manca {f}")
            continue
        prof = json.loads(f.read_text()).get("profili", {})
        for piat in ("youtube", "tiktok", "instagram"):
            for p in prof.get(piat, {}).get("post", []) or []:
                if p.get("views") is None:
                    continue
                chiave = p.get("id") or _id_yt(p.get("url")) or (p.get("url") or "").rstrip("/")
                r = per_link.get(chiave, {})
                x = per_titolo.get((p.get("titolo") or "").strip().lower())
                quando = _ora(p["quando"]) if p.get("quando") else (
                    x["quando"] if x else (dt.datetime.strptime(f"{r['Data']} {r['Ora']}", "%d/%m/%Y %H:%M")
                                           .replace(tzinfo=TZ) if r.get("Data") else None))
                righe.append({
                    "piattaforma": piat, "canale": canale, "views": int(p["views"]), "quando": quando,
                    "campagna": (x or {}).get("campagna") or r.get("Campagna") or "da verificare",
                    "codice": (x or {}).get("codice") or r.get("Clip") or "?",
                    "durata": _durata(x["mp4"]) if x else None,
                    "eta_h": (adesso - quando).total_seconds() / 3600 if quando else None})
    return righe


def _gruppi(righe):
    """Aggiunge ordine nel giorno, clip nel giorno, stessa campagna nei 7 giorni prima, ore dal post prima."""
    per = defaultdict(list)
    for r in righe:
        if r["quando"]:
            per[(r["piattaforma"], r["canale"])].append(r)
    for lista in per.values():
        lista.sort(key=lambda r: r["quando"])
        giorno = defaultdict(int)
        for i, r in enumerate(lista):
            giorno[r["quando"].date()] += 1
            r["ordine"] = giorno[r["quando"].date()]
            prima = [y for y in lista[:i] if (r["quando"] - y["quando"]).days < 7]
            r["stessa_campagna_7g"] = sum(1 for y in prima if y["campagna"] == r["campagna"])
            r["ore_dal_prima"] = min([(r["quando"] - y["quando"]).total_seconds() / 3600 for y in prima] or [None],
                                     key=lambda v: v if v is not None else 1e9)
        for r in lista:
            r["nel_giorno"] = giorno[r["quando"].date()]
    return per


CHIAVI = {
    "ora (Roma)": lambda r: r["quando"].strftime("%H:%M"),
    "ordine nel giorno": lambda r: r["ordine"],
    "clip nello stesso giorno": lambda r: r["nel_giorno"],
    "campagna": lambda r: r["campagna"],
    "stessa campagna nei 7 giorni prima": lambda r: "0" if not r["stessa_campagna_7g"] else (
        "1-3" if r["stessa_campagna_7g"] <= 3 else "4+"),
    "ore dal post precedente": lambda r: None if r["ore_dal_prima"] is None else (
        "<6" if r["ore_dal_prima"] < 6 else "6-12" if r["ore_dal_prima"] < 12 else "12+"),
    "durata": lambda r: None if not r["durata"] else (
        "<25 s" if r["durata"] < 25 else "25-32 s" if r["durata"] < 32 else "32-40 s" if r["durata"] < 40 else "40+ s"),
}


def tabella(lista, chiave, minimo):
    g = defaultdict(list)
    for r in lista:
        k = CHIAVI[chiave](r)
        if k is not None:
            g[str(k)].append(r["views"])
    return [(k, st.median(v), len(v), len(v) < minimo) for k, v in sorted(g.items())]


def analizza(c, adesso=None):
    adesso = adesso or dt.datetime.now(TZ)
    minimo = c.get("analisi", {}).get("min_campione", 5)
    tutte = raccogli(c, adesso)
    mature = [r for r in tutte if r["eta_h"] is not None and r["eta_h"] >= 44]
    per = _gruppi(mature)
    out = [f"# Analisi views per caratteristica · {adesso:%d/%m/%Y %H:%M}",
           f"Post letti: {len(tutte)}; maturi (uscite da almeno 44 ore, con data): {len(mature)}. "
           f"Sotto {minimo} clip = campione piccolo, non decidere da solo quel gruppo.", ""]
    sintesi = []
    for (piat, can), lista in sorted(per.items()):
        recenti = [r for r in lista if (adesso - r["quando"]).days < 7]
        med7 = f"{st.median([r['views'] for r in recenti]):.0f}" if recenti else "da verificare"
        out += [f"## {piat} · {can}", f"Clip mature: {len(lista)} · ultimi 7 giorni: {len(recenti)} "
                f"(mediana {med7})", ""]
        migliore = None
        for chiave in CHIAVI:
            t = tabella(lista, chiave, minimo)
            if len(t) < 2:
                continue
            out += [f"**{chiave}**", "", "| gruppo | mediana views | clip | nota |", "|---|---|---|---|"]
            out += [f"| {k} | {m:.0f} | {n} | {'campione piccolo' if p else ''} |" for k, m, n, p in t]
            out.append("")
            ok = [x for x in t if not x[3]]
            if len(ok) >= 2:
                hi, lo = max(ok, key=lambda x: x[1]), min(ok, key=lambda x: x[1])
                scarto = hi[1] - lo[1]
                if migliore is None or scarto > migliore[0]:
                    migliore = (scarto, chiave, hi, lo)
        sintesi.append((piat, can, len(recenti), med7, migliore))
    sett = c.get("analisi", {}).get("registro_settimane")
    reg = Path(sett).expanduser() if sett else c["cartella_lavoro"] / "REGISTRO-SETTIMANE.md"
    if not reg.exists():
        reg.write_text("# Registro settimane\n\n| data | piattaforma | canale | clip 7 gg | mediana 7 gg | "
                       "variabile più forte | meglio | peggio | decisione |\n|---|---|---|---|---|---|---|---|---|\n",
                       encoding="utf-8")
    with open(reg, "a", encoding="utf-8") as fh:
        for piat, can, n, med, m in sintesi:
            var, hi, lo = (m[1], f"{m[2][0]} ({m[2][1]:.0f}, n={m[2][2]})", f"{m[3][0]} ({m[3][1]:.0f}, n={m[3][2]})") \
                if m else ("da verificare", "", "")
            fh.write(f"| {adesso:%d/%m/%Y} | {piat} | {can} | {n} | {med} | {var} | {hi} | {lo} | da scrivere |\n")
    out += ["## Cosa fare adesso", "1. Leggi la variabile più forte per ogni piattaforma (registro settimane).",
            "2. Cambia UNA sola regola in config.json (canali.<id>.piattaforme o limiti) e scrivi la decisione "
            "nella colonna «decisione».", "3. Il sabato dopo confronta la mediana a 7 giorni con questa."]
    f = c["cartella_lavoro"] / f"ANALISI-{adesso:%Y-%m-%d}.md"
    f.write_text("\n".join(out) + "\n", encoding="utf-8")
    log(c, f"analisi: {len(mature)} post maturi -> {f.name}, registro {reg}")
    return f
