import io
import os
import re

import numpy as np
import pymupdf as fitz  # PyMuPDF
import pytesseract
from PIL import Image, ImageFilter, ImageOps, ImageSequence

from app.core.config import resolve_path, settings
from app.core.storage import read_file

if os.path.exists(settings.TESSERACT_CMD):
    pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD

MAX_SIDE = 3200  # au-delà, Tesseract devient très lent
MIN_SIDE = 1800  # en dessous, les chiffres sont mal lus : on agrandit
MAX_DARK_COLUMN = 0.4  # au-delà de cette part de pixels sombres, une colonne n'est pas du texte
_LANGS: str | None = None
# Dossier de langues du projet (ex. ajout de « ara » sans droits administrateur) ; vide ou absent
# (image Docker, qui installe ses langues) = celui de Tesseract. Variable d'environnement plutôt que
# --tessdata-dir : pytesseract ne transmet pas correctement un chemin contenant des espaces.
_TESSDATA = resolve_path(settings.TESSDATA_DIR) if settings.TESSDATA_DIR else None
if _TESSDATA and _TESSDATA.is_dir():
    os.environ["TESSDATA_PREFIX"] = str(_TESSDATA)


def _langs() -> str:
    """Langues demandées ET réellement installées (évite l'erreur si « ara » manque)."""
    global _LANGS
    if _LANGS is None:
        try:
            available = set(pytesseract.get_languages(config=""))
        except Exception:
            available = set()
        wanted = [lang for lang in settings.OCR_LANGS.split("+") if not available or lang in available]
        _LANGS = "+".join(wanted) or "eng"
    return _LANGS


def _best_angle(gray: Image.Image) -> float:
    """Inclinaison du texte (-8° à +8°) : l'angle qui maximise la netteté des lignes de texte."""
    small = gray.copy()
    small.thumbnail((700, 700))
    # Colonne de couleur ou photo : ces aplats sombres ne sont pas du texte et feraient croire à une inclinaison
    is_text = (np.asarray(small) < 128).mean(axis=0) < MAX_DARK_COLUMN
    best, best_score, base = 0.0, -1.0, -1.0
    for a in np.arange(-8.0, 8.01, 0.5):
        rotated = small.rotate(float(a), resample=Image.BILINEAR, fillcolor=255)
        score = float((np.asarray(rotated)[:, is_text] < 128).sum(axis=1).astype(float).var())
        if abs(a) < 1e-9:
            base = score
        if score > best_score:
            best, best_score = float(a), score
    return best if best_score > base * 1.05 and abs(best) >= 0.5 else 0.0


def _orientation(img: Image.Image) -> int:
    """Rotation (0/90/180/270, sens horaire) détectée par Tesseract OSD ; 0 si incertain."""
    try:
        small = img.copy()
        small.thumbnail((1400, 1400))
        osd = pytesseract.image_to_osd(small, output_type=pytesseract.Output.DICT)
        if float(osd.get("orientation_conf", 0)) >= 2:
            return int(osd.get("rotate", 0)) % 360
    except Exception:
        pass
    return 0


def _prepare(img: Image.Image) -> tuple[Image.Image, bool]:
    """Niveaux de gris, mise à l'échelle, contraste, redressement, débruitage.
    Retourne (image, déformée) : si l'image a été pivotée, les zones sources ne sont plus fiables."""
    img = img.convert("L")
    w, h = img.size
    longest = max(w, h)
    if longest < MIN_SIDE:
        scale = MIN_SIDE / longest
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    elif longest > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE))
    img = ImageOps.autocontrast(img)
    moved = False
    if settings.PREPROCESS:
        if settings.PREPROCESS_ROTATE:
            r = _orientation(img)
            if r:
                img, moved = img.rotate(-r, expand=True, fillcolor=255), True
        angle = _best_angle(img)
        if angle:
            img, moved = img.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=255), True
        img = img.filter(ImageFilter.MedianFilter(3))
    return img, moved


ARABIC_LETTER = re.compile(r"[ء-ي]")
MIN_ARABIC_LETTERS = 3


def _has_arabic_line(lines: list[str]) -> bool:
    """Vrai texte arabe : une ligne majoritairement en lettres arabes (« فاتورة رقم 777 »). Des lettres arabes
    isolées dans une ligne latine sont des parasites : chiffres sur fond sombre lus de droite à gauche."""
    for line in lines:
        arabic = len(ARABIC_LETTER.findall(line))
        letters = len(re.findall(r"[^\W\d_]", line))
        if arabic >= MIN_ARABIC_LETTERS and arabic * 2 >= letters:
            return True
    return False


