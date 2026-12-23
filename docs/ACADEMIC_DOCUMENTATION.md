# ScanAugment AI: Scanned Document Augmentation Engine
*Academic project documentation - Technique: Data Augmentation · Domain: Legal (Document Intelligence)*

## 1. Abstract
OCR systems for legal archives are usually trained and tested on clean scans, yet production documents arrive skewed, noisy, faded, stained or photocopied. ScanAugment AI is a full-stack application that takes clean scanned legal pages and produces many *physically motivated* degraded variants while preserving the original text and layout. It then runs real OCR (Tesseract) on originals and variants, computes Character and Word Error Rate against reference text, visualises which degradations hurt OCR most, and exports image pairs, parameters and ground truth as a training dataset and PDF report.

## 2. Introduction
Data augmentation enlarges and diversifies training data. For document OCR, augmentation must reproduce scanner and paper phenomena (skew, illumination, ink loss, toner artifacts) rather than generic image jitter, and it must never alter the *content* of a legal text.

## 3. Problem statement
"OCR pipelines for scanned legal documents need to handle skew, noise, and low contrast, but training data is often clean and well-scanned samples. Augmenting scanned documents with realistic degradation would make OCR models robust to real-world scan quality variation." **Use case:** scanned document augmentation pipeline for OCR robustness.

## 4. Existing system
Generic augmentation libraries (random flips, crops, colour jitter) and manual collection of poor scans. Limitations: not document-specific, flips/crops can corrupt text, no OCR feedback loop, no provenance metadata, no measurable robustness evaluation.

## 5. Proposed system
A document-specific augmentation studio with 18 parameterised operators, 5 realistic presets, a hybrid generative layer, integrated OCR with CER/WER, analytics, dataset export and reporting - with provenance (seed + parameters) stored for every image.

## 6. Objectives
1. Generate realistic degraded versions of clean legal scans. 2. Preserve text and layout (no content generation). 3. Provide user control over every degradation. 4. Measure OCR robustness with genuine CER/WER. 5. Export reproducible datasets and reports. 6. Keep documents private and local.

## 7. System architecture
```mermaid
flowchart LR
  UI[React + TypeScript + Tailwind + Recharts] -->|REST /api| API[FastAPI]
  API --> CORE[core.py application logic]
  CORE --> PRE[preprocess.py / recommend.py]
  CORE --> AUG[augment.py + presets.py + generative.py]
  CORE --> OCR[ocr.py Tesseract / PaddleOCR]
  CORE --> MET[metrics.py CER/WER]
  CORE --> DS[dataset.py ZIP/CSV/JSON]
  CORE --> REP[report.py PDF]
  CORE --> DB[(SQLite)]
  CORE --> FS[(Local files: uploads / generated / exports)]
```

## 8. Technology stack
React 18 · TypeScript · Tailwind CSS · Recharts · Vite | Python 3 · FastAPI · Pydantic | OpenCV · NumPy · Pillow | Tesseract (pytesseract) · optional PaddleOCR | PyMuPDF / pdf2image | SQLite | ReportLab · Matplotlib.

## 9. Module descriptions and technology classification
| Module | Implementation | Category |
|---|---|---|
| Dashboard | aggregates from SQLite | - |
| Upload | extension/magic-byte/size validation, PDF rasterisation | Traditional |
| Preprocessing | resize, grayscale, percentile normalisation, projection-profile skew, orientation, Otsu boundary, quality score | Traditional CV |
| Augmentation Studio | 18 operators, seeded, adjustable | Traditional CV + procedural generation |
| AI Image Generation | procedural paper synthesis (fractal noise, fibres), preset compositing; optional diffusion paper-texture plug-in | **Procedural generative (default)**; diffusion optional |
| Smart Recommendation | threshold rules on measured statistics | **Heuristic - not a trained model** |
| Comparison/Gallery | side-by-side, before/after slider, zoom, full-screen | UI |
| OCR | Tesseract psm 3 / psm 6; PaddleOCR optional | **OCR** |
| Analytics | CER/WER aggregation by technique/preset | Evaluation |
| Dataset / Report | ZIP + CSV/JSON; ReportLab PDF | - |

