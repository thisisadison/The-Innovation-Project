"""Writing-habit rules as a small part of the score: fit them, choose their weight, and test whether to adopt them.

RESULT (17 Dec 2026): NOT ADOPTED for v2. They help a detector that has not seen a model (v1: +4.9 points on Claude and
Gemini 3), but v2 already knows these habits: at the dashboard's cut-offs it would catch less GPT-6 (90% -> 85%), no more
of the unseen Claude Sonnet (73% -> 72%), and flag one more human paper in each set. Kept to repeat the test later.

    .venv-train/Scripts/python -u scripts/ai_detection/fit_style.py features   # rule values of every passage, cached
    .venv-train/Scripts/python -u scripts/ai_detection/fit_style.py weight     # on v1, for which new models are unseen
    .venv-train/Scripts/python -u scripts/ai_detection/fit_style.py rules      # rules for v2, its known-model check
    .venv/Scripts/python scripts/ai_detection/fit_calibration.py --dev data/ai_detection/devsets/eval_v3.jsonl \\
        --sections data/ai_detection/devsets/pmc_sections_v2.jsonl --variant encoder+rules --encoder sci-v2 --cal-splits calib \\
        --body-humans data/ai_detection/devsets/arxiv_calib_v1.jsonl --version pmc-20261217 --out-dir data/ai_detection/eval/style
    .venv/Scripts/python scripts/ai_detection/fit_style.py papers              # whole human arXiv papers

"weight" imitates the future: v1 and these rules saw older AI models only. The weight is chosen on GPT-5/6 and DeepSeek
and confirmed on Claude and Gemini. Pass marks, fixed before the first run:
  1. confirmation models: at least 3 points more text caught at 5% human false flags, 95% interval above 0
  2. v2 on models it knows: at most 1 point lost
  3. no more wrongly flagged human papers than now (fit_calibration.py and eval_arxiv_papers.py)
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fit_reasons import AI, read, view  # noqa: E402

from backend.services.ai_detection.pipeline import PACKAGED_BASELINES  # noqa: E402
from backend.services.ai_detection.reasons import measure  # noqa: E402
from backend.services.ai_detection.textutils import scoring_text, words  # noqa: E402

OUT = AI / "eval" / "style"
NEW = ("claude", "gpt-6", "gpt-5", "gemini-3", "gemini 3", "grok-4", "deepseek-flash", "qwen3.8")
CHOOSE, CONFIRM = ("gpt-5", "gpt-6", "deepseek-flash"), ("claude", "gemini-3", "gemini 3")
WEIGHTS = (0.0, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5)
N_WORDS = 300
FPR = 0.05
CANDIDATE = "pmc-20261217"
MIN_GAIN, MAX_LOSS = 0.03, 0.01


MAX_Z = 5.0
_TOKEN_RE = re.compile(r"[a-z']+|[,.;:()—-]")
_RATES = {
    "hedges": r"\b(?:may|might|could|possibly|likely|suggests?|appears?|seems?)\b",
    "adverbs": r"\b\w{3,}ly\b",
    "compounds": r"\b[a-z]+-[a-z]+\b",
    "contrast": r"\b(?:however|although|whereas|while|but)\b",
    "rather_than": r"\b(?:rather than|not only|instead of)\b",
}
_RATE_RES = {k: re.compile(v, re.IGNORECASE) for k, v in _RATES.items()}


def tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(scoring_text(text).lower())


def rule_values(text: str, vocabulary: list[str]) -> dict[str, float]:
    """All rule inputs: the named patterns, a few more rates, and the rate of each common word ("w:the"), per 1,000."""
    n = max(len(words(scoring_text(text))), 1)
    toks = tokens(text)
    counts = Counter(toks)
    total = max(len(toks), 1)
    return (measure(text) | {k: 1000.0 * len(rx.findall(text)) / n for k, rx in _RATE_RES.items()}
            | {f"w:{w}": 1000.0 * counts[w] / total for w in vocabulary})


def style_logit(text: str, rules: dict[str, Any]) -> float:
    """Above 0: reads more like AI text; below 0: more like human text."""
    values = rule_values(text, rules["vocabulary"])
    z = rules["intercept"]
    for name, mean, sd, coef in zip(rules["features"], rules["means"], rules["sds"], rules["coef"]):
        z += coef * max(-MAX_Z, min(MAX_Z, (values[name] - mean) / sd))
    return z if math.isfinite(z) else 0.0


def has(generator: str, names: tuple[str, ...]) -> bool:
    return any(n in generator.lower() for n in names)


def rows_of(name: str) -> list[dict]:
    return read(AI / "train" / "v2" / f"{name}.jsonl" if name in ("train", "val") else AI / "devsets" / f"{name}.jsonl")


def vocabulary() -> list[str]:
    """Words frequent in both biomedical and arXiv text, so that they are writing habits and not a field's topics."""
    seen: dict[str, Counter] = {"pmc": Counter(), "arxiv": Counter()}
    n = Counter()
    for r in rows_of("train"):
        side = "pmc" if r["source"] in ("pmc", "gen") else "arxiv"
        n[side] += 1
        seen[side].update(set(tokens(r["text"])))
    share = {w: min(seen["pmc"][w] / n["pmc"], seen["arxiv"][w] / n["arxiv"]) for w in seen["pmc"] if w in seen["arxiv"]}
    return sorted(share, key=lambda w: -share[w])[:N_WORDS]


