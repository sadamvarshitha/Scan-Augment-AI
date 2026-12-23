# ScanAugment AI — Project Documentation

**Project domain:** Document intelligence and OCR robustness  
**Application type:** Local full-stack web application  
**Document status:** Describes the current implementation; see the limitations and verification sections before relying on benchmark claims.

## 1. Project description

ScanAugment AI is a local workbench for studying how image quality affects optical character recognition (OCR) on scanned documents. Users can upload image files or multi-page PDFs, inspect and preprocess pages, create repeatable degraded variants, run OCR, compare extracted text with verified reference text, review errors, analyze image quality, and export datasets and reports.

The application combines a React and TypeScript interface with a FastAPI backend. OpenCV-based image processing and procedural effects create document variations. Tesseract is the default OCR engine; PaddleOCR is optional. Data, database records, uploads, and generated files are stored locally by default and separated by account.

This project does **not** train a neural network. Dataset exports are intended for use in a separate model-training workflow. Quality scores and recommendations are rule-based; paper effects are procedural.

## 2. Problem statement and objectives

Scanned documents vary in skew, contrast, illumination, blur, noise, fading, and paper condition. OCR tested only on clean pages may perform poorly on real scans. Gathering and labeling realistic low-quality scans is expensive, and uncontrolled image changes can damage text or layout.

ScanAugment AI aims to:

1. Produce configurable, reproducible document-image variations.
2. Keep source documents and generated workspaces private on the local machine by default.
3. Separate OCR predictions from reference text and calculate CER/WER only after a reference is verified.
4. Compare available OCR engines and inspect character- and word-level discrepancies.
5. Analyze image quality and document readiness using interpretable measurements.
6. Export verified document examples with source-level train, validation, and test assignments.
7. Preserve experiment metadata and support downloadable reports.

## 3. Example usage scenarios

- **Photocopy robustness:** Upload a clean contract page, generate photocopy-like variants, run OCR, and compare each result to verified text.
- **Historical archive review:** Inspect faded or stained pages, use the quality analyzer to identify likely issues, and compare OCR results across available engines.
- **Dataset preparation:** Verify a document’s reference text, create variations, build a dataset, and validate that source documents do not leak between splits.
- **Account privacy:** Create an account so documents, settings, outputs, and reports are associated with a private local workspace. Delete the account to remove its records and files.

## 4. System architecture

```mermaid
flowchart LR
  U[React + TypeScript UI] -->|HTTP JSON / multipart| V[Vite development proxy]
  V -->|/api| F[FastAPI application]
  F --> AU[Authentication and access control]
  F --> SV[Application services]
  SV --> CV[OpenCV preprocessing and augmentation]
  SV --> OCR[Tesseract; optional PaddleOCR]
  SV --> MT[Reference comparison: CER / WER / alignment]
  SV --> DV[Dataset validation and ZIP export]
  SV --> RP[PDF reports]
  AU --> DB[(SQLite: users and workspaces)]
  SV --> DB
  SV --> FS[(Local user files)]
```

The React application communicates with the backend through `/api`. During development, Vite proxies these requests to the local FastAPI server. In a production build, the backend can serve `frontend/dist` itself. The backend coordinates validation, authentication, storage, OCR, augmentation, metrics, dataset creation, and report generation. SQLite stores application metadata; files remain in the configured local data directory.

## 5. Technology stack and prerequisites

| Area | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, Recharts, Lucide icons |
| Backend | Python, FastAPI, Pydantic, Uvicorn |
| Image processing | OpenCV, NumPy, Pillow |
| OCR | Tesseract via pytesseract; PaddleOCR is optional |
| Persistence | SQLite |
| PDF and exports | PyMuPDF/pdf2image support, ReportLab, ZIP/CSV/JSON |
| Authentication | Argon2 password hashing, signed tokens, rotating refresh tokens, rate limits |

Install Python 3.10 or later, Node.js 18 or later, npm, and Tesseract OCR 5.x. Ensure the `tesseract` executable is on `PATH`, or configure `TESSERACT_CMD` in the backend environment. The exact Python dependencies are listed in `backend/requirements.txt`; frontend dependencies are locked in `frontend/package-lock.json`.

