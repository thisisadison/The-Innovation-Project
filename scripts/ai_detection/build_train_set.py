"""Build the training set for the new classifier, and run the shortcut probe (gate before training).

    .venv-train/Scripts/python scripts/ai_detection/build_train_set.py            # build + probe
    .venv-train/Scripts/python scripts/ai_detection/build_train_set.py --probe-only

Human  every scored chunk of every PMC *fit* paper (pmc_sections_v2), plus RAID human arXiv abstracts from the
       training four fifths of RAID papers, with the same attacks as the RAID AI rows (so an attack's traces do not
       mark a class).
AI     our generations from data/ai_detection/gen/fit/ (held-out generators excluded), chunked like the pipeline
       chunks a section; plus RAID AI abstracts from older and other-family models (no mistral: held out).
The calib and test PMC papers, eval_v2 sets (AI_Polish, AI-GA, APT-Eval) and bench_v1 are never used here.

Balance: within each (PMC or RAID, section type, length band) cell the larger class is cut to 1.5x the smaller.

Validation: one tenth of the fit papers (and of the RAID training papers), by a salted hash of the paper id.

Shortcut probe: on the same random windows training uses, a logistic regression on surface cues only (length, digits, citation and figure markers,
parentheses, capitals, non-ASCII characters) must not separate the classes: validation AUROC <= 0.65. Style cues
such as sentence-length variation are left out on purpose: they are part of what a detector should learn.

Output: data/ai_detection/train/v1/{train,val}.jsonl and probe.txt.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_bench import HELD_OUT, raid_split  # noqa: E402
from build_eval_set import chunks_of  # noqa: E402
from generate_ai_set import is_degenerate, tidy  # noqa: E402
from train_classifier import view  # noqa: E402

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.textutils import normalize_whitespace, word_count  # noqa: E402

AI = PROJECT_ROOT / "data" / "ai_detection"
OUT = AI / "train" / "v1"
RAID_TRAIN_MODELS = ("chatgpt", "gpt4", "gpt3", "cohere-chat", "llama-chat", "mpt-chat")
RAID_ATTACKS = ("none", "paraphrase", "synonym")
RAID_AI_CAP = 6000
MIN_WORDS = 60
PROBE_GATE = 0.65

_CITE = re.compile(r"\[\d+(?:\s*[,–-]\s*\d+)*\]|\(\s*[A-Z][A-Za-z-]+(?: et al\.?)?,? (?:19|20)\d\d[a-z]?")
_FIG = re.compile(r"\b(?:Fig(?:ure)?s?|Tables?|Supplementary)\.?\s*S?\d", re.I)


def is_val(key: str) -> bool:
    return int(hashlib.sha256(f"val:{key}".encode()).hexdigest()[:8], 16) % 10 == 0


def pmc_human() -> list[dict]:
    rows = []
    for line in (AI / "devsets" / "pmc_sections_v2.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["split"] == "fit":
            rows.append({"id": f"train:{r['id']}", "label": 0, "source": "pmc", "generator": "human",
                         "group": r["paper"], "section_type": r["section_type"], "text": r["text"]})
    return rows


def gen_ai() -> list[dict]:
    rows = []
    for path in sorted((AI / "gen" / "fit").glob("*.jsonl")):
        if path.stem in HELD_OUT:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                g = json.loads(line)
            except json.JSONDecodeError:
                continue
            if is_degenerate(g["text"]):
                continue
            text = normalize_whitespace(tidy(g["text"]))
            parts = chunks_of(text) or ([text] if word_count(text) >= MIN_WORDS else [])
            for i, part in enumerate(parts):
                rows.append({"id": f"train:gen:{g['model']}:{g['id']}:{i}", "label": 1, "source": "gen",
                             "generator": g["model"], "task": g["task"], "group": g["paper"],
                             "section_type": g["section_type"], "text": part})
    return rows


def raid() -> list[dict]:
    import pandas as pd

    d = pd.read_parquet(AI / "datasets" / "raid" / "abstracts.parquet",
                        columns=["id", "source_id", "model", "attack", "generation"])
    d = d[d["attack"].isin(RAID_ATTACKS) & d["model"].isin(("human",) + RAID_TRAIN_MODELS)]
    d = d[d["source_id"].map(raid_split) == "train"]
    ai = d[d["model"] != "human"]
    ai = ai.sample(n=min(RAID_AI_CAP, len(ai)), random_state=2)
    rows = []
    for r in list(d[d["model"] == "human"].itertuples()) + list(ai.itertuples()):
        text = " ".join(r.generation.split())
        if word_count(text) < MIN_WORDS:
            continue
        rows.append({"id": f"train:raid:{r.id}", "label": int(r.model != "human"), "source": "raid",
                     "generator": "human" if r.model == "human" else f"raid-{r.model}", "attack": r.attack,
                     "group": r.source_id, "section_type": "abstract", "text": text})
    return rows


def balance(rows: list[dict], ratio: float = 1.5) -> list[dict]:
    """Within each (data family, section type, 60-word length band) cell keep at most `ratio` x as many of the larger class as of the
    smaller, so neither the section mix nor the dataset a row came from can mark its label."""
    rng = random.Random(4)
    cells: dict[tuple, list[list[dict]]] = {}
    for r in rows:
        key = ("raid" if r["source"] == "raid" else "pmc", r["section_type"], min(word_count(r["text"]) // 60, 5))
        cells.setdefault(key, [[], []])[r["label"]].append(r)
    out = []
    for human, ai in cells.values():
        cap = int(ratio * min(len(human), len(ai)))
        for part in (human, ai):
            out += part if len(part) <= cap else rng.sample(part, cap)
    return out


def surface(text: str, rng: random.Random) -> list[float]:
    t = view(text, rng)  # exactly what training feeds the model: random window, PDF noise, scoring_view
    w = max(word_count(t), 1)
    return [
        w,
        100 * sum(c.isdigit() for c in t) / w,
        100 * len(_CITE.findall(t)) / w,
        100 * len(_FIG.findall(t)) / w,
        100 * t.count("(") / w,
        100 * sum(c.isupper() for c in t) / w,
        100 * sum(ord(c) > 127 for c in t) / w,
    ]


def probe(train: list[dict], val: list[dict]) -> tuple[float, str]:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    clf = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced"))
    rng = random.Random(5)
    clf.fit([surface(r["text"], rng) for r in train], [r["label"] for r in train])
    p = clf.predict_proba([surface(r["text"], rng) for r in val])[:, 1]
    auc = roc_auc_score([r["label"] for r in val], p)
    names = ["words", "digits/100w", "citations/100w", "fig-refs/100w", "parens/100w", "capitals/100w",
             "non-ascii/100w"]
    coef = clf[-1].coef_[0]
    lines = [f"surface-only validation AUROC: {auc:.3f} (gate <= {PROBE_GATE})"]
    lines += [f"  {n:<16} {c:+.2f}" for n, c in sorted(zip(names, coef), key=lambda x: -abs(x[1]))]
    # per-source view: where would a shortcut come from?
    for key in sorted({r["source"] for r in val} | {r["section_type"] for r in val}):
        sub = [(r["label"], pp) for r, pp in zip(val, p) if key in (r["source"], r["section_type"])]
        if len({lab for lab, _ in sub}) == 2:
            lines.append(f"  AUROC within {key}: {roc_auc_score([a for a, _ in sub], [b for _, b in sub]):.3f}")
    return auc, "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--probe-only", action="store_true", help="Run the probe on the existing train/val files")
    ap.add_argument("--no-raid", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    if args.probe_only:
        load = lambda n: [json.loads(x) for x in (OUT / f"{n}.jsonl").read_text(encoding="utf-8").splitlines()]  # noqa: E731
        train, val = load("train"), load("val")
    else:
        rows = pmc_human() + gen_ai() + ([] if args.no_raid else raid())
        rows = balance([r for r in rows if word_count(r["text"]) >= MIN_WORDS])
        random.Random(3).shuffle(rows)
        train = [r for r in rows if not is_val(r["group"])]
        val = [r for r in rows if is_val(r["group"])]
        for name, part in (("train", train), ("val", val)):
            with (OUT / f"{name}.jsonl").open("w", encoding="utf-8") as fh:
                for r in part:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"train {len(train)}  val {len(val)}  -> {OUT}")
        print("by source/label:", dict(sorted(Counter((r["source"], r["label"]) for r in train).items())))
        ai = Counter(r["generator"] for r in train if r["label"] == 1)
        n_ai = sum(ai.values())
        print("AI share by generator:", {g: f"{c / n_ai:.0%}" for g, c in ai.most_common()})
        print("by section (human/AI):", {s: (c0, c1) for s in sorted({r["section_type"] for r in train})
                                          for c0, c1 in [(sum(1 for r in train if r["section_type"] == s and r["label"] == 0),
                                                          sum(1 for r in train if r["section_type"] == s and r["label"] == 1))]})

    auc, report = probe(train, val)
    (OUT / "probe.txt").write_text(report + "\n", encoding="utf-8")
    print(report)
    print("PROBE PASSED" if auc <= PROBE_GATE else "PROBE FAILED: surface cues separate the classes; fix the data first")


if __name__ == "__main__":
    main()
