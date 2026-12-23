"""Application logic (framework-independent so it can be unit-tested without FastAPI)."""
import json
import re
import uuid
from collections import defaultdict
from pathlib import Path
import cv2
import numpy as np
from .. import db
from ..config import DATA, UPLOADS, GENERATED, ALLOWED_EXT, MAX_PDF_PAGES
from . import augment as A, generative, metrics, ocr, preprocess, sample_docs
from .presets import PRESETS

MAX_IMG_SIDE = 3500


class UserError(ValueError):
    """Message is safe to show to the end user."""

class NotFoundError(UserError):
    """The requested record is absent or belongs to another workspace."""


def safe_name(name):
    return re.sub(r"[^A-Za-z0-9._ -]", "_", Path(name or "file").name)[:120]


def _save_png(img, folder):
    owner = db.current_user()
    if owner is not None: folder = DATA / "users" / str(owner) / folder.name
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / f"{uuid.uuid4().hex}.png"
    cv2.imwrite(str(p), img)
    return p


def load(path):
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        raise UserError("Image file is missing or unreadable.")
    return img


def _add_doc(group, filename, page, img, size, fmt, gt=None, source="upload"):
    if max(img.shape[:2]) > MAX_IMG_SIDE:
        s = MAX_IMG_SIDE / max(img.shape[:2]); img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    p = _save_png(img, UPLOADS)
    did = db.ex("INSERT INTO documents(upload_group,filename,page,path,width,height,size_bytes,fmt,ground_truth,ground_truth_verified,source,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (group, filename, page, str(p), img.shape[1], img.shape[0], size, fmt, gt, int(bool(gt and source == "sample")), source, db.now()))
    return db.q1("SELECT * FROM documents WHERE id=?", (did,))


def ingest_file(filename, data: bytes):
    """Validate (extension, size, magic bytes) and store. PDFs are rasterised page by page (never executed)."""
    name = safe_name(filename)
    ext = Path(name).suffix.lower()
    limit = int(db.get_settings()["max_upload_mb"]) * 1024 * 1024
    if ext not in ALLOWED_EXT:
        raise UserError(f"'{name}': unsupported type '{ext}'. Allowed: JPG, JPEG, PNG, PDF.")
    if len(data) == 0:
        raise UserError(f"'{name}' is empty.")
    if len(data) > limit:
        raise UserError(f"'{name}' is {len(data)/1e6:.1f} MB; the limit is {limit/1e6:.0f} MB.")
    group = uuid.uuid4().hex[:10]
    if ext == ".pdf":
        if not data.startswith(b"%PDF"):
            raise UserError(f"'{name}' is not a valid PDF (bad file signature).")
        pages = _pdf_pages(data)
        return [_add_doc(group, name, i + 1, pg, len(data), "pdf") for i, pg in enumerate(pages)]
    sig_ok = data.startswith(b"\x89PNG") if ext == ".png" else data.startswith(b"\xff\xd8")
    if not sig_ok:
        raise UserError(f"'{name}' content does not match its extension.")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise UserError(f"'{name}' could not be decoded as an image.")
    return [_add_doc(group, name, 1, img, len(data), ext[1:])]


def _pdf_pages(data):
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(stream=data, filetype="pdf")
        if doc.page_count == 0:
            raise UserError("PDF has no pages.")
        out = []
        for i in range(min(doc.page_count, MAX_PDF_PAGES)):
            pix = doc[i].get_pixmap(dpi=150, alpha=False)
            a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)
            out.append(cv2.cvtColor(a, cv2.COLOR_RGB2BGR) if pix.n == 3 else cv2.cvtColor(a, cv2.COLOR_GRAY2BGR))
        return out
    except ImportError:
        pass
    try:
        from pdf2image import convert_from_bytes
        pages = convert_from_bytes(data, dpi=150, first_page=1, last_page=MAX_PDF_PAGES)
    except Exception as e:
        raise UserError("PDF could not be read. Install PyMuPDF (`pip install pymupdf`) or poppler. Detail: %s" % str(e)[:120])
    return [cv2.cvtColor(np.array(p.convert("RGB")), cv2.COLOR_RGB2BGR) for p in pages]


def add_sample(kind="lease", seed=0):
    img, gt = sample_docs.generate(kind, seed=seed)
    return _add_doc(uuid.uuid4().hex[:10], f"sample_{kind}.png", 1, img, 0, "png", gt, "sample")


# ---------------------------------------------------------------- analysis ---
def analyze(doc_id):
    d = _doc(doc_id)
    from .recommend import recommend
    img = load(d["path"])
    _, rep = preprocess.preprocess(img)
    rec = recommend(img)
    return {"preprocessing": rep, "recommendations": rec}


def _doc(doc_id):
    d = db.q1("SELECT * FROM documents WHERE id=?", (doc_id,))
    if not d:
        raise NotFoundError("Document not found.")
    return d


