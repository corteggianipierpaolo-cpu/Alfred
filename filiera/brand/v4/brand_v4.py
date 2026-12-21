"""Brand v4 di The Build Room (15/12/2026): un sistema di locandine con 4 formati che ruotano.

Tutti i formati condividono la stessa «cornice» (così il feed è riconoscibile):
  - firma in alto a sinistra: marchio BR + THE BUILD ROOM (Poppins), logo campagna in alto a destra;
  - titoli in Poppins Black maiuscolo, crema #F2F0EA, parola chiave in giallo #FFE600;
  - la barra di avanzamento (rosso #FF4A3D, testina crema) sotto il titolo: è il segno del brand;
  - testo solo tra l'8% e il 62% dell'altezza, il 22% in basso resta libero.
Cambia solo l'impaginazione:
  TITOLO  = 2-3 righe sopra la testa, ultima riga gialla             (storie, spoiler, default)
  NUMERO  = numero gigante giallo + riga sotto                       (gancio con $, %, K, M, x)
  CITAZIONE = virgolette gialle, frase detta + pillola col nome      (opinioni nette, frasi forti)
  ETICHETTA = bollino giallo (HOT TAKE, HOW TO...) + titolo          (scontri, consigli, domande)
Uso diretto: python3 brand/v4/brand_v4.py  -> rifà gli esempi in brand/v4/esempi/.
"""
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

D = Path(__file__).resolve().parent
FONTS = D.parent / "fonts"
W, H = 1080, 1920
INK = (14, 14, 16); CREMA = (242, 240, 234); GIALLO = (255, 230, 0); ROSSO = (255, 74, 61)
GRAFITE = (44, 44, 48); GRIGIO = (150, 150, 156)
ETICHETTE_BR = {"scontro": "HOT TAKE", "opinione": "HOT TAKE", "consiglio": "HOW TO", "domanda": "REAL QUESTION",
                "storia": "TRUE STORY", "spoiler": "WAIT FOR IT", "errore": "RED FLAG"}
ETICHETTE_GAME = {"domanda": "DID YOU SPOT THIS?", "spoiler": "WAIT FOR IT", "dettaglio": "HIDDEN DETAIL",
                  "trailer": "NEW TRAILER", "data": "RELEASE DATE", "storia": "FIRST LOOK", "opinione": "HOT TAKE",
                  "scontro": "HOT TAKE", "consiglio": "PRO TIP"}
TEMI = {
    "buildroom": dict(INK=(14, 14, 16), CREMA=(242, 240, 234), GIALLO=(255, 230, 0), ROSSO=(255, 74, 61),
                      GRAFITE=(44, 44, 48), SIGLA="BR", NOME="THE BUILD ROOM", FAMIGLIA="Poppins",
                      STILE="classico", ETICHETTE=ETICHETTE_BR, TAG_BASE="HOT TAKE"),
    # Canale giochi (ex Getaway Clips, nome scelto da Pier Paolo: Prespawn Clips, @prespawn.clips, 15/12/2026): stessa struttura, identità sua.
    # Lime = parola chiave, viola = barra a segmenti, staffe HUD attorno al titolo, font Chakra Petch.
    "getaway": dict(INK=(11, 12, 20), CREMA=(244, 241, 234), GIALLO=(200, 255, 46), ROSSO=(139, 92, 255),
                    GRAFITE=(42, 44, 58), SIGLA="", NOME="PRESPAWN", FAMIGLIA="ChakraPetch",
                    STILE="hud", ETICHETTE=ETICHETTE_GAME, TAG_BASE="FIRST LOOK"),
}
SIGLA, NOME, FAMIGLIA, STILE, TAG_BASE = "BR", "THE BUILD ROOM", "Poppins", "classico", "HOT TAKE"
ETICHETTE = ETICHETTE_BR
FIRMA_ON = True


def usa_tema(nome):
    """Cambia i colori e la firma per il canale (buildroom | getaway)."""
    g = globals()
    for k, v in TEMI[nome].items():
        g[k] = v


FORMATI = ("TITOLO", "NUMERO", "CITAZIONE", "ETICHETTA")
NUM = re.compile(r"\$?\d[\d,.]*\s?(?:%|[kKmMbB]\b|x\b|million\b|billion\b)?")


def font(peso, px):
    if FAMIGLIA != "Poppins" and peso in ("Black", "ExtraBold"):
        peso = "Bold"                                  # Chakra Petch arriva fino al Bold
    for p in (FONTS / f"{FAMIGLIA}-{peso}.ttf", FONTS / f"{FAMIGLIA}-Bold.ttf", FONTS / "Poppins-Bold.ttf"):
        if p.exists():
            return ImageFont.truetype(str(p), int(px))
    return ImageFont.load_default()


