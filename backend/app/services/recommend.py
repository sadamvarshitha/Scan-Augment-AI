"""Rule-based augmentation recommendations. Heuristic image analysis - NOT a trained AI model."""
from .preprocess import quality_metrics


def recommend(img):
    q = quality_metrics(img)
    recs = []

    def add(tech, reason, strength):
        recs.append({"technique": tech, "reason": reason, "suggested_intensity": strength, "source": "heuristic rule"})

    if q["contrast"] > 170 and q["noise_level"] < 3:
        add("gaussian_noise", f"Scan is very clean (noise {q['noise_level']}); training data lacks sensor noise.", 0.35)
        add("salt_pepper", "Clean binary-like page; add impulse noise so OCR sees isolated pixel errors.", 0.15)
    if q["contrast"] > 150:
        add("contrast", f"Tonal range is wide ({q['contrast']}); simulate low-contrast scans.", 0.4)
        add("faded_ink", "High-contrast ink; fading produces weak-ink conditions common in old documents.", 0.45)
    if q["brightness"] > 215:
        add("brightness", f"Page is very bright (mean {q['brightness']}); darken to simulate under-exposed scans.", -0.3)
    if q["sharpness_laplacian_var"] > 300:
        add("gaussian_blur", f"Image is sharp (Laplacian variance {q['sharpness_laplacian_var']}).", 0.3)
        add("motion_blur", "Sharp source; add scanner-head / hand-movement blur.", 0.3)
    if abs(q["skew_deg"]) < 1.0:
        add("rotation", f"Page is nearly straight ({q['skew_deg']}°); add 1-4° skew as in real feeders.", 3.0)
        add("perspective", "No keystone distortion detected; add mild perspective.", 0.25)
    if q["brightness"] > 190:
        add("uneven_light", "Evenly lit page; add illumination gradient and edge shadow.", 0.3)
        add("shadow", "Add a scanner-lid / spine shadow.", 0.3)
    add("paper_texture", "Synthetic or digital-born pages have no paper fibre texture.", 0.4)
    if q["quality_score"] > 70:
        add("aging", "High quality score: add aging for degraded-archive robustness.", 0.4)
    # keep one entry per technique
    seen, out = set(), []
    for r in recs:
        if r["technique"] not in seen:
            seen.add(r["technique"]); out.append(r)
    return {"quality": q, "recommendations": out,
            "disclaimer": "Recommendations come from hand-written threshold rules on measured image statistics. No trained model is used."}
