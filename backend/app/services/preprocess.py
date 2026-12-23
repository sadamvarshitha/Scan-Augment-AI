"""Document preprocessing + heuristic quality analysis (classical computer vision, no trained model)."""
import cv2
import numpy as np

MAX_SIDE = 2000


def resize_max(img, max_side=MAX_SIDE):
    h, w = img.shape[:2]
    s = max_side / max(h, w)
    if s >= 1:
        return img
    return cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)


def to_gray(img):
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img


def normalize(gray):
    """Min-max normalise using 1st/99th percentiles (robust to specks)."""
    lo, hi = np.percentile(gray, (1, 99))
    if hi - lo < 1:
        return gray
    return np.clip((gray.astype(np.float32) - lo) * 255.0 / (hi - lo), 0, 255).astype(np.uint8)


def _binary_ink(gray):
    small = gray
    h, w = gray.shape
    if max(h, w) > 1000:
        s = 1000 / max(h, w)
        small = cv2.resize(gray, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    return (cv2.adaptiveThreshold(small, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 25, 12) > 0).astype(np.uint8)


def detect_skew(gray, search=15.0, step=0.25):
    """Projection-profile skew estimate in degrees (positive = text rotated counter-clockwise).
    Maximises the variance of the horizontal row-sum profile over candidate angles."""
    ink = _binary_ink(gray)
    if ink.sum() < 50:
        return 0.0, 0.0
    h, w = ink.shape
    best, best_a, scores = -1.0, 0.0, []
    for a in np.arange(-search, search + step, step):
        M = cv2.getRotationMatrix2D((w / 2, h / 2), a, 1.0)
        r = cv2.warpAffine(ink, M, (w, h), flags=cv2.INTER_NEAREST)
        s = float(np.var(r.sum(axis=1)))
        scores.append(s)
        if s > best:
            best, best_a = s, float(a)
    conf = float(best / (np.mean(scores) + 1e-6))
    return -best_a, conf   # rotating by +best_a straightens the page -> page is skewed by -best_a


def orientation(gray):
    """Portrait/landscape + whether text lines are horizontal (row profile variance > column profile variance)."""
    ink = _binary_ink(gray)
    rv, cv_ = float(np.var(ink.sum(axis=1))), float(np.var(ink.sum(axis=0)))
    h, w = gray.shape
    return {"layout": "portrait" if h >= w else "landscape",
            "text_direction": "horizontal" if rv >= cv_ else "possibly rotated 90°",
            "note": "Heuristic only; 180° flips cannot be detected without OCR orientation detection."}


def detect_boundary(gray):
    """Largest bright quadrilateral-ish region (the sheet). Returns bbox + coverage."""
    h, w = gray.shape
    s = 600 / max(h, w)
    sm = cv2.resize(gray, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    _, th = cv2.threshold(cv2.GaussianBlur(sm, (9, 9), 0), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    th = cv2.morphologyEx(th, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    cnts, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return {"found": False}
    c = max(cnts, key=cv2.contourArea)
    x, y, bw, bh = cv2.boundingRect(c)
    cov = cv2.contourArea(c) / float(sm.shape[0] * sm.shape[1])
    return {"found": cov > 0.3, "bbox": [int(x / s), int(y / s), int(bw / s), int(bh / s)], "coverage": round(float(cov), 3)}


def quality_metrics(img):
    g = to_gray(img)
    g = resize_max(g, 1400)
    lap = float(cv2.Laplacian(g, cv2.CV_64F).var())
    sigma_noise = float(np.mean(np.abs(g.astype(np.float32) - cv2.medianBlur(g, 3).astype(np.float32))))
    lo, hi = np.percentile(g, (2, 98))
    skew, conf = detect_skew(g)
    # score: heuristic 0-100 (higher = cleaner scan)
    s_sharp = np.clip(lap / 800.0, 0, 1)
    s_contrast = np.clip((hi - lo) / 160.0, 0, 1)
    s_noise = 1 - np.clip(sigma_noise / 12.0, 0, 1)
    s_bright = 1 - np.clip(abs(float(g.mean()) - 200) / 120.0, 0, 1)
    s_skew = 1 - np.clip(abs(skew) / 8.0, 0, 1)
    score = 100 * (0.25 * s_sharp + 0.25 * s_contrast + 0.2 * s_noise + 0.15 * s_bright + 0.15 * s_skew)
    return {"brightness": round(float(g.mean()), 1), "contrast": round(float(hi - lo), 1),
            "sharpness_laplacian_var": round(lap, 1), "noise_level": round(sigma_noise, 2),
            "skew_deg": round(float(skew), 2), "skew_confidence": round(conf, 2),
            "quality_score": round(float(score), 1), "method": "heuristic (classical CV, not a trained model)"}


def preprocess(img):
    """Resize -> grayscale -> normalise. Returns processed BGR image + report."""
    r = resize_max(img)
    g = to_gray(r)
    n = normalize(g)
    report = {"original_size": [int(img.shape[1]), int(img.shape[0])], "processed_size": [int(r.shape[1]), int(r.shape[0])],
              "steps": ["resize (max side %d px)" % MAX_SIDE, "grayscale", "percentile normalisation"],
              "orientation": orientation(n), "boundary": detect_boundary(n), "quality": quality_metrics(r)}
    return cv2.cvtColor(n, cv2.COLOR_GRAY2BGR), report
