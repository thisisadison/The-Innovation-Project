# AI Detection — Sequential Build & Test Plan

Branch: `feature/ai-detection` · Owner: AI detection engine (dashboard UI is owned by the dashboard team)

The engine is built in stages. **Each stage has a gate**: its checks must pass before the next stage starts, so
every later result rests on logic that has already been verified. The final stage benchmarks the engine against
commercial checkers (GPTZero, Turnitin) to decide between in-house, vendor-wrapper, or hybrid.

The output is always an **editorial triage signal** (Low / Moderate / Elevated), never a verdict.

---

## Test layers

| Layer | What | How to run | Speed |
|---|---|---|---|
| Unit | Parsing, sections, chunking, features, fusion maths, API with stub detectors | `pytest` | seconds, no models |
| Model integration | Real models load, run, and point the right way on known samples | `AI_RUN_MODEL_TESTS=1 pytest -m models` | minutes, needs `requirements-ai.txt` + model downloads |
| Benchmark | Time and peak RAM per paper on the target machine | `python scripts/ai_detection/benchmark_laptop.py <paper>` | ~1–3 min per paper |
| Evaluation | AUROC, TPR @ fixed FPR, fairness gap on held-out data | `python scripts/ai_detection/run_eval.py` | minutes–hours |
| Manual UI | Upload, heatmap, highlights, references on the dev page | `uvicorn backend.main:app` → `/ai-detection-dev.html` | — |

Rule: unit tests stay fast and model-free, so teammates without the ML extras can always run `pytest`.

---

## Stage 0 — Environment ✅
- Clone the dashboard repo, branch `feature/ai-detection`, Python 3.12 venv, `pip install -r requirements.txt`.
- **Gate:** the dashboard's existing tests pass (5/5). ✅

## Stage 1 — Skeleton: parse → sections → chunks → stylometry → API ✅ (milestone 1)
- Ingest PDF / LaTeX / text; IMRaD sections; strip captions, equations, references; 200–400-word chunks;
  stylometry detector; provisional bands; reference + DOI extraction; job queue; SQLite; API; dev page.
- **Gate (all met):**
  - [x] Unit tests for every component (38 new tests)
  - [x] Human-style sample → Low, AI-style sample → Elevated
  - [x] PDF and text versions of the same paper give the same scores
  - [x] Dashboard still runs and passes its tests without `requirements-ai.txt`

## Stage 2 — Neural signals on CPU (milestone 2)
Build in this order, testing each step before the next:
1. **`ModelRunner` interface.** `LocalRunner` runs in-process; `RemoteRunner` makes an HTTP call with the same
   request and response shape. Test: a stub runner and the remote runner against an in-process server give
   identical scores.
2. **Encoder classifier (Signal A1).** Supports any Hugging Face sequence classifier with safetensors weights.
   Laptop candidates:
   - `fakespot-ai/roberta-base-ai-text-detection-v1` (2025, Apache-2.0, 498 MB)
   - `MayZhou/e5-small-lora-ai-generated-detector` (133 MB, fastest)
   - `openai-community/roberta-base-openai-detector` (GPT-2 era, reference only)

   Optional int8 dynamic quantisation for CPU speed.
3. **Binoculars (Signal A2).** Observer/performer pair (`Qwen2.5-0.5B` base / instruct); score = log-perplexity ÷
   cross-perplexity. **Lower = more AI-like.** Mapped to 0–1 with provisional parameters until stage 5 fits them.
4. **Inference server.** `scripts/ai_detection/inference_server.py` exposes the local runners over HTTP. This is
   what a cloud GPU box runs, so porting a detector means setting `AI_*_BACKEND=remote` and `AI_*_URL`.
5. **Laptop benchmark.** Per-detector time and peak RAM per paper.
- **Gate:**
  - [x] Unit tests (stubbed models) pass; the dashboard still runs without the ML extras
  - [x] Model integration: each detector scores the AI-style sample above the human-style sample
  - [x] Local runner and remote runner give the same scores (tolerance 1e-4)
  - [x] ~8k-word paper finishes in **≤ 2 min** on the target laptop (32 GB RAM, CPU only). Peak RAM: **≤ 8 GB**
        on `laptop` (Qwen2.5-0.5B pair), **≤ 14 GB** on `laptop-large` (Qwen2.5-1.5B pair).
        Measured on a Ryzen (Zen 3, 8 cores): `laptop` 95 s warm, 6.1 GB peak.
        (The original 5 GB target assumed 16 GB RAM. bfloat16 would fit 5 GB but was 6× slower on this CPU.)
  - [ ] Both profiles benchmarked. `laptop-large` becomes the default only if it stays within the time budget
        **and** separates the stage 3 dev set clearly better.

## Stage 3 — Development dataset (small, for sanity and model choice)
- About 100 human and 100 AI chunks across 3–4 disciplines.
  - **Human:** papers published before Nov 2022, from OpenAlex open access or the team's paper downloader.
  - **AI:** fully generated and AI-polished rewrites of the same papers' sections.
- Pick the default encoder: best TPR at 5% FPR on this set within the laptop budget.
- **Gate:**
  - [ ] Every detector separates the dev set better than chance (AUROC > 0.7), or it is dropped
  - [ ] Splits are by **paper**, not by chunk (no leakage between train and test)
  - [ ] The encoder choice is recorded with its dev-set numbers

