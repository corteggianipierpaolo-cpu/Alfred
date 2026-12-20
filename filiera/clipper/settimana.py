"""La settimana del sabato: legge DA-PROGRAMMARE da domenica a sabato, trova i buchi, controlla i collegamenti,
programma YouTube (API), mette Instagram in uscita automatica, prepara la lista TikTok Studio, riempie la coda
degli invii a Content Rewards e aggiorna il registro. Scrive SETTIMANA-<data>.md, il resoconto unico.

Stato di ogni clip accanto al video: ORA_canale_CODICE.uscite.json (così niente si carica due volte).
"""
import datetime as dt
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from . import collegamenti, pubblica, uscite
from .base import log

TZ = ZoneInfo("Europe/Rome")
GIORNI = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"]
NOME_FILE = re.compile(r"^(\d{4})_([a-z]+)_([A-Za-z]+)(\d*)\.mp4$")


def sezioni(testo):
    sez, cur = {}, None
    for riga in testo.splitlines():
        m = re.match(r"^([A-ZÀ-Ü][A-ZÀ-Ü /]+)(?:\([^)]*\))?:\s*(.*)$", riga)
        if m and len(m.group(1).strip()) > 3:
            cur = m.group(1).strip()
            sez[cur] = m.group(2).strip()
        elif cur:
            sez[cur] += "\n" + riga
    return {k: v.strip() for k, v in sez.items()}


def _voce(sez, *inizi):
    for k, v in sez.items():
        if any(k.startswith(i) for i in inizi):
            return v
    return ""


def leggi_clip(c, mp4):
    m = NOME_FILE.match(mp4.name)
    if not m:
        return None
    ora = f"{m.group(1)[:2]}:{m.group(1)[2:]}"
    can_id = next((k for k, v in c["canali"].items() if v.get("nome_file", k) == m.group(2)), m.group(2))
    base = mp4.with_suffix("")
    testi = Path(str(base) + "_testi.txt")
    sez = sezioni(testi.read_text(encoding="utf-8")) if testi.exists() else {}
    piat = {}
    for riga in _voce(sez, "PIATTAFORME").splitlines():
        mm = re.match(r"-\s*([A-Za-z]+):\s*(.*)", riga.strip())
        if mm:
            piat[mm.group(1).lower()] = not mm.group(2).strip().upper().startswith("NO")
    camp = sez.get("CAMPAGNA", "").strip()
    if camp not in c["campagne"]:                           # file vecchi: campagna dalla sigla del codice
        camp = next((k for k, v in c["campagne"].items()
                     if v.get("sigla") == m.group(3) and v["canale"] == can_id), "")
    cop = next((Path(str(base) + e) for e in ("_copertina.jpg", "_copertina.png") if Path(str(base) + e).exists()), None)
    giorno = dt.date.fromisoformat(mp4.parent.name)
    quando = dt.datetime.combine(giorno, dt.time(int(ora[:2]), int(ora[3:])), TZ)
    capt = _voce(sez, "CAPTION")
    capt_ig = _voce(sez, "CAPTION INSTAGRAM") or capt         # versione per piattaforma, se c'è
    capt_tt = _voce(sez, "CAPTION TIKTOK") or capt
    return {"mp4": mp4, "copertina": cop, "testi": testi if testi.exists() else None, "giorno": giorno, "ora": ora,
            "quando": quando, "canale": can_id, "codice": m.group(3) + m.group(4), "campagna": camp,
            "piattaforme": {k: piat.get(k, True) for k in ("youtube", "instagram", "tiktok")},
            "titolo_yt": _voce(sez, "TITOLO YOUTUBE").splitlines()[0] if _voce(sez, "TITOLO YOUTUBE") else "",
            "titolo_tt": _voce(sez, "TITOLO TIKTOK").splitlines()[0] if _voce(sez, "TITOLO TIKTOK") else "",
            "caption": capt, "caption_ig": capt_ig, "caption_tt": capt_tt, "hashtag": re.findall(r"#\w+", capt)}


def regola_piattaforma(c, x, piattaforma, accettate):
    """Regole per piattaforma da config (canali.<id>.piattaforme.<p>): orari, max al giorno, ore tra due post,
    max clip della stessa campagna in 7 giorni. Ritorna None se va bene, altrimenti il motivo.
    Senza regole in config non blocca nulla (comportamento di prima)."""
    r = c["canali"].get(x["canale"], {}).get("piattaforme", {}).get(piattaforma)
    if not r:
        return None
    if r.get("orari") and x["ora"] not in r["orari"]:
        return f"orario {x['ora']} non usato su {piattaforma} (orari {', '.join(r['orari'])})"
    stesso = [y for y in accettate if y["canale"] == x["canale"]]
    if sum(1 for y in stesso if y["giorno"] == x["giorno"]) >= r.get("max_al_giorno", 99):
        return f"già {r['max_al_giorno']} clip quel giorno su {piattaforma}"
    ore = r.get("ore_min_tra_post")
    if ore and any(abs((x["quando"] - y["quando"]).total_seconds()) < ore * 3600 for y in stesso):
        return f"meno di {ore} ore dal post precedente su {piattaforma}"
    n = r.get("max_campagna_7g")
    if n and x["campagna"] and sum(1 for y in stesso if y["campagna"] == x["campagna"]
                                   and 0 <= (x["quando"] - y["quando"]).days < 7) >= n:
        return f"già {n} clip di {x['campagna']} in 7 giorni su {piattaforma}"
    return None


