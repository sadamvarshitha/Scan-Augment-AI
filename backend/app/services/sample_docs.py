"""Safe synthetic legal-document generator: produces page images AND exact ground-truth text (fictional parties)."""
import textwrap
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import cv2

FONT_REG = ["/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            "C:/Windows/Fonts/times.ttf", "/Library/Fonts/Times New Roman.ttf"]
FONT_BOLD = ["/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
             "C:/Windows/Fonts/timesbd.ttf", "/Library/Fonts/Times New Roman Bold.ttf"]


def _font(paths, size):
    for p in paths:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


TEMPLATES = {
    "lease": ("RESIDENTIAL LEASE AGREEMENT", [
        "This Lease Agreement is made on the 12th day of March 2019 between Harrow Estates Limited, the Landlord, and Marian Quill, the Tenant.",
        "1. Premises. The Landlord leases to the Tenant the apartment located at 48 Linden Court, Brookfield, for a term of twelve months.",
        "2. Rent. The Tenant shall pay monthly rent of one thousand two hundred dollars, due on the first day of each calendar month.",
        "3. Security Deposit. The Tenant shall deposit one month of rent, which shall be returned within thirty days after the lease ends.",
        "4. Maintenance. The Tenant shall keep the premises clean and shall promptly notify the Landlord of any damage or necessary repairs.",
        "5. Termination. Either party may terminate this Agreement by giving sixty days written notice to the other party.",
        "6. Governing Law. This Agreement shall be governed by the laws of the State of Westmark."]),
    "nda": ("MUTUAL NON-DISCLOSURE AGREEMENT", [
        "This Agreement is entered into by Calder Analytics Inc. and Torren Robotics LLC, collectively referred to as the Parties.",
        "1. Confidential Information. Confidential Information means all non-public technical, financial and business information disclosed by either Party.",
        "2. Obligations. The receiving Party shall protect Confidential Information with reasonable care and shall not disclose it to any third party.",
        "3. Exclusions. Obligations do not apply to information that is publicly available or independently developed without use of the disclosure.",
        "4. Term. This Agreement remains in effect for three years from the effective date, and obligations survive for two years thereafter.",
        "5. Remedies. The Parties agree that unauthorised disclosure may cause irreparable harm for which injunctive relief is appropriate."]),
    "affidavit": ("AFFIDAVIT OF SERVICE", [
        "I, Daniel Roarke, being duly sworn, depose and state that I am over eighteen years of age and not a party to this action.",
        "1. On the 4th day of June 2021 at approximately 2:15 in the afternoon, I served the Summons and Complaint upon Elena Voss.",
        "2. Service was made by delivering a true copy of the documents to the named individual at 17 Marlow Street, Ashford.",
        "3. The person served was described as a female of approximately forty years of age with brown hair and a medium build.",
        "4. I declare under penalty of perjury that the foregoing statements are true and correct to the best of my knowledge."]),
}


def generate(kind="lease", size=(1240, 1754), seed=0):
    """Returns (BGR image, ground_truth_text)."""
    kind = kind if kind in TEMPLATES else "lease"
    title, paras = TEMPLATES[kind]
    W, H = size
    img = Image.new("RGB", (W, H), (252, 252, 250))
    d = ImageDraw.Draw(img)
    ft, fb = _font(FONT_BOLD, 40), _font(FONT_REG, 27)
    lines = [title]
    tw = d.textlength(title, font=ft)
    d.text(((W - tw) / 2, 130), title, font=ft, fill=(15, 15, 15))
    y, lh, margin = 250, 42, 120
    max_chars = 62
    for p in paras:
        for ln in textwrap.wrap(p, max_chars):
            d.text((margin, y), ln, font=fb, fill=(20, 20, 20)); lines.append(ln); y += lh
        y += 22
    y += 40
    for label in ("Landlord / First Party", "Tenant / Second Party"):
        d.line([(margin, y + 40), (margin + 420, y + 40)], fill=(30, 30, 30), width=2)
        d.text((margin, y + 50), label, font=_font(FONT_REG, 24), fill=(20, 20, 20)); lines.append(label)
        margin += 560
    gt = "\n".join(lines)
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR), gt