## Stage 4 — Citation integrity (milestone 3)
1. Extraction: from GROBID TEI when `GROBID_URL` is set, otherwise from the regex splitter.
2. Lookup clients for CrossRef, OpenAlex and Semantic Scholar, with a SQLite cache, polite-pool headers and
   rate limits. Tests use recorded responses only: no live network calls in unit tests.
3. Matcher: **Verified** (found, metadata agrees) / **Mismatch** (DOI resolves to a different work, or title found
   with different authors or year) / **Unverified** (not found; shown neutrally).
4. Citation flag at ≥ 2 Mismatch references (configurable). It never overrides the style score.
- **Gate:**
  - [ ] Extraction accuracy ≥ 90% on a hand-labelled set of 100 references from real PDFs
  - [ ] **Zero false Mismatches** on 200 genuine references; every swapped/fabricated DOI in a synthetic set is caught
  - [ ] Books, proceedings and non-English sources come out Unverified, never Mismatch

## Stage 5 — Evaluation set, fusion & calibration (milestone 4)
- **Human baseline:** ≥ 2,000 pre-Nov-2022 papers, grouped by discipline, including papers by non-native English
  authors (important for The Innovation's author base).
- **AI set:** fully generated and AI-polished variants from several generators. Include the models authors
  actually use (ChatGPT, Claude, Gemini) plus DeepSeek, GLM and Kimi.
- **Splits:** fit / calibrate / test, by paper. Also leave-one-generator-out.
- **Fusion:** logistic regression per section type over A1, A2 and the stylometry z-scores. Report the
  calibration curve.
- **Thresholds:** per section type. **Moderate ≤ 5% FPR, Elevated ≤ 1% FPR**, each with a Clopper-Pearson upper
  bound. Store them as a versioned baseline in `aid_baselines`.
- **Gate:**
  - [ ] Test-set FPR is at or below target, and the CI upper bound is reported
  - [ ] Recall reported per generator and per section, including the held-out generator
  - [ ] No significant FPR gap on the non-native-author subset; otherwise fix before continuing
  - [ ] Every analysis records its baseline version, so results are reproducible

## Stage 6 — Whole-system test
- **End-to-end on 50 unseen papers**, including edge cases: scanned PDF, LaTeX with external .bib, reviews and
  commentaries, math-heavy papers, very short papers, a non-English abstract, and a supplement uploaded by
  mistake.
- **Regression snapshots:** stored scorecards for 10 fixed papers. Any change in score above a tolerance fails CI
  until it is explained.
- **Queue soak:** 100 papers through the laptop worker. Check there are no crashes or memory growth, and record
  throughput.
- **Gate:**
  - [ ] No unhandled failures; every failure gives a clear message
  - [ ] Snapshot suite green
  - [ ] Throughput and RAM within budget over the full soak

## Stage 7 — Benchmark against commercial checkers (decision point)
**Question:** is this engine more suitable than an existing checker, or is it better to wrap a vendor
(e.g. GPTZero's API) inside our pipeline?

**Wrapping is cheap to test.** The pipeline already separates parsing, sections, citations, queue and UI from
scoring. A vendor becomes one more `Detector` (an "external" adapter), so each option runs on the same papers
and produces the same scorecard.

| Option | Description |
|---|---|
| A. In-house | Our detectors and calibration only |
| B. Vendor wrapper | Our parsing, sections, citations and UI; the vendor scores each section or chunk |
| C. Hybrid | In-house for every paper; vendor second opinion only on Moderate/Elevated (limits cost and data sent out) |

**Protocol**
- Use the stage 5 **test split**. Only public pre-2022 papers and our generated texts are sent to vendors:
  **never confidential manuscripts.**
- GPTZero has a public API. Turnitin's AI detection is normally available only through an institutional
  licence, so it may need a partner's account or manual uploads. Confirm access, terms and cost before the run.
- Score each paper with A, B and C, plus the vendors' own whole-document scores.

**Compare on**

| Criterion | Measure |
|---|---|
| Accuracy | AUROC; TPR at 1% and 5% FPR (with CIs), whole-document and per section |
| Fairness | FPR on the non-native-author subset |
| Robustness | Recall on AI-polished text and on the held-out generator |
| Granularity | Section- and passage-level output? Citation checks? |
| Cost | Per 1,000 papers at expected volume (vendor fees vs our compute) |
| Latency | Seconds per paper |
| Data protection | Where manuscript text goes; vendor retention terms |
| Control | Can we set thresholds per discipline/section, and reproduce scores later? |
| Maintenance | Effort to keep up with new generators (retraining vs vendor updates) |

**Decision rule (proposed)**
- Choose B or C only if the vendor beats A by a meaningful margin on TPR at 1% FPR **without** a worse fairness
  gap, and its cost and data terms are acceptable.
- Otherwise keep A.
- Citation integrity and section-level triage stay in-house either way, because vendors don't provide them.

## Stage 8 — Hand-off & portability (milestone 5)
- `cloud-gpu` profile tested on a GPU host, or the remote runner tested against a hosted endpoint; `Dockerfile.ai`.
- Freeze the API contract; add an AI-detection section to the README for the dashboard team.
- PR from `feature/ai-detection`.
- **Gate:**
  - [ ] Clean-venv check: the dashboard works without the extras
  - [ ] All stage gates above are green
  - [ ] The dashboard team signs off on the API shape