def stato(clip):
    f = clip["mp4"].with_suffix(".uscite.json")
    return f, (json.loads(f.read_text()) if f.exists() else {})


def periodo(oggi=None):
    """Da domenica a sabato. Il sabato: la settimana che parte domani (regola del sabato)."""
    oggi = oggi or dt.date.today()
    if oggi.weekday() == 5:
        dom = oggi + dt.timedelta(days=1)
    else:                                                    # altri giorni: la settimana in corso
        dom = oggi - dt.timedelta(days=(oggi.weekday() + 1) % 7)
    return dom, dom + dt.timedelta(days=6)


def accoda_cr(c, clip, piattaforma, url=""):
    f = c.get("coda_invii_cr")
    camp = c["campagne"].get(clip["campagna"], {})
    if not f or not camp.get("cr_id"):
        return False
    f = Path(f).expanduser()
    coda = json.loads(f.read_text()) if f.exists() else []
    vid = f"{clip['codice']}-{piattaforma}-{clip['giorno']:%m%d}"
    if any(x.get("id") == vid for x in coda):
        return True
    coda.append({"id": vid, "canale": clip["canale"], "campagna_id": camp["cr_id"], "piattaforma": piattaforma,
                 "uscita": clip["quando"].isoformat(), "url": url, "testo": clip["titolo_tt"] or clip["titolo_yt"]})
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(coda, indent=1, ensure_ascii=False))
    return True


def programma(c, da=None, a=None, davvero=False):
    da, a = (da, a) if da else periodo()
    esiti = collegamenti.controlla_tutto(c)
    clip, buchi = [], []
    for k in range((a - da).days + 1):
        g = da + dt.timedelta(days=k)
        cart = c["da_programmare"] / g.isoformat()
        trovate = [x for x in (leggi_clip(c, p) for p in sorted(cart.glob("*.mp4"))) if x] if cart.exists() else []
        clip += trovate
        for cid, can in c["canali"].items():
            for ora in can.get("orari", []):
                if not any(x["canale"] == cid and x["ora"] == ora for x in trovate):
                    buchi.append((g, ora, cid))
    adesso = dt.datetime.now(TZ)
    tiktok, fatti, problemi = [], [], []
    accettate = {"youtube": [], "instagram": [], "tiktok": []}
    clip.sort(key=lambda x: x["quando"])
    for x in clip:
        st0 = stato(x)[1]
        for p in accettate:                                  # regole per piattaforma (config): dove non va, si toglie
            if x["piattaforme"][p] and p not in st0:
                motivo = regola_piattaforma(c, x, p, accettate[p])
                if motivo:
                    x["piattaforme"][p] = False
                    problemi.append(f"{x['codice']} {x['giorno']:%d/%m} {x['ora']}: niente {p} ({motivo})")
                    continue
            if x["piattaforme"][p]:
                accettate[p].append(x)
    for x in clip:
        f, st = stato(x)
        acc = c["canali"].get(x["canale"], {}).get("account", {})
        if x["quando"] <= adesso + dt.timedelta(minutes=20):
            problemi.append(f"{x['codice']} {x['giorno']} {x['ora']}: orario troppo vicino o passato, saltata")
            continue
        if not x["testi"] or not x["titolo_yt"]:
            problemi.append(f"{x['codice']} {x['giorno']} {x['ora']}: manca il file testi")
            continue
        desc = x["caption"]
        # YouTube
        if x["piattaforme"]["youtube"] and "youtube" not in st:
            if not collegamenti.ok(esiti, x["canale"], "youtube"):
                problemi.append(f"{x['codice']}: YouTube non collegato per {x['canale']}")
            elif davvero:
                try:
                    q = x["quando"].astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                    vid = pubblica.youtube(acc["youtube"], x["mp4"], x["copertina"], x["titolo_yt"], desc,
                                           x["hashtag"], q)
                    url = f"https://youtube.com/shorts/{vid}"
                    st["youtube"] = {"id": vid, "url": url, "programmata": q}
                    accoda_cr(c, x, "youtube", url)
                    uscite.aggiorna_registro(c, x["giorno"], x["ora"], x["codice"], "YouTube", "programmato", url)
                    fatti.append(f"{x['codice']} YouTube programmata {x['giorno']:%d/%m} {x['ora']}")
                except Exception as e:
                    problemi.append(f"{x['codice']}: YouTube errore {str(e)[:120]}")
            else:
                fatti.append(f"(prova) {x['codice']} YouTube {x['giorno']:%d/%m} {x['ora']}: «{x['titolo_yt']}»")
        # Instagram: uscita automatica all'orario (comando `uscite`)
        if x["piattaforme"]["instagram"] and "instagram" not in st:
            if collegamenti.ok(esiti, x["canale"], "instagram"):
                if davvero:
                    st["instagram"] = {"stato": "in attesa", "quando": x["quando"].isoformat()}
                    uscite.aggiorna_registro(c, x["giorno"], x["ora"], x["codice"], "Instagram", "programmato", "")
                fatti.append(f"{'(prova) ' if not davvero else ''}{x['codice']} Instagram esce da sola alle {x['ora']}")
            else:
                tiktok.append(("Instagram", x))
        # TikTok: lista per TikTok Studio
        if x["piattaforme"]["tiktok"] and "tiktok" not in st:
            tiktok.append(("TikTok", x))
        if davvero:
            f.write_text(json.dumps(st, indent=1, ensure_ascii=False))
    rep = resoconto(c, da, a, clip, buchi, esiti, fatti, problemi, tiktok, davvero)
    if buchi or problemi:
        collegamenti.avvisa("settimana", f"{len(buchi)} posti vuoti, {len(problemi)} problemi")
    return rep


