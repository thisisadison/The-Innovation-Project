"""Compare detector candidates on the development sets, at the same share of human text flagged. For choosing between
training runs only: the final test (exam_v3) is not read here.

    AI_DEVICE=cuda .venv-train/Scripts/python scripts/ai_detection/run_eval.py --dev data/ai_detection/devsets/arxiv_v1.jsonl \\
        --systems r0 --batch 16 --no-report                                        (and the same for eval_v3.jsonl)
    .venv-train/Scripts/python scripts/ai_detection/compare_detectors.py --base sci-v2 --new sci-r0

A system is a folder name without "ai-detector-" and "-modernbert" (run_eval.py); sci-l1@768 reads eval/tokens768/. Each detector gets its own cut-off per
source, the one that flags FPR of that source's human passages, so no calibration is needed. Differences are paired by
passage; intervals resample whole papers.

"weak" is the figure the choice is made on: the plain mean of the shares caught in the groups marked with *, so that a
group with many passages does not decide alone.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.config import PROJECT_ROOT  # noqa: E402

AI = PROJECT_ROOT / "data" / "ai_detection"
FPR = 0.02
GROUPS = [  # name, part of the generator's name, kind ("" = any); * = the choice is made on these
    ("Claude Sonnet *", ("sonnet",), ""),
    ("Claude Opus *", ("opus",), ""),
    ("GPT-5.1 *", ("gpt-5.1",), ""),
    ("GPT-6 astra *", ("astra",), ""),
    ("GPT-6, polished *", ("gpt-6",), "polished"),
    ("Llama *", ("llama-4", "llama-3.3"), ""),
    ("Haiku + DeepSeek Flash, polished *", ("haiku-5-5", "deepseek-flash"), "polished"),
    ("OpenAI newer, all (GPT-5, GPT-6, o4)", ("gpt-5", "gpt-6", "o4-"), ""),
]


def read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").split("\n") if x.strip()]


def load(devset: str, system: str) -> dict[str, float]:
    name, _, tokens = system.partition("@")  # sci-l1@768: scored with a limit of 768 tokens instead of 512
    path = AI / "eval" / (f"tokens{tokens}" if tokens else "") / devset / f"{name}.jsonl"
    if not path.exists():
        raise SystemExit(f"not scored yet: {path}")
    return {r["id"]: r["score"] for r in read(path)}


def rows_with(systems: list[str]) -> list[dict]:
    """Development passages with, per system, whether it is flagged at that system's own cut-off."""
    out = []
    for devset in ("arxiv_v1", "eval_v3"):
        scores = {s: load(devset, s) for s in systems}
        rows = [r for r in read(AI / "devsets" / f"{devset}.jsonl") if r.get("split") == "test"]
        lost = [r["id"] for r in rows if any(scores[s].get(r["id"]) is None for s in systems)]
        if lost:
            print(f"{devset}: {len(lost)} passages without a score left out")
        rows = [r for r in rows if r["id"] not in set(lost)]
        for r in rows:
            r["kind"] = r.get("kind") or r.get("mode") or ""
            r["pool"] = r["source"] if devset == "arxiv_v1" else "biomedical"
        for pool in sorted({r["pool"] for r in rows}):
            part = [r for r in rows if r["pool"] == pool]
            # human passages only: AI-translated ones (kind "translated") are not used to set a cut-off
            human = [r for r in part if r["label"] == 0 and r["kind"] != "translated" and r["generator"] in ("human", "")]
            for s in systems:
                h = np.sort([scores[s][r["id"]] for r in human])[::-1]
                cut = h[int(FPR * len(h))]  # flags the FPR share: strictly above this score
                for r in part:
                    r[s] = scores[s][r["id"]] > cut
        out += rows
    return out


def interval(rows: list[dict], a: str, b: str, n: int = 500) -> tuple[float, float]:
    by = defaultdict(lambda: [0, 0])
    for r in rows:
        c = by[r.get("group") or r["id"]]
        c[0] += int(r[b]) - int(r[a])
        c[1] += 1
    d, w = np.array([v[0] for v in by.values()]), np.array([v[1] for v in by.values()])
    pick = np.random.default_rng(0).integers(0, len(d), (n, len(d)))
    return tuple(100 * np.percentile(d[pick].sum(1) / w[pick].sum(1), [2.5, 97.5]))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="sci-v2")
    ap.add_argument("--new", required=True, help="Comma-separated systems")
    args = ap.parse_args()
    news = args.new.split(",")
    rows = rows_with([args.base, *news])
    ai = [r for r in rows if r["label"] == 1]

    def member(r: dict, parts: tuple[str, ...], kind: str) -> bool:
        return any(p in r["generator"].lower() for p in parts) and kind in ("", r["kind"])

    groups = [(n, [r for r in ai if r["pool"] != "biomedical" and member(r, p, k)]) for n, p, k in GROUPS]
    named = {r["id"] for _, g in groups for r in g}
    groups += [("All other models, arXiv", [r for r in ai if r["pool"] != "biomedical" and r["id"] not in named]),
               ("All arXiv, polished", [r for r in ai if r["pool"] != "biomedical" and r["kind"] == "polished"]),
               ("Biomedical, AI_Polish", [r for r in ai if r["source"] == "ai_polish"]),
               ("Biomedical, 8 open models", [r for r in ai if r["source"] == "gen"])]
    print(f"Caught when {FPR:.0%} of human passages are flagged; difference from {args.base} in points (95% interval)\n")
    print(f"{'':<38}{'passages':>9}{args.base:>10}" + "".join(f"{s:>32}" for s in news))
    weak = defaultdict(list)
    for name, g in groups:
        if not g:
            continue
        old = 100 * np.mean([r[args.base] for r in g])
        line = f"{name:<38}{len(g):>9}{old:>9.1f}%"
        for s in news:
            new = 100 * np.mean([r[s] for r in g])
            lo, hi = interval(g, args.base, s)
            line += f"{new:>10.1f}% {new - old:+5.1f} ({lo:+5.1f},{hi:+5.1f})"
            if "*" in name:
                weak[s].append(new - old)
        print(line)
    print(f"\n{'weak (mean of the * groups)':<57}" + "".join(f"{np.mean(weak[s]):>+17.1f} points       " for s in news))
    trans = [r for r in rows if r["kind"] == "translated"]
    print(f"human abstracts translated by AI, flagged: {args.base} {np.mean([r[args.base] for r in trans]):.1%}  "
          + "  ".join(f"{s} {np.mean([r[s] for r in trans]):.1%}" for s in news))


if __name__ == "__main__":
    main()