def _read(img: Image.Image, langs: str) -> dict:
    return pytesseract.image_to_data(img, lang=langs, output_type=pytesseract.Output.DICT)


def _ocr_image(img: Image.Image, page_no: int) -> tuple[str, float, list[dict]]:
    """Retourne (texte, confiance 0-100, mots avec coordonnées normalisées 0..1).
    Avec l'arabe installé : sans vraie ligne arabe, la page est relue en langues latines seules (l'arabe y
    inversait des chiffres : « 06 12 34 56 78 » lu « 8 56 34 12 06 »)."""
    langs = _langs()
    data = _read(img, langs)
    latin = "+".join(lang for lang in langs.split("+") if lang != "ara")
    if latin and latin != langs and any(ARABIC_LETTER.search(w) for w in data["text"]):
        lines: dict[tuple, list[str]] = {}
        for i, word in enumerate(data["text"]):
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            lines.setdefault(key, []).append(word)
        if not _has_arabic_line([" ".join(ws) for ws in lines.values()]):
            data = _read(img, latin)
    width, height = img.size
    lines: dict[tuple, list[str]] = {}
    words: list[dict] = []
    confs: list[float] = []
    for i, raw in enumerate(data["text"]):
        word = raw.strip()
        if not word:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(word)
        try:
            c = float(data["conf"][i])
        except (TypeError, ValueError):
            c = -1.0
        if c >= 0:
            confs.append(c)
        left, top, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        words.append(
            {
                "t": word,
                "p": page_no,
                "x0": left / width,
                "y0": top / height,
                "x1": (left + w) / width,
                "y1": (top + h) / height,
                "c": c if c >= 0 else None,  # confiance Tesseract du mot (0-100), pour la confiance de chaque champ
            }
        )
    text = "\n".join(" ".join(ws) for ws in lines.values())
    return text, (sum(confs) / len(confs) if confs else 0.0), words


def _ocr_page(img: Image.Image, page_no: int) -> tuple[str, float, list[dict]]:
    prepared, moved = _prepare(img)
    text, conf, words = _ocr_image(prepared, page_no)
    return text, conf, ([] if moved else words)  # image pivotée : pas de zones sources pour cette page


def extract_text(path: str, mime: str) -> tuple[str, str, float, list[dict]]:
    """Retourne (texte, méthode, confiance OCR 0-100, mots localisés).
    Le fichier est déchiffré en mémoire. PDF natif d'abord, OCR Tesseract sinon."""
    data = read_file(path)
    texts: list[str] = []
    confs: list[float] = []
    words: list[dict] = []
    used_ocr = False

    if mime == "application/pdf":
        with fitz.open(stream=data, filetype="pdf") as pdf:
            for i, page in enumerate(pdf):
                if i >= settings.MAX_PAGES:
                    break
                native = page.get_text().strip()
                if len(native) >= 40:
                    pw, ph = page.rect.width, page.rect.height
                    for w in page.get_text("words"):
                        words.append(
                            {
                                "t": w[4],
                                "p": i + 1,
                                "x0": w[0] / pw,
                                "y0": w[1] / ph,
                                "x1": w[2] / pw,
                                "y1": w[3] / ph,
                                "c": 100.0,
                            }
                        )
                    texts.append(native)
                    confs.append(100.0)
                    continue
                pix = page.get_pixmap(dpi=settings.OCR_DPI)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                t, c, ws = _ocr_page(img, i + 1)
                texts.append(t)
                confs.append(c)
                words.extend(ws)
                used_ocr = True
    else:
        used_ocr = True
        with Image.open(io.BytesIO(data)) as im:
            for i, frame in enumerate(ImageSequence.Iterator(im)):
                if i >= settings.MAX_PAGES:
                    break
                t, c, ws = _ocr_page(ImageOps.exif_transpose(frame), i + 1)
                texts.append(t)
                confs.append(c)
                words.extend(ws)

    avg = sum(confs) / len(confs) if confs else 0.0
    return "\n\n".join(texts), ("ocr" if used_ocr else "pdf-natif"), round(avg, 1), words
