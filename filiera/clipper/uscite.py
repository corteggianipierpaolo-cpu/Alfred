"""Testi da copiare, controllo qualità, posto in calendario, limiti, registro."""
import csv
import datetime as dt
import json
from pathlib import Path

from .base import ffprobe, log

# ---------- testi ----------

def scrivi_testi(path, s, giorno, ora, camp):
    piat = camp.get("piattaforme", {"TikTok": "pagata", "Instagram": "pagata", "YouTube": "pagata"})
    righe = [f"CODICE: {s['id']}", f"CAMPAGNA: {s.get('_campagna', '')}", f"ORARIO: {giorno:%d/%m/%Y} {ora} (ora di Roma)", "PIATTAFORME:"]
    righe += [f"- {k}: {v}" for k, v in piat.items()]
    righe += ["", f"GANCIO: {s['gancio']}", "", "TITOLO YOUTUBE:", s["titolo_youtube"], "",
              "TITOLO TIKTOK / INSTAGRAM:", s["titolo_tiktok_ig"], "",
              "CAPTION (da copiare):", s["caption"], "", " ".join(s["hashtag"]), ""]
    # versioni per piattaforma (regole 20/12): TikTok con parole che la gente cerca, Instagram con riga da condividere
    if s.get("caption_tiktok"):
        righe += ["CAPTION TIKTOK:", s["caption_tiktok"], "", " ".join(s["hashtag"]), ""]
    if s.get("caption_instagram"):
        righe += ["CAPTION INSTAGRAM:", s["caption_instagram"], "", " ".join(s["hashtag"]), ""]
    if str(camp.get("piattaforme", {}).get("Instagram", "")).startswith("pagata"):
        righe += ["NOTA INSTAGRAM: attivare l'etichetta «partnership retribuita» (campagna con permesso).", ""]
    righe += [
              f"FONTE: {s['creator']} · {s['fonte_link']} · {s['inizio']}-{s['fine']}",
              f"MOTIVO: {s.get('motivo', '')}",
              f"CONTROLLO AUTOMATICO {dt.datetime.now():%d/%m %H:%M}: superato. Da guardare prima di programmare."]
    Path(path).write_text("\n".join(righe) + "\n", encoding="utf-8")


# ---------- controllo qualità del video ----------

def controlla_video(path, min_s=20, max_s=50):
    err = []
    info = ffprobe(path)
    v = [s for s in info["streams"] if s["codec_type"] == "video"]
    if not v:
        return ["nessuna traccia video"]
    if (int(v[0]["width"]), int(v[0]["height"])) != (1080, 1920):
        err.append(f"formato {v[0]['width']}x{v[0]['height']} (serve 1080x1920)")
    if not any(s["codec_type"] == "audio" for s in info["streams"]):
        err.append("senza audio")
    d = float(info["format"]["duration"])
    if not min_s <= d <= max_s:
        err.append(f"durata {d:.1f}s fuori da {min_s}-{max_s}s")
    out = _cropdetect(path)
    if out and (out[0] < 1000 or out[1] < 1800):
        err.append(f"bande nere ({out[0]}x{out[1]} di immagine utile)")
    return err


def _cropdetect(path):
    import subprocess
    r = subprocess.run(["ffmpeg", "-v", "info", "-ss", "3", "-i", str(path), "-vf", "cropdetect=24:2:0",
                        "-frames:v", "60", "-f", "null", "-"], capture_output=True, text=True)
    righe = [x for x in r.stderr.splitlines() if "crop=" in x]
    if not righe:
        return None
    w, h = righe[-1].split("crop=")[1].split(":")[:2]
    return int(w), int(h)


# ---------- calendario e limiti ----------

def _storico(c):
    f = c["cartella_lavoro"] / "fatti" / "storico.json"
    return f, (json.loads(f.read_text()) if f.exists() else [])


def limiti_ok(c, ordine, giorno, nuove_fonte=0):
    _, st = _storico(c)
    lim = c.get("limiti", {})
    fonte = ordine.get("fonte_link") or ordine["fonte"]
    if sum(1 for x in st if x["fonte"] == fonte) + nuove_fonte >= lim.get("per_episodio", 3):
        return "massimo clip per episodio raggiunto"
    sett = giorno.isocalendar()[:2]
    n = sum(1 for x in st if x["campagna"] == ordine["campagna"]
            and dt.date.fromisoformat(x["giorno"]).isocalendar()[:2] == sett)
    if n >= lim.get("per_settimana_campagna", 5):
        return "massimo clip a settimana per la campagna raggiunto"
    return None