> No model is trained anywhere in this project. The diffusion model, if the user installs it, is used **only** off-the-shelf to create a blank paper-texture tile.

## 10. Data augmentation methodology
Pipeline order follows the physical capture chain: **paper → ink → illumination → geometry → optics → sensor**.
`paper_texture → aging → stains → faded_ink → photocopy → uneven_light → shadow → brightness → contrast → rotation → skew → perspective → warp → motion_blur → gaussian_blur → gaussian_noise → salt_pepper → dust`.

| Operator | Principle |
|---|---|
| Rotation / skew / perspective / warp | affine, shear, homography and sinusoidal remap; border filled with estimated paper colour |
| Gaussian / motion blur | Gaussian kernel σ=0.4+2.6k; line kernel length 3+20k at random angle |
| Gaussian / salt-and-pepper noise | N(0, 4+36k) additive; impulse probability 0.002+0.05k |
| Brightness / contrast | gain/offset; contrast compression toward mid-grey |
| Faded ink | ink density (255−gray) pulled toward paper colour with spatially varying fade and patchy dropout |
| Dust | random specks and polyline hairs, blurred, multiplied |
| Stains | blurred ellipses with darker rim (coffee ring) × fractal modulation × brown tint |
| Uneven light / scanner shadow | linear gradient + Gaussian blob; edge band with Gaussian falloff |
| Photocopy | contrast boost, partial hard threshold, vertical toner streaks, dark margins, grain |
| Paper texture / aging | multi-octave fractal + oriented fibre noise; yellowing, vignette, foxing |

**Text preservation:** photometric layers are multiplicative (dark stays dark), geometric layers resample the original pixels, no operator draws glyphs. The pipeline reports an *ink-retention* check (fraction of original ink pixels still clearly darker than local background; 97.5 % on the old-legal test) when no geometric warp is used.
Variation: each image uses seed `base+101·i`; non-random modes jitter intensities (default ±15 % of range); random mode draws 3–6 techniques.

## 11. OCR integration methodology
Tesseract via pytesseract (`--oem 3`, psm 3 or 6); per-word confidences are averaged. Results are stored per image/engine. If Tesseract is missing the API returns installation instructions - OCR is never simulated.

## 12. Evaluation metrics
CER = (S+D+I)/N_ref_chars; WER = (S+D+I)/N_ref_words. Text is whitespace-normalised, then aligned with Levenshtein distance (vectorised DP + back-trace to count S/D/I separately). **Metrics need reference text**; without it the app shows OCR output only and excludes the run from every chart. Sample documents carry exact ground truth because their text is known at generation time.

## 13. Workflow / data-flow / algorithm diagrams
```mermaid
flowchart TD
  A[Upload JPG/PNG/PDF] --> B[Validate + rasterise pages]
  B --> C[Preprocess + quality analysis]
  C --> D{Choose mode}
  D -->|preset| E[Preset params]
  D -->|custom/single| F[Slider params]
  D -->|random| G[Random params]
  E & F & G --> H[Jitter per variation + seed]
  H --> I[Augmentation pipeline]
  I --> J[(Generated images + params)]
  J --> K[OCR]
  K --> L[CER/WER vs ground truth]
  L --> M[Analytics]
  J --> N[Dataset ZIP]
  M --> O[PDF report]
```
```mermaid
flowchart LR
  U((User)) --> P1[1. Upload] --> D1[(Documents)]
  D1 --> P2[2. Augment] --> D2[(Generated + params)]
  D1 & D2 --> P3[3. OCR] --> D3[(OCR results)]
  D3 --> P4[4. Metrics/Analytics] --> U
  D2 & D3 --> P5[5. Dataset/Report] --> U
```
```mermaid
flowchart TD
  S[start: image, params, seed] --> C[clean + clamp params]
  C --> L{for op in ORDER}
  L -->|param != 0| R[rng = default_rng seed, index] --> O[apply op] --> L
  L -->|param == 0| L
  L -->|done| E[return image]
```

