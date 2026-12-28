# The Innovation Dashboard

Editorial analytics for The Innovation journal family: publications, citations, research trends, promotion, AI
detection and ethics pre-check. One FastAPI server serves the web page and the API, and keeps its data in one SQLite
file.

## Architecture

![The Innovation Dashboard architecture](docs/architecture.svg)

The red path is the daily refresh: while the server runs, the background jobs fetch new data from OpenAlex, Crossref,
Altmetric and official science media RSS feeds, then save it in the database. Paths in the server box are under
`backend/`. To change the picture, edit `docs/render_architecture_diagram.py` and run
`python docs/render_architecture_diagram.py`.

- **One server, one database.** The FastAPI app serves the web page and the `/api` endpoints at the same address and
  stores everything in `data/innovation.db`. The page has no build step: edit a file in `frontend/` and refresh.
- **The catalogue comes first.** The publications workbook is imported on the first start (from
  `data/innovation_publications.xlsx`) and can be uploaded again from the page. It also supports in-app editing,
  master Excel export, and automatic workbook hygiene checks (flagging missing DOIs, invalid dates, and papers with
  missing issue dates that stay out of date-filtered charts until filled in). Every other view builds on it.
- **Outside data.** Citation counts, research topics and the Cell / Nature / Science comparison come from OpenAlex.
  Promotion adds Crossref dates, Altmetric mentions and Promotion Radar (Altmetric Explorer live mentions plus official
  science media RSS feeds matched against the catalog). X figures come from X Analytics exports uploaded on the page.
- **Background jobs.** While the server runs, background jobs follow a fixed daily clock schedule (`AUTO_SYNC_TIME`,
  default `06:00` UTC+8 via `AUTO_SYNC_TZ_OFFSET_HOURS=8`): **06:00** Citations, **06:05** Research Topics & CNS,
  **06:10** Promotion & Radar. Failed or partial runs retry automatically after a 1-hour cooldown, and each section also
  has a manual refresh button.
- **Automatic backups.** WAL-safe SQLite backups are written automatically to `data/backups/` once per day (keeps 14)
  and before every Excel workbook upload (keeps 10).
- **Editorial Integrity runs on this PC.** AI Detection scores manuscript text locally with the two models in `models/`
  (only reference entries are looked up online). Ethics Pre-Check runs local deterministic checks on `.pdf`, `.docx`,
  `.tex`, `.txt` files (or reuses an AI Detection upload) with nothing sent externally.

## Project structure

```text
innovation-dashboard/
├── backend/
│   ├── main.py                  # FastAPI app: mounts the routers, serves frontend/, starts the background jobs
│   ├── config.py                # Environment & path settings (.env)
│   ├── db/
│   │   ├── database.py          # Shared SQLite connection (WAL mode) & init_db()
│   │   └── backup.py            # WAL-safe online SQLite backups & retention rotation
│   ├── api/routers/             # health, dashboard, citations, cns, papers, promotion, x_analytics, i18n, ai_detection, ethics
│   ├── schemas/                 # Pydantic request/response models
│   └── services/                # One folder per feature (see the diagram)
├── frontend/                    # Web UI (plain HTML, CSS and JavaScript; no build step)
├── scripts/
│   ├── download_papers.py       # CLI for batch PDF downloading
│   └── ai_detection/            # Training, calibration and evaluation of the detector
├── docs/                        # Architecture diagram and its script; AI Detection model report/evaluation; data-flow docs
├── tests/
├── requirements.txt             # Dashboard
├── requirements-ai.txt          # Extra packages for AI Detection
├── data/                        # Local SQLite database, automatic backups and uploads (gitignored)
├── models/                      # AI Detection models, from the GitHub release (gitignored)
└── downloads/                   # Downloaded PDFs & Excel batches (gitignored)
```

## Setup (once)

