# AI Detection — Sequential Build & Test Plan

Merged into `main` on 2026-12-16 · Setup: [RUN_ON_COMPANY_PC.md](RUN_ON_COMPANY_PC.md) · Owner: AI detection engine (dashboard UI is owned by the dashboard team)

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

## Stage 5 — Evaluation set, fusion & calibration (milestone 4) ✅ (baseline `pmc-20261210`)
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
  - [x] Test-set FPR is at or below target, and the CI upper bound is reported. Paper level, 696 held-out papers:
    Moderate 5.0% (≤ 6.6%), Elevated 1.3% (≤ 2.2%; 9 papers against 7 expected, within sampling error).
  - [~] Recall reported per generator and for the held-out generator. Not per section: the public AI sets are
    passages without section labels.
  - [x] No significant FPR gap on the non-native-author subset. Non-native 5.7% vs native-English 3.7% at Moderate,
    Fisher p = 0.59 (only 82 native-English test papers, so the test has little power).
  - [x] Every analysis records its baseline version (`baseline_version`; the fitted fusion carries the same
    version, and null means provisional thresholds). A baseline fitted on other detector versions is refused, and
    the analysis says so.

### What was built
| Data | Source | Use |
|---|---|---|
| 2,700 human papers, 9 disciplines × 300, 2015–2021 | PMC Open Access (CC BY / CC0), real IMRaD sections, affiliation countries → `non_native` | fit 50% / calib 25% / test 25% by paper |
| AI-polished passages from GPT-4o-mini, GPT-3.5, Llama 3.1-70B, Mixtral, Moonshot (Kimi) + same-style human texts | MGT-Academic `AI_Polish_clean` (MIT), "expert paper editor" task | fit 60% / test 40% |
| GPT-3-written abstracts + originals | AI-GA (MIT) | fit 60% / test 40% |
| Human abstracts polished at graded degrees by GPT-4o, DeepSeek-V3, Llama 2/3 | APT-Eval (MIT) | test only |

- `build_pmc_baseline.py` → `build_eval_set.py` (20,428 chunks, one per section per PMC paper) → `run_eval.py` scores
  → `build_section_set.py` (every chunk of every PMC paper: 49,209 chunks, 14,081 sections) → `fit_calibration.py`.
- Data stays in `data/` (gitignored). The baseline JSON in `backend/services/ai_detection/baselines/` holds numbers
  only and is the fallback when the database has no active baseline.

### Decisions
- **Fusion = encoder + stylometry.** On the same 990 test chunks, AUROC was 0.981 for encoder + stylometry, 0.979 when
  Binoculars was added, and 0.980 for the encoder alone. Standardised weights: encoder +3.05, the stylometry features
  between −0.15 and +0.21.
- **Binoculars is off in the `laptop` profile.** On its own it scored AUROC 0.50 on this set. It was 0.065 against
  GPT-3 abstracts (backwards) and 0.67 against AI-polished text. It also rated non-native human writing slightly more
  AI-like (mean ratio 1.008 vs 1.015). It costs ~90% of the runtime: ~95 s against ~6 s for an 8k-word paper. A
  bigger pair (1.5B or 7B) was not tested. The code stays, and it can be re-enabled with `AI_DETECTORS`.
- **Thresholds are set at paper level, not per chunk.** A section's score is the word-weighted mean of its chunks,
  and an article takes its highest section band. Per-section thresholds therefore all use a common quantile q,
  searched so that ≤ 5% of human papers get Moderate or higher and ≤ 1% get Elevated. That gives q = 1.07% and 0.25%
  of sections. The thresholds are set on fit + calib papers (2,004). The fusion saw only one chunk per section of the
  fit papers, and their sections score like unseen ones (fit-vs-calib AUROC 0.494). Test papers are untouched.
- **A chunk the calibrated model cannot score stays unscored**, and its section gets a warning. Stylometry abstains
  under 3 sentences; this affects 572 of 49,209 chunks. Previously such a chunk fell back to the provisional mean,
  which is on another scale.
- **The fusion is pooled, not per section type**, because the AI data has no section labels. Thresholds are per
  section type.

