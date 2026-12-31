# AI Detection: full evaluation of the detector

**Detector v3 (`ai-detector-sci-v3-full-modernbert`, cut-offs `pmc-20261224`, paper rule `paper-rule-v2`) replaced v2 on 24 December 2026.**
Its final test is [near the end](#final-test-result-24-december-2026-all-nine-marks-passed), followed by a [larger check of false
flags](#false-flags-on-1227-more-human-papers-31-december-2026). The table below repeats the main tests of this page for v3. The verdict and
sections 1 to 10 were written on 21 December 2026 for v2 (`ai-detector-sci-v2-modernbert`, cut-offs `pmc-20261216`) and are kept as they were. What the system is and how it was built: [MODEL_REPORT.md](MODEL_REPORT.md).

## v3 on the same tests

These sets were used to choose v3, so its figures here are slightly optimistic. The final test is the fairer comparison.

| Test (section) | v2 | v3 |
|---|---|---|
| Ranking AI above human text, AUROC, eight comparisons (1) | 0.984-0.999 | 0.987-1.000 |
| Human biomedical papers flagged, 696 (2) | 4.0% | 2.9% |
| Human arXiv papers flagged, 199 (2) | 0.5% | 0% |
| Human papers with a Low result but a passage highlighted (2) | 21% | 17% |
| Human abstracts translated by AI, flagged (2) | 29.3% | **35.3%** |
| Claude Sonnet / Claude Opus 5.5 caught (3) | 73% / 59% | 80% / 75% |
| Polished by DeepSeek Flash / Claude Haiku 5.5 caught (3) | 49% / 72% | 58% / 81% |
| Papers flagged with one AI passage (4) | 24-32% | 24-30% |
| Papers flagged with a tenth of the passages by AI (4) | 60-76% | 60-76% |
| Papers flagged with one whole AI section (4) | 90-99% | 90-98% |
| Changed text, AI caught: as is / 10% typos / first 50 words only (6) | 95% / 86% / 82% | 99% / 95% / 91% |
| A quarter / half / three quarters of the sentences replaced by human ones (6) | 75% / 38% / 15% | 82% / 47% / 21% |
| "Written" or "polished" label right (7) | 96.0% | 96.0% |
| 39 ChatGPT and Claude passages: caught / exact type right (8) | 29 / 22 | 29 / 21 |
| Test text found in the training data (9) | 37 passages, no effect | 37 passages, no effect |
| Text never read because of the token limit (9) | 5% | 0.4% |
| Same result on processor and graphics card, 60 passages (9) | yes | yes |

One pass mark of the paper rule fails for v3 as it did for v2: with one whole AI section, the rule catches 1.6 to 4.2 points fewer papers than
section averages alone. It was kept for the same reason (section 10).

## Verdict

**Good enough to decide which manuscripts deserve a closer look. Not good enough to decide anything about an author.**

| Question | Answer | Grade |
|---|---|---|
| Can it tell AI from human text? | Yes. AUROC 0.984-0.999 on eight comparisons (0.5 is guessing, 1 is perfect) | Strong |
| Does it leave human papers alone? | 4.0% of biomedical and 0.5% of arXiv papers are flagged | Good |
| Does it catch papers with a lot of AI text? | One whole AI section: 90-99% of papers flagged. A quarter of the passages: 95-100% | Strong |
| Does it catch a little AI text in a paper? | A tenth of the passages: 60-76%. One passage: only 24-32%, though the passage itself is highlighted 89-99% of the time | **Weak** |
| Does it catch the newest models? | Claude Opus 5.5 59%, Claude Sonnet 73%, most others 84-99% | **Uneven** |
| Does it cope with messy text? | Yes for PDF noise, reordering, lower case. Mixed human and AI sentences defeat it | Mixed |
| Is it fair? | No significant difference by field, country or paper length, but the groups are small | Not settled |
| Is the test itself sound? | Almost no training text in the tests, and scores repeat | Good |

**Three things matter for use:**

1. **A highlighted passage on its own is weak evidence.** 21% of human biomedical papers get the result "Low" but still show at least
   one highlighted passage. The headline therefore asks for a check only when a passage is Elevated, which
   is the case for 6% of human papers.
2. **One AI passage in a paper is mostly missed by the paper result.** The passage list still shows it.
3. **Sentence-by-sentence mixing hides AI text.** With a quarter of the sentences human, detection falls from 95% to 75%; with half, to 38%.

This evaluation led to a new way of judging whole papers, the paper rule (section 10). All figures below are for the system with that
rule, unless they say "before".

## How it was tested

"Flagged" means Moderate or higher at the live cut-offs. Brackets are 95% intervals. For passages they are calculated by resampling
whole papers, because passages from one paper are not independent. Nothing was trained for this evaluation, and the
paper rule was set on other papers.

Run it again with `scripts/ai_detection/evaluate.py` (five parts, each about a minute or less).

## 1. Telling AI from human text

The last two columns set the cut-off so that 1% or 0.1% of the human passages in that row are flagged.

| Test set | Human + AI passages | AUROC | Caught at 1% | Caught at 0.1% |
|---|---|---|---|---|
| Biomedical, written or polished by 8 open models | 3,655 + 1,994 | 0.988 (0.984-0.991) | 92% | 79% |
| Biomedical against AI_Polish | 3,655 + 638 | 0.984 (0.976-0.989) | 88% | 65% |
| arXiv abstracts, written | 2,747 + 2,919 | 0.999 (0.999-1.000) | 99.6% | 94% |
| arXiv abstracts, polished | 2,747 + 2,379 | 0.992 (0.990-0.993) | 88% | 58% |
| arXiv paragraphs, written | 3,200 + 6,029 | 0.985 (0.982-0.986) | 85% | 61% |
| arXiv paragraphs, polished | 3,200 + 676 | 0.989 (0.986-0.992) | 80% | 35% |
| HAP-E (source never trained on) | 1,227 + 1,200 | 0.999 (0.999-1.000) | 99% | 96% |
| LLMTrace abstracts | 1,276 + 1,567 | 0.999 (0.998-0.999) | 98% | 96% |

On the same biomedical passages, writing-style measures alone reach AUROC 0.751 and catch 18% at 1%, against 0.987 and 91% for the
detector. The older v1 detector does as well as v2 there (0.988 and 91%), so v2 brought no gain on that biomedical set.

## 2. Human text flagged

| Human text | Flagged |
|---|---|
| Whole biomedical papers | 28 of 696 = 4.0% (2.8-5.8%) |
| - of which Elevated | 11 of 696 = 1.6% (0.9-2.8%) |
| - result Low, but at least one passage highlighted | **144 of 696 = 20.7%** (17.8-23.9%) |
| - result Low, and the headline asks for a check | 42 of 696 = 6.0% |
| Whole arXiv papers | 1 of 199 = 0.5% (0.1-2.8%) |
| Passages from arXiv and similar sources, four sets | 0.1% to 1.8% |
| Human abstracts translated there and back by AI | **29.3%** (27.0-31.6%) |

### Fairness

| Group | Papers flagged | Could the differences be chance? |
|---|---|---|
| Field (9 biomedical and science fields) | 1.2% to 7.4% | Yes (p = 0.55) |
| Non-English-speaking / English-speaking countries | 3.7% of 353 / 2.4% of 82 | Yes (p = 0.73) |
| Short / medium / long papers | 3.3% / 5.2% / 3.8% | Yes (p = 0.53) |

Neuroscience (6 of 81) and materials chemistry (5 of 83) are highest. This test cannot show whether that is real: with about 75 papers per
field, each figure could be off by several points. "No significant difference" is not proof of fairness.

## 3. AI text caught, by model

All test sets pooled, at the live cut-offs. The sets differ in difficulty, so gaps of a few points between models mean little.

| Model | Passages | Caught | Written | Polished |
|---|---|---|---|---|
| **Claude Opus 5.5** | 91 | **59%** (49-69%) | 58% | (5 passages) |
| **Claude Sonnet 5 and 5.5** | 373 | **73%** (69-78%) | 73% | (21 passages) |
| **Llama** | 1,323 | **75%** (73-78%) | 72% | 87% |
| DeepSeek Flash | 566 | 84% (81-87%) | 99% | **49%** |
| Claude Haiku 5.5 | 700 | 88% (85-90%) | 99.5% | **72%** |
| GPT-5 family | 849 | 88% (86-90%) | 88% | 89% |
| GPT-6 family | 1,089 | 90% (88-92%) | 96% | 80% |
| OpenAI o3 / o4-mini | 515 | 90% (88-93%) | 90% | - |
| Other open models | 3,393 | 93% (92-94%) | 97% | 85% |
| Gemini 3 | 1,234 | 93% (92-94%) | 93% | 93% |
| gpt-oss | 724 | 94% (92-95%) | 96% | 88% |
| Qwen | 2,880 | 94% (93-95%) | 96% | 89% |
| Grok 4.3 | 73 | 95% (88-100%) | 97% | 91% |
| DeepSeek R1 distilled | 1,067 | 95% (94-96%) | 97% | 85% |
| Gemma 4 | 929 | 96% (95-97%) | 99.6% | 92% |
| Gemini 2 | 306 | 96% (94-98%) | 97% | 93% |
| GPT-4 family | 1,249 | 97% (97-98%) | 98% | 93% |
| Claude Haiku 4.5 | 400 | 99% (98-100%) | 99% | - |

**Length.** Passages of 50-100 words are worst on both sides: 86% of AI caught and 3.1% of human flagged, against about 90-93% and
1.3-1.9% for longer ones.

## 4. How much AI text must a paper contain?

AI passages were put into the 696 human biomedical papers, three random draws each, and each paper was judged again the way
the live system does it. "Commercial" is Claude Sonnet and Opus, GPT-5, GPT-6 and Gemini 3.

**Share of papers flagged**

| AI text in the paper | Open models, written | Open models, polished | Commercial, written |
|---|---|---|---|
| None | 4.0% | 4.0% | 4.0% |
| One passage | **32%** | **25%** | **24%** |
| 10% of passages, scattered | 76% | 60% | 60% |
| 25% of passages, scattered | 100% | 95% | 97% |
| 50% of passages, scattered | 100% | 99.6% | 100% |
| One whole section | 99% | 91% | 90% |
| Whole paper | 100% | 100% | 100% |

The single AI passage is itself highlighted in 99%, 89% and 89% of cases. The passage list therefore sees what the paper result misses.

These figures are optimistic for whole papers: the passages were drawn at random and combined, while in a real paper one author using
one prompt could slip through everywhere at once. The commercial passages are arXiv paragraphs placed into biomedical papers.

## 5. What a flag means

How often a mark is right depends on how common AI text is among submissions, which we do not know. Example: commercial models wrote a
quarter of the passages.

| Mark | Caught | Human papers marked | Right if 5% of papers have AI text | 10% | 20% | 50% |
|---|---|---|---|---|---|---|
| Paper flagged (Moderate or higher) | 97% | 4.0% | 56% | 73% | 86% | 96% |
| Paper Elevated | 42% | 1.6% | 58% | 75% | 87% | 96% |
| Any passage highlighted | 99.9% | 24.7% | **18%** | **31%** | 50% | 80% |

**In practice:** treat a flagged paper as worth reading closely. Treat a lone highlight in a Low paper as a pointer to where to look,
not as a finding. The false-flag rate used here is the biomedical one; on arXiv papers it was lower.

## 6. Changed and messy text

200 AI and 200 human passages of at least 150 words, each changed in 15 ways. A star marks a change from "as is" that is unlikely to
be chance (p < 0.05).

| Change | AI caught | Human flagged |
|---|---|---|
| As is | 94.5% | 0.5% |
| Words split by hyphens / line numbers in the text (bad PDF) | 95.5% / 94.0% | 0.5% / 0.5% |
| Bracketed citations removed | 94.5% | 0.5% |
| Sentences in random order | 93.5% | 1.0% |
| Invisible characters / look-alike letters | 94.5% / 93.5% | 0.5% / 1.0% |
| All lower case | 91.0% * | 0.5% |
| Typos in 3% / 10% of words | 90.0% * / 86.0% * | 0.5% / 0.5% |
| Only the first 150 / 100 / 50 words | 93.5% / 91.0% / 81.5% * | 1.0% / 3.5% * / 3.5% * |
| **25% of sentences replaced by human ones** | **75.0%** * | 1.0% |
| **50% replaced** | **37.5%** * | 1.0% |
| **75% replaced** | **14.5%** * | 1.0% |

In a separate set of GPT-4, ChatGPT and Mistral abstracts (RAID), rewording by a paraphrasing tool cut detection from 96% to 78%, and
swapping in synonyms cut it to 87.5%.

The human sentences came from other papers, so the mixed passages read less smoothly than real co-writing. How well the detector does on
real co-written text is not known.

## 7. AI-written or AI-polished?

Tested on 15,262 passages that the detector had flagged.

| Truth | Called written | Called polished | Called unclear |
|---|---|---|---|
| Written (11,501) | **87.5%** | 3.6% | 8.9% |
| Polished (3,761) | 5.2% | **82.5%** | 12.4% |

How far a label can be trusted depends on the mix. With equal amounts of each, "written" is right 94% of the time and "polished" 96%.
If only 20% of flagged AI text is AI-written, "written" is right 81%. These figures are slightly optimistic, because the "unclear"
zone was widened after a first look at this test set.

## 8. Against GPTZero

39 ChatGPT and Claude passages. Caught: ours 29, GPTZero 27 (p = 0.73). Exact type right: 22 each (p = 1.00). The true share caught
could be anywhere from 59% to 85% for ours and 54% to 81% for GPTZero. **This test is too small to rank the two**, and GPTZero has not
been run on human text.

## 9. Is the test sound?

- **Training text in the tests:** checked again from scratch, by paper, exact text and shared 8-word runs. No test paper is in the
  training data by its identifier. 37 of about 36,000 passages in the two main test sets have the same text as a training passage, all
  human abstracts (34 from LLMTrace, 3 from arXiv). Leaving out every passage that shares half or more of its text changes no result.
- **Repeatability:** 60 passages, mostly borderline ones, were scored again on the processor. The largest difference was 0.00001, and
  no result changed.
- **Unread text:** the model reads at most 512 tokens. 28% of biomedical passages are longer, so **5% of the text is never read**,
  always at the end of a passage.
- **Reused test papers:** the same 696 biomedical papers were used to judge v1, v2 and v3. Choosing between versions on them makes
  v2's figures there slightly optimistic.

The reference check, speed and memory were not tested again; see [MODEL_REPORT.md](MODEL_REPORT.md#reference-check).

## 10. Paper rule

In use since 21 December 2026. The first run of this evaluation showed that section averages hid scattered AI passages, and that a
quarter of human papers were marked for the reader in some way. This rule addresses both.

**The rule.** A paper is flagged if a section average reaches Moderate **and** at least one passage is Elevated, **or** if at least two
passages are Elevated and hold 8% or more of the text. Elevated papers stay exactly as they were, and texts under 5 passages keep the
old rule: the band of the highest section. In a Low paper, the headline asks for a check only when a passage is Elevated. Moderate passages stay marked in the text.

**The test.** The rule was chosen on the 681 calibration papers. Six pass marks were written down before it was run on the test papers.

| Human papers | Before | With the rule |
|---|---|---|
| Biomedical, flagged (696) | 26 = 3.7% | 28 = 4.0% |
| Biomedical, flagged or "passages to check" in the headline | 172 = 24.7% | **70 = 10.1%** |
| arXiv, flagged (199) | 2 = 1.0% | 1 = 0.5% |
| arXiv, flagged or "passages to check" in the headline | 19 = 9.5% | **8 = 4.0%** |

| AI text in the paper: share of papers flagged | Open, written | Open, polished | Commercial, written |
|---|---|---|---|
| One passage | 29% -> 32% | 23% -> 25% | 23% -> 24% |
| 10% of passages, scattered | 40% -> **76%** | 34% -> **60%** | 34% -> **60%** |
| 25% of passages, scattered | 84% -> **100%** | 74% -> **95%** | 73% -> **97%** |
| One whole section | 99.0% -> 98.7% | 93.0% -> **90.8%** | 91.2% -> **89.6%** |

| Pass mark | Result |
|---|---|
| 1. At most 5% of human biomedical papers flagged | Passed |
| 2. At most 2 more human arXiv papers flagged | Passed |
| 3. Elevated papers unchanged | Passed |
| 4. 10% AI passages: at least 15 points more caught, all three kinds | Passed (+26 to +36) |
| 5. One whole AI section: at most 1 point less caught, all three kinds | **Failed** (-0.3, -2.2, -1.6) |
| 6. Human papers marked in any way: down by a quarter | Passed (down 59%) |

**Why it is on although mark 5 failed.** Some papers with one AI section used to be flagged only because of a borderline average, with
no passage that stood out. Those are now missed. The gain on scattered AI text is far larger than that loss, so it was switched on by
decision. The rule was not adjusted to pass, because that would have meant tuning it on the test papers. A single AI passage is
still mostly missed.

**To go back:** put `AI_PAPER_RULE=0` in `.env` and restart. Results made with the other setting are marked as outdated and can be
re-run. Each detector has its own entry, which applies only with its calibrated cut-offs; a new detector needs one too, set in `PAPER_RULES`
(`backend/services/ai_detection/scoring/aggregate.py`).

## What is still unknown

1. **Real manuscripts.** Everything uses published papers and AI text made for testing. No submission to The Innovation with a known
   history has been tested. Both detectors flag most recent machine-learning papers (81% of those from 2025), and no one knows how those were written
   (see the final test of v3).
2. **Whole AI-written papers** from outside biomedicine, and by commercial models.
3. **Real co-writing**, where an author edits AI text or the reverse.
4. **GPTZero's false flags** on human papers.
5. **Fairness by field and country** at a size that could show a difference of a few points. That needs several hundred papers per group.

## What to do next, in order

1. **Collect 30-50 manuscripts of known history**, above all recent ones. Only they can show how many flags on current papers are right.
2. **Build a new final test** before any later detector is judged. This one has been used.

## Detector v3: goals and final test, fixed before training

Written on 21 December 2026, before any v3 training run and before anything in the final test was scored by any detector.

**Aim:** catch more Claude and OpenAI text at the same rate of false flags. v3 is trained again from the start, in two sizes
(ModernBERT base and large). The host is now a PC with a graphics card, so the larger one is possible.

**Final test** (`scripts/ai_detection/build_exam_v3.py`), opened once, v2 and v3 on the same texts:

| Part | Size |
|---|---|
| AI passages from arXiv papers | about 7,800, of which Claude Sonnet 360, Claude Opus 105, newer OpenAI models about 1,300, Llama 750 |
| New human biomedical papers | 702 |
| New human arXiv papers | about 300 |
| Whole AI-written papers (Scientific_Slop, 390) | for information only: the AI models are not named |

200 of the Sonnet passages were taken out of the training data; v2 never trained on Sonnet. No human arXiv passage of 80 words or more is
left, so false flags are measured on whole papers. Passages of 50-79 words are reported apart, because earlier tests had none.
The test sets used so far become development sets, used to choose between versions.

**Pass marks.** "Caught" and "flagged" mean Moderate or higher at each detector's own cut-offs.

| | v2 today, on the older test sets | v3 against v2 on the final test |
|---|---|---|
| 1. Claude Sonnet | 73% | at least 5 points more |
| 2. Newer OpenAI models (GPT-5, GPT-6, o4-mini), pooled | about 89% | at least 2 points more |
| 3. Llama | 75% | at least 4 points more |
| 4. Claude Opus | 59% | not worse (goal: 65%) |
| 5. GPT-5.1; GPT-6 astra; polished by GPT-6 | 83%; 73%; 80% | none of them worse |
| 6. AI-polished biomedical text (AI_Polish, development set) | 83% | at most 2 points less |
| 7. All other AI models, pooled | 94% | at most 1 point less |
| 8. Human biomedical papers flagged | 4.0% | at most 0.5 points more |
| 9. Human arXiv papers flagged | 0.5% | at most 1 point more |

v3 replaces v2 only if marks 4 to 9 all hold and at least two of marks 1 to 3 are reached. "Not worse" means that the 95% interval of the
paired difference does not lie wholly below zero. With so few Opus passages only a gain of roughly 10 points could be proven,
so Opus is a goal. Text polished by DeepSeek and Haiku is reported without a mark, because almost none is left to test on.

### Training runs so far (development sets, not the final test)

Share of AI passages caught when each detector flags 2% of human passages (`scripts/ai_detection/compare_detectors.py`); changes in
points against v2. R0 is v2's data with another random start and shows what chance alone does.

| | v2 | R0: v2 again | R1: + research text | R2: + weights | R3: R1 + other subjects | R4: R3 + hard human text | L1: R3's data, large |
|---|---|---|---|---|---|---|---|
| Claude Sonnet (373) | 77.5% | -2.4 | 0.0 | -0.5 | +2.4 | +2.4 | +4.0 |
| Claude Opus (91) | 63.7% | +4.4 | +4.4 | +2.2 | +3.3 | +5.5 | **+14.3** |
| GPT-5.1 (311) | 86.5% | 0.0 | +1.3 | +2.6 | +3.9 | +2.6 | +4.5 |
| GPT-6 astra (77) | 80.5% | -9.1 | -2.6 | -2.6 | 0.0 | 0.0 | 0.0 |
| GPT-6, polished (424) | 87.7% | -0.5 | +0.7 | 0.0 | +3.8 | +1.2 | +4.0 |
| Llama (1,051) | 74.9% | -2.4 | +5.9 | +5.7 | +5.9 | +6.8 | **+11.2** |
| Haiku and DeepSeek Flash, polished (466) | 78.8% | -3.4 | -3.2 | -1.3 | +2.6 | +0.4 | +2.8 |
| *Mean of the groups above* | | -1.9 | +0.9 | +0.9 | +3.1 | +2.7 | **+5.8** |
| Newer OpenAI, all (2,338) | 93.5% | -0.7 | 0.0 | -0.5 | +1.2 | +0.2 | +1.9 |
| Biomedical, AI_Polish (638) | 90.9% | -0.9 | +0.6 | +0.2 | +0.2 | +0.5 | +1.6 |
| Human abstracts translated by AI, flagged | 43.3% | +0.5 | 0.0 | +2.5 | +2.0 | -1.3 | +4.7 |

- **Text:** R3's is used. Counting weak models double (R2) made no difference beyond chance. Adding the 2,233 human passages that R3
  scored highest (R4, `build_hard_humans.py`) gave nothing on the whole and caught less newer OpenAI text than R3 (-1.0, 95% interval -1.8 to -0.2).
- **Size:** with the same text, large beats base by 2.7 points on the mean of the weak groups, mostly Opus (+11.0, interval +3.3 to +19.3) and
  Llama (+5.3, +3.6 to +6.9).
- **Repeat:** L2 is L1 with another random start. The rule was fixed before L2 was scored: L1 is the candidate if L2 also beats R3 on the mean of
  the weak groups and is no worse on AI_Polish; the better of the two is not picked, because that would favour a lucky run.
  L2 beats R3 by 3.5 points on that mean (L1: 2.7) and has +1.7 on AI_Polish (L1: +1.4), so **L1 is the candidate**.
  Against v2, L2 has Sonnet +7.8, Opus +13.2, GPT-5.1 +4.8, GPT-6 astra +2.6, GPT-6 polished +3.1, Llama +12.0, Haiku and DeepSeek
  polished +3.2, mean +6.7; newer OpenAI +1.9, AI_Polish +1.9, translated human abstracts flagged 46.8%.
- **To watch:** more human text translated by AI is flagged (48.0% against 43.3%).

### Final test result (24 December 2026): all nine marks passed

Opened once, for L1 (`scripts/ai_detection/exam_v3.py --open`). **L1 then replaced v2, under the name `ai-detector-sci-v3-full-modernbert`.**

Settings fixed beforehand: 768 tokens instead of 512 (no group worse on the development sets), its own cut-offs from the same 681
calibration papers, and v2's paper rule unchanged (it flags 3.2% of those papers for L1; the limit is 5%).

| | Tested | v2 | L1 | Difference in points (95%) | Mark |
|---|---|---|---|---|---|
| 1. Claude Sonnet | 360 | 69.7% | 79.2% | **+9.4** (+6.0 to +13.1) | at least +5: passed |
| 2. Newer OpenAI models, pooled | 1,270 | 85.8% | 91.0% | **+5.2** (+3.6 to +6.8) | at least +2: passed |
| 3. Llama | 751 | 67.8% | 81.4% | **+13.6** (+10.9 to +16.3) | at least +4: passed |
| 4. Claude Opus | 105 | 59.0% | 66.7% | +7.6 (0.0 to +16.2) | not worse: passed |
| 5. GPT-5.1 | 182 | 83.0% | 92.9% | +9.9 (+5.5 to +14.8) | not worse: passed |
| 5. GPT-6 astra | 73 | 60.3% | 72.6% | +12.3 (+1.4 to +23.3) | not worse: passed |
| 5. Polished by GPT-6 | 222 | 73.4% | 79.3% | +5.9 (+0.9 to +10.8) | not worse: passed |
| 6. AI_Polish (development set) | 638 | 83.4% | 89.0% | +5.6 (+3.3 to +7.8) | at most -2: passed |
| 7. All other AI models, pooled | 5,278 | 93.3% | 96.0% | +2.7 (+2.1 to +3.3) | at most -1: passed |
| 8. Human biomedical papers flagged | 702 | 4.1% (29) | 3.7% (26) | -0.4 (-1.9 to +0.9) | at most +0.5: passed |
| 9. Human arXiv papers flagged | 299 | 2.0% (6) | 2.0% (6) | 0.0 (-1.7 to +1.7) | at most +1: passed |

Without a mark:

| | Tested | v2 | L1 |
|---|---|---|---|
| Human biomedical papers, Elevated | 702 | 1.4% (10) | 1.1% (8) |
| Human arXiv papers, Elevated | 299 | 0.7% (2) | 0.3% (1) |
| **Short human passages (50-79 words) flagged** | 3,469 | 2.7% | **3.4%** (+0.7, +0.1 to +1.3) |
| Polished by Haiku and DeepSeek Flash | 41 | 61.0% | 58.5% (-14.6 to +9.8 points: too few to tell) |
| Whole AI-written papers flagged | 390 | 99.7% | 100% |

**Checks**

- **Recount:** a separate script gives the same shares and paper counts from the raw scores.
- **Equal false flags:** L1 flags slightly more short human passages. With both detectors set to flag 2.7% of them, the gains are smaller but
  marks 1-3 would still be met: Sonnet +7.2, newer OpenAI +3.5, Llama +11.9 (Opus +4.8, GPT-6 astra +4.1).
- **Training text:** of the 30,024 passages behind the marks on new texts, 6 share 30% or more of their 8-word runs with L1's training data, none 80%.

**What the marks do not cover**

- **Human text translated by AI:** 35.3% of abstracts flagged, against 29.3% for v2 (development set).
- **Papers partly written by AI:** about the same as v2 (development set). With a tenth of the passages by AI, 60-76% are flagged; with a single
  one, 24-30%.
- **Recent papers.** The whole AI-written papers come with 383 recent papers labelled human, mostly on machine learning. Both
  detectors flag about 60% of them, depending on the year of the paper:

  | First on arXiv | Papers | v2 flags | L1 flags |
  |---|---|---|---|
  | up to November 2022 (before ChatGPT) | 68 | 4% (3) | 1% (1) |
  | December 2022 to 2023 | 37 | 35% (13) | 30% (11) |
  | 2024 | 67 | 54% (36) | 51% (34) |
  | 2025 | 171 | 81% (139) | 81% (138) |
  | 2026 | 40 | 98% (39) | 95% (38) |

  The subject alone is not the cause, because the older papers are hardly flagged. AI-assisted writing is the likely reason, but it is not proven:
  no one recorded how these papers were written, topics changed too, and another detector (Pangram) had found almost no AI text in 197 of
  them, of which L1 flags 82%. **In use, expect far more current manuscripts to be flagged than the 2-4% of older human papers.** This is true of v2 as well.

## False flags on 1,227 more human papers, 31 December 2026

**v3 flags 3.3% of them, which confirms the final test.** Only v3 was scored, with its live cut-offs, 768 tokens and paper rule. Nothing was adjusted afterwards.

**Papers.** 900 biomedical papers from PubMed Central (100 for each of 9 fields, published 2015-2021, 80% of them in 2021) and 341 arXiv
PDFs from 7 fields (submitted 2016-2021, last revised by April 2022). ChatGPT came out in November 2022. 14 papers were left out: 12 were already
in the training or test sets, one shared 10% or more of its 8-word runs with them, and one had no text to score. No paper that was kept shares more than 4.9%.

| | Papers | Flagged (Moderate or higher) | Elevated |
|---|---|---|---|
| Biomedical | 899 | 3.9% (35; 2.8-5.4%) | 1.1% (10; 0.6-2.0%) |
| arXiv | 328 | 1.5% (5; 0.7-3.5%) | 0.6% (2; 0.2-2.2%) |
| **Both** | **1,227** | **3.3% (40; 2.4-4.4%)** | **1.0% (12; 0.6-1.7%)** |
| Both, together with the final test | 2,228 | 3.2% (72; 2.6-4.1%) | 0.9% (21) |

The figure for both depends on the mix of biomedical and arXiv papers, so use the row that fits the manuscript.

**Low papers with a highlight.** 21.7% of the biomedical and 8.2% of the arXiv papers are Low but have at least one highlighted passage. In 7.8%
and 2.7%, a passage is Elevated.

**Short passages.** 8.7% of the 323 biomedical passages of 50-79 words are flagged, against 2.7% of all 16,329. On arXiv it is 3.3% of 150, against 0.9% of 6,246.

**Fairness**, biomedical papers:

| Group | Papers flagged | Could the differences be chance? |
|---|---|---|
| Field (9) | 2.0% to 6.0% | Yes (p = 0.81) |
| Non-English-speaking / English-speaking countries | 3.1% of 450 / 6.5% of 108 | Yes (p = 0.15) |
| Short / medium / long papers (a third each) | **6.7%** / 3.3% / 1.7% | **Unlikely (p = 0.005)** |

**Short papers are flagged more often.** Those with up to about 4,000 scored words are flagged about four times as often as those with more than
about 5,800. Read a flag on a short paper with more caution.

**What this does not show.** These are published papers, not submissions, and all are from before ChatGPT. It says nothing about how often current
manuscripts are flagged wrongly: see "Recent papers" above.
