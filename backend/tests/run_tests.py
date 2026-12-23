"""End-to-end verification of the service layer (no web server needed). Run:  python tests/run_tests.py"""
import os, sys, json, tempfile, zipfile, time
tmp = tempfile.mkdtemp(); os.environ["SCANAUGMENT_DATA"] = tmp
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2, numpy as np
from app import db, config
from app.services import core, metrics, augment as A, dataset, report, preprocess, generative
from app.services.presets import PRESETS
db.init()
R = []
def check(name, cond, info=""):
    R.append((name, bool(cond), info)); print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info else ""))

# T1 metrics
c = metrics.cer("kitten", "sitting"); check("CER Levenshtein (kitten->sitting = 3/6)", (c["substitutions"], c["deletions"], c["insertions"]) == (2, 0, 1) and abs(c["error_rate"] - .5) < 1e-9)
w = metrics.wer("the cat sat on the mat", "the cat on a mat dog"); check("WER S/D/I counts", (w["substitutions"], w["deletions"], w["insertions"]) == (1, 1, 1))
check("Identical text -> 0 error", metrics.cer("abc def", "abc  def")["error_rate"] == 0)
check("No reference -> no accuracy invented", metrics.evaluate("", "text") is None)
# T2 upload validation
for fn, data, exp in [("x.exe", b"MZ", "unsupported"), ("a.png", b"notpng", "does not match"), ("b.pdf", b"hello", "not a valid PDF"), ("e.png", b"", "empty")]:
    try: core.ingest_file(fn, data); check("reject " + fn, False)
    except core.UserError as e: check("reject " + fn, exp in str(e), str(e)[:50])
# T3 upload real image + multipage PDF
doc = core.add_sample("lease"); gt_doc = doc
ok, buf = cv2.imencode(".png", core.load(doc["path"])); r = core.ingest_file("scan.png", buf.tobytes()); check("PNG upload", len(r) == 1 and r[0]["width"] > 100)
from reportlab.pdfgen import canvas
pdfp = os.path.join(tmp, "m.pdf"); cv = canvas.Canvas(pdfp)
for i in range(3): cv.drawString(100, 700, f"Page {i+1} of the agreement"); cv.showPage()
cv.save(); pages = core.ingest_file("multi.pdf", open(pdfp, "rb").read()); check("Multipage PDF -> 3 page documents", len(pages) == 3, str([p["page"] for p in pages]))
# T4 preprocessing + skew
img = core.load(doc["path"])
rot = A.apply_pipeline(img, {"rotation": 5.0}, 1); sk, _ = preprocess.detect_skew(preprocess.to_gray(rot))
check("Skew detection recovers ~5 deg", abs(abs(sk) - 5) < 1.0, f"detected {sk:.2f}")
_, rep = preprocess.preprocess(img); check("Preprocess report has quality score", 0 <= rep["quality"]["quality_score"] <= 100)
# T5 every technique changes the image; presets apply
for k in A.TECHNIQUES:
    p = A.default_params(); p[k] = A.TECHNIQUES[k][4]; o = A.apply_pipeline(img, p, 7)
    check(f"technique {k} alters image", np.abs(o.astype(int) - img.astype(int)).mean() > 0.05)
for k, v in PRESETS.items():
    o = A.apply_pipeline(img, v["params"], 3); check(f"preset {k} applies", np.abs(o.astype(int) - img.astype(int)).mean() > 1)