## 14. Test cases (automated: `backend/tests/run_tests.py`, 50 checks, all passing)
| ID | Test | Result |
|---|---|---|
| T1 | CER kitten→sitting gives S=2,I=1 (3/6); WER S/D/I = 1/1/1; identical text = 0 | pass |
| T2 | reject `.exe`, wrong signature, fake PDF, empty file | pass |
| T3 | PNG upload; 3-page PDF → 3 documents | pass |
| T4 | skew detection on image rotated 5° returns 5.00° | pass |
| T5 | each of 18 techniques changes the image; all 5 presets apply; same seed reproducible; intensity monotonic | pass |
| T6 | preset / random / custom batches create distinct variants; empty custom rejected; ink retention > 0.8 | pass |
| T7 | Tesseract OCR on original with reference gives CER 0.43 %; no reference → no CER/WER; analytics built from real runs | pass |
| T8 | dataset ZIP valid, contains pairs, metadata.csv/json, ground truth | pass |
| T9 | PDF report generated (`%PDF`) | pass |
| T10 | delete removes files and rows; dashboard counts are real | pass |

**Not verified in the development sandbox:** the FastAPI HTTP layer and the React frontend could not be launched there (no network to install FastAPI/npm packages). The service functions behind every endpoint are tested; `main.py` was syntax- and symbol-checked, the TypeScript was syntax-checked. Please run the manual checklist in §17 on your machine.

## 15. Results and discussion
Measured with Tesseract 5.3.4 (psm 3) on the generated fictional lease page (`docs/samples/`), 4 seeds per preset, cream paper:

| Setting | Mean CER | Mean WER | CER range over seeds |
|---|---|---|---|
| Original (clean) | 0.43 % | 2.56 % | - |
| Poor Quality Photocopy | 7.58 % | 26.44 % | 6.1 – 9.1 % |
| Damaged Paper Document | 31.53 % | 52.24 % | 17.5 – 58.7 % |
| Faded Historical Agreement | 38.40 % | 42.47 % | 7.0 – 73.8 % |
| Old Legal Document | 24.70 % | 27.56 % | 0.8 – 95.6 % |
| Low-Quality Scanner | 53.29 % | 64.74 % | 13.2 – 100 % |

Observations: (1) clean pages are read almost perfectly, so clean-only evaluation hides the problem the project targets; (2) degradation raises error substantially; (3) the large seed-to-seed range shows failures are often *page-level* (Tesseract's layout analysis returned ~44 characters on one Old-Legal seed) rather than gradual character noise - a robustness weakness that augmented training data is meant to address; (4) psm 6 helps some seeds and hallucinates on others, which the multi-engine comparison page lets you inspect. This is a single synthetic page and a single OCR engine: indicative, not a benchmark. These numbers measure *OCR sensitivity*, they do not show that training on this data improves a model - that experiment (fine-tuning an OCR model on the exported dataset) is future work.

## 16. Advantages, limitations, future work
**Advantages:** runs fully locally on CPU; text-safe by construction; reproducible (seed + parameters stored); every statistic computed from real runs; modular code.
**Limitations:** procedural effects approximate but do not replicate physical scanners; OCR metrics need reference text; Tesseract-only OCR out of the box; no 180° flip detection; PDFs rasterised at 150 DPI; synchronous CPU processing (about 0.5–1.5 s per page); no authentication; jobs are in-memory; recommendations are rules not learning.
**Future work:** fine-tune an OCR model on exported data and measure the improvement; learn degradation parameters from real scans; GAN/diffusion style transfer of whole-page appearance with a text-lock; layout-aware metrics; user accounts; Celery job queue.

## 17. Manual verification checklist
☐ upload JPG/PNG/multi-page PDF ☐ drag-and-drop works ☐ oversized/invalid file shows clear error ☐ each slider changes the preview ☐ all 5 presets render ☐ generate batch with progress bar ☐ gallery: slider compare, zoom, full-screen, PNG download ☐ OCR original and variants ☐ CER/WER shown only with reference text ☐ sweep fills analytics charts ☐ dataset ZIP downloads and opens ☐ PDF report downloads ☐ delete document / delete all data ☐ layout on phone width.

## 18. Conclusion
ScanAugment AI demonstrates a practical, explainable, privacy-preserving pipeline that converts clean legal scans into realistic degraded training data and quantifies OCR sensitivity with genuine CER/WER. It uses classical CV and procedural generation; no training was performed, and the optional diffusion component never touches text.
