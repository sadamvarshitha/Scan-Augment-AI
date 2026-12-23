"""OCR service: Tesseract (via pytesseract) with optional PaddleOCR. Results are never simulated."""
import shutil
import cv2
import numpy as np

try:
    import pytesseract
    from pytesseract import Output
except Exception:  # pragma: no cover
    pytesseract = None

INSTALL_HELP = ("Tesseract not found. Install: Ubuntu/Debian `sudo apt install tesseract-ocr`; macOS `brew install tesseract`; "
                "Windows: https://github.com/UB-Mannheim/tesseract/wiki then add it to PATH (or set TESSERACT_CMD).")

ENGINES = {
    "tesseract_smart": {"label": "Tesseract SMART (orientation fix + preprocessing, best real result)", "kind": "smart", "config": "--oem 3 --psm 3"},
    "tesseract_auto": {"label": "Tesseract (auto page segmentation, psm 3)", "kind": "tesseract", "config": "--oem 3 --psm 3"},
    "tesseract_block": {"label": "Tesseract (uniform block, psm 6)", "kind": "tesseract", "config": "--oem 3 --psm 6"},
    "paddleocr": {"label": "PaddleOCR (optional)", "kind": "paddle", "config": ""},
}
_paddle = None


def _paddle_available():
    try:
        import paddleocr  # noqa
        return True
    except Exception:
        return False


def status():
    import os
    cmd = os.environ.get("TESSERACT_CMD")
    if cmd and pytesseract:
        pytesseract.pytesseract.tesseract_cmd = cmd
    ok = bool(pytesseract and shutil.which(pytesseract.pytesseract.tesseract_cmd or "tesseract"))
    ver = None
    if ok:
        try:
            ver = str(pytesseract.get_tesseract_version())
        except Exception:
            ok = False
    return {"tesseract": ok, "tesseract_version": ver, "paddleocr": _paddle_available(),
            "engines": [{"id": k, "label": v["label"], "available": (ok if v["kind"] in ("tesseract", "smart") else _paddle_available())} for k, v in ENGINES.items()],
            "help": None if ok else INSTALL_HELP}


def _score(data):
    """Total 'confident characters': rewards recovering more text AND being confident. Uses only real OCR output."""
    tot = 0.0
    for c, t in zip(data["conf"], data["text"]):
        t = str(t).strip()
        try: c = float(c)
        except Exception: continue
        if t and c >= 0:
            tot += sum(ch.isalnum() for ch in t) * c / 100.0
    return tot


