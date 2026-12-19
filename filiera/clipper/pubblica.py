"""Programmazione sulle piattaforme con le API ufficiali e gratuite.

- YouTube: caricamento con publishAt (il video resta privato e YouTube lo pubblica all'orario).
- Instagram: l'API non programma, quindi la clip si pubblica all'orario dal Mac (comando `uscite`, ogni 5 min),
  con caricamento diretto del file (upload «resumable», niente hosting esterno).
- TikTok: nessuna API gratuita senza app approvata: la clip va in una lista per TikTok Studio.
"""
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .collegamenti import GRAPH, meta_token, youtube_credenziali


def youtube(acc, video, copertina, titolo, descrizione, tag, quando_utc):
    """Ritorna l'id del video. quando_utc = 'AAAA-MM-GGTHH:MM:SSZ'."""
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    creds, stato, nota = youtube_credenziali(acc)
    if not creds:
        raise RuntimeError(f"YouTube {stato}: {nota}")
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    body = {"snippet": {"title": titolo[:100], "description": descrizione[:4900],
                        "tags": [t.lstrip("#") for t in tag][:15], "categoryId": acc.get("categoria", "24")},
            "status": {"privacyStatus": "private", "publishAt": quando_utc, "selfDeclaredMadeForKids": False}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), chunksize=-1, resumable=True))
    res = None
    while res is None:
        _, res = req.next_chunk()
    vid = res["id"]
    if copertina and Path(copertina).exists():
        try:                                  # serve il canale verificato; se non va, resta il fotogramma
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(copertina))).execute()
        except Exception:
            pass
    return vid


def _graph(metodo, url, dati=None, headers=None, corpo=None):
    if dati is not None:
        corpo = urllib.parse.urlencode(dati).encode()
    req = urllib.request.Request(url, data=corpo, method=metodo, headers=headers or {})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())


def instagram(acc, video, didascalia, attesa=600):
    """Pubblica ORA un Reel. Ritorna (id_media, permalink)."""
    t = meta_token(acc)
    if not t or not t.get("ig_user_id"):
        raise RuntimeError("Instagram: token Meta o ig_user_id mancante")
    tok, ig = t["access_token"], t["ig_user_id"]
    cont = _graph("POST", f"{GRAPH}/{ig}/media", {"media_type": "REELS", "upload_type": "resumable",
                                                    "caption": didascalia[:2200], "share_to_feed": "true",
                                                    "access_token": tok})
    dati = Path(video).read_bytes()
    _graph("POST", f"https://rupload.facebook.com/ig-api-upload/v21.0/{cont['id']}", corpo=dati,
           headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(len(dati))})
    fine = time.time() + attesa
    while time.time() < fine:
        st = _graph("GET", f"{GRAPH}/{cont['id']}?fields=status_code&access_token={tok}")
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise RuntimeError("Instagram ha rifiutato il video")
        time.sleep(10)
    pub = _graph("POST", f"{GRAPH}/{ig}/media_publish", {"creation_id": cont["id"], "access_token": tok})
    info = _graph("GET", f"{GRAPH}/{pub['id']}?fields=permalink&access_token={tok}")
    return pub["id"], info.get("permalink", "")
