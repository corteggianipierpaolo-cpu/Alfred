"""Montaggio 9:16 1080x1920 a schermo intero: pause tagliate, ritaglio sul volto, cambi di inquadratura
(zoom massimo 1,1x), gancio in alto, sottotitoli grandi parola per parola. Solo ffmpeg (+ OpenCV se c'è)."""
import re
from pathlib import Path

from .base import RADICE, esegui, ffprobe, secondi

W, H = 1080, 1920


def intervalli(parole, a, b, pausa=0.35, pad=0.08, pezzo_max=4.5):
    """Pezzi da tenere (secondi della fonte): si saltano le pause > pausa; pezzi lunghi divisi tra due parole."""
    w = [p for p in parole if p["s"] >= a - 0.05 and p["e"] <= b + 0.05]
    if not w:
        return [(a, b)], []
    iv, cur = [], [max(a, w[0]["s"] - pad), w[0]["e"] + pad, w[0]["s"]]
    for p in w[1:]:
        if p["s"] - (cur[1] - pad) > pausa:
            iv.append(cur[:2]); cur = [p["s"] - pad, p["e"] + pad, p["s"]]
        elif p["s"] - cur[2] > pezzo_max:                     # cambio inquadratura tra due parole
            m = (cur[1] - pad + p["s"]) / 2
            iv.append([cur[0], m]); cur = [m, p["e"] + pad, p["s"]]
        else:
            cur[1] = p["e"] + pad
    iv.append(cur[:2])
    out = []
    for s, e in iv:
        s, e = max(a, s), min(b + 0.3, e)
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        elif e - s > 0.15:
            out.append((s, e))
    return out, w


def mappa(iv):
    """Funzione: secondo della fonte -> secondo della clip montata."""
    def f(t):
        acc = 0.0
        for s, e in iv:
            if t < s:
                return acc
            if t <= e:
                return acc + t - s
            acc += e - s
        return acc
    return f


def centro_volto(video, a, b, larghezza):
    """x del centro del volto (pixel della fonte), mediana su 8 fotogrammi. None se OpenCV manca o nessun volto."""
    try:
        import cv2
        casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    except (ImportError, AttributeError):                  # OpenCV assente o 5.x: si ritaglia al centro
        return None
    cap = cv2.VideoCapture(str(video))
    xs = []
    for i in range(8):
        cap.set(cv2.CAP_PROP_POS_MSEC, (a + (b - a) * (i + 0.5) / 8) * 1000)
        ok, fr = cap.read()
        if not ok:
            continue
        g = cv2.cvtColor(cv2.resize(fr, (640, int(640 * fr.shape[0] / fr.shape[1]))), cv2.COLOR_BGR2GRAY)
        facce = casc.detectMultiScale(g, 1.1, 6, minSize=(40, 40))
        if len(facce):
            x, y, w, h = max(facce, key=lambda f: f[2] * f[3])
            xs.append((x + w / 2) * larghezza / 640)
    cap.release()
    return sorted(xs)[len(xs) // 2] if xs else None


def _ass_t(t):
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _colore(hexrgb):
    h = hexrgb.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}&"


PAROLACCE = re.compile(r"\b(fuck|shit|bitch)", re.I)


def pulisci(w, censura):
    return PAROLACCE.sub(lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), w) if censura else w