def resoconto(c, da, a, clip, buchi, esiti, fatti, problemi, manuali, davvero):
    r = [f"# Settimana {da:%d/%m} – {a:%d/%m/%Y}" + ("" if davvero else " (PROVA: niente caricato)"),
         f"Preparato {dt.datetime.now(TZ):%d/%m %H:%M}. Clip pronte: {len(clip)}. Posti vuoti: {len(buchi)}.", ""]
    guasti = [e for e in esiti if e["stato"] != "ok"]
    r += ["## Collegamenti"] + ([f"- {e['canale']} {e['servizio']}: **{e['stato']}** {e['nota']}" for e in guasti]
                               or ["- tutti ok"]) + [""]
    r += ["## Calendario"]
    for k in range((a - da).days + 1):
        g = da + dt.timedelta(days=k)
        oggi = sorted([x for x in clip if x["giorno"] == g], key=lambda x: x["ora"])
        vuoti = [f"{o} {cid}" for (gg, o, cid) in buchi if gg == g]
        r.append(f"- **{GIORNI[g.weekday()]} {g:%d/%m}**: " + (", ".join(f"{x['ora']} {x['canale']} {x['codice']}"
                                                                        for x in oggi) or "niente")
                 + (f" · vuoti: {', '.join(vuoti)}" if vuoti else ""))
    r += ["", "## Fatto"] + ([f"- {x}" for x in fatti] or ["- niente"])
    r += ["", "## Problemi"] + ([f"- {x}" for x in problemi] or ["- nessuno"])
    r += ["", "## Da programmare a mano (TikTok Studio / Instagram non collegato)"]
    for piat, x in sorted(manuali, key=lambda t: t[1]["quando"]):
        r += [f"### {piat} · {GIORNI[x['giorno'].weekday()]} {x['giorno']:%d/%m} {x['ora']} · {x['canale']} {x['codice']}",
              f"- video: `{x['mp4']}`", f"- copertina: `{x['copertina']}`", f"- titolo: {x['titolo_tt']}",
              "- caption:", "```", x["caption_tt"] if piat == "TikTok" else x["caption_ig"], "```"]
    out = c["cartella_lavoro"] / f"SETTIMANA-{da:%Y-%m-%d}.md"
    out.write_text("\n".join(r) + "\n", encoding="utf-8")
    log(c, f"settimana {da}–{a}: {len(clip)} clip, {len(buchi)} vuoti, {len(problemi)} problemi -> {out.name}")
    return out


def esci(c, davvero=True):
    """Ogni 5 minuti: pubblica su Instagram le clip arrivate all'orario e le mette in coda per Content Rewards."""
    adesso = dt.datetime.now(TZ)
    for f in sorted(c["da_programmare"].glob("*/*.uscite.json")):
        st = json.loads(f.read_text())
        ig = st.get("instagram") or {}
        if ig.get("stato") != "in attesa" or dt.datetime.fromisoformat(ig["quando"]) > adesso:
            continue
        x = leggi_clip(c, f.with_name(f.name.replace(".uscite.json", ".mp4")))
        if not x or adesso - x["quando"] > dt.timedelta(hours=2):
            ig["stato"] = "saltata (troppo tardi)"
        elif davvero:
            try:
                acc = c["canali"][x["canale"]]["account"]["instagram"]
                mid, link = pubblica.instagram(acc, x["mp4"], f"{x['titolo_tt']}\n\n{x['caption_ig']}")
                ig.update({"stato": "pubblicata", "id": mid, "url": link, "ora": adesso.isoformat(timespec="minutes")})
                accoda_cr(c, x, "instagram", link)
                uscite.aggiorna_registro(c, x["giorno"], x["ora"], x["codice"], "Instagram", "pubblicato", link)
            except Exception as e:
                ig["tentativi"] = ig.get("tentativi", 0) + 1
                ig["errore"] = str(e)[:200]
                if ig["tentativi"] >= 3:
                    ig["stato"] = "errore"
                    collegamenti.avvisa("Instagram", f"{x['codice']} non pubblicata: {str(e)[:80]}")
        st["instagram"] = ig
        f.write_text(json.dumps(st, indent=1, ensure_ascii=False))