def _prep_variants(img):
    """Candidate images for OCR. The original pixels are never altered on disk."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    h, w = g.shape
    if g.mean() < 110:                       # light text on dark background -> invert
        g = 255 - g
    long_side = max(h, w)
    if long_side < 2000:                      # upscale small images (Tesseract wants ~30px text height)
        f = min(3.0, 2000.0 / long_side); g = cv2.resize(g, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
    elif long_side > 4200:
        f = 4200.0 / long_side; g = cv2.resize(g, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    g = cv2.copyMakeBorder(g, 30, 30, 30, 30, cv2.BORDER_CONSTANT, value=int(np.median(g)))
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(g)
    bg = cv2.medianBlur(cv2.resize(g, None, fx=0.25, fy=0.25), 31); bg = cv2.resize(bg, (g.shape[1], g.shape[0]))
    flat = cv2.normalize(cv2.divide(g, np.maximum(bg, 1), scale=255), None, 0, 255, cv2.NORM_MINMAX)  # removes shadows / uneven light
    _, otsu = cv2.threshold(cv2.GaussianBlur(flat, (3, 3), 0), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return [("grayscale", g), ("flattened", flat), ("clahe", clahe), ("otsu", otsu)]


def _osd_angle(g):
    """Rotation Tesseract suggests (0/90/180/270). Needs osd.traineddata; returns 0 if unavailable or unsure."""
    try:
        o = pytesseract.image_to_osd(g, config="--psm 0", output_type=Output.DICT)
        return int(o.get("rotate", 0)) if float(o.get("orientation_conf", 0)) >= 2.0 else 0
    except Exception:
        return 0


def _rot_old(g, ang):
    return {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(ang) is None and g or cv2.rotate(g, {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}[ang])


def _smart(img, lang):
    base = _prep_variants(img)
    angle = _osd_angle(base[0][1])
    best = None; tried = []; warnings = []
    angles = [angle] + ([a for a in (0, 180) if a != angle] if angle == 0 else [])
    for ang in angles:
        for name, g in base:
            gg = _rot(g, ang)
            for psm in (3, 6):
                cfg = f"--oem 3 --psm {psm}"
                data = pytesseract.image_to_data(gg, lang=lang, config=cfg, output_type=Output.DICT)
                sc = _score(data); tried.append({"variant": name, "psm": psm, "rotate": ang, "score": round(sc, 1)})
                if best is None or sc > best[0]:
                    best = (sc, data, gg, cfg, name, psm, ang)
            if best and best[0] > 0 and ang == angles[0] and name == "flattened" and len(angles) > 1:
                pass
        if best and best[0] > 40 and ang == angles[0]:
            break                                   # good enough with the first orientation
    sc, data, gg, cfg, name, psm, ang = best
    text = pytesseract.image_to_string(gg, lang=lang, config=cfg)
    confs = [float(c) for c, t in zip(data["conf"], data["text"]) if str(t).strip() and float(c) >= 0]
    mc = round(float(np.mean(confs)), 1) if confs else None
    if not text.strip():
        warnings.append("No text could be recognised. Possible reasons: very low resolution, heavy blur, handwriting, or a page without printed text. Try a sharper or higher-resolution scan.")
    elif mc is not None and mc < 60:
        warnings.append(f"Low OCR confidence ({mc}). The text below may contain mistakes; review and correct it manually.")
    return {"text": text.strip(), "mean_confidence": mc, "word_count": len(confs), "warnings": warnings,
            "chosen": {"variant": name, "psm": psm, "rotated_degrees": ang}, "candidates_tried": len(tried)}


def run_ocr(img, engine="tesseract_smart", lang="eng"):
    if engine not in ENGINES:
        raise ValueError("Unknown OCR engine")
    spec = ENGINES[engine]
    if spec["kind"] == "smart":
        if not status()["tesseract"]:
            raise RuntimeError(INSTALL_HELP)
        r = _smart(img, lang); r["engine"] = engine; return r
    if spec["kind"] == "tesseract":
        st = status()
        if not st["tesseract"]:
            raise RuntimeError(INSTALL_HELP)
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB) if img.ndim == 3 else img
        data = pytesseract.image_to_data(rgb, lang=lang, config=spec["config"], output_type=Output.DICT)
        text = pytesseract.image_to_string(rgb, lang=lang, config=spec["config"])
        confs = [float(c) for c, t in zip(data["conf"], data["text"]) if str(t).strip() and float(c) >= 0]
        return {"engine": engine, "text": text.strip(), "mean_confidence": round(float(np.mean(confs)), 1) if confs else None,
                "word_count": len(confs)}
    global _paddle
    if not _paddle_available():
        raise RuntimeError("PaddleOCR not installed. Optional: `pip install paddlepaddle paddleocr`.")
    if _paddle is None:
        from paddleocr import PaddleOCR
        _paddle = PaddleOCR(use_angle_cls=True, lang="en")
    res = _paddle.ocr(img, cls=True)
    lines, confs = [], []
    for page in res or []:
        for item in page or []:
            lines.append(item[1][0]); confs.append(float(item[1][1]) * 100)
    return {"engine": engine, "text": "\n".join(lines), "mean_confidence": round(float(np.mean(confs)), 1) if confs else None,
            "word_count": len(lines)}


def _rot(g, ang):
    m = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}
    return cv2.rotate(g, m[ang]) if ang in m else g