## 6. Functional modules

| Module | Purpose |
|---|---|
| Welcome and authentication | Account creation, sign-in, password reset, session refresh, and logout |
| Dashboard | Summary of the current user’s documents, generated work, and activity |
| Upload and library | Upload images/PDFs, browse documents, and open source pages |
| Quality Analyzer | Inspect image-quality indicators and recommendations |
| Augmentation Studio | Configure and generate repeatable image degradations |
| AI Image Generation | Create procedural paper-style imagery; it does not generate or rewrite document text |
| Gallery | Review source and generated images and experiment outputs |
| OCR Testing | Run OCR on source pages or generated images and inspect results |
| OCR Comparison | Compare the OCR engines installed in the environment |
| Ground Truth | Edit and verify reference text for a document |
| Error Highlighting | Inspect character- and word-level differences against verified text |
| Analytics | Summarize measured OCR results and augmentation outcomes |
| Dataset Generator | Export verified-reference examples and assign document-level splits |
| Dataset Validation | Check exported metadata, images, references, duplicates, and split leakage |
| External Training Export | Guidance for using exported data in a separate training workflow |
| Reports | Generate and download PDF reports |
| Profile and Settings | Manage profile, preferences, and account data |

### 6.1 Image workflow

Uploads are checked for supported format and size. PDFs are rasterized into page images. Preprocessing and augmentation apply configurable image operations such as geometry changes, blur, contrast or illumination changes, paper aging, and noise. The selected operation parameters and random seed support reproducibility. Effects approximate capture and paper conditions; they do not guarantee physical realism.

### 6.2 OCR and evaluation

Tesseract is the default engine. Optional engines are shown as unavailable when their packages are not installed. OCR output is stored as a prediction. Reference text is maintained separately and must be explicitly verified before CER (Character Error Rate) or WER (Word Error Rate) is calculated. Comparison results depend on image quality, OCR configuration, and the accuracy of the verified reference.

### 6.3 Dataset workflow

Only verified references qualify for dataset export. Variants of the same source document stay in the same split to reduce source leakage. The default split proportions are 70% training, 15% validation, and 15% test, and can be configured. Dataset validation checks files and metadata; it cannot establish that a reference transcription is legally or linguistically correct.

## 7. Data model

The primary entities are:

- **User** — account identity and password hash.
- **Refresh token / password reset token** — expiring authentication records associated with a user.
- **Document** — uploaded source page, metadata, and ownership.
- **Generated image / batch** — an augmented result and its generation context.
- **Ground truth** — a user-owned reference transcription and verification state.
- **OCR result** — engine output and optional measured quality metrics.
- **Quality analysis** — analysis output for a document.
- **Dataset, item, and split** — export metadata, included examples, and source-level assignments.
- **Report, export, settings, and activity log** — user-scoped application records.

```mermaid
erDiagram
  USER ||--o{ DOCUMENT : owns
  USER ||--o{ REFRESH_TOKEN : has
  USER ||--o{ GROUND_TRUTH : verifies
  USER ||--o{ OCR_RESULT : runs
  USER ||--o{ DATASET : builds
  DOCUMENT ||--o{ GENERATED_IMAGE : produces
  DOCUMENT ||--o{ OCR_RESULT : evaluated_by
  DOCUMENT ||--o| GROUND_TRUTH : described_by
  DATASET ||--o{ DATASET_ITEM : contains
  DATASET ||--o{ DATASET_SPLIT : assigns
```

SQLite is initialized and migrated by the backend at startup. User-owned records are scoped by the authenticated account. Files are stored below `backend/data` by default, with account files under user-specific directories. `SCANAUGMENT_DATA` can change the data root.

## 8. Security and privacy

Passwords are stored as Argon2 hashes. Access tokens are signed, short-lived, and paired with rotating refresh tokens; authenticated endpoints enforce account ownership. Registration, sign-in, and password-reset requests are rate-limited per server process. Browser image and download requests use protected routes and short-lived same-site cookies where needed.