def features() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    vocab = vocabulary()
    (OUT / "vocabulary.json").write_text(json.dumps(vocab), encoding="utf-8")
    for name in ("train", "val", "arxiv_v1", "eval_v3", "arxiv_calib_v1", "pmc_sections_v2"):
        t0, rows = time.time(), rows_of(name)
        vals = [rule_values(view(r["text"]), vocab) for r in rows]
        np.save(OUT / f"{name}.npy", np.array([list(v.values()) for v in vals], dtype="f4"))
        if name == "train":
            (OUT / "names.json").write_text(json.dumps(list(vals[0])), encoding="utf-8")
        print(name, len(rows), f"{time.time() - t0:.0f} s", flush=True)


def sample_weights(rows: list[dict]) -> np.ndarray:
    """Every AI model counts equally inside its source; human and AI text weigh the same in each source, so the rules
    cannot learn the source instead of the author."""
    n = Counter((r["source"], r["label"], r["generator"]) for r in rows)
    models = Counter((s, y) for s, y, _ in n)
    w = np.array([1 / (max(n[(r["source"], r["label"], r["generator"])], 50) * models[(r["source"], r["label"])]) for r in rows])
    total: dict = defaultdict(float)
    for r, x in zip(rows, w):
        total[(r["source"], r["label"])] += x
    ai_models = Counter(s for s, y, _ in n if y == 1)
    return np.array([x / total[(r["source"], r["label"])] * ai_models[r["source"]] for r, x in zip(rows, w)])


def fit(rows: list[dict], X: np.ndarray, kind: str):
    """(predict function, rules dict or None)."""
    y, w = np.array([r["label"] for r in rows]), sample_weights(rows)
    w *= len(w) / w.sum()
    if kind == "trees":
        from sklearn.ensemble import HistGradientBoostingClassifier

        m = HistGradientBoostingClassifier(max_iter=250, learning_rate=0.06, random_state=0).fit(X, y, sample_weight=w)
        return m.decision_function, None
    from sklearn.linear_model import LogisticRegression

    mean, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1.0

    def z(a):
        return np.clip((a - mean) / sd, -MAX_Z, MAX_Z)

    m = LogisticRegression(C=0.05, max_iter=3000).fit(z(X), y, sample_weight=w)
    names = json.loads((OUT / "names.json").read_text(encoding="utf-8"))
    rules = {"vocabulary": json.loads((OUT / "vocabulary.json").read_text(encoding="utf-8")), "features": names,
             "means": [round(float(v), 5) for v in mean], "sds": [round(float(v), 5) for v in sd],
             "coef": [round(float(v), 5) for v in m.coef_[0]], "intercept": round(float(m.intercept_[0]), 5)}
    return (lambda a: m.decision_function(z(a))), rules


def encoder_logit(dev: str, system: str, rows: list[dict]) -> np.ndarray:
    got = {r["id"]: r["features"]["p_ai"] for r in read(AI / "eval" / dev / f"{system}.jsonl")}
    p = np.clip([got[r["id"]] for r in rows], 1e-4, 1 - 1e-4)  # as scoring/fusion.py
    return np.log(p / (1 - p))