# ---------- cornice comune ----------
def _grade(im):
    """Leggero contrasto e calore: tutte le foto sembrano della stessa famiglia."""
    from PIL import ImageEnhance
    im = ImageEnhance.Contrast(im).enhance(1.08)
    im = ImageEnhance.Color(im).enhance(0.92)
    return im


def _velo(im, da, a, alpha_max, su=True):
    """Sfumatura scura (INK) tra y=da e y=a. su=True: piena in alto e sfuma verso il basso."""
    m = Image.new("L", (1, H), 0)
    for y in range(H):
        if su:
            k = 1.0 if y <= da else max(0.0, 1 - (y - da) / max(1, a - da))
        else:
            k = 0.0 if y <= da else min(1.0, (y - da) / max(1, a - da))
        m.putpixel((0, y), int(alpha_max * k))
    m = m.resize((W, H))
    return Image.composite(Image.new("RGB", (W, H), INK), im, m)


def spawn(d, x, y, h, col=None, base=None):
    """Segno del canale giochi: freccia di spawn (chevron giù) sopra la linea del terreno. (x, y) = angolo in alto a sinistra."""
    col = col or GIALLO; base = base or ROSSO
    w = h * 0.9; t = max(3, h * 0.16)
    d.line([(x, y), (x + w / 2, y + h * 0.55), (x + w, y)], fill=col, width=int(t), joint="curve")
    d.rounded_rectangle([x - h * 0.05, y + h * 0.78, x + w + h * 0.05, y + h * 0.78 + t], t / 2, fill=base)
    return w


def staffe(d, x0, y0, x1, y1, col=None, l=46, t=7):
    """Staffe HUD agli angoli di un blocco (stile mirino / schermata di gioco)."""
    col = col or GIALLO
    for cx, cy, sx, sy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        d.rectangle([min(cx, cx + sx * l), min(cy, cy + sy * t), max(cx, cx + sx * l), max(cy, cy + sy * t)], fill=col)
        d.rectangle([min(cx, cx + sx * t), min(cy, cy + sy * l), max(cx, cx + sx * t), max(cy, cy + sy * l)], fill=col)


def _hud(d, y0, y1, x0=60, x1=W - 60):
    if STILE == "hud":
        staffe(d, x0, y0, x1, y1)


def marchio(d, x, y, h):
    """BR piccolo con barra: angolo in alto a sinistra di ogni locandina."""
    if STILE == "hud":
        return spawn(d, x, y - h * 0.75, h * 0.8)
    f = font("Black", h)
    a, b = SIGLA[0], SIGLA[1]
    wb = d.textlength(a, font=f)
    d.text((x, y), a, font=f, fill=CREMA, anchor="ls")
    d.text((x + wb - h * 0.03, y), b, font=f, fill=GIALLO, anchor="ls")
    bw = d.textlength(SIGLA, font=f); by = y + h * 0.18; bh = max(3, h * 0.09)
    d.rounded_rectangle([x, by, x + bw, by + bh], bh / 2, fill=GRAFITE)
    d.rounded_rectangle([x, by, x + bw * 0.62, by + bh], bh / 2, fill=ROSSO)
    k = bh * 1.1; px = x + bw * 0.62
    d.ellipse([px - k, by + bh / 2 - k, px + k, by + bh / 2 + k], fill=CREMA)
    return bw


def firma(im, logo=None, attiva=True):
    if not attiva:        # campagne che vietano loghi e firme (es. Spyro): la cornice resta, la firma no
        return im
    # velo in alto: la firma si legge anche sopra loghi o scritte del video originale
    m = Image.new("L", (1, 64), 0)
    for y in range(64):
        m.putpixel((0, y), int(200 * max(0.0, 1 - y / 63) ** 1.4))
    im = Image.composite(Image.new("RGB", (W, H), INK), im, _alto(m))
    d = ImageDraw.Draw(im)
    bw = marchio(d, 56, 124, 66)
    d.text((56 + bw + 24, 112), NOME, font=font("Bold", 34), fill=CREMA, anchor="ls")
    if logo and Path(logo).exists():
        lg = Image.open(logo).convert("RGBA"); lg.thumbnail((220, 70))
        im.paste(lg, (W - lg.width - 56, 64), lg)
    return im


def _alto(col):
    m = Image.new("L", (W, H), 0)
    m.paste(col.resize((W, 260)), (0, 0))
    return m


def barra(d, x, y, larg, quota=0.62, spess=12):
    if STILE == "hud":    # barra di caricamento a segmenti: 10 tacche, 6 piene viola, la 7a lime = «sta caricando»
        n, gap = 10, 6; sw = (larg - gap * (n - 1)) / n; h = spess + 4
        for i in range(n):
            c = ROSSO if i < 6 else (GIALLO if i == 6 else GRAFITE)
            d.rectangle([x + i * (sw + gap), y, x + i * (sw + gap) + sw, y + h], fill=c)
        return
    d.rounded_rectangle([x, y, x + larg, y + spess], spess / 2, fill=GRAFITE)
    d.rounded_rectangle([x, y, x + larg * quota, y + spess], spess / 2, fill=ROSSO)
    k = spess * 1.35; px = x + larg * quota
    d.ellipse([px - k, y + spess / 2 - k, px + k, y + spess / 2 + k], fill=CREMA)


