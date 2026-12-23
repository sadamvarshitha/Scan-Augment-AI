"""Augmentation engine (traditional computer vision + procedural generation).

Every operation is a pure function ``f(img_bgr_uint8, intensity, rng) -> img_bgr_uint8``.
No operation draws glyphs or text, so the legal text is never invented or replaced:
photometric layers are multiplicative (dark ink stays dark) and geometric layers are
rigid/smooth warps of the original pixels.
"""
from __future__ import annotations
import cv2
import numpy as np

# key -> (label, group, min, max, default_when_enabled, description)
TECHNIQUES = {
    "rotation":       ("Rotation (deg)", "Geometric", -15, 15, 3.0, "Rotates page to simulate a mis-fed sheet."),
    "skew":           ("Skew / shear", "Geometric", 0, 1, 0.3, "Horizontal shear of the page."),
    "perspective":    ("Perspective", "Geometric", 0, 1, 0.3, "Keystone distortion (scanner lid lifted / camera capture)."),
    "warp":           ("Slight warping", "Geometric", 0, 1, 0.3, "Smooth sinusoidal page curl."),
    "gaussian_blur":  ("Gaussian blur", "Quality", 0, 1, 0.3, "Out-of-focus softness."),
    "motion_blur":    ("Motion blur", "Quality", 0, 1, 0.3, "Linear blur from moving paper / scanner head."),
    "gaussian_noise": ("Gaussian noise", "Quality", 0, 1, 0.3, "Sensor noise."),
    "salt_pepper":    ("Salt & pepper noise", "Quality", 0, 1, 0.3, "Random black/white pixel corruption."),
    "brightness":     ("Brightness (-/+)", "Quality", -1, 1, -0.3, "Negative = darker scan."),
    "contrast":       ("Contrast reduction", "Quality", 0, 1, 0.3, "Compresses the tonal range."),
    "faded_ink":      ("Faded ink", "Realistic", 0, 1, 0.4, "Ink loses density with patchy dropout."),
    "dust":           ("Dust & speckles", "Realistic", 0, 1, 0.3, "Specks, hairs and fibres on the glass."),
    "stains":         ("Paper stains", "Realistic", 0, 1, 0.3, "Coffee-ring / water stains."),
    "uneven_light":   ("Uneven lighting", "Realistic", 0, 1, 0.3, "Illumination gradient across the page."),
    "shadow":         ("Scanner shadow", "Realistic", 0, 1, 0.3, "Dark band along an edge / spine."),
    "photocopy":      ("Photocopy artifacts", "Realistic", 0, 1, 0.4, "Toner streaks, hard thresholding, dark margins."),
    "paper_texture":  ("Paper texture", "Realistic", 0, 1, 0.4, "Procedural paper fibre texture."),
    "aging":          ("Aging", "Realistic", 0, 1, 0.4, "Yellowing, vignette and foxing spots."),
}
# physically sensible order: paper -> ink -> illumination -> capture geometry -> optics -> sensor
ORDER = ["paper_texture", "aging", "stains", "faded_ink", "photocopy", "uneven_light", "shadow",
         "brightness", "contrast", "rotation", "skew", "perspective", "warp",
         "motion_blur", "gaussian_blur", "gaussian_noise", "salt_pepper", "dust"]


def default_params() -> dict:
    return {k: 0.0 for k in TECHNIQUES}


def clean_params(p: dict | None) -> dict:
    out = default_params()
    for k, v in (p or {}).items():
        if k in TECHNIQUES:
            try:
                out[k] = float(np.clip(float(v), TECHNIQUES[k][2], TECHNIQUES[k][3]))
            except (TypeError, ValueError):
                pass
    return out


def active(params: dict) -> list:
    return [k for k in ORDER if abs(params.get(k, 0)) > 1e-6]


def catalog() -> list:
    return [{"key": k, "label": v[0], "group": v[1], "min": v[2], "max": v[3], "default": v[4], "description": v[5]}
            for k, v in TECHNIQUES.items()]


