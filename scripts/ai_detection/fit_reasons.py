"""Weights for the "why was this flagged" reasons (backend/services/ai_detection/reasons.py). Runs in .venv-train on the GPU.

    .venv-train/Scripts/python -u scripts/ai_detection/fit_reasons.py score   # detector logits, ~6 min, cached
    .venv-train/Scripts/python -u scripts/ai_detection/fit_reasons.py fit     # choose patterns, test them, write weights

Run both again after retraining the detector: the weights only count for the version they were fitted on.

  1. Usual values: human papers per section type, biomedical (pmc_sections_v2, fit + calib) and arXiv papers from 7 fields.
     The more permissive of the two counts, so that the normal style of a field is not given as a reason.
  2. Weights: ridge regression of the detector's logit on the patterns, on validation passages, each weight >= 0. Text by
     older and newer AI models weighs the same in total: most validation text is by older or open models, whose habits
     (AI-favoured and linking words) newer models have dropped, while varied vocabulary matters more for the newer ones.
  3. Does the detector react? In flagged passages where the pattern is unusual, take out the two sentences that carry it
     most. The score must fall more than when two other sentences of about the same length go (95% interval above 0).
  4. Report on held-out test passages.

Go/no-go (fixed before the first run): at least 4 patterns survive and at least half of the flagged AI test passages get a reason.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection import reasons as rs  # noqa: E402
from backend.services.ai_detection.pipeline import packaged_baseline  # noqa: E402
from backend.services.ai_detection.settings import DEFAULT_MAX_TOKENS, ENCODER_MAX_TOKENS, OWN_ENCODER, load_settings  # noqa: E402
from backend.services.ai_detection.textutils import normalize_whitespace, scoring_view, sentences, word_count  # noqa: E402

AI = PROJECT_ROOT / "data" / "ai_detection"
OUT = AI / "eval" / "reasons" / OWN_ENCODER
MIN_PASSAGES = 100  # passages needed for a section's usual values, and for a reaction test
MIN_PATTERNS, MIN_COVERED = 4, 0.5
# Models newer than the ones the open-model sets were made with (as in model_watch.py and fit_style.py)
NEWER = ("claude", "gpt-6", "gpt-5", "gemini-3", "gemini 3", "grok-4", "deepseek-flash", "qwen3.8")


def newer(r: dict) -> bool:
    return r["label"] == 1 and any(n in r["generator"].lower() for n in NEWER)


def read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").split("\n") if x]


class Detector:
    """Raw logits (AI minus human): the probability the backend reports is rounded and saturates at 1."""

    def __init__(self) -> None:
        from backend.services.ai_detection.runners.local import LocalEncoderRunner

        self.r = LocalEncoderRunner(OWN_ENCODER, device="cuda")
        self.r._load()

    def __call__(self, texts: list[str]) -> list[float]:
        import torch

        out = [0.0] * len(texts)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        ai = self.r._ai_idx
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
            for i in range(0, len(order), 16):
                idx = order[i: i + 16]
                enc = self.r._tok([texts[j] for j in idx], return_tensors="pt", padding=True, truncation=True,
                                  max_length=ENCODER_MAX_TOKENS.get(OWN_ENCODER, DEFAULT_MAX_TOKENS)).to("cuda")
                lg = self.r._model(**enc).logits.float()
                for j, v in zip(idx, (lg[:, ai] - lg[:, 1 - ai]).tolist()):
                    out[j] = v
        return out


def view(text: str) -> str:
    return scoring_view(normalize_whitespace(text))


def passages(name: str) -> list[dict]:
    if name == "val":
        rows = read(AI / "train" / "v2" / "val.jsonl")  # not in v3's training data either
    else:
        rows = [r for f in ("eval_v3", "arxiv_v1") for r in read(AI / "devsets" / f"{f}.jsonl") if r["split"] == "test"]
    return [{"id": r["id"], "label": r["label"], "source": r["source"], "generator": r["generator"],
             "section_type": r["section_type"], "kind": r.get("kind") or r.get("mode") or "", "text": view(r["text"])} for r in rows]


def score() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    det = Detector()
    for name in ("val", "test"):
        rows = passages(name)
        got = det([r["text"] for r in rows])
        (OUT / f"{name}.jsonl").write_text(
            "".join(json.dumps({"id": r["id"], "logit": round(v, 4)}) + "\n" for r, v in zip(rows, got)), encoding="utf-8")
        print(name, len(rows), flush=True)


def scored(name: str) -> list[dict]:
    rows, got = passages(name), read(OUT / f"{name}.jsonl")
    assert [r["id"] for r in rows] == [g["id"] for g in got], "run the score step again"
    base, settings = packaged_baseline(), load_settings()
    for r, g in zip(rows, got):
        r["logit"], r["m"] = g["logit"], rs.measure(r["text"])
        p = base.fusion.predict({"encoder.p_ai": 1 / (1 + math.exp(-g["logit"]))})
        r["flagged"] = p >= base.thresholds(None, r["section_type"], settings).moderate
    return rows


# ------------------------------------------------------------------------------------------------------ usual values
def summary(rows: list[dict], key: str) -> dict[str, float]:
    vals = sorted(r[key] for r in rows)
    mean = sum(vals) / len(vals)
    sd = math.sqrt(sum((v - mean) ** 2 for v in vals) / len(vals))
    q = 0.9 if rs.BY_KEY[key].more else 0.1
    return {"mean": round(mean, 4), "sd": round(sd, 4), "edge": round(vals[int(q * (len(vals) - 1))], 4)}


def usual_values() -> dict[str, dict]:
    groups: dict[str, dict[str, list]] = {"biomedical": defaultdict(list), "arXiv papers": defaultdict(list)}
    for r in read(AI / "devsets" / "pmc_sections_v2.jsonl"):
        if r["split"] != "test":
            groups["biomedical"][r["section_type"]].append(rs.measure(view(r["text"])))
    for paper in json.loads((AI / "arxiv_papers" / "chunks_v2.json").read_text(encoding="utf-8")):
        for s in paper["sections"]:
            groups["arXiv papers"][s["type"]] += [rs.measure(view(c[3])) for c in s["chunks"] if c[0] >= 50]
    # Text without a standard heading: every kind of section, plus arXiv paragraphs.
    groups["biomedical"]["body"] = [m for t, ms in groups["biomedical"].items() if t != "body" for m in ms]
    groups["arXiv papers"]["body"] += [rs.measure(view(r["text"])) for r in read(AI / "devsets" / "arxiv_calib_v1.jsonl")]

    usual: dict[str, dict] = {}
    print("usual values: passages per section type")
    for t in sorted(set(groups["biomedical"]) | set(groups["arXiv papers"])):
        have = {g: by[t] for g, by in groups.items() if len(by.get(t, [])) >= MIN_PASSAGES}
        print(f"  {t:<18}", {g: len(by.get(t, [])) for g, by in groups.items()}, "" if have else "(too few: uses body)")
        if not have:
            continue
        usual[t] = {}
        for p in rs.PATTERNS:
            options = [summary(ms, p.key) for ms in have.values()]
            usual[t][p.key] = (max if p.more else min)(options, key=lambda o: o["edge"])
    return usual


# ---------------------------------------------------------------------------------------------------------- weights
def design(rows: list[dict], keys: list[str], usual: dict) -> list[list[float]]:
    return [[rs.excess(k, r["m"][k], usual.get(r["section_type"], usual["body"])[k]) for k in keys] for r in rows]


def sample_weights(rows: list[dict]) -> list[float]:
    """Human text keeps its weight; AI text keeps its total, split equally between older and newer models."""
    n_ai = sum(r["label"] for r in rows)
    n_new = sum(newer(r) for r in rows)
    return [1.0 if r["label"] == 0 else n_ai / 2 / (n_new if newer(r) else n_ai - n_new) for r in rows]


def fit_weights(rows: list[dict], keys: list[str], usual: dict):
    from sklearn.linear_model import Ridge

    return Ridge(alpha=10.0, positive=True).fit(design(rows, keys, usual), [r["logit"] for r in rows],
                                                sample_weight=sample_weights(rows))


# ---------------------------------------------------------------------------------------------------------- reaction
def without_carriers(text: str, key: str, rng: random.Random) -> tuple[str, list[str]] | None:
    """The passage without the two sentences that carry the pattern most, and without other pairs of similar length."""
    ss = sentences(text)
    if len(ss) < 6:
        return None
    sign = 1 if rs.BY_KEY[key].more else -1

    def drop(idx) -> str:
        return " ".join(s for i, s in enumerate(ss) if i not in idx)

    left = [(sign * rs.measure(drop((i,)))[key], i) for i in range(len(ss))]
    pair = tuple(i for _, i in sorted(left)[:2])
    lens = [word_count(s) for s in ss]
    target = sum(lens[i] for i in pair)
    others = [c for c in itertools.combinations([i for i in range(len(ss)) if i not in pair], 2)
              if abs(sum(lens[i] for i in c) - target) <= 0.25 * target]
    if not others:
        return None
    return drop(pair), [drop(c) for c in rng.sample(others, min(3, len(others)))]


def reaction(rows: list[dict], keys: list[str], usual: dict, det: Detector) -> dict[str, dict]:
    out = {}
    print("\nreaction test: extra fall of the logit when the pattern's sentences go, against other sentences")
    for k in keys:
        rng = random.Random(f"reaction:{k}")  # own seed: one pattern's change cannot flip another's result
        pool = [r for r in rows if r["flagged"] and r["label"] == 1
                and rs.is_unusual(k, r["m"][k], usual.get(r["section_type"], usual["body"])[k])]
        cases = [c for c in (without_carriers(r["text"], k, rng) for r in pool) if c]
        flat = [t for a, bs in cases for t in (a, *bs)]
        got = iter(det(flat))
        diffs = []
        for _, bs in cases:
            a = next(got)
            diffs.append(sum(next(got) for _ in bs) / len(bs) - a)
        n = len(diffs)
        if n < MIN_PASSAGES:
            out[k] = {"n": n, "kept": False}
            print(f"  {k:<16} n {n:>4}  too few passages: dropped")
            continue
        boots = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(2000))
        mean, lo, hi = sum(diffs) / n, boots[50], boots[1949]
        out[k] = {"n": n, "fall": round(mean, 3), "ci": [round(lo, 3), round(hi, 3)], "kept": lo > 0}
        print(f"  {k:<16} n {n:>4}  {mean:+.2f} ({lo:+.2f} to {hi:+.2f})  {'kept' if lo > 0 else 'DROPPED'}", flush=True)
    return out


# -------------------------------------------------------------------------------------------------------------- test
def report(rows: list[dict], weights: dict, model, keys: list[str], usual: dict) -> dict:
    from sklearn.metrics import r2_score

    pred = model.predict(design(rows, keys, usual))
    r2 = r2_score([r["logit"] for r in rows], pred)
    out = {"r2": round(r2, 3)}
    print(f"\ntest passages {len(rows)}; share of the score explained (R2) {r2:.2f}")
    groups = {"ai": ("AI text, flagged", [r for r in rows if r["label"] == 1]),
              "human": ("human text, wrongly flagged", [r for r in rows if r["label"] == 0 and r["generator"] == "human"]),
              "translated": ("human text translated by AI, flagged",
                             [r for r in rows if r["label"] == 0 and r["generator"] != "human"])}
    for group, (name, members) in groups.items():
        part = [r for r in members if r["flagged"]]
        why = [rs.explain(r["text"], r["section_type"], weights) for r in part]
        share = sum(bool(w) for w in why) / len(part)
        out[f"{group}_covered"] = round(share, 3)
        print(f"{name}: {len(part)}, with a reason {share:.1%}; reasons per passage "
              f"{dict(sorted(Counter(len(w) for w in why).items()))}")
        print("   ", ", ".join(f"{k} {c / len(part):.0%}" for k, c in Counter(x["key"] for w in why for x in w).most_common()))
        if group == "ai":
            by = defaultdict(list)
            for r, w in zip(part, why):
                by[r["source"]].append(bool(w))
            print("    by source:", ", ".join(f"{s} {sum(v) / len(v):.0%} of {len(v)}" for s, v in sorted(by.items())))
            for name, keep in (("older models", lambda r: not newer(r)), ("newer models", newer),
                               ("Claude", lambda r: "claude" in r["generator"].lower())):
                got = [(r, w) for r, w in zip(part, why) if keep(r)]
                out[f"ai_covered_{name.split()[0].lower()}"] = round(sum(bool(w) for _, w in got) / len(got), 3)
                print(f"    {name}: {sum(bool(w) for _, w in got) / len(got):.0%} of {len(got)};",
                      ", ".join(f"{k} {c / len(got):.0%}" for k, c in Counter(x["key"] for _, w in got for x in w).most_common()))
    low = [r for r in rows if not r["flagged"] and r["label"] == 0 and r["generator"] == "human"]
    would = sum(bool(rs.explain(r["text"], r["section_type"], weights)) for r in low) / len(low)
    out["human_not_flagged_would_have"] = round(would, 3)
    print(f"human text, not flagged (never shown): {would:.1%} of {len(low)} would have had a reason")
    return out


def fit() -> None:
    usual = usual_values()
    val = scored("val")
    print(f"\nvalidation passages {len(val)}, flagged AI {sum(r['flagged'] and r['label'] == 1 for r in val)}")
    keys = [p.key for p in rs.PATTERNS]
    model = fit_weights(val, keys, usual)
    print("first weights (logit per human sd):", {k: round(float(c), 2) for k, c in zip(keys, model.coef_)})
    keys = [k for k, c in zip(keys, model.coef_) if c > 0.01]
    tests = reaction(val, keys, usual, Detector())
    keys = [k for k in keys if tests[k]["kept"]]
    model = fit_weights(val, keys, usual)
    weights = {"encoder": OWN_ENCODER, "weights": {k: round(float(c), 4) for k, c in zip(keys, model.coef_) if c > 0.01},
               "usual": {t: {k: v for k, v in u.items() if k in keys} for t, u in usual.items()}}
    print("\nfinal weights:", weights["weights"])
    result = report(scored("test"), weights, model, keys, usual)
    ok = len(weights["weights"]) >= MIN_PATTERNS and result["ai_covered"] >= MIN_COVERED
    print("\nGO" if ok else "\nNO-GO", f"({len(weights['weights'])} patterns, needs {MIN_PATTERNS}; "
          f"{result['ai_covered']:.1%} of flagged AI passages with a reason, needs {MIN_COVERED:.0%})")
    weights |= {"test": result, "reaction": tests}
    path = (rs.WEIGHTS_DIR if ok else OUT) / f"{OWN_ENCODER}.json"
    path.write_text(json.dumps(weights, indent=1) + "\n", encoding="utf-8")
    print("written", path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["score", "fit"])
    {"score": score, "fit": fit}[ap.parse_args().step]()