def preview_image(doc_id, params, preset, seed, paper_style=None, backend="procedural"):
    d = _doc(doc_id)
    img = load(d["path"])
    s = int(db.get_settings()["preview_max_side"])
    img = preprocess.resize_max(img, s)
    p = PRESETS[preset]["params"] if preset in PRESETS else params
    out, info = generative.synthesize(img, p, seed, paper_style, backend)
    return out, info


# -------------------------------------------------------------- generation ---
def generate(doc_id, mode="custom", preset=None, params=None, count=4, jitter=0.25, seed=None, paper_style=None,
             backend="procedural", progress=None):
    """mode: custom | preset | random | combined(= custom with jitter, several techniques) | single (one technique)."""
    d = _doc(doc_id)
    img = load(d["path"])
    count = int(np.clip(count, 1, 50))
    base_seed = int(seed) if seed is not None else int(np.random.default_rng().integers(1, 1_000_000))
    rng = np.random.default_rng(base_seed)
    if mode == "preset":
        if preset not in PRESETS:
            raise UserError("Unknown preset.")
        base = PRESETS[preset]["params"]
    elif mode in ("custom", "combined", "single"):
        base = A.clean_params(params)
        if not A.active(base):
            raise UserError("Enable at least one technique (set a non-zero intensity).")
    elif mode == "random":
        base = None
    else:
        raise UserError("Unknown mode.")
    batch_id = db.ex("INSERT INTO batches(document_id,mode,preset,count,created_at) VALUES(?,?,?,?,?)", (doc_id, mode, preset, count, db.now()))
    rows = []
    for i in range(count):
        s = base_seed + i * 101
        if mode == "random":
            p = A.random_params(rng)
        elif i == 0 and mode in ("single",):
            p = A.clean_params(base)
        elif jitter and (mode != "single") and (i > 0 or mode in ("preset", "combined", "random")):
            p = A.jitter_params(base, rng, jitter)
        else:
            p = A.clean_params(base)
        out, info = generative.synthesize(img, p, s, paper_style, backend)
        path = _save_png(out, GENERATED)
        gid = db.ex("INSERT INTO generated(document_id,batch_id,path,params,techniques,seed,mode,preset,label,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (doc_id, batch_id, str(path), json.dumps(p), json.dumps(A.active(p)), s, mode, preset,
                     PRESETS[preset]["label"] if preset in PRESETS else mode, db.now()))
        rows.append(db.q1("SELECT * FROM generated WHERE id=?", (gid,)))
        if progress:
            progress(i + 1, count)
    db.log("generate", f"doc {doc_id}: {count} images ({mode}{'/' + preset if preset else ''})")
    return rows, batch_id


def generate_single_technique_sweep(doc_id, intensity_map=None, seed=1, progress=None):
    """One image per technique at its default intensity (feeds per-augmentation analytics)."""
    d = _doc(doc_id); img = load(d["path"]); rows = []
    keys = list(A.TECHNIQUES)
    batch_id = db.ex("INSERT INTO batches(document_id,mode,preset,count,created_at) VALUES(?,?,?,?,?)", (doc_id, "single", None, len(keys), db.now()))
    for i, k in enumerate(keys):
        p = A.default_params(); p[k] = (intensity_map or {}).get(k, A.TECHNIQUES[k][4])
        out, _ = generative.synthesize(img, p, seed + i)
        path = _save_png(out, GENERATED)
        gid = db.ex("INSERT INTO generated(document_id,batch_id,path,params,techniques,seed,mode,preset,label,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (doc_id, batch_id, str(path), json.dumps(p), json.dumps([k]), seed + i, "single", None, A.TECHNIQUES[k][0], db.now()))
        rows.append(db.q1("SELECT * FROM generated WHERE id=?", (gid,)))
        if progress: progress(i + 1, len(keys))
    db.log("sweep", f"doc {doc_id}: per-technique sweep")
    return rows, batch_id


# --------------------------------------------------------------------- OCR ---
def run_ocr(kind, ref_id, engine="tesseract_auto"):
    if kind == "document":
        d = _doc(ref_id); path, doc_id = d["path"], d["id"]
    elif kind == "generated":
        g = db.q1("SELECT * FROM generated WHERE id=?", (ref_id,))
        if not g: raise NotFoundError("Generated image not found.")
        d = _doc(g["document_id"]); path, doc_id = g["path"], d["id"]
    else:
        raise UserError("kind must be 'document' or 'generated'")
    try:
        res = ocr.run_ocr(load(path), engine, db.get_settings()["ocr_language"])
    except RuntimeError as e:
        raise UserError(str(e))
    verified_gt = d.get("ground_truth") if d.get("ground_truth_verified") else None
    ev = metrics.evaluate(verified_gt, res["text"])
    meta = {k: res[k] for k in ("warnings", "chosen", "candidates_tried") if k in res}
    if not res["text"].strip() and "warnings" not in meta:
        meta["warnings"] = ["No text could be recognised in this image."]
    det = dict(ev or {}); det["ocr"] = meta
    db.ex("DELETE FROM ocr_results WHERE kind=? AND ref_id=? AND engine=?", (kind, ref_id, engine))
    oid = db.ex("INSERT INTO ocr_results(kind,ref_id,document_id,engine,text,confidence,cer,wer,details,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (kind, ref_id, doc_id, engine, res["text"], res["mean_confidence"], ev["cer"] if ev else None, ev["wer"] if ev else None,
                 json.dumps(det), db.now()))
    db.log("ocr", f"{kind} {ref_id} via {engine}")
    out = db.q1("SELECT * FROM ocr_results WHERE id=?", (oid,))
    out["has_reference"] = ev is not None
    return out