# ---------------------------------------------------------------- helpers ---
def _fractal(h, w, rng, octaves=((4, 1.0), (16, .5), (64, .25), (256, .12))):
    """Smooth multi-scale noise field normalised to [0,1]."""
    acc = np.zeros((h, w), np.float32)
    tot = 0.0
    for cells, amp in octaves:
        gh = max(2, int(cells * h / max(h, w)))
        gw = max(2, int(cells * w / max(h, w)))
        g = rng.random((gh, gw)).astype(np.float32)
        acc += cv2.resize(g, (w, h), interpolation=cv2.INTER_CUBIC) * amp
        tot += amp
    acc /= tot
    return np.clip((acc - acc.min()) / (acc.max() - acc.min() + 1e-6), 0, 1)


def _mul(img, field):
    if field.ndim == 2:
        field = field[..., None]
    return np.clip(img.astype(np.float32) * field, 0, 255).astype(np.uint8)


def _paper_color(img):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    m = g > np.percentile(g, 60)
    if not m.any():
        return (235, 235, 235)
    return tuple(int(v) for v in img[m].reshape(-1, 3).mean(0))


def text_mask(img) -> np.ndarray:
    """Binary mask of ink pixels."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    return cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15) > 0


def _line_kernel(n, ang):
    kern = np.zeros((n, n), np.float32)
    cv2.line(kern, (0, n // 2), (n - 1, n // 2), 1, 1)
    M = cv2.getRotationMatrix2D((n / 2 - .5, n / 2 - .5), ang, 1)
    kern = cv2.warpAffine(kern, M, (n, n))
    return kern / (kern.sum() + 1e-6)


# ---------------------------------------------------- realistic / photometric ---
def op_paper_texture(img, k, rng):
    h, w = img.shape[:2]
    fine = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 1.2)
    fib = _fractal(h, w, rng)
    streak = cv2.filter2D(rng.random((h, w)).astype(np.float32), -1, _line_kernel(15, float(rng.uniform(0, 180))))
    streak = (streak - streak.mean()) / (streak.std() + 1e-6)
    field = 1 - k * (0.10 * (1 - fib) + 0.03 * fine + 0.025 * streak)
    return _mul(img, np.clip(field, 0.3, 1.05))


def op_aging(img, k, rng):
    h, w = img.shape[:2]
    out = img.astype(np.float32) * np.array([1 - .38 * k, 1 - .16 * k, 1 - .02 * k], np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    out *= (1 - k * 0.28 * np.clip(d - 0.55, 0, 1) ** 1.5)[..., None]
    spots = np.zeros((h, w), np.float32)
    for _ in range(int(25 * k) + 1):  # foxing
        cv2.circle(spots, (int(rng.integers(0, w)), int(rng.integers(0, h))), int(rng.integers(2, 9)), float(rng.uniform(.3, 1)), -1)
    spots = cv2.GaussianBlur(spots, (0, 0), 2.5)
    out *= (1 - k * 0.35 * spots)[..., None] * (1 - spots[..., None] * np.array([0, .08, .2], np.float32))
    return np.clip(out, 0, 255).astype(np.uint8)


def op_stains(img, k, rng):
    h, w = img.shape[:2]
    m = np.zeros((h, w), np.float32)
    for _ in range(max(1, int(1 + 4 * k))):
        cx, cy = int(rng.integers(0, w)), int(rng.integers(0, h))
        r = max(8, int(rng.uniform(.04, .13) * min(h, w)))
        blob = np.zeros((h, w), np.float32)
        cv2.ellipse(blob, (cx, cy), (r, max(4, int(r * rng.uniform(.6, 1)))), float(rng.uniform(0, 180)), 0, 360, 1, -1)
        inner = cv2.erode(blob, np.ones((3, 3), np.uint8), iterations=max(2, r // 6))
        ring = cv2.GaussianBlur(blob - 0.55 * inner, (0, 0), max(2, r * .06))   # darker rim = coffee ring
        m = np.maximum(m, ring * float(rng.uniform(.5, 1)))
    m *= 0.6 + 0.8 * _fractal(h, w, rng)
    col = np.array([0.55, 0.72, 0.88], np.float32)  # brownish multiplier (BGR)
    f = 1 - (k * 0.6) * m[..., None] * (1 - col)[None, None, :] * 1.6
    return _mul(img, np.clip(f, 0.2, 1))


def op_faded_ink(img, k, rng):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    ink = np.clip((255 - g).astype(np.float32) / 255.0, 0, 1)
    drop = _fractal(*g.shape, rng)
    rand = rng.random(g.shape).astype(np.float32)
    fade = 1 - np.clip(k * (0.55 + 0.35 * drop), 0, .95)
    fade = np.where(rand < k * 0.25, fade * 0.3, fade)
    paper = np.array(_paper_color(img), np.float32)
    f = img.astype(np.float32)
    f = f + (paper - f) * (ink * (1 - fade))[..., None]
    return np.clip(f, 0, 255).astype(np.uint8)


def op_photocopy(img, k, rng):
    h, w = img.shape[:2]
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    g = np.clip((g - 128) * (1 + 0.8 * k) + 128 + 15 * k, 0, 255)
    hard = np.where(g > 150, 255, g * 0.6)
    g = (1 - 0.6 * k) * g + 0.6 * k * hard
    col = cv2.GaussianBlur(rng.random(w).astype(np.float32)[None, :], (0, 0), 3)[0]
    col = (col - col.min()) / (col.max() - col.min() + 1e-6)
    g -= ((col > 0.93).astype(np.float32) * rng.uniform(15, 45) * k)[None, :]
    b = int(max(2, min(h, w) * 0.012 * (1 + 2 * k)))
    edge = np.zeros_like(g)
    edge[:b, :] = 1; edge[-b:, :] = 1; edge[:, :b] = 1; edge[:, -b:] = 1
    g *= 1 - 0.55 * k * cv2.GaussianBlur(edge, (0, 0), b / 2)
    g += rng.normal(0, 4 * k, g.shape)
    return cv2.cvtColor(np.clip(g, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def op_uneven_light(img, k, rng):
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = rng.uniform(0, 2 * np.pi)
    grad = (xx / w - .5) * np.cos(a) + (yy / h - .5) * np.sin(a)
    cx, cy = rng.uniform(.2, .8) * w, rng.uniform(.2, .8) * h
    blob = np.exp(-(((xx - cx) / (.6 * w)) ** 2 + ((yy - cy) / (.6 * h)) ** 2))
    return _mul(img, np.clip(1 - k * (0.55 * (grad + .5) + 0.25 * (1 - blob)), .25, 1.05))


def op_shadow(img, k, rng):
    h, w = img.shape[:2]
    side = int(rng.integers(0, 4))
    L = w if side in (0, 1) else h
    width = L * (0.06 + 0.16 * k)
    field = 1 - 0.85 * k * np.exp(-(np.arange(L, dtype=np.float32) / width) ** 2 * 1.5)
    if side == 0: f = np.tile(field[None, :], (h, 1))
    elif side == 1: f = np.tile(field[::-1][None, :], (h, 1))
    elif side == 2: f = np.tile(field[:, None], (1, w))
    else: f = np.tile(field[::-1][:, None], (1, w))
    return _mul(img, f)


def op_brightness(img, k, rng):
    if k < 0:
        return np.clip(img.astype(np.float32) * (1 + 0.6 * k), 0, 255).astype(np.uint8)
    return np.clip(img.astype(np.float32) + 70 * k, 0, 255).astype(np.uint8)


def op_contrast(img, k, rng):
    return np.clip((img.astype(np.float32) - 128) * (1 - 0.75 * k) + 128, 0, 255).astype(np.uint8)


# ----------------------------------------------------------------- geometric ---
def _affine(img, M):
    h, w = img.shape[:2]
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=_paper_color(img))


def op_rotation(img, deg, rng):
    h, w = img.shape[:2]
    return _affine(img, cv2.getRotationMatrix2D((w / 2, h / 2), deg, 1.0))


def op_skew(img, k, rng):
    h, w = img.shape[:2]
    s = 0.12 * k * (1 if rng.random() > .5 else -1)
    return _affine(img, np.float32([[1, s, -s * h / 2], [0, 1, 0]]))


def op_perspective(img, k, rng):
    h, w = img.shape[:2]
    m = 0.06 * k
    j = lambda: float(rng.uniform(0, m))
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[j() * w, j() * h], [w - j() * w, j() * h], [w - j() * w, h - j() * h], [j() * w, h - j() * h]])
    return cv2.warpPerspective(img, cv2.getPerspectiveTransform(src, dst), (w, h), flags=cv2.INTER_CUBIC,
                               borderMode=cv2.BORDER_CONSTANT, borderValue=_paper_color(img))


def op_warp(img, k, rng):
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    A = 0.006 * k * h
    f = rng.uniform(.6, 1.6) * 2 * np.pi / w
    ph = rng.uniform(0, 6.28)
    return cv2.remap(img, xx + 0.4 * A * np.sin(yy * f * 1.3 + ph), yy + A * np.sin(xx * f + ph), cv2.INTER_CUBIC,
                     borderMode=cv2.BORDER_CONSTANT, borderValue=_paper_color(img))


# ------------------------------------------------------------- sensor level ---
def op_gaussian_blur(img, k, rng):
    return cv2.GaussianBlur(img, (0, 0), 0.4 + 2.6 * k)


def op_motion_blur(img, k, rng):
    n = int(3 + 20 * k) | 1
    return cv2.filter2D(img, -1, _line_kernel(n, float(rng.uniform(0, 180))), borderType=cv2.BORDER_REPLICATE)


def op_gaussian_noise(img, k, rng):
    n = rng.normal(0, 4 + 36 * k, img.shape[:2]).astype(np.float32)
    return np.clip(img.astype(np.float32) + n[..., None], 0, 255).astype(np.uint8)


def op_salt_pepper(img, k, rng):
    out = img.copy()
    r = rng.random(img.shape[:2])
    p = 0.002 + 0.05 * k
    out[r < p / 2] = 0
    out[(r >= p / 2) & (r < p)] = 255
    return out


def op_dust(img, k, rng):
    h, w = img.shape[:2]
    layer = np.zeros((h, w), np.float32)
    for _ in range(int(60 + 700 * k)):
        cv2.circle(layer, (int(rng.integers(0, w)), int(rng.integers(0, h))), int(rng.integers(1, 3 + int(3 * k))), float(rng.uniform(.3, 1)), -1)
    for _ in range(int(2 + 18 * k)):  # hairs / fibres
        x, y = int(rng.integers(0, w)), int(rng.integers(0, h))
        pts = [(x, y)]
        for _ in range(4):
            x += int(rng.integers(-25, 25)); y += int(rng.integers(-25, 25)); pts.append((x, y))
        cv2.polylines(layer, [np.array(pts, np.int32)], False, float(rng.uniform(.3, .7)), 1, cv2.LINE_AA)
    layer = cv2.GaussianBlur(layer, (0, 0), 0.8)
    return _mul(img, 1 - 0.75 * np.clip(layer, 0, 1))


OPS = {
    "paper_texture": op_paper_texture, "aging": op_aging, "stains": op_stains, "faded_ink": op_faded_ink,
    "photocopy": op_photocopy, "uneven_light": op_uneven_light, "shadow": op_shadow,
    "brightness": op_brightness, "contrast": op_contrast, "rotation": op_rotation, "skew": op_skew,
    "perspective": op_perspective, "warp": op_warp, "gaussian_blur": op_gaussian_blur,
    "motion_blur": op_motion_blur, "gaussian_noise": op_gaussian_noise, "salt_pepper": op_salt_pepper, "dust": op_dust,
}


def apply_pipeline(img: np.ndarray, params: dict, seed: int = 0) -> np.ndarray:
    """Apply all non-zero techniques in order. Deterministic for a given seed."""
    params = clean_params(params)
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    out = img.copy()
    for i, key in enumerate(ORDER):
        v = params[key]
        if abs(v) > 1e-6:
            out = OPS[key](out, v, np.random.default_rng([int(seed) & 0x7FFFFFFF, i]))
    return out


def random_params(rng: np.random.Generator, n_range=(3, 7), strength=(0.2, 0.8)) -> dict:
    chosen = rng.choice(list(TECHNIQUES), size=int(rng.integers(*n_range)), replace=False)
    p = default_params()
    for k in chosen:
        if k == "rotation": p[k] = float(rng.uniform(-8, 8))
        elif k == "brightness": p[k] = float(-rng.uniform(*strength) * .6)
        else: p[k] = float(rng.uniform(*strength))
    return p


def jitter_params(base: dict, rng: np.random.Generator, amount=0.25) -> dict:
    p = clean_params(base)
    for k in active(p):
        span = (TECHNIQUES[k][3] - TECHNIQUES[k][2]) * amount
        p[k] = float(np.clip(p[k] + rng.uniform(-span, span) * 0.6, TECHNIQUES[k][2], TECHNIQUES[k][3]))
    return clean_params(p)