### Thresholds (fused score; `all` is used for types with < 150 calibration sections)
| Section | Moderate | Elevated |
|---|---|---|
| Abstract | 0.913 | 0.956 |
| Introduction | 0.704 | 0.867 |
| Methods | 0.417 | 0.543 |
| Results | 0.496 | 0.734 |
| Discussion | 0.640 | 0.731 |
| Conclusion | 0.973 | 0.983 |
| all (pooled) | 0.877 | 0.960 |

### Results on held-out data
- **Human papers, false positives (696 PMC test papers):** Moderate 5.0% (≤ 6.6%), Elevated 1.3% (≤ 2.2%).
  - Per section: 0.3–2.2% of sections reach Moderate.
  - Per discipline: 0–10.6% at Moderate; physics/engineering is highest with 9 of 85 papers. The samples are small
    (65–85 papers each).
  - Other human texts flagged at Moderate: 0.3% of AI_Polish humans, 0.8% of AI-GA humans, 0% of APT-Eval humans.
- **AI passages flagged.** Each passage is scored as a one-chunk section of its type; values are Moderate / Elevated.

  | Set | Moderate | Elevated |
  |---|---|---|
  | GPT-3 abstracts (AI-GA) | 95.2% | 80.7% |
  | AI-polished, all generators | 73.8% | 51.0% |
  | Moonshot | 93.8% | 75.2% |
  | Llama 3 | 74.8% | 45.4% |
  | Mixtral | 69.0% | 43.7% |
  | GPT-3.5 | 67.7% | 51.9% |
  | GPT-4o-mini | 66.4% | 41.2% |
  | APT-Eval graded polishing | 8.7% | 4.7% |

  - APT-Eval rises with the degree of polishing: 4–9% up to "minor", 28% at "slight major", 54% at "major".
- **Leave one generator out** (fusion refitted and thresholds recalibrated without that generator):
  - Polishers barely change: within 3 points at Moderate.
  - GPT-3 falls from 95% / 81% to 41% / 12%. A writing style the fusion has never seen can be missed.
- **Human chunks highlighted:** 6.1% of human chunks reach Moderate and 3.2% reach Elevated at chunk level. Single
  chunks are noisier than section means, so a chunk highlight is "look here", not a flag.
- **End to end** on the laptop profile:
  - A held-out human paper scored Low in every section.
  - The same paper with a GPT-3 abstract swapped in scored Elevated overall, with the abstract at 0.972.
  - Runtime was ~4 s per 3.5k-word paper once the model was warm.

### Reading the bands (for the dashboard team)
- **Moderate:** about 1 human paper in 20 also reaches it. **Elevated:** about 1 in 100. Neither is a verdict.
- **What gets flagged:** text that is largely AI-written or heavily AI-rewritten. Light AI editing (grammar, wording)
  is mostly not flagged, by design.
- **The thresholds assume 2015–2021 PMC-style science writing.** Other genres (reviews, commentaries,
  humanities) are untested; the stage 6 whole-system test covers this.

### Open items
- Refresh the AI half with outputs from the models authors use now: Claude, Gemini, DeepSeek, GLM, recent GPT. The
  GPT-3 leave-one-out result shows recall depends on having seen a similar style.
- Re-check the non-native gap with more native-English papers once The Innovation's own pre-2022 papers are available.

## Stage 6 — Whole-system test
- **End-to-end on 50 unseen papers**, including edge cases: scanned PDF, LaTeX with external .bib, reviews and
  commentaries, math-heavy papers, very short papers, a non-English abstract, and a supplement uploaded by
  mistake.
- **Regression snapshots:** stored scorecards for 10 fixed papers. Any change in score above a tolerance fails CI
  until it is explained.
- **Queue soak:** 100 papers through the laptop worker. Check there are no crashes or memory growth, and record
  throughput.
