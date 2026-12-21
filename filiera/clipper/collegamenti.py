"""Controllo dei collegamenti agli account: YouTube (API), Meta/Instagram (API), TikTok Studio e Content Rewards
(profilo Chrome dedicato). Non scrive mai password: dice solo cosa è valido, cosa scade e cosa va rifatto.

Esito per ogni (canale, servizio): ok | scade (entro 7 giorni) | scaduto | manca | da verificare.
"""
import datetime as dt
import json
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from .base import log

YT_SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly",
             "https://www.googleapis.com/auth/youtube"]
GRAPH = "https://graph.facebook.com/v21.0"
PAGINE = {  # servizio -> (pagina da aprire, parole nell'indirizzo che vogliono dire «non sei dentro»)
    "tiktok": ("https://www.tiktok.com/tiktokstudio/upload", ("login", "signup")),
    "content_rewards": ("https://contentrewards.com/c/submissions", ("login", "sign-in", "signin", "auth")),
}


def _p(x):
    return Path(x).expanduser() if x else None


def youtube_credenziali(acc, scopes=YT_SCOPES):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    tok = _p(acc.get("token"))
    if not tok or not tok.exists():
        return None, "manca", "nessun token: rifare l'accesso YouTube una volta"
    creds = Credentials.from_authorized_user_file(str(tok))
    if not creds.valid:
        if not creds.refresh_token:
            return None, "scaduto", "token senza rinnovo: rifare l'accesso"
        try:
            creds.refresh(Request())
            tok.write_text(creds.to_json())
        except Exception as e:
            return None, "scaduto", f"rinnovo rifiutato ({str(e)[:80]}): rifare l'accesso"
    return creds, "ok", ""


def controlla_youtube(acc):
    creds, stato, nota = youtube_credenziali(acc)
    if not creds:
        return stato, nota
    from googleapiclient.discovery import build
    r = build("youtube", "v3", credentials=creds, cache_discovery=False).channels().list(part="snippet", mine=True).execute()
    ch = (r.get("items") or [{}])[0]
    if acc.get("canale_id") and ch.get("id") != acc["canale_id"]:
        return "scaduto", f"il token è del canale «{ch.get('snippet', {}).get('title')}», non di quello giusto"
    return "ok", ch.get("snippet", {}).get("title", "")


def meta_token(acc):
    f = _p(acc.get("token_file"))
    return json.loads(f.read_text()) if f and f.exists() else None


def controlla_meta(acc):
    t = meta_token(acc)
    if not t or not t.get("access_token"):
        return "manca", "nessun token Meta (file token_file)"
    q = urllib.parse.urlencode({"input_token": t["access_token"], "access_token": t["access_token"]})
    try:
        with urllib.request.urlopen(f"{GRAPH}/debug_token?{q}", timeout=20) as r:
            d = json.loads(r.read()).get("data", {})
    except Exception as e:
        return "scaduto", f"Meta rifiuta il token ({str(e)[:80]})"
    if not d.get("is_valid"):
        return "scaduto", "token Meta non valido: rifarlo"
    scad = d.get("expires_at") or 0
    if scad:
        giorni = (dt.datetime.fromtimestamp(scad) - dt.datetime.now()).days
        if giorni < 7:
            return "scade", f"il token Meta scade tra {giorni} giorni"
    if "instagram_content_publish" not in d.get("scopes", []):
        return "da verificare", "manca il permesso instagram_content_publish"
    return "ok", ""


def controlla_chrome(servizio, acc):
    """Apre la pagina nel profilo Chrome dedicato (senza finestra) e guarda se finisce sul login."""
    prof = _p(acc.get("profilo_chrome"))
    if not prof or not prof.exists():
        return "manca", f"profilo Chrome {prof} inesistente: fare l'accesso una volta"
    url, parole = PAGINE[servizio]
    codice = (
        "import sys\nfrom playwright.sync_api import sync_playwright\n"
        "with sync_playwright() as p:\n"
        "    b = p.chromium.launch_persistent_context(sys.argv[1], channel='chrome', headless=True)\n"
        "    pg = b.new_page(); pg.goto(sys.argv[2], timeout=45000); pg.wait_for_timeout(4000)\n"
        "    print(pg.url); b.close()\n")
    try:
        r = subprocess.run([sys.executable, "-c", codice, str(prof), url], capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return "da verificare", "la pagina non risponde"
    if r.returncode != 0:
        err = r.stderr.strip().splitlines()[-1:] or ["?"]
        if "ProcessSingleton" in r.stderr or "already in use" in r.stderr:
            return "da verificare", "profilo Chrome aperto in un'altra finestra: chiuderla"
        return "da verificare", f"Chrome non parte ({err[0][:80]})"
    finale = r.stdout.strip().splitlines()[-1].lower() if r.stdout.strip() else ""
    if any(w in finale for w in parole):
        return "scaduto", "rimanda al login: rifare l'accesso nel profilo dedicato"
    return "ok", ""


def controlla_tutto(c, servizi=None):
    righe = []
    for cid, can in c["canali"].items():
        for serv, acc in (can.get("account") or {}).items():
            if servizi and serv not in servizi:
                continue
            try:
                if serv == "youtube":
                    stato, nota = controlla_youtube(acc)
                elif serv in ("instagram", "meta"):
                    stato, nota = controlla_meta(acc)
                elif serv in PAGINE:
                    stato, nota = controlla_chrome(serv, acc)
                else:
                    continue
            except Exception as e:
                stato, nota = "da verificare", str(e)[:120]
            righe.append({"canale": cid, "servizio": serv, "stato": stato, "nota": nota})
    lav = c["cartella_lavoro"]
    (lav / "collegamenti.json").write_text(json.dumps(
        {"controllo": dt.datetime.now().isoformat(timespec="minutes"), "esiti": righe}, indent=1, ensure_ascii=False))
    md = ["# Collegamenti agli account", f"Controllo: {dt.datetime.now():%d/%m/%Y %H:%M}", "",
          "| Canale | Servizio | Stato | Cosa fare |", "|---|---|---|---|"]
    md += [f"| {r['canale']} | {r['servizio']} | {r['stato'].upper() if r['stato'] != 'ok' else 'ok'} | {r['nota']} |"
           for r in righe]
    (lav / "COLLEGAMENTI.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    guasti = [r for r in righe if r["stato"] != "ok"]
    for r in guasti:
        log(c, f"COLLEGAMENTO {r['canale']}/{r['servizio']}: {r['stato']} - {r['nota']}")
    if guasti:
        avvisa(f"{len(guasti)} collegamenti da sistemare", ", ".join(f"{r['canale']} {r['servizio']}" for r in guasti))
    return righe


def ok(esiti, canale, servizio):
    return any(r["canale"] == canale and r["servizio"] == servizio and r["stato"] in ("ok", "scade") for r in esiti)


def avvisa(titolo, testo):
    """Notifica sul Mac (gratis, nessun servizio esterno). Altrove non fa nulla."""
    if sys.platform == "darwin":
        t = testo.replace('"', "'")[:200]
        subprocess.run(["osascript", "-e", f'display notification "{t}" with title "Clipping: {titolo}"'],
                       capture_output=True)