# --------------------------------------------------------------- analytics ---
def dashboard():
    c = lambda t: db.q1(f"SELECT COUNT(*) n FROM {t}")["n"]
    st = ocr.status()
    ev = db.q1("SELECT COUNT(*) n, AVG(cer) c, AVG(wer) w FROM ocr_results WHERE cer IS NOT NULL")
    return {"documents": c("documents"), "generated": c("generated"), "techniques": len(A.TECHNIQUES), "presets": len(PRESETS),
            "batches": c("batches"), "ocr_runs": c("ocr_results"), "ocr_evaluated": ev["n"],
            "mean_cer": ev["c"], "mean_wer": ev["w"], "ocr_available": st["tesseract"],
            "history": db.q("SELECT * FROM history ORDER BY id DESC LIMIT 8")}


def analytics():
    """All numbers are aggregated from stored OCR results that have reference text."""
    rows = db.q("""SELECT o.*, g.techniques, g.preset, g.mode, g.params FROM ocr_results o LEFT JOIN generated g
                   ON o.kind='generated' AND o.ref_id=g.id WHERE o.cer IS NOT NULL""")
    base = {r["document_id"]: r for r in rows if r["kind"] == "document"}
    per_tech, per_preset, pairs = defaultdict(list), defaultdict(list), []
    for r in rows:
        if r["kind"] != "generated":
            continue
        techs = json.loads(r["techniques"] or "[]")
        if len(techs) == 1:
            per_tech[techs[0]].append((r["cer"], r["wer"]))
        if r["preset"]:
            per_preset[r["preset"]].append((r["cer"], r["wer"]))
        b = base.get(r["document_id"])
        pairs.append({"generated_id": r["ref_id"], "document_id": r["document_id"], "engine": r["engine"], "label": f"#{r['ref_id']}",
                      "original_cer": b["cer"] if b else None, "original_wer": b["wer"] if b else None, "augmented_cer": r["cer"], "augmented_wer": r["wer"],
                      "techniques": techs, "preset": r["preset"]})
    agg = lambda d, names=None: [{"name": (names or {}).get(k, k), "key": k, "cer": float(np.mean([x[0] for x in v])), "wer": float(np.mean([x[1] for x in v])), "n": len(v)} for k, v in d.items()]
    names = {k: v[0] for k, v in A.TECHNIQUES.items()}
    pn = {k: v["label"] for k, v in PRESETS.items()}
    unref = db.q1("SELECT COUNT(*) n FROM ocr_results WHERE cer IS NULL")["n"]
    return {"per_technique": sorted(agg(per_tech, names), key=lambda x: -x["cer"]), "per_preset": sorted(agg(per_preset, pn), key=lambda x: -x["cer"]),
            "pairs": pairs, "evaluated_runs": len(rows), "runs_without_reference": unref,
            "note": "CER/WER need reference text. Runs without reference text are listed as OCR output only and excluded from all charts."}


# ------------------------------------------------------------------ delete ---
def _rm(path):
    try: Path(path).unlink(missing_ok=True)
    except Exception: pass


def delete_generated(gid):
    g = db.q1("SELECT * FROM generated WHERE id=?", (gid,))
    if g:
        _rm(g["path"]); db.ex("DELETE FROM ocr_results WHERE kind='generated' AND ref_id=?", (gid,)); db.ex("DELETE FROM generated WHERE id=?", (gid,))


def delete_document(did):
    for g in db.q("SELECT id FROM generated WHERE document_id=?", (did,)):
        delete_generated(g["id"])
    d = db.q1("SELECT * FROM documents WHERE id=?", (did,))
    if d:
        _rm(d["path"]); db.ex("DELETE FROM ocr_results WHERE document_id=?", (did,)); db.ex("DELETE FROM batches WHERE document_id=?", (did,)); db.ex("DELETE FROM documents WHERE id=?", (did,))
    db.log("delete", f"document {did} and its results")


def purge_all():
    for d in db.q("SELECT id FROM documents"):
        delete_document(d["id"])
    for e in db.q("SELECT * FROM exports"):
        _rm(e["path"])
    db.ex("DELETE FROM exports"); db.ex("DELETE FROM history")
    db.log("purge", "all data removed")