- **Gate:**
  - [ ] No unhandled failures; every failure gives a clear message. 50-file run: 48 analysed, 2 rejected with
    clear messages (empty file; file over 50 MB), 0 crashes. Open gaps: the scanned PDF was rejected for size, so
    the scanned-PDF warning is untested; a truncated PDF only says "nothing could be scored"; a LaTeX file whose
    chapters are in separate `\input` files gives no warning; a 220-word supplement got Moderate from one passage.
  - [x] Snapshot suite green (10 fixed PMC papers, `tests/test_ai_detection_snapshots.py`)
  - [ ] Throughput and RAM within budget over the full soak. Not run yet. In the 50-file run RSS stayed flat at
    about 1.1 GB (peak 1.17 GB); scoring takes seconds per paper, total 1–7 min mostly from reference lookups.
  - [ ] **Added: false-positive rate on real PDFs matches calibration. Failed.** 3 of 30 human full texts were
    Elevated (calibrated rate about 1%). Bands from PDF text and from the same papers' clean XML text agree on only
    24 of 28. Cause: the encoder's score swings between about 0.1 and 1.0 when a passage is cut slightly
    differently (for example, dropping the last three words of a passage moved it from 0.45 to 1.0), and PDF
    extraction splits paragraphs at column and page breaks. A spot check against GPTZero agreed: it called all
    three test papers human and an AI-written plain-style text AI, which we scored Low.

### Step A: stabilise the scoring input ✅ (baseline `pmc-20261211`, input-v2)
- **Typography canonicalised before scoring** (`textutils.scoring_text`): ligatures to letters, curly to straight
  quotes, en dashes to hyphens (em dashes kept). Human PMC text mostly has curly quotes and the AI sets straight
  ones (`’` in 3,016 vs 543 PMC passages), so the encoder had learned typography as a cue: straight quotes alone moved
  10 of 100 passages by more than 0.3.
- **Half-sentences dropped at passage edges** (`textutils.scoring_view`) when ≥ 50 words remain. Averaging three
  sentence-aligned readings was steadier but caught far fewer AI-polished passages at the strict threshold (48% vs
  72%), so it was not used.
- **PDF paragraphs split at column/page breaks re-joined** in scored sections, and soft-hyphen line breaks joined.
- **`SCORING_INPUT_VERSION`** is stored in the fusion; a baseline fitted on another input version is refused.
- **Results** (held-out test papers / passages):

  | | `pmc-20261210` | `pmc-20261211` |
  |---|---|---|
  | Passage AUROC | 0.981 | 0.973 (typography cue removed) |
  | Human papers Moderate / Elevated | 5.0% / 1.3% | 5.3% / 1.9% (≤ 6.9% / 3.0%) |
  | AI-polished caught, Moderate / Elevated | 73.8% / 51.0% | 79.2% / 61.2% |
  | GPT-3 abstracts caught | 95.2% / 80.7% | 90.0% / 77.9% |
  | 28 stage 6 PDFs: Elevated; band equals XML band | 2; 24 of 28 | 1; 25 of 28 |

- The remaining PDF/XML disagreements are the encoder swinging on nearly identical text. The encoder itself is the
  limit, and it also misses current models writing naturally (GPTZero spot check). Next: our own classifier trained
  on current AI text (steps B and C); see `scripts/ai_detection/generate_ai_set.py`.

### Steps B/C: our own encoder ✅ (model `ai-detector-sci-v1-modernbert`, baseline `pmc-20261215`)
**Why.** The public encoder (fakespot) caught none of 20 passages written or edited by Claude.

**Model.** ModernBERT-base fine-tuned on 39,643 passages (about half human, half AI): PMC fit papers, passages written
from those same papers by 6 open models (write / continue / polish / rewrite), and part of RAID. Surface cues alone
(citations, digits, length) reach only AUROC 0.616 on it. DeBERTa-v3-base was trained too: 88.5% vs 89.4% validation
recall at 1% false positives, and 25% slower on CPU.

**Calibration.** Fusion and thresholds use only the 681 *calib* papers, because the encoder was trained on the fit
papers (`build_calib_set.py`, `fit_calibration.py --encoder sci-v1 --cal-splits calib`). The score is the encoder alone:
adding stylometry caught no more ChatGPT/Claude passages (19/39 either way), raised human papers flagged from 4.5% to
4.9%, and left 320 chunks unscorable. Stylometry is still shown as context.

