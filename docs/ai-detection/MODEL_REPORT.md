# AI Detection: what we built and how well it works

Current version, December 2026. Setup on a new PC: [RUN_ON_COMPANY_PC.md](RUN_ON_COMPANY_PC.md).

## Summary

- **What it does.** Paste text or upload papers (PDF, LaTeX, text). It says whether the text is likely human, AI-polished or
  AI-written, gives every passage a score, lists the passages to check, and checks that the references exist.
- **How.** Two ModernBERT models that we fine-tuned on research text. They run on an ordinary PC without a graphics card.
- **False flags.** 1.0% of 199 human arXiv papers and 3.7% of 696 human biomedical papers.
- **Against GPTZero,** on 39 ChatGPT and Claude passages: about level. We caught 29, GPTZero 27; both got the exact type right
  on 22.
- **Use.** A reason to look closer, never proof. Non-commercial use only.

## What we built

| Part | What it does |
|---|---|
| 1. Reading | Extracts the text, finds the sections, and cuts them into passages of 200-400 words |
| 2. Detector, `ai-detector-sci-v2-modernbert` | Scores each passage: human or AI |
| 3. Cut-offs, `pmc-20261216` | Turn scores into Low, Moderate or Elevated, separately for each section type |
| 4. Type model, `ai-type-sci-v1-modernbert` | Labels flagged passages AI-written, AI-polished or unclear. It cannot flag a passage itself |
| 5. Reference check | Looks each reference up in CrossRef, OpenAlex and Semantic Scholar. It never changes the AI result |
| 6. Reasons | Lists up to 3 writing patterns behind each flagged passage, chosen from 7 the detector was shown to react to. They explain about a third of the score; 72% of flagged AI passages get one. They never change the result |
| 7. Dashboard tab | Upload one file or a batch, results list, report with passages to check, English and Chinese |

**From passages to a paper.** A section's score is the average of its passages, weighted by length. The paper takes the band of
its highest section.