def scrivi_ass(path, parole, f, durata, gancio, stile):
    """Sottotitoli: gruppi di max 3 parole, la parola detta colorata e più grande. Gancio grande 3 s, poi testata."""
    col = _colore(stile.get("colore_parola", "FFE600"))
    font = stile.get("font_ass", "Poppins Black")
    righe = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Sub,{font},{stile.get('dim_sottotitoli', 108)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,2,2,70,70,{stile.get('margine_sottotitoli', 610)},1",
        f"Style: Gancio,{font},88,&H00FFFFFF,&H00FFFFFF,&H00101010,&H00101010,-1,0,0,0,100,100,0,0,3,18,0,8,90,90,330,1",
        f"Style: Testata,{font},44,&H00FFFFFF,&H00FFFFFF,&H00101010,&HA0101010,-1,0,0,0,100,100,0,0,3,10,0,8,120,120,190,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    if gancio:
        g = gancio.upper()
        righe.append(f"Dialogue: 2,{_ass_t(0)},{_ass_t(min(3.0, durata))},Gancio,,0,0,0,,{{\\fad(0,150)}}{g}")
        if durata > 3.2:
            righe.append(f"Dialogue: 2,{_ass_t(3.0)},{_ass_t(durata)},Testata,,0,0,0,,{g}")
    gruppi, cur = [], []
    for i, p in enumerate(parole):
        cur.append(p)
        fine_frase = p["w"][-1:] in ".!?,"
        pausa = i + 1 < len(parole) and parole[i + 1]["s"] - p["e"] > 0.3
        if len(cur) == 3 or fine_frase or pausa or len("".join(x["w"] for x in cur)) > 14:
            gruppi.append(cur); cur = []
    if cur:
        gruppi.append(cur)
    for gi, gr in enumerate(gruppi):
        fine_gr = f(gr[-1]["e"])
        prossimo = f(gruppi[gi + 1][0]["s"]) if gi + 1 < len(gruppi) else durata
        if prossimo - fine_gr < 0.5:
            fine_gr = prossimo
        for k, p in enumerate(gr):
            s = f(p["s"])
            e = f(gr[k + 1]["s"]) if k + 1 < len(gr) else fine_gr
            if e - s < 0.04:
                continue
            cens = stile.get("censura", True)
            testo = " ".join(
                (f"{{\\c{col}\\fscx112\\fscy112}}{pulisci(x['w'], cens).upper()}{{\\r}}" if j == k
                 else pulisci(x["w"], cens).upper()) for j, x in enumerate(gr))
            righe.append(f"Dialogue: 1,{_ass_t(s)},{_ass_t(e)},Sub,,0,0,0,,{testo}")
    Path(path).write_text("\n".join(righe) + "\n", encoding="utf-8")


def monta(c, video, scheda, dati, out, stile):
    a = scheda.get("_s") or secondi(scheda["inizio"])
    b = scheda.get("_e") or secondi(scheda["fine"])
    iv, parole = intervalli(dati["parole"], a, b)
    f = mappa(iv)
    durata = sum(e - s for s, e in iv)
    info = ffprobe(video)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    sw, sh = int(v["width"]), int(v["height"])
    cw, ch = (min(sw, sh * 9 / 16), sh) if sw / sh > 9 / 16 else (sw, sw * 16 / 9)
    cx = centro_volto(video, a, b, sw) or sw / 2
    zmax = min(1.1, float(stile.get("zoom_max", 1.1)))
    zoom = [1.0, round(1 + (zmax - 1) * 0.6, 3)]
    off = max(0.0, a - 2)                                  # salto veloce: ffmpeg legge solo da qui
    parti, cat = [], ""
    for i, (s, e) in enumerate(iv):
        z = zoom[i % 2]
        w_, h_ = int(cw / z) // 2 * 2, int(ch / z) // 2 * 2
        x = int(min(max(cx - w_ / 2, 0), sw - w_)); y = int((sh - h_) / 2)
        parti.append(f"[0:v]trim=start={s - off:.3f}:end={e - off:.3f},setpts=PTS-STARTPTS,"
                     f"crop={w_}:{h_}:{x}:{y},scale={W}:{H}:flags=lanczos,setsar=1,fps=30[v{i}];"
                     f"[0:a]atrim=start={s - off:.3f}:end={e - off:.3f},asetpts=PTS-STARTPTS[a{i}];")
        cat += f"[v{i}][a{i}]"
    out = Path(out)
    ass = out.with_suffix(".ass")
    scrivi_ass(ass, parole, f, durata, scheda.get("gancio", ""), stile)
    fonts = RADICE / "brand" / "fonts"
    grafo = "".join(parti) + f"{cat}concat=n={len(iv)}:v=1:a=1[vc][ac];" \
            f"[vc]subtitles=filename='{ass}':fontsdir='{fonts}'[vo];[ac]loudnorm=I=-14:TP=-1.5:LRA=11[ao]"
    esegui(["ffmpeg", "-y", "-v", "error", "-ss", f"{off:.3f}", "-i", str(video), "-filter_complex", grafo,
            "-map", "[vo]", "-map", "[ao]", "-c:v", c.get("encoder", "libx264"), "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", str(out)])
    return {"durata": round(durata, 2), "tagli": len(iv), "volto_x": round(cx), "ass": str(ass)}