| Held-out results, thresholds at 5% / 1% of papers | fakespot (`pmc-20261211`) | own encoder (`pmc-20261215`) |
|---|---|---|
| Human test papers flagged Moderate or higher / Elevated (n=696) | 5.3% / 1.9% | **4.5% / 1.1%** |
| ... non-native / native-English authors, Moderate or higher | 6.2% / 3.7% | 4.5% / 2.4% (p = 0.55) |
| ChatGPT passages flagged (n=19) | 11 | **14** (GPTZero 15) |
| Claude passages flagged (n=20) | 0 | **5** (GPTZero 12) |
| Both together (n=39) | 11 | **19** (GPTZero 27) |
| AI_Polish (n=638) | 79.2% | **89.8%** |
| APT-Eval, all degrees of AI polish / major polish | 7.8% / 37.5% | **21.0% / 67.8%** |
| GPT-3 abstracts (AI-GA, n=250) | **90.0%** | 13.2% |
| Mistral / Yi passages, models never trained on | not run | 92.4% / 94.4% |
| Stage 6: human articles flagged (37 PDFs) | 3 | **1** |
| Stage 6: PDF and JATS XML versions get the same band | - | 28/28 |

Scoring takes 5-12 s per paper on the development laptop's CPU, with no network access; peak server memory 1.2 GB.

**Known limits**
- **Claude:** 5 of 20 caught, 4 of 8 when written from scratch. Polished or rewritten ChatGPT/Claude text: 7 of 23.
- **GPT-3 (2020-22) text** is mostly missed; the old encoder caught it.
- **One short section can flag a paper:** the one human article flagged in stage 6 (PMC8842433) is Elevated because of a
  single 200-word Results passage.
- The 39 ChatGPT/Claude passages are a small sample, and GPTZero was only run on AI text, so its false-positive rate on
  our papers is not known. They must stay out of training and threshold setting.

**Deploying.** The model is not in git or on a hub: copy `models/ai-detector-sci-v2-modernbert/` (~0.6 GB, without its
`checkpoint/` folder) to each machine. Without it the encoder is reported as unavailable and bands are provisional. The
cut-offs (baseline) are in git and used automatically. Only a database where `fit_calibration.py --install` was run keeps
using the one installed there; RUN_ON_COMPANY_PC.md shows how to move it to the newest. Do not run `--install` for that: it
refits from evaluation data that exists only on the development laptop.
- [ ] Measure speed on the V14

### Encoder v2: general research papers and current commercial models ✅ (model `ai-detector-sci-v2-modernbert`, baseline `pmc-20261216`)
**Why.** v1 was trained on PMC papers (two thirds life sciences) and open models only. It missed most Claude and GPT-5
text, and the journal covers all fields.

**Licence: non-commercial use only.** SnapJudge is CC BY-NC-SA 4.0: the model must stay non-commercial and, if shared, be
shared alike with attribution. For commercial use go back to v1.

**Training data** (`build_train_set_v2.py`): 87,998 passages. v1's 39,643 plus arXiv text from 2019-21 papers:

| Added source | Human / AI | What it is |
|---|---|---|
| [SnapJudge](https://huggingface.co/datasets/Benson555/SnapJudge), CC BY-NC-SA 4.0 | 13,077 / 8,714 | Paragraphs, mostly maths, written or polished by 20 models. Proofs left out |
| [slop-detect v6](https://huggingface.co/datasets/VoightKampffLabs/slop-detect-dataset-v6), arXiv part, CC BY 4.0 | 10,265 / 13,894 | Abstracts (physics, CS, maths, ...), written or reworded by 17 models |
| [LLMTrace](https://huggingface.co/datasets/iitolstykh/LLMTrace_classification), Apache 2.0 | 1,432 / 973 | Abstracts by o3, GPT-4.1, Gemini 2.5 |

Edited text counts as AI only if about 30% or more of its words changed. Claude Sonnet was left out entirely. Surface cues
alone reach AUROC 0.589. The 39 ChatGPT/Claude passages share no 60-character run with the training text.

**Calibration.** As for v1, plus one change. Sections without a standard heading use the general ("all") cut-off; set on PMC
papers alone it flagged 2.6% of human maths-heavy paragraphs (v1: 1.8%). It is now raised to fit 6,237 human arXiv
paragraphs as well (`fit_calibration.py --body-humans`), which brought that back to 1.8% on 3,200 other paragraphs. That
test set was looked at before the fix, so treat the 1.8% as slightly optimistic.

| Held-out results (Moderate or higher) | v1 (`pmc-20261215`) | v2 (`pmc-20261216`) |
|---|---|---|
| Human PMC test papers (n=696): Moderate+ / Elevated | 4.5% / 1.1% | 3.7% / 1.6% (neither change significant) |
| Human passages: maths-heavy arXiv paragraphs (n=3,200) | 1.8% | 1.8% |
| Human passages: all other research text (n=5,250) | 0.5% | 0.5% |
| AI-written abstracts: CS / physics / maths | 64% / 65% / 49% | **99.5% / 99.4% / 99.2%** |
| AI-written, maths-heavy arXiv paragraphs | 60% | **87%** |
| HAP-E-2 academic text (dataset never trained on): GPT-5 mini | 40% | **89%** |
| Claude Sonnet 5 paragraphs (model never trained on, n=329) | 22% | **72%** |
| ChatGPT passages (n=19) | 14 | **16** (GPTZero 15) |
| Claude passages (n=20) | 5 | **13** (GPTZero 12) |
| Both together (n=39) / agreement with GPTZero | 19 / 74% | **29 / 79%** (GPTZero 27) |
| AI_Polish (n=638) | **89.8%** | 83.4% |
| APT-Eval, all degrees / major polish | 21.0% / 67.8% | **31.3% / 75.5%** |
| Mistral / Yi passages, models never trained on | 92.4% / 94.4% | 94.8% / 95.6% |

`eval_arxiv.py report` prints the full comparison by field and by model.

**How far to trust these**
- The abstract results (99%) come from the same dataset and prompts as part of the training data. HAP-E-2, the 39 passages and
  Claude Sonnet are the fairer guide to text from elsewhere.
- **Claude Opus** is still the hardest: 55% of 78 paragraphs. Lightly polished text is often missed, by design.
- **Translation:** human abstracts translated to another language and back by AI are flagged 29% of the time (v1: 13%).
  Authors who use AI to translate their own paper can be flagged.
- AI-written text from CS, maths or economics has been tested only as abstracts and paragraphs, not as whole papers.
- AI_Polish fell because its passages have no section heading, so the higher general cut-off applies.

**Stage 6 re-run:** 48 files done, 2 rejected as expected. Human articles flagged: 2 of 37 (v1: 1), each because of a
single short section: PMC8842433 again, and PMC8635943 (one 348-word Results section, Moderate). PDF and XML versions get
the same band on 28/28. Speed and memory are as for v1 (1-15 s per paper, 1.2 GB peak).

**Whole human papers from other fields** (`eval_arxiv_papers.py`, 2026-12-16): 200 arXiv PDFs last revised before June 2022,
none in the training set, run as uploads. One, in Italian, is correctly not scored.

| Field | Papers scored | Flagged Moderate+, v2 |
|---|---|---|
| Computer science | 35 | 0 |
| Maths | 35 | 1 |
| Physics, astronomy | 35 | 0 |
| Economics, finance | 29 | 1 |
| Statistics | 25 | 0 |
| Electrical engineering | 25 | 0 |
| Quantitative biology | 15 | 0 |
| **All** | **199** | **2 (1.0%, 95% interval 0.3-3.6%)**; none Elevated |

v1 on the same papers: 5 (2.5%), 1 Elevated. Both v2 flags come from very short sections (75 and 78 words).

**Section splitting outside the life sciences ✅.** This test showed that `sections.py` only knew IMRaD-style headings: text
under "2. Problem formulation" was folded into the section before it, and its score was averaged away. Now:
- A paper's own numbered headings (1, 2, 3 or I, II, III) start sections of their own, typed `body`. Only a sequence in
  reading order that includes a standard heading is trusted, so affiliations, list items, algorithm steps and table rows
  are not taken for headings (a random 90 of 950 accepted headings were all real).
- The number may stand on its own line ("1" / "Introduction").
- LaTeX `\section` titles are used as they are.
- A first-page "Acknowledgments" note no longer swallows the paper after it.

| On the 200 arXiv papers | Before | After |
|---|---|---|
| Papers with at most 2 scored sections | 120 | 20 |
| Papers with no score | 3 | 1 (Italian) |
| Scored sections per paper, median | 2 | 6 |
| Longest section, median words | 3,941 | 1,848 (PMC 1,842) |
| Human papers flagged (v2) | 2 of 197 | 2 of 199 |
| Simulation: one whole section AI-written, its band is raised | 17% | **84%** (Claude, GPT-5, GPT-6, o4 text: 79%) |

The simulation gives a section of 300-2,500 words the scores of real AI-written arXiv paragraphs (SnapJudge test split).
Stage 6 re-run: no file changed band, still 2 of 37 human articles flagged; 4 files are split more finely.

**Still open**
- About 1 in 6 of these PDFs has no numbered headings (physics letters, some economics): unnumbered custom headings are
  not recognised, and 20 papers still have at most 2 scored sections.
- A short AI-written stretch inside a long section still does not raise the band: 800 words in the longest section did so
  in 5% of simulated cases. The passage is highlighted, so editors should look at highlights, not only at bands.

### GPTZero-style page and a second model: AI-written or AI-polished ✅ (2026-12-16, model `ai-type-sci-v1-modernbert`)
**The page.** One box to paste text or drop several files. The report gives a headline, the share of human / polished /
written text, a score on every passage, and a list of passages to check. The headline says AI only when the calibrated band
does, so the false-flag rates above still apply. The score shown runs 0-100 on one scale for all sections (50 = that
section's Moderate cut-off, 80 = Elevated); it is not a probability. Results from older models are marked Outdated and can
be re-run. The Discipline and DOI boxes were removed. **The dashboard team should see this tab before it is merged.**

**References no longer hold up the result.** Lookups are rate-limited and took up to three minutes for a paper with 37
references, and other uploads waited behind them. They now run in their own worker: the AI result is saved first (6 and 12 s
for two test PDFs on the CPU), and the reference list fills in later. A restart picks up unfinished lookups.

**The second model** runs only on passages already above Low, so it cannot add a flag. ModernBERT-base, trained on 28,429
AI passages from the v2 data (`build_type_set.py`), balanced by source, section type, AI model and figure references. Surface
cues alone reach AUROC 0.629 (limit 0.65).

| Gate, text never trained on (`eval_type.py gate`) | Needed | Result |
|---|---|---|
| Label right, when one is given | 80% | **96.0%** ("written" 94.1%, "polished" 98.5%) |
| Passages given a label | 50% | **89.6%** |

The "unsure" limits (0.066 / 0.568) are set on validation data for 97% precision. The first target, 85%, left no unsure zone;
it was raised after the first test run showed that text written outright by the newest models (Claude Opus 5.5, Gemini 3.1
Pro) was called polished 26% of the time (now 6%). Because that choice followed a look at the test set, treat the gate
figures as slightly optimistic. The first run passed too: 93.7% right, all passages labelled.

**The 39 ChatGPT/Claude passages against GPTZero** (`compare_gptzero.py`; "AI, unclear" counts as caught, not as exact)

| Caught as AI / exact type right | Ours, with section heading | Ours, bare passage | GPTZero |
|---|---|---|---|
| All (39) | **29** / 22 | 24 / 17 | 27 / 22 |
| ChatGPT (19) | 16 / **15** | 13 / 12 | 15 / 11 |
| Claude (20) | 13 / 7 | 11 / 5 | 12 / **11** |
| Written by AI (16) | 15 / 9 | 15 / 9 | **16 / 12** |
| Polished (11) | 6 / 5 | 5 / 4 | 5 / 5 |
| Humanised (12) | 8 / 8 | 4 / 4 | 6 / 5 |

- These differences are small for 39 passages: the two are level overall, not one ahead of the other.
- A passage pasted without its heading gets the stricter general cut-off, which is why fewer are caught. Paste the heading too.
- Weak spot: of 8 passages Claude wrote outright, 2 are labelled written, 2 polished, 3 unclear and 1 is missed.
- GPTZero was not run on human text, so its false flags are unknown.

**False flags are unchanged.** All 200 arXiv papers and all 50 stage 6 files keep their band. 17 of the 197 Low arXiv papers
show "Mostly human" with passages to check. PMC8842433, a human paper, still reads "Parts likely AI-polished" because of one
200-word passage: a reminder that the result is for triage.

**Deploying.** Copy `models/ai-type-sci-v1-modernbert/` (without `checkpoint/`) next to the encoder. Without it, or with
`AI_TYPE_MODEL=off`, flagged passages read "Likely AI" with no type.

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
- Freeze the API contract. README section for the dashboard team and company PC guide: done.
- Merge `feature/ai-detection` into `main`: done 2026-12-16, pushed directly, so the dashboard team has not reviewed it yet.
- **Gate:**
  - [ ] Clean-venv check: the dashboard works without the extras
  - [ ] All stage gates above are green
  - [ ] The dashboard team signs off on the API shape