You need [Python 3.12+](https://www.python.org/downloads/) (64-bit) and [Git](https://git-scm.com/downloads). For AI
Detection, also 8 GB of memory, about 6 GB of free disk space and about 2.5 GB to download. No graphics card is needed; with an
NVIDIA one, allow about 5 GB more disk space and 2 GB more to download.

**1. Get the code**

```bash
git clone https://github.com/thisisadison/The-Innovation-Project.git
cd The-Innovation-Project
```

**2. Install the packages**

macOS / Linux:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-ai.txt     # only for AI Detection
.venv/bin/playwright install chromium            # only for the paper downloader
```

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip install -r requirements-ai.txt     # only for AI Detection
.venv\Scripts\python.exe -m playwright install chromium            # only for the paper downloader
```

If the download is very slow, stop it with `Ctrl+C` and add `-i https://pypi.tuna.tsinghua.edu.cn/simple` to the
`pip install` line to use the Tsinghua University mirror.

**3. Settings**

```bash
cp .env.example .env          # Windows: copy .env.example .env
```

Fill in your email and OpenAlex API key, and the Altmetric key and secret if you use Promotion → Radar & Platforms. Replace the
sample values or leave them empty: a made-up key makes lookups fail. AI Detection needs no `.env`.

- **API keys:** `UNPAYWALL_EMAIL`, `OPENALEX_API_KEY`, `ALTMETRIC_API_KEY`, `ALTMETRIC_API_SECRET` (Promotion → Radar & Platforms), plus optional `AZURE_TRANSLATOR_KEY` / `DEEPL_API_KEY` (Chinese translation) and `CORE_API_KEY` (paper downloader).
- **Daily sync schedule:** `AUTO_SYNC_TIME` (default `06:00`), `AUTO_SYNC_TZ_OFFSET_HOURS` (default `8`), `AUTO_SYNC_DAILY`, `AUTO_SYNC_CNS`, and `AUTO_SYNC_PROMO`.

**4. AI Detection models** (optional, 2.1 GB, two files) from the
[ai-models-v3 release](https://github.com/thisisadison/The-Innovation-Project/releases/tag/ai-models-v3).

macOS / Linux:

```bash
mkdir -p models
for f in ai-detector-v3 ai-type-v1; do
  curl -L -C - -o models/$f.zip https://github.com/thisisadison/The-Innovation-Project/releases/download/ai-models-v3/$f.zip
  unzip models/$f.zip -d models
done
```

Windows (PowerShell):

```powershell
New-Item -ItemType Directory -Force models
foreach ($f in "ai-detector-v3", "ai-type-v1") {
  curl.exe -L -C - -o models\$f.zip https://github.com/thisisadison/The-Innovation-Project/releases/download/ai-models-v3/$f.zip
  Expand-Archive models\$f.zip -DestinationPath models -Force
}
```

If you already have `ai-type-sci-v1-modernbert` from the v2 release, only `ai-detector-v3.zip` is new. If a download breaks off, run the
same lines again: it continues where it stopped. You can also download the zips in a browser and put them in `models` yourself.
Afterwards these two files must exist; the zips can then be deleted:

```text
models/ai-detector-sci-v3-full-modernbert/model.safetensors
models/ai-type-sci-v1-modernbert/model.safetensors
```

**5. NVIDIA graphics card** (optional): the check is much faster and gives the same results. The card needs about 2.5 GB of free memory;
an RTX 3070 laptop card (8 GB) and an RTX 4060 Ti have been used.

1. Run `nvidia-smi`. The driver version at the top must be 580 or higher; if not, update it from
   [nvidia.com/drivers](https://www.nvidia.com/drivers).
2. Stop the dashboard and install the CUDA build of PyTorch (2 GB). Copy the line instead of typing it: the address has `whl` with
   the letter l, not the number 1.

   ```powershell
   .venv\Scripts\python.exe -m pip install --force-reinstall torch --index-url https://download.pytorch.org/whl/cu130
   ```

3. This must print `True` and the name of the card:

   ```powershell
   .venv\Scripts\python.exe -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
   ```

4. Put `AI_PROFILE=pc-gpu` in `.env` (change the existing `AI_PROFILE` line) and start the dashboard.

Without the models the rest of the dashboard works as usual, and AI Detection results are marked provisional.

## Run the dashboard

**On your own computer** (restarts by itself when the code changes):

```bash
.venv/bin/uvicorn backend.main:app --reload
```

On Windows: `.venv\Scripts\python.exe -m uvicorn backend.main:app --reload`

Open <http://127.0.0.1:8000>. The API docs are at <http://127.0.0.1:8000/docs>.

**On the company PC, for the whole office:**

```powershell
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

- On that PC, open <http://localhost:8000>. Other computers on the office network open `http://<that PC's IP address>:8000`
  (`ipconfig` shows the address). They only need a browser; the AI models run on that PC.
- To let only that PC open the dashboard, leave out `--host 0.0.0.0`.
- Keep the PowerShell window open. `Ctrl+C` in it stops the dashboard; if it hangs at "Shutting down", press `Ctrl+C` again.
- `ConnectionResetError: [WinError 10054]` in that window is harmless: a browser closed its connection.

## Backups & restore

The server creates WAL-safe online SQLite backups automatically inside `data/backups/` (gitignored):

- **Daily:** `innovation_YYYY-MM-DD_HHMMSS_daily.db` — created once per day on server start and before the daily
  citation sync (keeps the newest **14**).
- **Pre-upload:** `innovation_YYYY-MM-DD_HHMMSS_pre_upload.db` — created before every Excel workbook upload on
  `POST /api/dashboard/import` (keeps the newest **10**).

To restore a backup:

1. Stop the running server.
2. Copy the chosen `.db` file from `data/backups/` over `data/innovation.db` and delete any stale
   `data/innovation.db-wal` / `data/innovation.db-shm` files.
3. Restart the server.

## Update

```bash
git pull
.venv/bin/pip install -r requirements.txt -r requirements-ai.txt
```

On Windows: `.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-ai.txt`

Then **stop and start the dashboard again**. Without `--reload`, a running dashboard keeps the old code until it is
restarted, and new features show up empty. Download the AI models again only if there is a newer release.

**From AI detector v2 to v3** (24 December 2026):

1. Update as above, then download and unzip `ai-detector-v3.zip` (setup step 4). The other model has not changed.
2. If `.env` has a line starting with `AI_ENCODER_MODEL=`, delete it, or the dashboard may stay on v2.
3. Restart, check that the page says **calibrated pmc-20261224**, and re-run older results that you still need.

To go back, keep the v2 folder in `models`, put `AI_ENCODER_MODEL=ai-detector-sci-v2-modernbert` in `.env` and restart.

## AI Detection

The AI Detection tab checks whether a manuscript is likely human, AI-polished or AI-written, passage by passage, and
checks that its references exist. It needs `requirements-ai.txt` and the models from setup step 4.

**Check it's ready:** open **AI Detection**. The line under the "Check for AI" button must say
**Detector ready · calibrated pmc-20261224**. Hold the mouse over it to see which models are running, and on what: `pc-gpu · cuda` is the
graphics card, `laptop · cpu` the processor.

**Use it**

1. Paste text, or drop one or more `.pdf`, `.tex` or `.txt` files. When pasting, include the section heading (for
   example "Methods"): without it fewer AI passages are caught.
2. Click **Check for AI**. A paper usually takes 10 to 40 seconds, or 1 to 4 with an NVIDIA graphics card; the first one after a
   start takes longer. References are looked up afterwards and can take a few minutes.
3. Read the passages listed under "Passages to check". Each flagged passage lists up to 3 writing patterns behind its score,
   such as sentences of similar length or long words. They explain the score; they never change it.

**A result is a reason to look closer, never proof. Don't reject a paper on the score alone.** Human papers are
sometimes flagged and light AI editing is often missed. **Expect many flags on recent papers:** in our tests, 81% of papers from 2025 that
were labelled human were flagged, against 1% of those from before ChatGPT. AI-assisted writing is the likely reason, but it is not
proven. The test results are in the [model report](docs/ai-detection/MODEL_REPORT.md). Only English text is scored (Chinese-language text is explicitly
marked as not scored). The models are for **non-commercial use only** (licence of part of the training data).

**Confidential manuscripts**

- **There is no login. Everyone who can open the dashboard can read every manuscript uploaded to this tab**, with its
  text and results. Don't upload confidential manuscripts while the dashboard is open to people who may not see them.
- Scoring runs on this PC. Manuscript text isn't sent to any outside service.
- Reference entries (authors, title, DOI) are sent to Crossref, OpenAlex and Semantic Scholar to check that they exist.
  To stop that, put `AI_CITATION_LOOKUPS=0` in `.env` and restart.
- Uploaded files and results stay in the `data` folder until you delete them: tick manuscripts in the list and click
  **Delete**, or use **Delete** on a report. This removes the result and the stored file and cannot be undone. With
  `AI_RETENTION_DAYS=30` in `.env`, files and text older than 30 days are deleted when the next manuscript is uploaded;
  scores are kept.

After an update, older results are marked **Outdated**: tick them in the list and click **Re-run** to check them with the
current version. If the dashboard is stopped while a paper is being checked, it finishes that paper when it starts again.

**If something goes wrong**

| What you see | What to do |
|---|---|
| "Not calibrated: results are provisional" | Hover over the line to see why. Usually `ai-detector-sci-v3-full-modernbert` is missing from `models` or is one folder too deep. Fix it and restart |
| "cannot tell AI-written from AI-polished" | The same for `ai-type-sci-v1-modernbert` |
| `py` is not recognised | Install Python 3.12 from python.org, then open a new PowerShell window |
| Checks are slow although the PC has an NVIDIA card | Hold the mouse over the "Detector ready" line. If it says `cpu`, go through setup step 5 again |
| Port 8000 is already in use | Use another port: `--port 8010`, then open <http://localhost:8010> |
| "the PDF may be scanned images" | The PDF has no readable text. Run OCR on it first |
| Many references "Unverified" | The lookup sites may be blocked or busy. The AI result isn't affected |
| "calibrated" shows an older version than pmc-20261224 | Only happens with a database copied from another PC. Stop the dashboard, run the command below, start it again |

```powershell
.venv\Scripts\python.exe -c "from backend.services.ai_detection import pipeline, repository; repository.save_baseline(pipeline.packaged_baseline().rows)"
```

How the detector was built, its accuracy and its limits: [docs/ai-detection/MODEL_REPORT.md](docs/ai-detection/MODEL_REPORT.md).
All tests in detail: [docs/ai-detection/EVALUATION.md](docs/ai-detection/EVALUATION.md).

## Ethics Pre-Check

Under **Editorial Integrity → Ethics Check**, the Ethics Pre-Check runs a local deterministic checklist on `.pdf`, `.docx`, `.tex` or
`.txt` manuscripts (or reuses an uploaded AI Detection manuscript). Nothing is sent to external services, and saved
records can be deleted directly from the list.

## Running tests

```bash
.venv/bin/pytest                                   # everything except the tests that load the AI models
AI_RUN_MODEL_TESTS=1 .venv/bin/pytest -m models    # only those; they need the models from setup step 4
```

On Windows, replace `.venv/bin/pytest` with `.venv\Scripts\python.exe -m pytest`, and run `$env:AI_RUN_MODEL_TESTS=1` first for the
model tests.

## Paper PDF downloader CLI

Takes a spreadsheet of DOIs, finds a free/open-access PDF for each paper, **verifies the PDF matches the paper**, and
records everything in `data/innovation.db` and an updated Excel export.

| What | Command |
|---|---|
| Download everything still missing | `.venv/bin/python scripts/download_papers.py run --excel "downloads/paper1/Copy of paper1.xlsx" --retry-manual` |
| Same, faster, no headless browser | add `--no-browser` |
| **Check every PDF is the right paper** | `.venv/bin/python scripts/download_papers.py verify` |
| Move wrong PDFs aside + re-queue them | `.venv/bin/python scripts/download_papers.py verify --fix` |
| Why did each remaining paper fail? | `.venv/bin/python scripts/download_papers.py report` (add `-v` for every URL tried) |
| Download the rest by hand, guided | `.venv/bin/python scripts/download_papers.py assist --excel "downloads/paper1/Copy of paper1.xlsx"` |
| Rebuild the Excel from the database | `.venv/bin/python scripts/download_papers.py export --excel "downloads/paper1/Copy of paper1.xlsx"` |

### PDF verification (`pdf_check` column)

| Verdict | Meaning | Action |
|---|---|---|
| `OK: ...` | DOI found or strong title match | None |
| `CHECK: ...` | Weak evidence (e.g. 1 page, partial match) | Open and spot-check |
| `UNREADABLE: ...` | Scanned image / no extractable text | Open and spot-check |
| `WRONG: ...` | Different document (policy, supplement, erratum) | Run `verify --fix`, then download manually |

Wrong files are quarantined in `downloads/<batch>/_rejected/` (never deleted).
