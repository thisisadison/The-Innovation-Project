# Running AI Detection on the company PC

For a Windows PC. No graphics card is needed. Type the commands into PowerShell.

## You need

- Windows 10 or 11, 8 GB of memory or more, about 5 GB of free disk space
- [Python 3.12](https://www.python.org/downloads/) (64-bit) and [Git](https://git-scm.com/download/win)
- Internet access for the setup: about 1.5 GB to download in total

## Set up (once)

**If the dashboard already runs on this PC,** use its existing folder: stop the dashboard, open PowerShell in that folder, run
`git pull`, then do the second command of step 2 and all of step 3, and start the dashboard the way you always do. On a new PC,
do all steps.

**1. Get the code**

```powershell
git clone https://github.com/thisisadison/The-Innovation-Project.git
cd The-Innovation-Project
```

**2. Install the packages** (needs internet, once; minutes to an hour or more, depending on the connection)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-ai.txt
```

The models need these packages to run: the model folders hold only what the models learned. If the download is very slow,
stop it with `Ctrl+C` and use the Tsinghua University mirror instead:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-ai.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

**3. Download the models** (1.1 GB) from the
[release page](https://github.com/thisisadison/The-Innovation-Project/releases/tag/ai-models-v2) and unpack them:

```powershell
New-Item -ItemType Directory -Force models
curl.exe -L -C - -o models\ai-detection-models.zip https://github.com/thisisadison/The-Innovation-Project/releases/download/ai-models-v2/ai-detection-models.zip
Expand-Archive models\ai-detection-models.zip -DestinationPath models
```

If the download breaks off, run the `curl.exe` line again: it continues where it stopped. You can also download the zip in a
browser and put it in the `models` folder yourself. Afterwards these two files must exist; the zip can be deleted:

```text
The-Innovation-Project\models\ai-detector-sci-v2-modernbert\model.safetensors
The-Innovation-Project\models\ai-type-sci-v1-modernbert\model.safetensors
```

AI Detection needs no `.env` file. If you make one for the rest of the dashboard, replace the sample values from
`.env.example` or leave them empty: a made-up OpenAlex key makes reference lookups fail.

## Start it (every time)

```powershell
cd The-Innovation-Project
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

- On this PC, open <http://localhost:8000>. On other computers in the office network, open `http://<this PC's IP address>:8000`
  (`ipconfig` shows the address).
- Other computers need only a browser. The models run on this PC, for everyone.
- To let only this PC open the dashboard, leave out `--host 0.0.0.0`.
- Keep the PowerShell window open; press `Ctrl+C` in it to stop.

Then click **AI Detection**.

**Check it is ready:** the line under the "Check for AI" button must say **Detector ready · calibrated pmc-20261216**.

## Use it

1. Paste text, or drop one or more `.pdf`, `.tex` or `.txt` files. When pasting, include the section heading (for example
   "Methods"): without it fewer AI passages are caught.
2. Click **Check for AI**. A paper usually takes 5 to 20 seconds; the first one after a start takes longer. References
   are looked up afterwards and can take a few minutes.
3. Read the passages listed under "Passages to check".

**A result is a reason to look closer, never proof. Do not reject a paper on the score alone.** Human papers are sometimes
flagged (2 of 199 arXiv papers and 2 of 37 biomedical papers in our tests), and light AI editing is often missed. Only
English text is scored.

## Confidential manuscripts

- **There is no login. Everyone who can open the dashboard can read every manuscript uploaded to this tab**, with its text and
  results. Do not upload confidential manuscripts while the dashboard is open to people who may not see them.
- Scoring runs on this PC. Manuscript text is not sent to any outside service.
- Reference entries (authors, title, DOI) are sent to CrossRef, OpenAlex and Semantic Scholar to check that they exist. To
  stop that, put `AI_CITATION_LOOKUPS=0` in a file called `.env` in the project folder and restart.
- Uploaded files and results stay in the `data` folder until you delete them: tick manuscripts in the list and press
  **Delete**, or use **Delete** on a report. This removes the result and the stored file, and cannot be undone. With
  `AI_RETENTION_DAYS=30` in `.env`, files and text older than 30 days are deleted when the next manuscript is uploaded;
  scores are kept.
- The models are for **non-commercial use only**.

## Update

```powershell
git pull
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-ai.txt
```

Then restart. Download the models again only if there is a newer release. Older results are marked **Outdated**; click
**Re-run** to check them with the current version.

## If something goes wrong

| What you see | What to do |
|---|---|
| "Not calibrated: results are provisional" | Hover over the line to see why. Usually `ai-detector-sci-v2-modernbert` is missing from `models` or is one folder too deep. Fix it and restart |
| "cannot tell AI-written from AI-polished" | The same for `ai-type-sci-v1-modernbert` |
| `py` is not recognised | Install Python 3.12 from python.org, then open a new PowerShell window |
| Port 8000 is already in use | Use another port: `--port 8010`, then open <http://localhost:8010> |
| "the PDF may be scanned images" | The PDF has no readable text. Run OCR on it first |
| Many references "Unverified" | The lookup sites may be blocked or busy. The AI result is not affected |
| "calibrated" shows an older version than pmc-20261216 | Only happens with a database copied from another PC. Stop the dashboard, run the command below, start it again |

```powershell
.venv\Scripts\python.exe -c "from backend.services.ai_detection import pipeline, repository; repository.save_baseline(pipeline.packaged_baseline().rows)"
```

How the detector was built, its accuracy and its limits: [MODEL_REPORT.md](MODEL_REPORT.md).
