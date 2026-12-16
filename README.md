# Innovation Dashboard

FastAPI backend and research automation toolkit for The Innovation dashboard.

## Project Structure

```text
innovation-dashboard/
├── backend/
│   ├── main.py                  # FastAPI app: mounts the routers and serves frontend/
│   ├── config.py                # Environment & path settings (.env)
│   ├── db/database.py           # Shared SQLite connection (WAL mode) & init_db()
│   ├── api/routers/             # health, dashboard, citations, cns, papers, promotion, x_analytics, i18n, ai_detection
│   ├── schemas/                 # Pydantic request/response models
│   └── services/                # One folder per feature
│       ├── publications/        # Excel workbook import, editing, export, KPIs
│       ├── citations/  cns/     # Citation sync, impact factor estimates, CNS benchmarks
│       ├── promotion/  x_analytics/
│       ├── papers/              # Open-access PDF downloader & verifier
│       ├── i18n/                # UI translation
│       └── ai_detection/        # AI Detection tab: text scoring and reference checks
├── frontend/                    # Web UI (plain HTML, CSS and JavaScript; no build step)
├── scripts/
│   ├── download_papers.py       # CLI for batch PDF downloading
│   └── ai_detection/            # Training, calibration and evaluation of the detector
├── docs/ai-detection/           # AI Detection: company PC guide, model report
├── tests/
├── requirements.txt             # Dashboard
├── requirements-ai.txt          # Extra packages for AI Detection
├── data/                        # Local SQLite database and uploads (gitignored)
├── models/                      # AI Detection models, from the GitHub release (gitignored)
└── downloads/                   # Downloaded PDFs & Excel batches (gitignored)
```

## One-time Setup

macOS / Linux:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium   # only for the paper downloader
cp .env.example .env      # add your email + OpenAlex API key
```

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m playwright install chromium   # only for the paper downloader
copy .env.example .env    # add your email + OpenAlex API key
```

## Running the Dashboard

```bash
.venv/bin/uvicorn backend.main:app --reload
```

On Windows: `.venv\Scripts\python.exe -m uvicorn backend.main:app --reload`

Open `http://127.0.0.1:8000`. Interactive API docs are at `http://127.0.0.1:8000/docs`.

## AI Detection (optional)

The AI Detection tab checks whether a manuscript is likely human, AI-polished or AI-written, passage by passage, and looks
up its references. It needs `requirements-ai.txt` and two models, downloaded from the
[ai-models-v2 release](https://github.com/thisisadison/The-Innovation-Project/releases/tag/ai-models-v2). Without them the rest of
the dashboard works as usual, and results in this tab are provisional.

- **[Running it on the company PC](docs/ai-detection/RUN_ON_COMPANY_PC.md)**: setup, daily use, problems
- [Model report](docs/ai-detection/MODEL_REPORT.md): what we built and used, results, comparison with GPTZero

Results are for triage, never proof. The models are for **non-commercial use only** (licence of part of the training data).

## Running Tests

```bash
.venv/bin/pytest          # Windows: .venv\Scripts\python.exe -m pytest
```

## Paper PDF Downloader CLI

Takes a spreadsheet of DOIs, finds a free/open-access PDF for each paper, **verifies the PDF matches the paper**, and records everything in `data/innovation.db` and an updated Excel export.

| What | Command |
|---|---|
| Download everything still missing | `.venv/bin/python scripts/download_papers.py run --excel "downloads/paper1/Copy of paper1.xlsx" --retry-manual` |
| Same, faster, no headless browser | add `--no-browser` |
| **Check every PDF is the right paper** | `.venv/bin/python scripts/download_papers.py verify` |
| Move wrong PDFs aside + re-queue them | `.venv/bin/python scripts/download_papers.py verify --fix` |
| Why did each remaining paper fail? | `.venv/bin/python scripts/download_papers.py report` (add `-v` for every URL tried) |
| Download the rest by hand, guided | `.venv/bin/python scripts/download_papers.py assist --excel "downloads/paper1/Copy of paper1.xlsx"` |
| Rebuild the Excel from the database | `.venv/bin/python scripts/download_papers.py export --excel "downloads/paper1/Copy of paper1.xlsx"` |

### PDF Verification (`pdf_check` column)

| Verdict | Meaning | Action |
|---|---|---|
| `OK: ...` | DOI found or strong title match | None |
| `CHECK: ...` | Weak evidence (e.g. 1 page, partial match) | Open and spot-check |
| `UNREADABLE: ...` | Scanned image / no extractable text | Open and spot-check |
| `WRONG: ...` | Different document (policy, supplement, erratum) | Run `verify --fix`, then download manually |

Wrong files are quarantined in `downloads/<batch>/_rejected/` (never deleted).