a = A.apply_pipeline(img, {"gaussian_noise": .3}, 5); b = A.apply_pipeline(img, {"gaussian_noise": .3}, 5); c2 = A.apply_pipeline(img, {"gaussian_noise": .3}, 6)
check("Deterministic per seed, different across seeds", (a == b).all() and not (a == c2).all())
lo = np.abs(A.apply_pipeline(img, {"gaussian_noise": .1}, 1).astype(int) - img).mean(); hi = np.abs(A.apply_pipeline(img, {"gaussian_noise": .9}, 1).astype(int) - img).mean()
check("Slider intensity changes output monotonically", hi > lo, f"{lo:.1f} < {hi:.1f}")
# T6 generation modes
rows, bid = core.generate(doc["id"], "preset", "old_legal", count=3, seed=11); check("preset batch (3 distinct variants)", len(rows) == 3 and len({r["params"] for r in rows}) == 3)
rows2, _ = core.generate(doc["id"], "random", count=3, seed=5); check("random mode", len(rows2) == 3)
rows3, _ = core.generate(doc["id"], "custom", params={"gaussian_blur": .5, "rotation": 2}, count=2, seed=2); check("custom mode", len(rows3) == 2)
try: core.generate(doc["id"], "custom", params={}); check("empty custom rejected", False)
except core.UserError: check("empty custom rejected", True)
o, info = generative.synthesize(img, PRESETS["old_legal"]["params"] | {"rotation": 0}, 1, "yellowed"); check("Generative layer keeps text (ink retention)", info["ink_retention"] and info["ink_retention"] > .8 and info["text_generated"] is False, f"{info['ink_retention']:.3f}")
# T7 OCR + metrics on real Tesseract
r0 = core.run_ocr("document", doc["id"]); check("OCR original works w/ reference -> CER present", r0["cer"] is not None and r0["cer"] < .05, f"CER {r0['cer']:.4f} WER {r0['wer']:.4f}")
sw, _ = core.generate_single_technique_sweep(doc["id"], seed=3)
for g in rows + sw[:0]: core.run_ocr("generated", g["id"])
for g in sw: core.run_ocr("generated", g["id"])
nogt = core.ingest_file("scan.png", buf.tobytes())[0]; rn = core.run_ocr("document", nogt["id"])
check("No ground truth -> OCR text only, no CER/WER", rn["cer"] is None and len(rn["text"]) > 50)
an = core.analytics()
check("Analytics from real results (per-technique + per-preset)", len(an["per_technique"]) >= 10 and len(an["per_preset"]) == 1, f"{len(an['per_technique'])} technique rows")
worst = an["per_technique"][0]; print("   hardest single technique for Tesseract:", worst["name"], f"CER {worst['cer']*100:.1f}%")
# T8 dataset zip
gens = db.q("SELECT * FROM generated"); docs = {d["id"]: d for d in db.q("SELECT * FROM documents")}
zp = os.path.join(tmp, "ds.zip"); n = dataset.build_zip(zp, gens, docs)
z = zipfile.ZipFile(zp); names = z.namelist()
check("Dataset ZIP has pairs, metadata.csv/json, ground truth", n == len(gens) and "metadata.csv" in names and "metadata.json" in names and any(x.startswith("ground_truth/") for x in names), f"{n} entries, {len(names)} files")
check("ZIP is valid", z.testzip() is None)
# T9 PDF report
rp = os.path.join(tmp, "rep.pdf"); gl = [{"row": g, "ocr": db.q1("SELECT * FROM ocr_results WHERE kind='generated' AND ref_id=?", (g["id"],))} for g in rows[:3]]
report.build_report(rp, "Test", doc, r0, gl); check("PDF report generated", open(rp, "rb").read(5) == b"%PDF-" and os.path.getsize(rp) > 5000, f"{os.path.getsize(rp)//1024} KB")
# T10 delete
core.delete_document(doc["id"]); check("Delete removes document + results", db.q1("SELECT COUNT(*) n FROM generated WHERE document_id=?", (doc["id"],))["n"] == 0 and not os.path.exists(doc["path"]))
d = core.dashboard(); check("Dashboard uses real counts", d["documents"] == len(db.q("SELECT 1 FROM documents")))
# T-smart: SMART OCR on realistic upload conditions (known text) - must never fabricate and must beat raw on rotated/tiny pages
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from fixtures import make, TEXT
    from app.services import ocr as _ocr
    for k in ("small_screenshot", "tiny_lowres", "phone_photo", "dark_bg_light_text", "rot90", "rot180"):
        img_k = make()[k]; r = _ocr.run_ocr(img_k, "tesseract_smart"); e = metrics.evaluate(TEXT, r["text"])
        check(f"SMART OCR reads '{k}' (CER<5%)", e["cer"] < .05, f"CER {e['cer']*100:.1f}%")
    blank = np.full((600, 800, 3), 255, np.uint8); rb = _ocr.run_ocr(blank, "tesseract_smart")
    check("Blank image -> empty text + warning, nothing invented", rb["text"] == "" and rb["warnings"], str(rb["warnings"])[:60])
except ImportError:
    print("SKIP smart fixtures (fixtures.py not found)")

f = [x for x in R if not x[1]]; print(f"\n{len(R)-len(f)}/{len(R)} checks passed"); json.dump([{"test": a, "passed": b, "info": c} for a, b, c in R], open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "last_results.json"), "w"), indent=1)
sys.exit(1 if f else 0)
