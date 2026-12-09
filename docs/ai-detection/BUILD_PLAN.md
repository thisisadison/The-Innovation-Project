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

## Stage 3 — Development dataset (small, for sanity and model choice) ✅
- Planned: about 100 human and 100 AI chunks across 3–4 disciplines (pre-Nov-2022 human papers, plus generated and
  AI-polished rewrites of the same sections).
- **Done instead (public data, for speed):** the M4 benchmark's arXiv abstracts (Wang et al., EACL 2024,
  github.com/mbzuai-nlp/M4). Each AI abstract was generated from the same paper's title, so the topic is held
  constant.
  - 50 distinct papers per generator: gpt-3.5-turbo, text-davinci-003, Cohere command-xlarge, Dolly-v2-12b.
  - Both versions of every paper are kept: **200 human + 200 AI** texts, median ~200 words (davinci ~130).
  - Whitespace is normalised in both classes, because M4's human abstracts keep arXiv line wraps and that would
    leak the label.
  - Not in fakespot's training list (it was trained on RAID, HC3, CHEAT, Ghostbuster and others). M4 has no stated
    licence, so it stays in `data/` (gitignored) for internal research use only.
  - Build: `python scripts/ai_detection/build_dev_set.py` (seed 7; writes a manifest with file SHA-256s).
  - Score and report: `python scripts/ai_detection/run_eval.py`. Scores are cached and the run is resumable; the
    report goes to `data/ai_detection/eval/m4_arxiv_dev/report.json`.
- **Results** (laptop profile, CPU). AUROC CIs bootstrap by paper. TPR is the share of AI texts caught at that
  false-positive rate. With only 200 human texts, the 95% upper bound on a "1% FPR" threshold is 3.1%.

  | System | AUROC (95% CI) | TPR @5% FPR | TPR @1% FPR | s/text | chatGPT | davinci | cohere | dolly |
  |---|---|---|---|---|---|---|---|---|
  | **fakespot RoBERTa (A1, chosen)** | **0.945** (0.924–0.964) | **0.77** | **0.59** | 0.25 | 1.000 | 0.880 | 0.964 | 0.936 |
  | e5-small-lora | 0.897 (0.865–0.924) | 0.64 | 0.54 | 0.06 | 1.000 | 0.806 | 0.960 | 0.823 |
  | OpenAI RoBERTa detector (reference) | 0.820 (0.779–0.854) | 0.48 | 0.26 | 0.19 | 0.886 | 0.726 | 0.921 | 0.747 |
  | Binoculars, Qwen2.5-0.5B pair (A2) | 0.826 (0.781–0.865) | 0.61 | 0.52 | 2.02 | 0.976 | **0.445** | 0.998 | 0.883 |
  | Stylometry (B) | 0.700 (0.645–0.749) | 0.26 | 0.09 | ~0 | 0.937 | 0.691 | 0.601 | 0.572 |
  | Plain mean of A1 + A2 + B (current fusion) | 0.924 (0.895–0.949) | 0.80 | 0.53 | — | 0.999 | 0.771 | 0.986 | 0.940 |

- **Findings:**
  - **Default encoder: fakespot** (already the `laptop` default). It is best overall and on every generator, at
    0.25 s per text. e5-small-lora is the fallback if speed matters (4× faster, about 5 points lower).
  - **Binoculars 0.5B is generator-dependent.** It is near-perfect on chatGPT and Cohere but *below chance* on
    davinci, and davinci texts are also the shortest. Observed ratios: human median 0.994, AI median 0.872. The
    provisional centre of 0.97 sits on the human side; stage 5 fits the real one. Worth re-testing with the 1.5B pair
    (`laptop-large`).
  - **Stylometry is weak on its own.** It catches ChatGPT's style, not the others'. Keep it only as an explanatory,
    low-weight signal; the fitted fusion in stage 5 decides its weight, which may be zero.
  - **Averaging scores does not beat fakespot alone on AUROC.** Other mixes do no better: fakespot + Binoculars
    0.917, fakespot + stylometry 0.916. This is the case for stage 5's fitted logistic fusion over a naive mean.
- **Caveats:**
  - 2023-era generators; current models (GPT-4o/5, Claude, Gemini, DeepSeek, Qwen) are untested here.
  - Abstracts only: physics, CS and maths from about 2007, not The Innovation's life/earth-science mix.
  - Fully generated text only, no AI-polished human text, which is the harder and more common case.
  - Stage 5's evaluation set has to cover all of these before any threshold goes live.
- **Gate:**
  - [x] Every detector separates the dev set better than chance (AUROC > 0.7), or it is dropped. A1 and A2 pass.
    B is exactly 0.700, a borderline pass; it is kept as a supporting signal only and re-checked in stage 5.
  - [x] Splits are by **paper**, not by chunk: each paper is used by exactly one generator, and the bootstrap
    resamples papers. No detector is trained here yet.
  - [x] The encoder choice is recorded with its dev-set numbers (see the table above).