def _righe(testo, f, larg, d):
    righe, cur = [], ""
    for p in testo.split():
        prova = (cur + " " + p).strip()
        if d.textlength(prova, font=f) <= larg or not cur:
            cur = prova
        else:
            righe.append(cur); cur = p
    return righe + ([cur] if cur else [])


def _adatta(testo, d, larg, max_righe, da, a, peso="Black"):
    for size in range(da, a, -4):
        f = font(peso, size)
        r = _righe(testo, f, larg, d)
        if len(r) <= max_righe and all(d.textlength(x, font=f) <= larg for x in r):
            return f, size, r
    f = font(peso, a)
    return f, a, _righe(testo, f, larg, d)


def _chiavi(testo):
    """Parole gialle: quelle tra *asterischi*, altrimenti i numeri. Ritorna (testo pulito, set di parole)."""
    star = re.findall(r"\*([^*]+)\*", testo)
    pulito = testo.replace("*", "")
    if star:
        return pulito, {w for s in star for w in s.upper().split()}
    return pulito, {w for w in pulito.upper().split() if any(c.isdigit() for c in w)}


def _scrivi(d, righe, f, size, y0, chiavi, ultima_gialla, interl=1.0, centro=True, x0=None):
    alt = int(size * interl)
    for i, r in enumerate(righe):
        x = (W - d.textlength(r, font=f)) / 2 if centro else x0
        for p in r.split(" "):
            giallo = p in chiavi or (ultima_gialla and not chiavi and i == len(righe) - 1)
            d.text((x, y0 + i * alt), p, font=f, fill=GIALLO if giallo else CREMA,
                   stroke_width=max(3, size // 26), stroke_fill=INK)
            x += d.textlength(p + " ", font=f)
    return y0 + len(righe) * alt


def _ombra_testo(im, box, r=40, a=120):
    """Alone scuro morbido dietro un blocco di testo (calcolato a 1/4)."""
    m = Image.new("L", (W // 4, H // 4), 0)
    x0, y0, x1, y1 = [v // 4 for v in box]
    ImageDraw.Draw(m).rounded_rectangle([x0, y0, x1, y1], 12, fill=a)
    m = m.filter(ImageFilter.GaussianBlur(r // 4)).resize((W, H))
    return Image.composite(Image.new("RGB", (W, H), INK), im, m)


# ---------- i 4 formati ----------
def titolo(base, testo, logo=None, zona="alto"):
    testo, chiavi = _chiavi(testo.upper())
    im = _grade(base.copy())
    im = _velo(im, 120, 820, 210) if zona == "alto" else _velo(im, 700, 1250, 200, su=False)
    d = ImageDraw.Draw(im)
    f, size, righe = _adatta(testo, d, int(W * 0.86), 3, 150, 76)
    alt = int(size * 1.0)
    y0 = 200 if zona == "alto" else 1150 - alt * len(righe)
    y = _scrivi(d, righe, f, size, y0, chiavi, True)
    larg = min(int(W * 0.6), int(max(d.textlength(r, font=f) for r in righe)))
    barra(d, (W - larg) / 2, y + 40, larg)
    _hud(d, y0 - 44, y + 86)
    return firma(im, logo, FIRMA_ON)


def numero(base, numero_txt, sotto, logo=None):
    im = _grade(base.copy())
    im = _velo(im, 260, 980, 235)
    d = ImageDraw.Draw(im)
    fn, sn, _ = _adatta(numero_txt.upper(), d, int(W * 0.88), 1, 330, 120)
    y = 210
    d.text((W / 2, y), numero_txt.upper(), font=fn, fill=GIALLO, anchor="mt", stroke_width=max(4, sn // 30), stroke_fill=INK)
    bb = d.textbbox((W / 2, y), numero_txt.upper(), font=fn, anchor="mt")
    y = bb[3] + 30
    fs, ss, rs = _adatta(sotto.upper(), d, int(W * 0.8), 2, 82, 46)
    y = _scrivi(d, rs, fs, ss, y, set(), False, 1.05)
    larg = int(min(W * 0.6, d.textlength(numero_txt.upper(), font=fn)))
    barra(d, (W - larg) / 2, y + 36, larg)
    _hud(d, 170, y + 82)
    return firma(im, logo, FIRMA_ON)


def citazione(base, frase, nome="", logo=None):
    frase, chiavi = _chiavi(frase)
    im = _grade(base.copy())
    im = _velo(im, 140, 900, 225)
    d = ImageDraw.Draw(im)
    x0 = 84
    d.text((x0 - 8, 150), "“", font=font("Black", 260), fill=GIALLO)
    f, size, righe = _adatta(frase.upper(), d, int(W * 0.84), 4, 118, 64, "ExtraBold")
    y = _scrivi(d, righe, f, size, 360, chiavi, not chiavi, 1.05, centro=False, x0=x0)
    if nome:
        fp = font("SemiBold", 34); t = "— " + nome.lstrip("@").upper()
        lw = d.textlength(t, font=fp)
        d.rounded_rectangle([x0, y + 40, x0 + lw + 56, y + 40 + 66], 33, fill=CREMA)
        d.text((x0 + 28, y + 40 + 33), t, font=fp, fill=INK, anchor="lm")
        y += 106
    barra(d, x0, y + 34, int(W * 0.42))
    _hud(d, 140, y + 80, 48, W - 48)
    return firma(im, logo, FIRMA_ON)


def etichetta(base, tag, testo, logo=None, zona="alto"):
    testo, chiavi = _chiavi(testo.upper())
    im = _grade(base.copy())
    im = _velo(im, 140, 880, 215) if zona == "alto" else _velo(im, 700, 1250, 200, su=False)
    d = ImageDraw.Draw(im)
    f, size, righe = _adatta(testo, d, int(W * 0.86), 3, 140, 72)
    alt = int(size * 1.0)
    y_tag = 200 if zona == "alto" else 1150 - alt * len(righe) - 120
    ft = font("Black", 44); tag = tag.upper()
    tw = d.textlength(tag, font=ft)
    x = (W - tw - 64) / 2
    d.rounded_rectangle([x, y_tag, x + tw + 64, y_tag + 84], 14, fill=GIALLO)
    d.text((W / 2, y_tag + 44), tag, font=ft, fill=INK, anchor="mm")
    y = _scrivi(d, righe, f, size, y_tag + 120, chiavi, False)
    larg = min(int(W * 0.6), int(max(d.textlength(r, font=f) for r in righe)))
    barra(d, (W - larg) / 2, y + 40, larg)
    _hud(d, y_tag - 44, y + 86)
    return firma(im, logo, FIRMA_ON)


# ---------- scelta del formato (rotazione) ----------
def formato_per_tipo(tipo, testo):
    tipo = (tipo or "").lower()
    if tipo == "numero" or (not tipo and NUM.search(testo or "")):
        return "NUMERO"
    if tipo in ("opinione", "citazione", "frase"):
        return "CITAZIONE"
    if tipo in ("scontro", "consiglio", "domanda", "errore"):
        return "ETICHETTA"
    return "TITOLO"


def scegli(tipo, testo, ultimi):
    """ultimi = formati delle ultime locandine del profilo, dalla più recente.
    Regole: mai lo stesso formato due volte di fila; max 2 uguali nelle ultime 6 (= griglia 3x2).
    Se il formato ideale non va, si prende quello meno usato nelle ultime 6 (a parità, l'ordine di FORMATI)."""
    ideale = formato_per_tipo(tipo, testo)
    sei = list(ultimi[:5])
    def ok(fm):
        return (not ultimi or ultimi[0] != fm) and sei.count(fm) < 2
    if ok(ideale):
        return ideale
    usabili = [fm for fm in FORMATI if fm != "NUMERO" or NUM.search(testo or "")]   # NUMERO solo se c'è un numero
    cand = [fm for fm in usabili if ok(fm)] or [fm for fm in usabili if not ultimi or ultimi[0] != fm] or [fm for fm in FORMATI if not ultimi or ultimi[0] != fm]
    return min(cand, key=lambda fm: (sei.count(fm), FORMATI.index(fm)))


def componi(formato, base, testo, tipo="", nome="", logo=None, zona="alto", con_firma=True):
    """Punto unico usato da copertina.py. testo = testo copertina (2-5 parole; *parola* = gialla).
    con_firma=False per le campagne che vietano loghi/firme (scheda: "senza_firma": true)."""
    global FIRMA_ON
    FIRMA_ON = con_firma
    if formato == "NUMERO":
        m = NUM.search(testo)
        if m:
            n = m.group(0).strip()
            sotto = re.sub(r"\s+", " ", testo.replace(m.group(0), " ")).strip() or "WATCH THIS"
            return numero(base, n, sotto, logo)
        formato = "TITOLO"
    if formato == "CITAZIONE":
        return citazione(base, testo, nome, logo)
    if formato == "ETICHETTA":
        return etichetta(base, ETICHETTE.get((tipo or "").lower(), TAG_BASE), testo, logo, zona)
    return titolo(base, testo, logo, zona)