class Bench:
    """arXiv test passages: AI text against human text of the same source."""

    def __init__(self, rows: list[dict], keep: np.ndarray) -> None:
        self.rows = [r for r, k in zip(rows, keep) if k]
        self.src = np.array([r["source"] for r in self.rows])
        self.y = np.array([r["label"] for r in self.rows])
        self.gen = [r["generator"] for r in self.rows]

    def mask(self, names: tuple[str, ...]) -> np.ndarray:
        return np.array([has(g, names) for g in self.gen]) & (self.y == 1)

    def caught(self, s: np.ndarray, fpr: float = FPR) -> np.ndarray:
        out = np.zeros(len(s), bool)
        for src in set(self.src):
            at = self.src == src
            out[at] = s[at] > np.quantile(s[at & (self.y == 0)], 1 - fpr)
        return out

    def gain(self, old: np.ndarray, new: np.ndarray, who: np.ndarray, n: int = 1000) -> tuple[float, float, float]:
        """Extra share caught, with a 95% interval; the human passages that set the cut-off are redrawn too."""
        rng = np.random.default_rng(3)

        def once(idx_h: dict, idx_a: np.ndarray) -> float:
            d = 0
            for src, h in idx_h.items():
                a = idx_a[self.src[idx_a] == src]
                d += (new[a] > np.quantile(new[h], 1 - FPR)).sum() - (old[a] > np.quantile(old[h], 1 - FPR)).sum()
            return d / len(idx_a)

        hum = {s: np.where((self.src == s) & (self.y == 0))[0] for s in sorted(set(self.src))}
        ai = np.where(who)[0]
        boots = sorted(once({s: rng.choice(h, len(h)) for s, h in hum.items()}, rng.choice(ai, len(ai))) for _ in range(n))
        return once(hum, ai), boots[int(0.025 * n)], boots[int(0.975 * n) - 1]


def arxiv_bench() -> tuple[Bench, np.ndarray, np.ndarray, np.ndarray]:
    rows = rows_of("arxiv_v1")
    keep = np.array([r["source"] in ("slop", "snapjudge") and (r["label"] == 1 or r["generator"] == "human") for r in rows])
    return (Bench(rows, keep), np.load(OUT / "arxiv_v1.npy")[keep], encoder_logit("arxiv_v1", "sci-v1", rows)[keep],
            encoder_logit("arxiv_v1", "sci-v2", rows)[keep])


def weight() -> None:
    bench, Xt, v1, _ = arxiv_bench()
    rows, X = rows_of("train"), np.load(OUT / "train.npy")
    old = np.array([r["label"] == 0 or not has(r["generator"], NEW) for r in rows])
    train = [r for r, k in zip(rows, old) if k]
    print(f"rules trained on {len(train)} passages, {len({r['generator'] for r in train}) - 1} older AI models")
    groups = {"choose": CHOOSE, "Claude": ("claude",), "Gemini 3": ("gemini-3", "gemini 3"), "all new": NEW}
    masks = {k: bench.mask(v) for k, v in groups.items()} | {"older": (bench.y == 1) & ~bench.mask(NEW)}
    best = {}
    for kind in ("linear", "trees"):
        s = fit(train, X[old], kind)[0](Xt)
        print(f"\n{kind}: rules alone", {k: f"{bench.caught(s)[m].mean():.0%}" for k, m in masks.items()})
        for w in WEIGHTS:
            hit = bench.caught(v1 + w * s)
            print(f"  v1 + {w:<4} rules ", {k: f"{hit[m].mean():.1%}" for k, m in masks.items()},
                  f"| at 1%: all new {bench.caught(v1 + w * s, 0.01)[masks['all new']].mean():.1%}")
            if w and (kind not in best or hit[masks["choose"]].mean() > best[kind][0]):
                best[kind] = (hit[masks["choose"]].mean(), w, s)
    kind = "trees" if best["trees"][0] > best["linear"][0] + 0.02 else "linear"
    _, w, s = best[kind]
    who = bench.mask(CONFIRM)
    g, lo, hi = bench.gain(v1, v1 + w * s, who)
    ok = g >= MIN_GAIN and lo > 0
    print(f"\nchosen on GPT-5/6 and DeepSeek: {kind}, weight {w}")
    print(f"PASS MARK 1 {'PASSED' if ok else 'FAILED'}: Claude and Gemini 3 ({who.sum()} passages) caught {g:+.1%} "
          f"({lo:+.1%} to {hi:+.1%}); needs +{MIN_GAIN:.0%} and an interval above 0")
    (OUT / "weight.json").write_text(json.dumps({"kind": kind, "weight": w, "gain": [round(float(v), 4) for v in (g, lo, hi)],
                                                 "passed": bool(ok)}), encoding="utf-8")


