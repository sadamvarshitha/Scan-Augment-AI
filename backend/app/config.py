import os
from pathlib import Path
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

BASE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("SCANAUGMENT_DATA", BASE / "data"))
UPLOADS, GENERATED, EXPORTS, REPORTS = (DATA / n for n in ("uploads", "generated", "exports", "reports"))
for p in (UPLOADS, GENERATED, EXPORTS, REPORTS):
    p.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA / "scanaugment.db"
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".pdf"}
MAX_UPLOAD_MB = int(os.environ.get("SCANAUGMENT_MAX_UPLOAD_MB", 25))
MAX_PDF_PAGES = 30