**The score on the page** runs from 0 to 100 and means the same in every section: under 50 likely human, 50-79 possibly AI (50 is
the section's Moderate cut-off), 80 or more likely AI (80 is its Elevated cut-off). It is not a probability.

**Stylometry is not part of the score.** Sentence length, vocabulary and similar measures are calculated and saved, but the score
comes from the detector alone. Adding them moved passage AUROC only from 0.977 to 0.980 in the calibration run.

## What we used

**Base model.** [ModernBERT-base](https://huggingface.co/answerdotai/ModernBERT-base) (Answer.AI and LightOn), an open model
already pre-trained on general English text. We fine-tuned it separately for each of our two models.

**Software.** Python, PyTorch and Hugging Face Transformers for the models, PyMuPDF for PDFs, FastAPI and SQLite for the dashboard.

**Hardware.** Trained on a laptop graphics card (RTX 3070, 8 GB). No paid services.

**Detector training data:** 87,998 passages.

| Source | Human | AI | What it is |
|---|---|---|---|
| PubMed Central papers, 2015-2021, and passages we generated from them | 16,938 | 16,973 | AI side: written, continued, polished or reworded by 6 open models (OLMo 2, Phi-4 mini, Granite 3.3, Qwen3 8B and 30B, gpt-oss 20B) |
| [SnapJudge](https://huggingface.co/datasets/Benson555/SnapJudge) | 13,077 | 8,714 | arXiv paragraphs, mostly maths; many models, including Claude, GPT and Gemini |
| [slop-detect v6](https://huggingface.co/datasets/VoightKampffLabs/slop-detect-dataset-v6), arXiv part | 10,265 | 13,894 | Abstracts in physics, computer science, maths and more |
| RAID | 3,107 | 2,625 | General AI-detection dataset |
| [LLMTrace](https://huggingface.co/datasets/iitolstykh/LLMTrace_classification) | 1,432 | 973 | Abstracts by o3, GPT-4.1 and Gemini 2.5 |
| **Total** | **44,819** | **43,179** | |

**Type model training data:** 28,429 of the AI passages above (14,271 written, 14,158 polished). Passages without a clear type were
left out.

**Keeping the test fair**
- Papers are split into training, cut-off setting and testing, so no paper is in two groups.
- We checked that simple clues (length, digits, citations) cannot give the answer away: they reach AUROC 0.589 for the detector
  data and 0.629 for the type data, where 0.5 is guessing.
- The 39 ChatGPT and Claude passages were never used for training or cut-offs.

**Cut-offs.** Set on 681 human biomedical papers the detector had not seen, aiming for at most 5% of human papers reaching
Moderate and 1% reaching Elevated. Text without a standard section heading also had to pass a check on 6,237 human arXiv paragraphs.

## Results

All on text not used for training. "Flagged" means Moderate or higher.

### Human text wrongly flagged

| Human text | Flagged | Elevated |
|---|---|---|
| Biomedical papers (PubMed Central), 696 | 3.7% | 1.6% |
| Whole arXiv papers from 7 fields, uploaded as PDFs, 199 | 1.0% (95% interval 0.3-3.6%) | 0 |
| Biomedical PDFs run through the full system, 37 | 2 papers | 1 paper |
| Maths-heavy arXiv paragraphs, 3,200 | 1.8% | 0.5% |
| Abstracts translated to another language and back by AI, 1,744 | **29%** | 20% |

Authors from non-English-speaking countries were not flagged more often: 3.1% of 353 papers, against 2.4% of 82 (no significant
difference, but the second group is small).

### AI text caught

| AI text | Flagged |
|---|---|
| AI-written abstracts: computer science, physics, maths | 99% |
| AI-written paragraphs, maths-heavy arXiv | 87% |
| Dataset never trained on (HAP-E): GPT-4o / Claude Haiku 4.5 / GPT-5 mini | 99.8% / 99% / 89% |
| Models never trained on: Mistral 7B / Yi 1.5 9B | 95% / 96% |
| Claude Sonnet 5 paragraphs (never trained on) | 72% |
| Claude Opus 5.5 paragraphs | **55%** |
| AI-polished passages from 5 models (AI_Polish) | 83% |
| Human abstracts with AI edits of every degree (APT-Eval) | 31% (major edits 76%, 5% edits 6%) |

The abstracts come from the same dataset as part of the training data, so 99% is optimistic for text from elsewhere.

### AI-written or AI-polished?

On 12,597 test passages the type model gave a label to 89.6%, and the label was right **96.0%** of the time ("written" 94.1%,
"polished" 98.5%). The target was 80%. This is slightly optimistic: the "unclear" zone was widened after a first look at the test
results (which were 93.7% right, with every passage labelled).

### Reference check

| Test references | Verified | Unverified | Mismatch |
|---|---|---|---|
| Genuine, 200 | 191 | 9 | **0** |
| Real paper, wrong DOI, 100 | 1 | 6 | **93** |
| Invented DOI, 100 | 0 | 9 | **91** |
| Real title, invented authors and year, 100 | 2 | 28 | **70** |

### Speed

On a laptop without using the graphics card, the AI result took 6 seconds per paper (median of 50 files; slowest 16), with 1.8 GB of
memory at peak. References are looked up afterwards and can take a few minutes.

## Comparison with GPTZero

**How.** 39 passages made with the ChatGPT and Claude apps, based on real papers: 16 written by AI, 11 human passages polished by
AI, and 12 human passages reworded to sound more human ("humanised"). Each was pasted by hand into the GPTZero website and run
through our full system. Polished and humanised passages both count as "polished" when judging the exact type.

Each cell shows **caught as AI / exact type right**.

| Passages | Ours, with section heading | Ours, without heading | GPTZero |
|---|---|---|---|
| **All (39)** | **29 / 22** | 24 / 17 | **27 / 22** |
| ChatGPT (19) | 16 / 15 | 13 / 12 | 15 / 11 |
| Claude (20) | 13 / 7 | 11 / 5 | 12 / 11 |
| Written by AI (16) | 15 / 9 | 15 / 9 | 16 / 12 |
| Polished by AI (11) | 6 / 5 | 5 / 4 | 5 / 5 |
| Humanised (12) | 8 / 8 | 4 / 4 | 6 / 5 |

**What it shows**
- **About level overall.** A gap of two passages in 39 is too small to say either is better.
- **Ours is stronger on** ChatGPT text (exact type) and humanised text.
- **GPTZero is stronger on** fully AI-written text, above all Claude's: of 8 passages Claude wrote, we label 2 written, 2 polished
  and 3 unclear, and miss 1. GPTZero labels all 8 written.
- **The heading matters.** Without one, a stricter cut-off applies and we catch fewer than GPTZero.
- The two agree on AI or human for 31 of 39. Both catch 24, only ours 5, only GPTZero 3, neither 7.

**What it does not show.** GPTZero was not run on human text, so its false flags are not known and cannot be compared with ours.

Beyond the AI check, our system also scores by section, checks references, and keeps manuscripts on our own computer.

## Future AI models

The team asked whether rules or features of AI writing could keep catching models that come out later. We tested this by
taking v1, which never saw today's models, and treating GPT-5/6, Claude 5.5, Gemini 3, Grok and DeepSeek as "future" models.

**Rules on their own are weak.** Share of AI text caught when 5% of human passages are wrongly flagged:

| Trained on older models only | Older models | New models | Claude |
|---|---|---|---|
| Rules only | 59% | 47% | 26% |
| Neural network only (v1) | 84% | 64% | 39% |

- Vocabulary clues expire: "delve"-type words and em dashes carry almost no signal for Claude. Structural habits last longer.
- Variety of AI models improved the rules more than amount of data: 300 passages from 17 models beat 300 from one model (44%
  against 30% caught), while 7,112 passages instead of 250 added only 7 points.

**Rules added to the score: tested, not adopted.** On v1 they raised the share of Claude and Gemini 3 text caught by 4.9
points (95% interval 2.8-6.8). On v2, which has already learned these habits, they gave almost nothing and cost elsewhere at
the dashboard's cut-offs: GPT-6 90% -> 85%, Claude Sonnet 73% -> 72%, and one more human paper flagged in each test set. They
stay as the reasons shown on flagged passages. (`scripts/ai_detection/fit_style.py`)

**Reasons on newer models.** Words that AI tools overused and linking words have almost vanished from newer models' text (no
measurable difference from human papers for Claude), so expect them mostly on text from older or open models. ", ...ing"
clauses and "this/these + noun" are fading; varied vocabulary, long words and lists of three hold. The reason weights are
fitted with text from older and newer models counting equally; on test passages this changed which reasons are shown very
little, because a reason only appears when the passage really shows the pattern. For Claude the seven patterns explain only a
small part of the detector's score, so its passages get a reason less often (66%, against 72% overall).

**Checking a new model** (`scripts/ai_detection/model_watch.py check`): give it 50 or more passages by the model. It reports
the share caught at the dashboard's cut-offs, the hardest known models, and the writing patterns the new model shows. Below
80% it says "update needed". Claude Sonnet: 73% of 373 passages (68-77%), update needed.

**Quick update: tested on Claude Sonnet, not adopted.** `model_watch.py update` teaches a copy of the detector a new model
from a few hundred passages, in about 15 minutes of training, and never changes the current one. With 448 Sonnet passages,
on passages kept apart, Sonnet rose from 72% to 82% caught with the known models unchanged (90%). On the full test sets with
its own cut-offs it was not good enough to replace v2:

| | v2 | Updated copy |
|---|---|---|
| Claude Sonnet caught (373) | 73% | 78% |
| AI-polished biomedical passages caught (638) | 83% | 68% |
| Human abstracts translated by AI, flagged (1,744) | 29% | 22% |
| Human biomedical papers flagged (696) | 26 | 29 |

Teaching it that human text translated by AI is human cost detection of AI-reworded and AI-polished text, because the two
read alike. Catching AI-polished text matters more, so updates no longer do this: translated text is only measured, and it
stays a known source of false flags.

**What to do when a major model comes out** (or every three months):
1. Collect 200-300 passages by it, ideally from a public dataset, and run `model_watch.py check`.
2. If it says "update needed", run `update`. Passages from several new models at once work better than many from one.
3. A candidate replaces the detector only if, on the full test sets with its own cut-offs, it catches the new model
   clearly better without flagging more human papers or missing more of the known models.

## Known limits

- Light AI editing is mostly missed, and newer Claude models are the hardest to catch.
- Human text translated by AI is flagged often (29% of abstracts). Authors who translate their own paper this way can be flagged.
- One short passage can flag a whole paper. `PMC8842433`, a human paper, is flagged because of one 200-word passage.
- A short AI stretch inside a long section may not raise the paper's result, so always read the list of passages to check.
- Text under 150 words is less reliable, and only English is scored. Scanned PDFs need OCR first.
- Very old AI text (GPT-3, 2020-22) is mostly missed: 14% caught.
- Outside biomedicine, AI text was tested as abstracts and paragraphs, not as whole AI-written papers.
- AI models keep changing. Check each major new model (see "Future AI models"); a quick update did not yet give a better
  detector, so a full retraining with several new models may be needed.

## Licence

The models are for **non-commercial use only**. SnapJudge is licensed CC BY-NC-SA 4.0, so if the models are shared, it must be under
the same terms with credit given. The other linked sources are CC BY 4.0 (slop-detect) and Apache 2.0 (LLMTrace).

## Where things are

| What | Where |
|---|---|
| Models ([download](https://github.com/thisisadison/The-Innovation-Project/releases/tag/ai-models-v2), 575 MB each) | `models/ai-detector-sci-v2-modernbert/`, `models/ai-type-sci-v1-modernbert/` |
| Detection code | `backend/services/ai_detection/` |
| Cut-offs | `backend/services/ai_detection/baselines/pmc-20261216.json` |
| Dashboard tab | `frontend/js/ai-detection.js`, `frontend/css/ai-detection.css` |
| Training | `scripts/ai_detection/`: `build_train_set_v2.py`, `build_type_set.py`, `train_classifier.py`, `fit_calibration.py`, `fit_reasons.py`, `model_watch.py` |
| Tests behind this page | `scripts/ai_detection/`: `eval_arxiv.py`, `eval_arxiv_papers.py`, `eval_type.py`, `eval_citations.py`, `run_stage6.py`, `compare_gptzero.py`, `fit_style.py` |
| Automatic tests | `pytest` |

Training and test data exist only on the development laptop (`data/`, not in git).

## Appendix: all 39 passages

Ours with the section heading. "Polished" in the Truth column includes humanised passages.

| Passage | Section | Truth | Our score | Ours | GPTZero |
|---|---|---|---|---|---|
| chatgpt/01 | introduction | written | 99 | **written** | polished |
| chatgpt/02 | introduction | written | 99 | **written** | polished |
| chatgpt/03 | methods | written | 99 | **written** | **written** |
| chatgpt/04 | methods | written | 99 | AI, type unclear | polished |
| chatgpt/05 | conclusion | written | 99 | **written** | polished |
| chatgpt/06 | discussion | written | 99 | **written** | **written** |
| chatgpt/07 | results | written | 99 | **written** | **written** |
| chatgpt/08 | discussion | written | 99 | **written** | **written** |
| chatgpt/10 | abstract | polished | 39 | human | human |
| chatgpt/11 | discussion | polished | 98 | **polished** | **polished** |
| chatgpt/12 | results | polished | 81 | **polished** | **polished** |
| chatgpt/13 | methods | polished | 30 | human | human |
| chatgpt/14 | introduction | polished | 99 | **polished** | **polished** |
| chatgpt/15 | methods | polished (humanised) | 56 | **polished** | human |
| chatgpt/16 | abstract | polished (humanised) | 90 | **polished** | **polished** |
| chatgpt/17 | discussion | polished (humanised) | 95 | **polished** | **polished** |
| chatgpt/18 | methods | polished (humanised) | 91 | **polished** | **polished** |
| chatgpt/19 | results | polished (humanised) | 15 | human | human |
| chatgpt/20 | results | polished (humanised) | 72 | **polished** | **polished** |
| claude/01 | introduction | written | 99 | polished | **written** |
| claude/02 | introduction | written | 99 | **written** | **written** |
| claude/03 | methods | written | 99 | polished | **written** |
| claude/04 | methods | written | 99 | **written** | **written** |
| claude/05 | conclusion | written | 45 | human | **written** |
| claude/06 | discussion | written | 99 | AI, type unclear | **written** |
| claude/07 | results | written | 99 | AI, type unclear | **written** |
| claude/08 | discussion | written | 98 | AI, type unclear | **written** |
| claude/09 | methods | polished | 12 | human | human |
| claude/10 | abstract | polished | 50 | **polished** | human |
| claude/11 | discussion | polished | 59 | **polished** | human |
| claude/12 | results | polished | 27 | human | **polished** |
| claude/13 | methods | polished | 14 | human | human |
| claude/14 | introduction | polished | 99 | AI, type unclear | **polished** |
| claude/15 | methods | polished (humanised) | 9 | human | human |
| claude/16 | abstract | polished (humanised) | 99 | **polished** | written |
| claude/17 | discussion | polished (humanised) | 79 | **polished** | human |
| claude/18 | methods | polished (humanised) | 96 | **polished** | human |
| claude/19 | results | polished (humanised) | 19 | human | **polished** |
| claude/20 | results | polished (humanised) | 6 | human | human |

**Bold** = exact type right. ChatGPT passage 09 was not collected.
