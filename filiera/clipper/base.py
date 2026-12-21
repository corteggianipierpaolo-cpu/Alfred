"""Cose comuni: configurazione, tempi, comandi esterni, log."""
import datetime as dt
import json
import shutil
import subprocess
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent          # cartella filiera/


def carica_config(path):
    """Legge config.json del cliente. I percorsi con ~ diventano assoluti."""
    p = Path(path).expanduser().resolve()
    c = json.loads(p.read_text(encoding="utf-8"))
    c["_file"] = str(p)
    lav = Path(c.get("cartella_lavoro", p.parent)).expanduser()
    c["cartella_lavoro"] = lav
    c["da_programmare"] = Path(c.get("da_programmare", lav / "DA-PROGRAMMARE")).expanduser()
    for k in ("fonti", "lavoro", "coda", "fatti", "da-rivedere"):
        (lav / k).mkdir(parents=True, exist_ok=True)
    return c


def secondi(t):
    """'1:02:03' | '12:31' | 12.5 -> secondi (float)."""
    if isinstance(t, (int, float)):
        return float(t)
    s = 0.0
    for x in str(t).strip().split(":"):
        s = s * 60 + float(x)
    return s


def mmss(s):
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def esegui(cmd, **kw):
    """Lancia un comando; se fallisce alza un errore con le ultime righe di output."""
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} fallito: {(r.stderr or r.stdout)[-800:]}")
    return r.stdout


def ffprobe(path):
    out = esegui(["ffprobe", "-v", "error", "-show_entries",
                  "format=duration:stream=codec_type,width,height,r_frame_rate", "-of", "json", str(path)])
    return json.loads(out)


def controlla_strumenti():
    manca = [x for x in ("ffmpeg", "ffprobe") if not shutil.which(x)]
    if manca:
        raise SystemExit(f"Mancano: {', '.join(manca)} (brew install ffmpeg)")


def log(c, testo):
    riga = f"{dt.datetime.now():%Y-%m-%d %H:%M} {testo}"
    print(riga)
    with open(c["cartella_lavoro"] / "filiera.log", "a", encoding="utf-8") as f:
        f.write(riga + "\n")