The default server binds to localhost. Data is local unless the operator explicitly changes the deployment. Without SMTP settings, password-reset instructions are written to the backend console for local development. Do not expose the development server to a network without configuring HTTPS, a production secret, a trusted origin, and appropriate email delivery.

Keep `backend/.env` private and out of source control. Replace the sample `SCANAUGMENT_SECRET_KEY` with a random secret of at least 32 characters before creating accounts. Never publish the `.env` file or include it in a project archive.

## 9. Development setup and deployment

### Windows PowerShell

From the repository root, configure the backend in one terminal:

```powershell
cd backend
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env; set SCANAUGMENT_SECRET_KEY to a random value of 32+ characters.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. Leave both terminals running. The frontend expects the backend at `http://localhost:8000`. On first use, the supplied `run_backend.bat` can create the virtual environment and install backend requirements; edit `backend/.env` with a real secret before starting the server.

For a single-server local build, run `npm ci` and `npm run build` in `frontend`, then start FastAPI. The backend serves the compiled application at `http://127.0.0.1:8000` when the distribution folder is present.

### Linux and macOS

Use `python3 -m venv .venv`, activate the environment with `source .venv/bin/activate`, install `backend/requirements.txt`, configure `backend/.env`, and run Uvicorn from the `backend` directory. In a second terminal, run `npm ci` and `npm run dev` from `frontend`. The `run_backend.sh` script is also provided.

## 10. Project workflow and milestones

1. **Requirements and architecture:** define document upload, privacy, reproducibility, OCR evaluation, and export needs; map the React, FastAPI, SQLite, and local-file components.
2. **Core processing:** validate and rasterize uploads; implement preprocessing, augmentation operators, presets, and provenance.
3. **OCR and evaluation:** integrate OCR engines, store predictions separately from reference text, and calculate metrics only against verified references.
4. **Workspace and security:** implement user accounts, token handling, account scoping, protected downloads, and local data deletion.
5. **Dataset and reporting:** create verified-reference exports, source-level splits, validation checks, and PDF reports.
6. **Frontend integration:** connect workflows through the API and provide document, OCR, quality, dataset, analytics, and profile pages.
7. **Verification and operation:** run backend tests and the frontend production build; launch the local services and check the health endpoint and protected routes.

## 11. Verification

The project includes an existing backend service test suite (`backend/tests/run_tests.py`) and an API/authentication suite (`backend/tests/test_auth_api.py`). The React package provides a production compile check with `npm run build`; it does not define a separate frontend automated test script. In the implementation handoff, the backend suites were reported passing at 57/57 and 9/9, respectively, and the frontend production build completed. These are handoff verification results; rerun the commands against the current checkout after making changes.

```powershell
# From backend
py -3 tests/run_tests.py
py -3 tests/test_auth_api.py

# From frontend
npm ci
npm run build
```

A local smoke check should also confirm backend startup, `/api/health`, the frontend route, account creation/sign-in, and that an unauthenticated protected API request is rejected.

## 12. Limitations and future development

- No OCR model is trained by the application. Model fine-tuning and evaluation on exported data are external follow-on work.
- Image-quality recommendations are heuristic, and procedural degradation is an approximation of real capture conditions.
- PaddleOCR is optional and may be unavailable; Tesseract is the default OCR engine.
- CER/WER require a correct, verified reference transcription.
- Rate limiting is process-local and is intended for a local single-instance deployment.
- PDF page rasterization uses a fixed resolution; very large documents can consume significant time and storage.
- Reset delivery requires SMTP for email; without it, the development token is visible only in the backend console.

Possible next steps include testing on a larger real-world document collection, measuring whether external training with the exported data improves a selected OCR model, adding background job processing for large batches, improving multi-language OCR support, and calibrating quality recommendations against labeled scans.

## 13. Conclusion

ScanAugment AI provides a local, account-scoped workflow for document upload, controlled image degradation, OCR inspection, reference-based evaluation, quality analysis, dataset preparation, and reporting. Its design emphasizes reproducibility, clear separation of predictions and verified references, and local data ownership. It is an OCR robustness and dataset-preparation workbench; improvements in a separately trained OCR model must be demonstrated through an external training and evaluation experiment.
