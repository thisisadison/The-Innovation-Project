"""The final test for detector v3: v2 and the candidate on the same unseen texts, judged by the pass marks written down on 21 December 2026
(docs/ai-detection/EVALUATION.md). Build the texts first with build_exam_v3.py.

    .venv-train/Scripts/python scripts/ai_detection/exam_v3.py --rehearse                 # development sets instead
    AI_DEVICE=cuda .venv-train/Scripts/python scripts/ai_detection/exam_v3.py --open      # the real one, once

The candidate is data/ai_detection/candidate_v3/: baseline.json (its cut-offs, from fit_calibration.py --out-dir) and settings.json:
    {"system": "sci-l1", "max_tokens": 512, "rule": {"version": "paper-rule-v2", "min_elevated": 2, "min_share": 0.08}}
--open writes down which candidate the test was opened for and refuses any other afterwards.

"Caught" and "flagged" mean Moderate or higher at each detector's own cut-offs. Passages count one by one; papers are judged as the
pipeline does it, with each detector's own paper rule. The marks use every passage; those of 50-79 words are also shown apart.
Marks 1-3 and 6-9 are read from the measured difference; "not worse" (4 and 5) means that the 95% interval of the paired
difference does not lie wholly below zero. Text polished by Haiku and DeepSeek Flash is shown without a mark.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.scoring.aggregate import PAPER_RULES, PaperRule, Thresholds, paper_band  # noqa: E402
from backend.services.ai_detection.scoring.fusion import FusionModel  # noqa: E402

AI = PROJECT_ROOT / "data" / "ai_detection"
DEV = AI / "devsets"
CANDIDATE = AI / "candidate_v3"
OUT = AI / "eval" / "exam_v3"
OPENED = OUT / "opened.json"
BASELINES = PROJECT_ROOT / "backend" / "services" / "ai_detection" / "baselines"
REAL = {"passages": DEV / "exam_v3.jsonl", "biomedical": DEV / "exam_v3_pmc.jsonl",
        "arxiv": AI / "arxiv_papers_v3" / "passages.jsonl", "ai_papers": DEV / "exam_v3_scislop.jsonl"}
REHEARSAL = {"passages": DEV / "arxiv_v1.jsonl", "biomedical": DEV / "pmc_sections_v2.jsonl",
             "arxiv": AI / "arxiv_papers" / "passages.jsonl"}
POLISH = DEV / "eval_v3.jsonl"  # mark 6 is measured on this development set in both cases

SONNET, OPUS, LLAMA, OPENAI = ("sonnet",), ("opus",), ("llama-4", "llama-3.3"), ("gpt-5", "gpt-6", "o4-")


def read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").split("\n") if x.strip()]


class Detector:
    def __init__(self, system: str, baseline: Path, rule: PaperRule, max_tokens: int):
        rows = json.loads(baseline.read_text(encoding="utf-8"))["rows"]
        self.system, self.rule, self.max_tokens = system, rule, max_tokens
        self.model = FusionModel.from_dict(next(r["stats"]["fusion"] for r in rows if r["stats"].get("fusion")))
        self.cuts = {r["section_type"]: Thresholds(r["thresholds"]["moderate"], r["thresholds"]["elevated"], True) for r in rows}
        self.print = hashlib.sha256(baseline.read_bytes() + repr((system, rule, max_tokens)).encode()).hexdigest()[:16]

    def limits(self, section_type: str) -> Thresholds:
        return self.cuts.get(section_type, self.cuts["all"])

    def score(self, devset: Path, rows: list[dict], batch: int) -> dict[str, float]:
        """The calibrated score of each passage; scored now if it is not on disk yet."""
        from run_eval import load_cache, score_system

        name = devset.stem if devset.stem != "passages" else devset.parent.name
        base = AI / "eval" / ("tokens768" if self.max_tokens == 768 else "") / name
        base.mkdir(parents=True, exist_ok=True)
        path = base / f"{self.system}.jsonl"
        os.environ["AI_MAX_TOKENS"] = str(self.max_tokens)
        score_system(self.system, rows, path, batch)
        cache = load_cache(path)
        return {r["id"]: round(self.model.predict({"encoder.p_ai": cache[r["id"]]["features"]["p_ai"]}), 4) for r in rows
                if cache[r["id"]]["score"] is not None}

    def paper(self, chunks: list[dict]) -> str:
        secs: dict[str, list] = defaultdict(lambda: [0.0, 0, ""])
        for c in chunks:
            a = secs[c["section_key"]]
            a[0] += c[self.system] * c["words"]
            a[1] += c["words"]
            a[2] = c["section_type"]
        return paper_band([self.limits(t).band(x / w) for x, w, t in secs.values()],
                          [(self.limits(c["section_type"]).band(c[self.system]), c["words"]) for c in chunks], self.rule)


def difference(rows: list[tuple[str, bool, bool]], n: int = 2000) -> tuple[float, float, float, float, float]:
    """Shares (old, new) and the paired difference in points with its 95% interval; whole papers are resampled."""
    by = defaultdict(lambda: [0, 0])
    for group, a, b in rows:
        by[group][0] += int(b) - int(a)
        by[group][1] += 1
    d, w = (np.array([v[i] for v in by.values()]) for i in (0, 1))
    pick = np.random.default_rng(0).integers(0, len(d), (n, len(d)))
    lo, hi = np.percentile(d[pick].sum(1) / w[pick].sum(1), [2.5, 97.5])
    old, new = (100 * np.mean([r[i] for r in rows]) for i in (1, 2))
    return old, new, new - old, 100 * lo, 100 * hi


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    how = ap.add_mutually_exclusive_group(required=True)
    how.add_argument("--rehearse", action="store_true", help="Run everything on development sets; the final test stays closed")
    how.add_argument("--open", action="store_true", help="Open the final test for this candidate")
    ap.add_argument("--batch", type=int, default=16)
    args = ap.parse_args()

    s = json.loads((CANDIDATE / "settings.json").read_text(encoding="utf-8"))
    old = Detector("sci-v2", BASELINES / "pmc-20261216.json", PAPER_RULES["ai-detector-sci-v2-modernbert"], 512)
    new = Detector(s["system"], CANDIDATE / "baseline.json", PaperRule(**s["rule"]), s["max_tokens"])
    OUT.mkdir(parents=True, exist_ok=True)
    if args.open:
        if OPENED.exists():
            before = json.loads(OPENED.read_text(encoding="utf-8"))
            if before["candidate"] != new.print:
                raise SystemExit(f"The final test was opened on {before['when']} for {before['system']}: it cannot judge another "
                                 "candidate. Build a new test first.")
        else:
            OPENED.write_text(json.dumps({"when": f"{datetime.now():%Y-%m-%d %H:%M}", "system": new.system,
                                          "candidate": new.print, "settings": s}, indent=1), encoding="utf-8")
    sets, res = REAL if args.open else REHEARSAL, {}
    pair = (old, new)

    def scored(path: Path, keep=lambda r: r["split"] == "test") -> list[dict]:
        rows = [r for r in read(path) if keep(r)]
        for det in pair:
            got = det.score(path, rows, args.batch)
            for r in rows:
                r[det.system] = got.get(r["id"])
        lost = sum(any(r[d.system] is None for d in pair) for r in rows)
        if lost:
            print(f"{path.name}: {lost} passages without a score left out")
        rows = [r for r in rows if all(r[d.system] is not None for d in pair)]
        for r in rows:
            r["old"], r["new"] = (r[d.system] >= d.limits(r["section_type"]).moderate for d in pair)
        return rows

    def line(name: str, rows: list[tuple[str, bool, bool]]) -> tuple | None:
        if not rows:
            print(f"  {name:<44}{'none':>7}")
            return None
        o, n, d, lo, hi = difference(rows)
        res[name] = {"n": len(rows), "v2": o, "v3": n, "difference": d, "interval": [lo, hi]}
        print(f"  {name:<44}{len(rows):>7}{o:>8.1f}%{n:>8.1f}%   {d:+5.1f} ({lo:+5.1f}, {hi:+5.1f})")
        return d, lo, hi

    passages = scored(sets["passages"])
    ai = [r for r in passages if r["label"] == 1]
    has = lambda r, parts, kind="": any(p in r["generator"].lower() for p in parts) and kind in ("", r["kind"])  # noqa: E731
    cheap = lambda r: has(r, ("haiku-5-5", "deepseek-flash"), "polished")  # noqa: E731
    named = lambda r: has(r, SONNET + OPUS + LLAMA + OPENAI) or cheap(r)  # noqa: E731
    groups = {
        "Claude Sonnet": lambda r: has(r, SONNET), "Newer OpenAI, pooled": lambda r: has(r, OPENAI),
        "Llama": lambda r: has(r, LLAMA), "Claude Opus": lambda r: has(r, OPUS), "GPT-5.1": lambda r: has(r, ("gpt-5.1",)),
        "GPT-6 astra": lambda r: has(r, ("astra",)), "GPT-6, polished": lambda r: has(r, ("gpt-6",), "polished"),
        "All other AI models, pooled": lambda r: not named(r),
        "Haiku and DeepSeek Flash, polished (no mark)": cheap}
    head = f"  {'':<44}{'n':>7}{'v2':>9}{'v3':>9}   difference in points (95%)"
    print(f"\n{'FINAL TEST' if args.open else 'REHEARSAL on development sets'}: v2 against {new.system}\n\nAI passages caught\n{head}")
    d = {name: line(name, [(r["group"], r["old"], r["new"]) for r in ai if test(r)]) for name, test in groups.items()}
    print("\nThe same, passages of 50-79 words only")
    for name, test in groups.items():
        line(f"{name}, short", [(r["group"], r["old"], r["new"]) for r in ai if test(r) and r["words"] < 80])
    print("\nHuman passages flagged (for information)")
    for kind in sorted({r["kind"] for r in passages if r["label"] == 0}):
        line(f"human passages, {kind}", [(r["group"], r["old"], r["new"]) for r in passages if r["label"] == 0 and r["kind"] == kind])
    print("\nAI-polished biomedical text (development set)")
    d["polish"] = line("AI_Polish", [(r["group"], r["old"], r["new"]) for r in
                                     scored(POLISH, lambda r: r["split"] == "test" and r["source"] == "ai_polish" and r["label"] == 1)])

    print(f"\nWhole papers\n{head}")
    for key, name in (("biomedical", "human biomedical papers"), ("arxiv", "human arXiv papers"), ("ai_papers", "ai_papers")):
        if key not in sets:
            continue
        papers = defaultdict(list)
        for r in scored(sets[key]):
            papers[(r["paper"], r["label"])].append(r)
        band = {p: tuple(det.paper(c) for det in pair) for p, c in papers.items()}
        for label, title in ((0, name if key != "ai_papers" else "recent papers labelled human (no mark)"),
                             (1, "whole AI-written papers (no mark)")):
            part = {p: b for p, b in band.items() if p[1] == label}
            if part:
                d[key if label == 0 else "written"] = line(f"{title}, flagged", [(p[0], a != "low", b != "low") for p, (a, b) in part.items()])
                line(f"{title}, Elevated", [(p[0], a == "elevated", b == "elevated") for p, (a, b) in part.items()])

    gain = lambda k, at_least: d[k][0] >= at_least - 1e-9  # noqa: E731
    fine = lambda k: d[k] is None or d[k][2] >= 0  # noqa: E731
    marks = {
        "1. Claude Sonnet: at least 5 points more": gain("Claude Sonnet", 5),
        "2. newer OpenAI models: at least 2 points more": gain("Newer OpenAI, pooled", 2),
        "3. Llama: at least 4 points more": gain("Llama", 4),
        "4. Claude Opus: not worse": fine("Claude Opus"),
        "5. GPT-5.1, GPT-6 astra, polished by GPT-6: none worse": all(map(fine, ("GPT-5.1", "GPT-6 astra", "GPT-6, polished"))),
        "6. AI_Polish: at most 2 points less": gain("polish", -2),
        "7. all other AI models: at most 1 point less": gain("All other AI models, pooled", -1),
        "8. human biomedical papers flagged: at most 0.5 points more": d["biomedical"][0] <= 0.5,
        "9. human arXiv papers flagged: at most 1 point more": d["arxiv"][0] <= 1.0}
    ok = list(marks.values())
    passed = all(ok[3:]) and sum(ok[:3]) >= 2
    print()
    for k, v in marks.items():
        print(f"  {'PASSED' if v else 'FAILED'}  {k}")
    print(f"\n{'v3 MEETS the conditions' if passed else 'v3 does NOT meet the conditions'} (marks 4-9 all, and two of 1-3)"
          + ("" if args.open else "  - rehearsal only, decides nothing"))
    name = "result.json" if args.open else "rehearsal.json"
    (OUT / name).write_text(json.dumps({"system": new.system, "settings": s, "groups": res, "marks": marks, "passed": passed},
                                       indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
