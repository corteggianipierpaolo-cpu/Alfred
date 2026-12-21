"""Fonte: scarica (yt-dlp, solo il pezzo che serve) e trascrive (faster-whisper, parola per parola)."""
import json
import re
from pathlib import Path

from .base import esegui, log, secondi


def nome_fonte(ordine):
    if ordine.get("nome"):
        return ordine["nome"]
    base = re.sub(r"[^a-z0-9]+", "-", (ordine.get("creator", "") + "-" + ordine["fonte"].rstrip("/").split("/")[-1]).lower())
    da = ordine.get("da")
    return (base.strip("-")[:50] + (f"-{int(secondi(da))}" if da else "")).strip("-")


def procura(c, ordine):
    """Ritorna il percorso del video locale. ordine['fonte'] = file locale o link."""
    f = ordine["fonte"]
    if not f.startswith("http"):
        p = Path(f).expanduser()
        if not p.exists():
            raise FileNotFoundError(p)
        return p
    out = c["cartella_lavoro"] / "fonti" / f"{nome_fonte(ordine)}.mp4"
    if out.exists():
        return out
    cmd = ["yt-dlp", "-q", "--no-warnings", "-f", c.get("formato_download", "bv*[height<=1080]+ba/b[height<=1080]"),
           "--merge-output-format", "mp4", "-o", str(out)]
    if ordine.get("da") and ordine.get("a"):
        cmd += ["--download-sections", f"*{ordine['da']}-{ordine['a']}"]
    log(c, f"scarico {f}")
    esegui(cmd + [f])
    return out


def trascrivi(c, video, suggerimento=""):
    """Crea <video>.parole.json = {"parole": [{"w","s","e"}], "frasi": [{"s","e","t"}]} (riusa se esiste)."""
    out = Path(str(video).rsplit(".", 1)[0] + ".parole.json")
    if out.exists():
        return json.loads(out.read_text(encoding="utf-8"))
    from faster_whisper import WhisperModel
    log(c, f"trascrivo {Path(video).name} (modello {c.get('whisper', 'small.en')})")
    m = WhisperModel(c.get("whisper", "small.en"), device="cpu", compute_type="int8")
    import subprocess
    import numpy as np                                   # audio letto con ffmpeg: niente dipendenza da PyAV
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0
    segs, _ = m.transcribe(audio, word_timestamps=True, vad_filter=True,
                           language=c.get("lingua_fonte", "en"),
                           initial_prompt=suggerimento or None)   # nomi giusti (creator, gioco)
    parole, frasi = [], []
    for s in segs:
        frasi.append({"s": round(s.start, 2), "e": round(s.end, 2), "t": s.text.strip()})
        for w in s.words or []:
            parole.append({"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)})
    dati = {"parole": parole, "frasi": frasi}
    out.write_text(json.dumps(dati, ensure_ascii=False), encoding="utf-8")
    return dati


def correggi(dati, correzioni):
    """Corregge le parole che whisper sbaglia sempre (es. {"Turroch": "Turok"}), da config della campagna."""
    for p in dati["parole"]:
        for k, v in (correzioni or {}).items():
            p["w"] = re.sub(k, v, p["w"], flags=re.I)
    for f in dati["frasi"]:
        for k, v in (correzioni or {}).items():
            f["t"] = re.sub(k, v, f["t"], flags=re.I)
    return dati


def testo_con_tempi(dati, da=0, a=None):
    """Trascrizione leggibile per l'AI: una frase per riga con [m:ss]."""
    righe = []
    for f in dati["frasi"]:
        if f["s"] >= da and (a is None or f["s"] < a):
            s = int(f["s"])
            righe.append(f"[{s // 60}:{s % 60:02d}] {f['t']}")
    return "\n".join(righe)
