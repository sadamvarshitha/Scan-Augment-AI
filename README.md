# ScanAugment AI — Scanned Document Augmentation Engine

ScanAugment AI is a local document OCR robustness workbench. It preserves the existing OpenCV augmentation operators, presets, SMART OCR, CER/WER, PDF rasterization, analytics, dataset ZIPs, PDF reports, and procedural paper effects, and adds local accounts, private workspaces, reference-text verification, OCR comparison, and document-level dataset splits.

**Honest scope:** augmentation and quality analysis use classical image processing and rules. Paper appearance is procedural. No model is trained here. The dataset export is intended for external training workflows; PaddleOCR is optional and reports “not installed” if unavailable.

## Requirements

- Python 3.10 or newer (`py` is supported on Windows)
- Node.js 18 or newer and npm
- Tesseract OCR 5.x installed and available on PATH (or `TESSERACT_CMD` set)

Install Tesseract with the Windows installer at [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki), `sudo apt install tesseract-ocr` on Debian/Ubuntu, or `brew install tesseract` on macOS. Check with `tesseract --version`.

## Configure and run

### Windows PowerShell

```powershell
cd backend
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and set SCANAUGMENT_SECRET_KEY to a random value of 32+ characters.
# One way to generate a secret: python -c "import secrets; print(secrets.token_urlsafe(48))"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

In another PowerShell window:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. To use the single-server production build, run `npm run build` in `frontend`, then start the backend; it serves `frontend/dist` at http://localhost:8000.

### Linux or macOS

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
# Edit .env and set SCANAUGMENT_SECRET_KEY to a random value of 32+ characters.
python -c 'import secrets; print(secrets.token_urlsafe(48))'
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

### Startup scripts

After editing `backend/.env`, run `run_backend.bat` on Windows. On Linux/macOS, run `chmod +x run_backend.sh` once, then `./run_backend.sh`. The script creates the backend virtual environment and installs requirements the first time. It stops after creating `.env` so you can set a real secret before starting the server.

## Tests and builds

From `backend`, run:

```powershell
# Windows
py -3 tests/run_tests.py
py -3 tests/test_auth_api.py
```

```bash
# Linux/macOS
python tests/run_tests.py
python tests/test_auth_api.py
```

The first suite exercises existing image augmentation, OCR, metrics, PDF, dataset, analytics, and file validation behavior. The second covers accounts, tokens, per-user isolation, verified references, persistence, and an authenticated workflow. From `frontend`, use `npm run build` to compile the React application.

## Features

- Local welcome, sign-up, sign-in, password reset, profile, password change, logout, and account deletion.
- Argon2 password hashes, signed short-lived access tokens, rotating refresh tokens, rate limits, and protected API routes.
- Per-account document, augmentation, OCR, export, settings, and activity scoping. Images and downloads are served through authenticated routes. Existing single-user records are assigned to the first account on first sign-up and moved under its user directory.
- Separate predicted OCR and editable reference text. CER/WER are absent until the reference is marked verified.
- OCR engine comparison reports actual engine, runtime, confidence, and metrics where available. Uninstalled engines are identified as such.
- Dataset exports include only verified references. Train/validation/test assignment defaults to 70/15/15 and is determined by source document, so variations of one source stay together. Validation reports missing or invalid images, duplicate images, missing verified references, and split leakage.
- Existing upload and multi-page PDF support, document library, quality analyzer, augmentation studio, gallery, analytics, reports, and settings remain available.

## Local storage and deletion

Files and SQLite data remain on the configured machine under `backend/data` by default. Set `SCANAUGMENT_DATA` in `backend/.env` to change the data directory. Delete Account removes that user’s records and files. Logging out does not delete data. A password reset token is emailed when SMTP is configured; otherwise, its local development link is printed in the backend console and never returned by the API.

The server binds to localhost by default. Do not expose it to a network without configuring HTTPS, a trusted origin, a production secret, and SMTP.

## Known limitations

- No neural OCR model is trained by this project. Dataset ZIPs can be used by external training tools; PaddleOCR is optional.
- Reset emails use standard SMTP when configured. Without it, the reset token is available only in the backend console for local development.
- Rate limiting is process-local, suitable for a single local instance rather than a multi-worker deployment.
- PDF pages are rasterized at 150 DPI. Image quality recommendations are heuristic; metrics depend on the user’s verified reference text.
- Authentication uses bearer tokens plus a short-lived HttpOnly same-site cookie for browser image/download requests. Run behind HTTPS if the app is reachable beyond localhost.
- Advanced data validation can only check files and metadata present in the generated dataset; it cannot judge the legal correctness of reference text.

