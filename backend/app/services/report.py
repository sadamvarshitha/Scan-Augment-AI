"""PDF experiment report (ReportLab) with Matplotlib charts computed from real stored results."""
import io
import json
from xml.sax.saxutils import escape
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle, PageBreak
import cv2

NAVY = colors.HexColor("#0B1F4B")


def _thumb(path, max_w=8 * cm, max_h=9 * cm):
    im = cv2.imread(str(path))
    if im is None:
        return Paragraph("(image missing)", getSampleStyleSheet()["Normal"])
    h, w = im.shape[:2]
    s = 900 / max(h, w)
    if s < 1:
        im = cv2.resize(im, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 85])
    h, w = im.shape[:2]
    sc = min(max_w / w, max_h / h)
    return Image(io.BytesIO(buf.tobytes()), width=w * sc, height=h * sc)


def _chart(items, title):
    """items: list of (label, cer, wer) with real values."""
    items = [i for i in items if i[1] is not None]
    if not items:
        return None
    fig, ax = plt.subplots(figsize=(7, 3.2), dpi=150)
    x = range(len(items))
    ax.bar([i - 0.2 for i in x], [i[1] * 100 for i in items], 0.4, label="CER %", color="#1D4ED8")
    ax.bar([i + 0.2 for i in x], [(i[2] or 0) * 100 for i in items], 0.4, label="WER %", color="#93C5FD")
    ax.set_xticks(list(x)); ax.set_xticklabels([i[0] for i in items], rotation=30, ha="right", fontsize=7)
    ax.set_ylabel("Error rate (%)"); ax.set_title(title, fontsize=10); ax.legend(fontsize=8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    b = io.BytesIO(); fig.savefig(b, format="png"); plt.close(fig); b.seek(0)
    return Image(b, width=16 * cm, height=7.3 * cm)


def build_report(path, title, doc, ocr_doc, gens):
    """doc: document row; ocr_doc: ocr row or None; gens: list of dict(row=..., ocr=ocr row or None)."""
    ss = getSampleStyleSheet()
    H1 = ParagraphStyle("H1", parent=ss["Title"], textColor=NAVY, fontSize=22)
    H2 = ParagraphStyle("H2", parent=ss["Heading2"], textColor=NAVY)
    SM = ParagraphStyle("SM", parent=ss["BodyText"], fontSize=8, leading=10)
    S = []
    S += [Paragraph("ScanAugment AI: Scanned Document Augmentation Engine", H1), Paragraph(escape(title), ss["Heading3"]),
          Paragraph("Experiment report - OCR robustness under synthetic scan degradation (Legal / Document Intelligence)", ss["BodyText"]), Spacer(1, 10)]
    has_gt = bool(doc.get("ground_truth"))
    ev = [(f"#{g['row']['id']}", g["ocr"]["cer"], g["ocr"]["wer"]) for g in gens if g.get("ocr") and g["ocr"].get("cer") is not None]
    S.append(Paragraph("1. Experiment summary", H2))
    summ = [f"Source document: <b>{escape(doc['filename'])}</b> (page {doc['page']}), {doc['width']}x{doc['height']} px.",
            f"Augmented variants in this report: <b>{len(gens)}</b>.",
            f"Reference (ground-truth) text: <b>{'provided' if has_gt else 'NOT provided'}</b>."]
    if has_gt and ocr_doc and ocr_doc.get("cer") is not None:
        summ.append(f"Baseline OCR on original: CER {ocr_doc['cer']*100:.2f}%, WER {ocr_doc['wer']*100:.2f}% (engine {escape(ocr_doc['engine'])}).")
    if ev:
        avg_c = sum(e[1] for e in ev) / len(ev); avg_w = sum(e[2] for e in ev) / len(ev)
        worst = max(ev, key=lambda e: e[1])
        summ.append(f"Mean over {len(ev)} evaluated variants: CER {avg_c*100:.2f}%, WER {avg_w*100:.2f}%. Highest CER: {worst[0]} ({worst[1]*100:.2f}%).")
    else:
        summ.append("No CER/WER is reported: either no reference text exists or OCR has not been run on the variants. "
                    "OCR text is shown below without an accuracy claim.")
    for t in summ:
        S.append(Paragraph("&bull; " + t, ss["BodyText"]))
    S += [Paragraph("2. Original document", H2), _thumb(doc["path"])]
    c = _chart([("original", ocr_doc["cer"], ocr_doc["wer"])] + ev if (ocr_doc and ocr_doc.get("cer") is not None) else ev, "OCR error rates (computed)")
    if c:
        S += [Paragraph("3. Performance comparison", H2), c]
    S.append(PageBreak())
    S.append(Paragraph("4. Augmented variants, parameters and OCR", H2))
    for g in gens:
        r, o = g["row"], g.get("ocr")
        params = {k: round(v, 3) for k, v in json.loads(r["params"]).items() if abs(v) > 1e-6}
        left = _thumb(r["path"], 7 * cm, 8.5 * cm)
        txt = [Paragraph(f"<b>Variant #{r['id']}</b> - mode: {escape(r['mode'] or '')}, preset: {escape(r['preset'] or '-')}, seed {r['seed']}", SM),
               Paragraph("<b>Techniques/parameters:</b> " + escape(", ".join(f"{k}={v}" for k, v in params.items())), SM)]
        if o:
            m = f"CER {o['cer']*100:.2f}% / WER {o['wer']*100:.2f}%" if o.get("cer") is not None else "no reference text - no accuracy measured"
            txt.append(Paragraph(f"<b>OCR ({escape(o['engine'])}):</b> {m}; mean confidence {o.get('confidence')}", SM))
            txt.append(Paragraph("<b>Extracted text:</b> " + escape((o["text"] or "")[:700]).replace("\n", "<br/>"), SM))
        else:
            txt.append(Paragraph("OCR not run for this variant.", SM))
        t = Table([[left, txt]], colWidths=[7.4 * cm, 9.6 * cm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOX", (0, 0), (-1, -1), .5, colors.lightgrey)]))
        S += [t, Spacer(1, 8)]
    if ocr_doc:
        S += [Paragraph("5. OCR text of the original", H2), Paragraph(escape(ocr_doc["text"][:2500]).replace("\n", "<br/>"), SM)]
    S += [Paragraph("6. Method notes", H2), Paragraph(
        "Degradations are produced by classical computer vision (OpenCV/NumPy) and procedural texture synthesis; no text is generated. "
        "CER = (S+D+I)/reference characters and WER = (S+D+I)/reference words, via Levenshtein alignment on whitespace-normalised text. "
        "These require reference text; without it no accuracy is claimed.", ss["BodyText"])]
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm,
                      title="ScanAugment AI Report").build(S)