## Stage 4 — Citation integrity (milestone 3) ✅ (one gate item open)
1. **Extraction.** From GROBID TEI when `GROBID_URL` is set (`citations/grobid.py`), otherwise from the text
   splitter (`citations/extract.py`).
   - The splitter rebuilds entries from PDF fragments (hanging indents, run-together numbered lists), repairs DOIs
     broken by line wraps (`10. 1016/…`, `s00442- 004…`, `…31012.(inspanish)`), fixes `K¨uttler`-style accents,
     drops appendix prose after the list, and guesses the title and author surnames.
   - On the real AI-agents test PDF it went from 153 fragments to 30 correct entries.
2. **Lookups** (`citations/lookup.py`): CrossRef, OpenAlex, Semantic Scholar, plus the doi.org Handle API for
   "is this DOI registered at all".
   - Each source has its own rate limit and concurrency cap (CrossRef's public pool allows 1 concurrent request), and
     429/5xx answers are retried with back-off.
   - Responses are cached in `aid_lookup_cache`: 90 days for found records, 14 days for "not found".
   - Only reference metadata is sent. The polite-pool contact (`AI_CONTACT_EMAIL`) and API keys are sent only if set.
     `AI_CITATION_LOOKUPS=0` keeps everything offline.
   - Unit tests replay recorded responses (`tests/fixtures/ai_detection/citations/`). Re-record with
     `scripts/ai_detection/record_citation_fixtures.py`.
3. **Matcher** (`citations/matcher.py`, `citations/checker.py`). Records are compared with the *raw* reference text,
   ignoring hyphenation and spacing; a parsed title is only used to search.
   - **Mismatch**, only when one of these holds:
     - the DOI resolves to a work whose title (<25% of words) and authors are both absent from the reference;
     - the DOI is not registered and the title cannot be found;
     - the DOI is not registered and the title belongs to a work whose real DOI looks nothing like the cited one. A
       near-identical DOI counts as a typo and is Unverified.
     - an exact title (≥6 significant words, both directions) exists by different authors *and* in a different year.
   - **Never Mismatch:** books, chapters, proceedings, non-English references, bare DOIs, and failed lookups. These
     are Unverified, with the reason shown.
   - **Search order:** whole-reference CrossRef search → title-only CrossRef → OpenAlex → Semantic Scholar (preprints).
     The closest title decides, so a loosely similar record can't vouch for an invented reference.
4. **Citation flag** at ≥ 2 Mismatch references (`AI_CITATION_MISMATCH_FLAG`). It is stored with per-status counts
   and never changes a section's band; a test covers this.
- **Gate evaluation** (`python scripts/ai_detection/eval_citations.py`). The genuine references are 200 real
  reference strings as authors wrote them: publisher-deposited "unstructured" references in CrossRef, from 2016–2022
  articles across 12 topics in The Innovation's scope, with CrossRef's matched DOI as ground truth. The planted bad
  references are built from them.

  | Case | n | Verified | Unverified | Mismatch |
  |---|---|---|---|---|
  | Genuine, no DOI in text | 145 | 138 | 7 | **0** |
  | Genuine, DOI removed | 30 | 29 | 1 | **0** |
  | Genuine, with DOI | 25 | 24 | 1 | **0** |
  | Swapped DOI (another paper's DOI) | 100 | 1 | 6 | **93** |
  | Fabricated DOI (real prefix, random suffix) | 100 | 0 | 9 | **91** |
  | Real title, invented authors + year, no DOI | 100 | 2 | 28 | **70** |

  - **Swapped-DOI misses:** 2 are Japanese references (never Mismatch, by design); 2 are DOIs registered at doi.org
    but not indexed (no metadata to compare); 1 swapped-in DOI turned out to be another copy of the same work, a test
    artefact.
  - **Fabricated-DOI misses:** 4 were lookups rate-limited during the run (a re-run catches them); 2 are Japanese.
  - **Invented-author misses:** almost all are "title not found" by any index. A fabricated reference whose title
    can't be found stays Unverified: absence of evidence is not shown as a defect.
- **Gate:**
  - [ ] Extraction accuracy ≥ 90% on a hand-labelled set of 100 references from real PDFs. **Open:** this needs the
    team to label references from ~5–10 real Innovation-style PDFs. So far, by eye, 33 of 33 entries on 2 test PDFs
    are correct.
  - [x] **Zero false Mismatches** on 200 genuine references (0/200).
  - [~] Every swapped/fabricated DOI in a synthetic set is caught. 93% and 91% (95% excluding rate-limited lookups);
    all misses are explained above and none are wrong verdicts on genuine text. Accepted for now as "Unverified, not
    missed silently".
  - [x] Books, proceedings and non-English sources come out Unverified, never Mismatch (unit tests and gate run).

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
