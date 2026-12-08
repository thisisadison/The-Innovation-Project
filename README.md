# Innovation Dashboard

FastAPI backend and research automation toolkit for The Innovation dashboard.

## Project Structure

```text
innovation-dashboard/
├── backend/
│   ├── main.py                  # FastAPI app factory, lifespan, CORS, router mounting
│   ├── config.py                # Environment & path settings (.env)
│   ├── db/
│   │   └── database.py          # Shared SQLite connection (WAL mode) & init_db()
│   ├── api/
│   │   ├── deps.py              # Shared FastAPI dependencies
│   │   └── routers/
│   │       ├── health.py        # GET /api/health
│   │       ├── dashboard.py     # /api/dashboard/* (analytics & KPIs)
│   │       └── papers.py        # /api/papers/* (paper batch status & downloads)
│   ├── schemas/
│   │   └── papers.py            # Pydantic response/request models
│   └── services/
│       └── papers/              # Open-access PDF downloader & verifier feature
│           ├── downloader.py
│           ├── verifier.py
│           └── repository.py
├── frontend/                    # Web UI (to be initialized)
├── scripts/
│   └── download_papers.py       # CLI entry point for batch PDF downloading
├── tests/
│   └── test_api.py              # FastAPI & repository smoke tests
├── data/                        # Local SQLite database (gitignored)
└── downloads/                   # Downloaded PDFs & Excel batches (gitignored)
```

## One-time Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
cp .env.example .env      # add your email + OpenAlex API key
```

## Running the FastAPI Server

```bash
.venv/bin/uvicorn backend.main:app --reload
```

Interactive API docs will be available at `http://127.0.0.1:8000/docs`.

## Running Tests

```bash
.venv/bin/pytest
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