def rules() -> None:
    choice = json.loads((OUT / "weight.json").read_text(encoding="utf-8"))
    bench, Xt, _, v2 = arxiv_bench()
    train = rows_of("train")
    predict, fitted = fit(train, np.load(OUT / "train.npy"), choice["kind"])
    s = predict(Xt)
    known = (bench.y == 1) & ~bench.mask(("sonnet",))
    print("rules alone, all models in training:", f"known {bench.caught(s)[known].mean():.1%}")
    for fpr in (0.01, 0.05):
        for name, m in (("known", known), ("Sonnet (unseen)", bench.mask(("sonnet",)))):
            print(f"  at {fpr:.0%} false flags, {name}: v2 {bench.caught(v2, fpr)[m].mean():.1%}  "
                  f"with rules {bench.caught(v2 + choice['weight'] * s, fpr)[m].mean():.1%}")
    loss, lo, hi = bench.gain(v2, v2 + choice["weight"] * s, known)
    ok = loss >= -MAX_LOSS
    print(f"PASS MARK 2 {'PASSED' if ok else 'FAILED'}: known models {loss:+.1%} ({lo:+.1%} to {hi:+.1%}); allowed -{MAX_LOSS:.0%}")
    for name in ("eval_v3", "arxiv_v1", "arxiv_calib_v1", "pmc_sections_v2"):  # for fit_calibration.py
        (AI / "eval" / name / "rules.jsonl").write_text("".join(
            json.dumps({"id": r["id"], "score": None, "features": {"logit": round(float(v), 4)}}) + "\n"
            for r, v in zip(rows_of(name), predict(np.load(OUT / f"{name}.npy")))), encoding="utf-8")
    if fitted:
        fitted = {"version": "style-v1", "weight": choice["weight"]} | fitted
        (OUT / "style_rules.json").write_text(json.dumps(fitted) + "\n", encoding="utf-8")
        check = [style_logit(view(r["text"]), fitted) for r in bench.rows[:50]]
        print("the written rules agree with the fit:", max(abs(a - b) for a, b in zip(check, s)) < 0.01)
        top = sorted(zip(fitted["coef"], fitted["features"]))
        print("most AI-like:", [n for _, n in top[::-1][:20]], "\nmost human-like:", [n for _, n in top[:20]])


def papers() -> None:
    """Pass mark 3, whole human arXiv papers: bands with and without the rules, each with its own cut-offs."""
    from backend.services.ai_detection.scoring.fusion import FusionModel

    def baseline(path: Path):
        rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
        return (FusionModel.from_dict(rows[0]["stats"]["fusion"]),
                {lv: {r["section_type"]: r["thresholds"][lv] for r in rows} for lv in ("moderate", "elevated")})

    fitted = json.loads((OUT / "style_rules.json").read_text(encoding="utf-8"))
    now = baseline(PACKAGED_BASELINES / "pmc-20261216.json")
    new = baseline(OUT / f"{CANDIDATE}.json")
    c, m, sd, b = now[0].coef[0], now[0].means[0], now[0].sds[0], now[0].intercept
    count, total = defaultdict(int), 0
    for paper in json.loads((AI / "arxiv_papers" / "chunks_v2.json").read_text(encoding="utf-8")):
        total += 1
        worst = defaultdict(int)
        for s in paper["sections"]:
            sums = {"now": 0.0, "with rules": 0.0}
            chunks = [x for x in s["chunks"] if x[1] is not None]
            if not chunks:
                continue
            for n_words, score, _, text in chunks:
                q = min(max(score, 1e-4), 1 - 1e-4)  # the stored score is the fused one: back to the detector's own
                p_ai = 1 / (1 + math.exp(-((math.log(q / (1 - q)) - b) * sd / c + m)))
                sums["now"] += n_words * score
                sums["with rules"] += n_words * new[0].predict({"encoder.p_ai": p_ai, "rules.logit": style_logit(view(text), fitted)})
            n = sum(x[0] for x in chunks)
            for name, (_, th) in (("now", now), ("with rules", new)):
                for i, lv in enumerate(("moderate", "elevated"), 1):
                    if sums[name] / n >= th[lv].get(s["type"], th[lv]["all"]):
                        worst[name] = max(worst[name], i)
        for name, level in worst.items():
            count[name, "moderate"] += 1
            count[name, "elevated"] += level == 2
    print(f"{total} human arXiv papers flagged:", {f"{a} {lv}": count[a, lv] for a in ("now", "with rules") for lv in ("moderate", "elevated")})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["features", "weight", "rules", "papers"])
    {"features": features, "weight": weight, "rules": rules, "papers": papers}[ap.parse_args().step]()
