"""Copertina v4 da un fotogramma della fonte (brand/v4/brand_v4.py), volto spostato in basso sotto il titolo."""
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageFilter

from .base import RADICE, esegui, secondi

sys.path.insert(0, str(RADICE / "brand" / "v4"))
import brand_v4  # noqa: E402

W, H = 1080, 1920


def fotogramma(video, t, cx=None):
    """Fotogramma 9:16 a schermo intero centrato su cx (pixel della fonte)."""
    with tempfile.TemporaryDirectory() as d:
        png = Path(d) / "f.png"
        esegui(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", str(png)])
        im = Image.open(png).convert("RGB")
    sw, sh = im.size
    cw = min(sw, int(sh * 9 / 16))
    x = int(min(max((cx or sw / 2) - cw / 2, 0), sw - cw))
    return im.crop((x, 0, x + cw, sh)).resize((W, int(sh * W / cw)), Image.LANCZOS)


def base_copertina(fr, giu=420):
    """Fondo: il fotogramma sfocato; sopra il fotogramma nitido spostato in basso di `giu` px (spazio al titolo)."""
    fondo = fr.resize((W, H)).filter(ImageFilter.GaussianBlur(40))
    fondo.paste(fr.crop((0, 0, W, min(fr.height, H - giu))), (0, giu))
    return fondo


def storico_formati(c, canale):
    f = c["cartella_lavoro"] / "fatti" / f"formati-{canale}.json"
    return f, (json.loads(f.read_text()) if f.exists() else [])


def miglior_istante(video, a, b, n=10):
    """Istante più nitido con un volto visibile (OpenCV); senza OpenCV il centro della clip."""
    try:
        import cv2
        casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    except (ImportError, AttributeError):
        return (a + b) / 2
    cap, best = cv2.VideoCapture(str(video)), ((a + b) / 2, -1.0)
    for i in range(n):
        t = a + (b - a) * (i + 0.5) / n
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, fr = cap.read()
        if not ok:
            continue
        g = cv2.cvtColor(cv2.resize(fr, (640, int(640 * fr.shape[0] / fr.shape[1]))), cv2.COLOR_BGR2GRAY)
        nitidezza = cv2.Laplacian(g, cv2.CV_64F).var()
        facce = casc.detectMultiScale(g, 1.1, 6, minSize=(40, 40))
        punti = nitidezza * (2 if len(facce) else 1)
        if punti > best[1]:
            best = (t, punti)
    cap.release()
    return best[0]


def crea(c, video, scheda, out, cx, tema, logo=None):
    t = scheda.get("copertina_t") or miglior_istante(video, scheda.get("_s") or secondi(scheda["inizio"]),
                                                     scheda.get("_e") or secondi(scheda["fine"]))
    base = base_copertina(fotogramma(video, float(t), cx), c.get("copertina_spostamento", 420))
    brand_v4.usa_tema(tema)
    f, ultimi = storico_formati(c, scheda["canale"])
    formato = scheda.get("copertina_formato") or "TITOLO"
    if ultimi and (ultimi[0] == formato or ultimi[:5].count(formato) >= 2):        # regola di rotazione del brand
        formato = brand_v4.scegli(scheda.get("tipo", ""), scheda["copertina_testo"], ultimi)
    im = brand_v4.componi(formato, base, scheda["copertina_testo"], scheda.get("tipo", ""),
                          scheda.get("creator", ""), logo, con_firma=not scheda.get("senza_firma"))
    im.convert("RGB").save(out, "JPEG", quality=90)
    f.write_text(json.dumps([formato] + ultimi[:11]))
    return formato