def prossimo_posto(c, ordine, canale_id, da=None):
    """Primo (giorno, ora) libero nei prossimi 8 giorni per il canale, rispettando i limiti."""
    can = c["canali"][canale_id]
    nome = can.get("nome_file", canale_id)
    _, st = _storico(c)
    presi = {(x["giorno"], x["ora"], x["canale"]) for x in st}
    giorno = da or (dt.date.today() + dt.timedelta(days=1))
    for k in range(8):
        g = giorno + dt.timedelta(days=k)
        if limiti_ok(c, ordine, g):
            continue
        cart = c["da_programmare"] / g.isoformat()
        for ora in can.get("orari", ["13:00", "17:00", "23:00"]):
            hhmm = ora.replace(":", "")
            occupato = cart.exists() and any(cart.glob(f"{hhmm}_{nome}_*.mp4"))
            if not occupato and (g.isoformat(), ora, canale_id) not in presi:
                return g, ora
    return None, None


def segna(c, ordine, s, giorno, ora, canale_id):
    f, st = _storico(c)
    st.append({"id": s["id"], "fonte": ordine.get("fonte_link") or ordine["fonte"], "campagna": ordine["campagna"],
               "canale": canale_id, "giorno": giorno.isoformat(), "ora": ora,
               "creata": dt.datetime.now().isoformat(timespec="minutes")})
    f.write_text(json.dumps(st, indent=1, ensure_ascii=False))


# ---------- registro (CSV sempre; Google Sheet se configurato) ----------

COLONNE = ["Settimana", "Data", "Ora", "Canale", "Clip", "Campagna", "Piattaforma", "Stato", "Link",
           "Inviato a CR", "Views", "Guadagno", "Note"]


def registra(c, s, giorno, ora, camp, nota=""):
    sett = f"{giorno.isocalendar()[0]}-W{giorno.isocalendar()[1]:02d}"
    righe = [[sett, giorno.strftime("%d/%m/%Y"), ora, s["canale"], s["id"], camp["nome"], p, "pronto",
              "", "", "", "", nota] for p in camp.get("piattaforme", {"TikTok": 1, "Instagram": 1, "YouTube": 1})
             if "NO" not in str(camp.get("piattaforme", {}).get(p, ""))]
    f = c["cartella_lavoro"] / "registro.csv"
    nuovo = not f.exists()
    with open(f, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if nuovo:
            w.writerow(COLONNE)
        w.writerows(righe)
    g = c.get("google_sheet") or {}
    if g.get("id") and g.get("token"):
        try:
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build
            cred = Credentials.from_authorized_user_file(str(Path(g["token"]).expanduser()))
            build("sheets", "v4", credentials=cred).spreadsheets().values().append(
                spreadsheetId=g["id"], range=g.get("foglio", "Registro") + "!A1", valueInputOption="USER_ENTERED",
                body={"values": righe}).execute()
        except Exception as e:                       # il CSV resta: si ricarica dopo
            log(c, f"registro Google non aggiornato ({e}); righe salvate in registro.csv")
    return len(righe)


def aggiorna_registro(c, giorno, ora, clip, piattaforma, stato, link=""):
    """Mette stato e link sulla riga (data, ora, clip, piattaforma); se non c'è, la aggiunge. CSV + Google Sheet."""
    data = giorno.strftime("%d/%m/%Y")
    chiave = lambda r: (r[1], r[2], r[4], r[6].lower()) == (data, ora, clip, piattaforma.lower())
    f = c["cartella_lavoro"] / "registro.csv"
    righe = list(csv.reader(open(f, encoding="utf-8"))) if f.exists() else [COLONNE]
    trovata = False
    for r in righe[1:]:
        if len(r) >= 9 and chiave(r):
            r[7], r[8] = stato, link or r[8]
            trovata = True
    if not trovata:
        sett = f"{giorno.isocalendar()[0]}-W{giorno.isocalendar()[1]:02d}"
        righe.append([sett, data, ora, "", clip, "", piattaforma, stato, link, "", "", "", ""])
    with open(f, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(righe)
    g = c.get("google_sheet") or {}
    if not (g.get("id") and g.get("token")):
        return
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        sh = build("sheets", "v4", credentials=Credentials.from_authorized_user_file(
            str(Path(g["token"]).expanduser())), cache_discovery=False).spreadsheets().values()
        foglio = g.get("foglio", "Registro")
        val = sh.get(spreadsheetId=g["id"], range=f"{foglio}!A1:M2000").execute().get("values", [])
        for i, r in enumerate(val[1:], start=2):
            r = r + [""] * (13 - len(r))
            if chiave(r):
                sh.update(spreadsheetId=g["id"], range=f"{foglio}!H{i}:I{i}", valueInputOption="USER_ENTERED",
                          body={"values": [[stato, link or r[8]]]}).execute()
                return
        sh.append(spreadsheetId=g["id"], range=f"{foglio}!A1", valueInputOption="USER_ENTERED",
                  body={"values": [righe[-1]]}).execute()
    except Exception as e:
        log(c, f"registro Google non aggiornato ({e})")
