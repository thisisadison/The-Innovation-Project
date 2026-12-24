"""Full evaluation of the live detector, in one place. Results and how to read them: docs/ai-detection/EVALUATION.md.

    .venv-train/Scripts/python scripts/ai_detection/evaluate.py stats     # cached scores only, no graphics card
    .venv-train/Scripts/python scripts/ai_detection/evaluate.py leak      # is any test text in the training data?
    .venv-train/Scripts/python scripts/ai_detection/evaluate.py robust    # re-scores changed text (graphics card)
    .venv-train/Scripts/python scripts/ai_detection/evaluate.py repeat    # same answer twice, and is all text read? (CPU)
    .venv-train/Scripts/python scripts/ai_detection/evaluate.py paper     # the paper rule against section averages only

The five are independent and can run at the same time. Each prints its tables and writes
data/ai_detection/eval/full/<name>.json. Nothing here trains, tunes or changes a cut-off.

"Flagged" means Moderate or higher at the live cut-offs. Intervals are 95%: Wilson for one-per-paper counts, a bootstrap
that resamples whole papers for passages (passages from one paper are not independent).
"""

from __future__ import annotations

import argparse
import json
import os
import math
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.scoring.aggregate import PAPER_RULES, PaperRule, Thresholds, paper_band  # noqa: E402
from backend.services.ai_detection.scoring.fusion import FusionModel  # noqa: E402
from backend.services.ai_detection.settings import DEFAULT_MAX_TOKENS, ENCODER_MAX_TOKENS, OWN_ENCODER, load_settings  # noqa: E402
from backend.services.ai_detection.textutils import normalize_whitespace, scoring_view, sentences, word_count  # noqa: E402

AI = PROJECT_ROOT / "data" / "ai_detection"
OUT = AI / "eval" / os.getenv("AI_EVAL_OUT", "full")
# The live detector, or a candidate: AI_EVAL_DETECTOR=<folder in models/> AI_EVAL_BASELINE=<its cut-offs, a .json file>
DETECTOR = os.getenv("AI_EVAL_DETECTOR", OWN_ENCODER)
SYSTEM = DETECTOR.removeprefix("ai-detector-").removesuffix("-modernbert")  # its name in run_eval.py
BASELINE = Path(os.getenv("AI_EVAL_BASELINE") or
                PROJECT_ROOT / "backend" / "services" / "ai_detection" / "baselines" / "pmc-20261224.json")
TOKENS = ENCODER_MAX_TOKENS.get(DETECTOR, DEFAULT_MAX_TOKENS)
RULE = PAPER_RULES.get(DETECTOR) or next(iter(PAPER_RULES.values()))  # a candidate starts from the rule in use
TRAIN = AI / "train" / ("v2" if SYSTEM == "sci-v2" else "v3_general")
LIVE_RULE = RULE if load_settings().paper_rule else None
LEVELS = ("moderate", "elevated")
ARXIV_SETS = ("slop", "snapjudge", "hape", "llmtrace")
WRITTEN_TASKS, POLISHED_TASKS = ("generate", "continue"), ("polish", "humanise")

_B = json.loads(BASELINE.read_text(encoding="utf-8"))["rows"]
MODEL = FusionModel.from_dict(next(r["stats"]["fusion"] for r in _B if r["stats"].get("fusion")))
CUTS = {lv: {r["section_type"]: r["thresholds"][lv] for r in _B} for lv in LEVELS}


def read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").split("\n") if x.strip()]


def cut(section_type: str, level: str = "moderate") -> float:
    return CUTS[level].get(section_type, CUTS[level]["all"])


def fused(p_ai: float) -> float:
    return round(MODEL.predict({"encoder.p_ai": p_ai}), 4)


def scored(devset: str, system: str = SYSTEM, splits: tuple[str, ...] = ("test",)) -> list[dict]:
    cache = {r["id"]: r for r in read(AI / "eval" / devset / f"{system}.jsonl")}
    rows = []
    for r in read(AI / "devsets" / f"{devset}.jsonl"):
        c = cache.get(r["id"])
        if r["split"] in splits and c and c.get("score") is not None:
            r["raw"] = c["features"].get("p_ai", c["score"])
            r["s"] = fused(r["raw"]) if system.startswith("sci") else c["score"]
            r["flag"] = r["s"] >= cut(r["section_type"])
            r["high"] = r["s"] >= cut(r["section_type"], "elevated")
            rows.append(r)
    return rows


# ------------------------------------------------------------------------------------------------------ statistics
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if not n:
        return 0.0, 1.0
    p = k / n
    mid, half = p + z * z / (2 * n), z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    return max(0.0, (mid - half) / (1 + z * z / n)), min(1.0, (mid + half) / (1 + z * z / n))


def cluster_ci(rows: list[dict], key: str = "flag", n_boot: int = 1000, seed: int = 0) -> tuple[float, float]:
    """Bootstrap interval for a share, resampling papers. Falls back to Wilson when the share is 0 or 1."""
    k = sum(r[key] for r in rows)
    if k in (0, len(rows)):
        return wilson(k, len(rows))
    g: dict = defaultdict(lambda: [0, 0])
    for r in rows:
        c = g[r.get("group") or r["id"]]
        c[0] += r[key]
        c[1] += 1
    a = np.array(list(g.values()), float)
    idx = np.random.default_rng(seed).integers(0, len(a), (n_boot, len(a)))
    x = a[idx].sum(axis=1)
    q = np.quantile(x[:, 0] / x[:, 1], [0.025, 0.975])
    return float(q[0]), float(q[1])


def share(rows: list[dict], key: str = "flag") -> dict:
    k, n = int(sum(r[key] for r in rows)), len(rows)
    lo, hi = cluster_ci(rows, key) if n else (0, 1)
    return {"k": k, "n": n, "share": k / n if n else None, "lo": lo, "hi": hi}


def fmt(d: dict) -> str:
    return f"{d['share']:6.1%} ({d['lo']:.1%}-{d['hi']:.1%})  n={d['n']}" if d["n"] else "-"


def auroc(h: np.ndarray, a: np.ndarray) -> float:
    s = np.sort(h)
    return float((np.searchsorted(s, a, "left") + np.searchsorted(s, a, "right")).mean() / (2 * len(h)))


def ranking(human: list[dict], ai: list[dict], key: str = "s", n_boot: int = 200) -> dict:
    """AUROC (papers resampled) and the share of AI caught when 5%, 1% and 0.1% of human passages are flagged."""
    h, a = np.array([r[key] for r in human]), np.array([r[key] for r in ai])
    out = {"n_human": len(h), "n_ai": len(a), "auroc": auroc(h, a)}
    for f in (0.05, 0.01, 0.001):
        t = np.sort(h)[max(0, len(h) - 1 - math.floor(f * len(h)))]
        out[f"tpr@{f}"] = float((a > t).mean())
    groups: dict = defaultdict(lambda: ([], []))
    for r in human:
        groups[r.get("group") or r["id"]][0].append(r[key])
    for r in ai:
        groups[r.get("group") or r["id"]][1].append(r[key])
    gs, rng, boots = list(groups.values()), np.random.default_rng(0), []
    for _ in range(n_boot):
        pick = rng.integers(0, len(gs), len(gs))
        hh, aa = [x for i in pick for x in gs[i][0]], [x for i in pick for x in gs[i][1]]
        if hh and aa:
            boots.append(auroc(np.array(hh), np.array(aa)))
    out["lo"], out["hi"] = (float(x) for x in np.quantile(boots, [0.025, 0.975]))
    return out


def permutation_p(groups: dict[str, list[int]], n: int = 5000) -> float:
    """Do the flag rates differ between groups at all? Permutation test on the chi-square statistic."""
    sizes = np.array([len(v) for v in groups.values()])
    flat = np.array([x for v in groups.values() for x in v], float)
    edges = np.cumsum(sizes)[:-1]

    def stat(x: np.ndarray) -> float:
        return float(sum((part.sum() - len(part) * flat.mean()) ** 2 / len(part) for part in np.split(x, edges)))

    rng, obs = np.random.default_rng(0), stat(flat)
    return (1 + sum(stat(rng.permutation(flat)) >= obs - 1e-12 for _ in range(n))) / (n + 1)


def mcnemar(b: int, c: int) -> float:
    n, k = b + c, min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0


# ----------------------------------------------------------------------------------------------------------- stats
def family(generator: str) -> str:
    g = generator.lower()
    for name, keys in (("Claude Opus 5.5", ("opus",)), ("Claude Sonnet 5 / 5.5", ("sonnet",)),
                       ("Claude Haiku 4.5", ("haiku-4",)), ("Claude Haiku 5.5", ("haiku-5",)),
                       ("GPT-6 family", ("gpt-6",)), ("GPT-5 family", ("gpt-5",)), ("GPT-4 family", ("gpt-4", "gpt4")),
                       ("OpenAI o3 / o4-mini", ("o3-", "o4-")), ("gpt-oss", ("gpt-oss",)), ("Gemini 3", ("gemini-3", "gemini 3")),
                       ("Gemini 2", ("gemini-2",)), ("Gemma 4", ("gemma",)), ("Grok 4.3", ("grok",)),
                       ("DeepSeek Flash", ("deepseek-flash",)), ("DeepSeek R1 distilled", ("deepseek-r1",)),
                       ("Qwen", ("qwen",)), ("Llama", ("llama",))):
        if any(k in g for k in keys):
            return name
    return "other open models"


def paper_view(chunks: list[dict]) -> dict[str, list[dict]]:
    papers: dict[str, list[dict]] = defaultdict(list)
    for c in chunks:
        papers[c["paper"]].append({"sec": c["section_key"], "type": c["section_type"], "w": c["words"], "s": c["s"]})
    return papers


def arxiv_papers() -> dict[str, list[dict]]:
    """The passages of the 199 human arXiv papers that could be scored, from their PDFs (eval_arxiv_papers.py)."""
    got = {x["id"]: x for x in read(AI / "eval" / "arxiv_papers" / f"{SYSTEM}.jsonl")}
    papers: dict[str, list[dict]] = defaultdict(list)
    for r in read(AI / "arxiv_papers" / "passages.jsonl"):
        if got[r["id"]]["score"] is not None:
            papers[r["paper"]].append({"sec": r["section_key"], "type": r["section_type"], "w": r["words"],
                                       "s": fused(got[r["id"]]["features"]["p_ai"])})
    return dict(papers)


def judge(chunks: list[dict], rule: PaperRule | None = LIVE_RULE) -> dict:
    """Band of a paper from its passages, exactly as the pipeline does it, plus what the reader sees highlighted."""
    secs: dict[str, list] = defaultdict(lambda: [0.0, 0, ""])
    hit = 0
    for c in chunks:
        a = secs[c["sec"]]
        a[0] += c["s"] * c["w"]
        a[1] += c["w"]
        a[2] = c["type"]
        hit += c["s"] >= cut(c["type"])
    band = lambda s, t: Thresholds(cut(t), cut(t, "elevated")).band(s)  # noqa: E731
    passages = [(band(c["s"], c["type"]), c["w"]) for c in chunks]
    result = paper_band([band(x / w, t) for x, w, t in secs.values()], passages, rule)
    elevated = sum(b == "elevated" for b, _ in passages)
    return {"flag": result != "low", "high": result == "elevated", "hits": hit, "elevated_hits": elevated}


def stats() -> None:
    res: dict = {}
    arx, evl, pmc = scored("arxiv_v1"), scored("eval_v3"), scored("pmc_sections_v2")
    pmc_one = [r for r in evl if r["source"] == "pmc"]
    human_arx = [r for r in arx if r.get("kind") == "human"]

    print("== 1. Ranking: can the score tell AI from human text? (AUROC, then share of AI caught at a fixed false-flag rate)")
    res["ranking"] = {}
    sets = {
        "biomedical: PMC vs 8 open models": (pmc_one, [r for r in evl if r["source"] == "gen"]),
        "biomedical: PMC vs AI_Polish": (pmc_one, [r for r in evl if r["source"] == "ai_polish"]),
        **{f"arXiv: {s}, {k}": ([r for r in human_arx if r["source"] == s],
                                [r for r in arx if r["source"] == s and r["kind"] == k])
           for s in ARXIV_SETS for k in ("written", "polished") if any(r["source"] == s and r["kind"] == k for r in arx)},
    }
    for name, (h, a) in sets.items():
        d = res["ranking"][name] = ranking(h, a)
        print(f"  {name:<36} AUROC {d['auroc']:.3f} ({d['lo']:.3f}-{d['hi']:.3f})  caught at 5% {d['tpr@0.05']:.1%}, "
              f"1% {d['tpr@0.01']:.1%}, 0.1% {d['tpr@0.001']:.1%}   n={d['n_human']}+{d['n_ai']}")

    print("\n== 2. Against simpler detectors, same passages (biomedical: PMC vs 8 open models + AI_Polish)")
    res["alternatives"] = {}
    for system in (SYSTEM, "sci-v1", "stylometry"):
        rows = scored("eval_v3", system)
        d = res["alternatives"][system] = ranking([r for r in rows if r["source"] == "pmc"],
                                                  [r for r in rows if r["source"] in ("gen", "ai_polish")], n_boot=100)
        print(f"  {system:<12} AUROC {d['auroc']:.3f}  caught at 5% {d['tpr@0.05']:.1%}, at 1% {d['tpr@0.01']:.1%}")

    print("\n== 3. Human text flagged at the live cut-offs")
    res["human"] = {}
    for s in ARXIV_SETS:
        d = res["human"][s] = share([r for r in human_arx if r["source"] == s])
        print(f"  passages, {s:<26} {fmt(d)}")
    d = res["human"]["translated"] = share([r for r in arx if r.get("kind") == "translated"])
    print(f"  passages, translated by AI          {fmt(d)}")
    for f in sorted({r["discipline"] for r in human_arx if r["source"] == "slop"}):
        d = res["human"][f"abstracts | {f}"] = share([r for r in human_arx if r["source"] == "slop" and r["discipline"] == f])
        print(f"    abstracts, {f:<24} {fmt(d)}")

    papers = paper_view(pmc)
    info = {r["paper"]: r for r in pmc}
    judged = {p: judge(c) for p, c in papers.items()}
    n = len(judged)
    paper = {}
    for name, k in (("Moderate or higher", sum(j["flag"] for j in judged.values())),
                    ("Elevated", sum(j["high"] for j in judged.values())),
                    ("result Low but at least one passage highlighted", sum(not j["flag"] and j["hits"] > 0 for j in judged.values())),
                    ("nothing highlighted at all", sum(j["hits"] == 0 for j in judged.values()))):
        lo, hi = wilson(k, n)
        paper[name] = {"k": k, "n": n, "share": k / n, "lo": lo, "hi": hi}
        print(f"  whole biomedical papers: {name:<48} {k}/{n} = {k / n:.1%} ({lo:.1%}-{hi:.1%})")
    ax = [judge(c) for c in arxiv_papers().values()]
    k = sum(j["flag"] for j in ax)
    lo, hi = wilson(k, len(ax))
    paper["arXiv papers"] = {"k": k, "n": len(ax), "share": k / len(ax), "lo": lo, "hi": hi}
    print(f"  whole arXiv papers: Moderate or higher {k}/{len(ax)} = {k / len(ax):.1%} ({lo:.1%}-{hi:.1%})")
    res["human_papers"] = paper

    print("\n== 4. Is it fair? Human biomedical papers flagged, by group")
    res["fairness"] = {}

    def by(name: str, key) -> None:
        g: dict[str, list[int]] = defaultdict(list)
        for p, j in judged.items():
            v = key(p)
            if v is not None:
                g[v].append(int(j["flag"]))
        p_val = permutation_p(g)
        res["fairness"][name] = {"p": p_val, "groups": {}}
        print(f"  by {name} (differences by chance alone: p = {p_val:.2f})")
        for v, x in sorted(g.items()):
            lo, hi = wilson(sum(x), len(x))
            res["fairness"][name]["groups"][v] = {"k": sum(x), "n": len(x), "lo": lo, "hi": hi}
            print(f"    {v:<28} {sum(x)}/{len(x)} = {sum(x) / len(x):.1%} ({lo:.1%}-{hi:.1%})")

    by("field", lambda p: info[p]["discipline"])
    by("author country", lambda p: {True: "non-English-speaking", False: "English-speaking"}.get(info[p]["non_native"]))
    lengths = np.quantile([len(c) for c in papers.values()], [1 / 3, 2 / 3])
    by("paper length", lambda p: ("1 short", "2 medium", "3 long")[int(np.searchsorted(lengths, len(papers[p])))])

    print("\n== 5. AI passages caught at the live cut-offs, by model family (all test sets pooled)")
    res["models"] = {}
    ai = [r for r in arx if r["label"] == 1 and r["kind"] != "translated"]
    ai += [r for r in evl if r["label"] == 1 and r["source"] in ("gen", "ai_polish", "raid") and r.get("attack") in (None, "none")]
    for r in ai:
        r["type"] = r.get("kind") or ("written" if r.get("task") in WRITTEN_TASKS else "polished" if r.get("task") in POLISHED_TASKS
                                      else r.get("mode") if r.get("mode") in ("polished",) else "written")
        r["family"] = family(r["generator"])
    for f in sorted({r["family"] for r in ai}):
        part = [r for r in ai if r["family"] == f]
        res["models"][f] = {t: share([r for r in part if r["type"] == t]) for t in ("written", "polished")} | {"all": share(part)}
        print(f"  {f:<24} all {fmt(res['models'][f]['all']):<34} written {fmt(res['models'][f]['written']):<34} "
              f"polished {fmt(res['models'][f]['polished'])}")

    print("\n== 5b. RAID abstracts (GPT-4, ChatGPT, Mistral) after the dataset's own attacks")
    res["raid"] = {}
    for a in ("none", "paraphrase", "synonym"):
        res["raid"][a] = share([r for r in evl if r["source"] == "raid" and r.get("attack") == a])
        print(f"  {a:<12} {fmt(res['raid'][a])}")

    print("\n== 6. By length of passage (AI caught / human flagged)")
    res["length"] = {}
    bins = ((50, 100), (100, 150), (150, 200), (200, 300), (300, 2000))
    humans = human_arx + pmc
    for lo_, hi_ in bins:
        a, h = share([r for r in ai if lo_ <= r["words"] < hi_]), share([r for r in humans if lo_ <= r["words"] < hi_])
        res["length"][f"{lo_}-{hi_}"] = {"ai": a, "human": h}
        print(f"  {lo_:>4}-{hi_:<5} words   AI {fmt(a):<36} human {fmt(h)}")

    print("\n== 7. How much AI must a paper contain? AI passages put into 696 human papers, 3 random draws each")
    res["mixed"] = mixed(papers, evl, arx)

    print("\n== 8. What a flag means: share of marked papers that really contain AI, by how common AI papers are")
    res["ppv"] = {}
    rules = {"paper flagged": ("paper", "flag"), "paper Elevated": ("elevated", "high"),
             "any passage highlighted": ("any_passage_highlighted", None)}
    for name in ("open models, polished: one whole section", "commercial models, written: 25% of passages, scattered",
                 "commercial models, written: one passage"):
        for rule, (caught, false) in rules.items():
            tpr = res["mixed"][name][caught]
            fpr = sum(j[false] if false else j["hits"] > 0 for j in judged.values()) / n
            right = {str(b): b * tpr / (b * tpr + (1 - b) * fpr) for b in (0.05, 0.1, 0.2, 0.5)}
            missed = {str(b): b * (1 - tpr) / (b * (1 - tpr) + (1 - b) * (1 - fpr)) for b in (0.05, 0.1, 0.2, 0.5)}
            res["ppv"][f"{name} | {rule}"] = {"tpr": tpr, "fpr": fpr, "mark_is_right": right, "unmarked_has_ai": missed}
            print(f"  {name:<56} {rule:<24} caught {tpr:6.1%} false {fpr:5.1%} | "
                  + "  ".join(f"{float(b):.0%} AI: {v:.0%} right" for b, v in right.items()))

    print("\n== 9. Written or polished? Flagged test passages only, at the live limits")
    res["type"] = type_check()

    print("\n== 10. GPTZero, 39 passages: is any difference real?")
    g = json.loads((AI / "eval" / "frontier" / "compare_gptzero.json").read_text(encoding="utf-8"))
    pairs = [(r["ours"] != "human", r["gptzero"] != "human") for r in g]
    exact = [(r["ours"] == r["truth"], r["gptzero"] == r["truth"]) for r in g]
    res["gptzero"] = {}
    for name, x in (("caught as AI", pairs), ("exact type right", exact)):
        b, c = sum(o and not z for o, z in x), sum(z and not o for o, z in x)
        oo, zz = sum(o for o, _ in x), sum(z for _, z in x)
        res["gptzero"][name] = {"ours": oo, "gptzero": zz, "only_ours": b, "only_gptzero": c, "p": mcnemar(b, c)}
        print(f"  {name:<18} ours {oo}/39 ({wilson(oo, 39)[0]:.0%}-{wilson(oo, 39)[1]:.0%}), GPTZero {zz}/39 "
              f"({wilson(zz, 39)[0]:.0%}-{wilson(zz, 39)[1]:.0%}); only ours {b}, only GPTZero {c}, p = {mcnemar(b, c):.2f}")
    save("stats", res)


def mixed(papers: dict[str, list[dict]], evl: list[dict], arx: list[dict],
          rule: PaperRule | None = LIVE_RULE, quiet: bool = False) -> dict:
    """Replace human passages by AI ones and judge the paper again. One AI model and task type per paper. The AI
    passages of the open models come from the same kind of section; the commercial ones are arXiv paragraphs."""
    pools: dict[str, dict] = {"open models, written": defaultdict(list), "open models, polished": defaultdict(list),
                              "commercial models, written": defaultdict(list)}
    for r in evl:
        if r["source"] == "gen":
            kind = "written" if r["task"] in WRITTEN_TASKS else "polished"
            pools[f"open models, {kind}"][(r["generator"], r["section_type"])].append(r["s"])
    for r in arx:
        if r["source"] == "snapjudge" and r["kind"] == "written" and re.search("claude|gpt-[56]|gemini", r["generator"].lower()):
            pools["commercial models, written"][(r["generator"], "*")].append(r["s"])
    doses = {
        "none (human as is)": lambda c, rng: set(),
        "one passage": lambda c, rng: {rng.randrange(len(c))},
        "10% of passages, scattered": lambda c, rng: set(rng.sample(range(len(c)), max(1, round(0.1 * len(c))))),
        "25% of passages, scattered": lambda c, rng: set(rng.sample(range(len(c)), max(1, round(0.25 * len(c))))),
        "50% of passages, scattered": lambda c, rng: set(rng.sample(range(len(c)), max(1, round(0.5 * len(c))))),
        "one whole section": lambda c, rng: (lambda s: {i for i, x in enumerate(c) if x["sec"] == s})(
            rng.choice(sorted({x["sec"] for x in c}))),
        "whole paper": lambda c, rng: set(range(len(c))),
    }
    out = {}
    for pool_name, pool in pools.items():
        models = sorted({g for g, _ in pool})
        for dose, pick in doses.items():
            rng = random.Random(7)
            flag = high = found = marked = shown = total = 0
            for _ in range(3):
                for p in sorted(papers):
                    c, g = papers[p], rng.choice(models)
                    ids, new, ok = pick(c, rng), [], 0
                    for i, x in enumerate(c):
                        s = x["s"]
                        if i in ids:
                            cand = pool.get((g, x["type"])) or pool.get((g, "*")) or [
                                v for (gg, _), vs in pool.items() if gg == g for v in vs]
                            s = rng.choice(cand)
                            ok += s >= cut(x["type"])
                        new.append({**x, "s": s})
                    j = judge(new, rule)
                    flag, high, total = flag + j["flag"], high + j["high"], total + 1
                    found += ok > 0
                    marked += j["hits"] > 0
                    shown += ok / len(ids) if ids else 0
            row = {"paper": flag / total, "elevated": high / total, "an_ai_passage_highlighted": found / total,
                   "any_passage_highlighted": marked / total,
                   "ai_passages_highlighted": shown / total}
            out[f"{pool_name}: {dose}"] = row
            if quiet:
                continue
            print(f"  {pool_name:<28} {dose:<28} paper flagged {row['paper']:6.1%} (Elevated {row['elevated']:6.1%})   "
                  f"at least one AI passage highlighted {row['an_ai_passage_highlighted']:6.1%}")
    return out


def paper_rule() -> None:
    """The live paper rule against the highest section band, used before it and with AI_PAPER_RULE=0. The pass marks were written down on 21 December
    2026 before the rule was run on any of these papers; the rule itself was set on the calibration papers only."""
    rule, pmc = RULE, scored("pmc_sections_v2")
    papers = paper_view(pmc)
    res: dict = {"rule": rule.version, "human": {}, "mixed": {}}
    print(f"human papers{'':<34}{'before':>16}{'now':>16}")
    for name, group in (("biomedical", papers), ("arXiv", arxiv_papers())):
        old, new = ({p: judge(c, r) for p, c in group.items()} for r in (None, rule))
        n = len(group)
        marked = {  # the headline asks the reader to look: before for any highlight, now only for an Elevated passage
            "flagged": [sum(j["flag"] for j in x.values()) for x in (old, new)],
            "Elevated": [sum(j["high"] for j in x.values()) for x in (old, new)],
            "flagged, or headline 'passages to check'": [sum(j["flag"] or j["hits"] > 0 for j in old.values()),
                                                        sum(j["flag"] or j["elevated_hits"] > 0 for j in new.values())]}
        res["human"][name] = {"n": n} | marked | {
            "newly_flagged": sum(new[p]["flag"] and not old[p]["flag"] for p in group),
            "no_longer_flagged": sum(old[p]["flag"] and not new[p]["flag"] for p in group)}
        for k, (a, b) in marked.items():
            print(f"  {name + ', ' + k:<44}{a:>6} = {a / n:5.1%}{b:>8} = {b / n:5.1%}   ({wilson(b, n)[0]:.1%}-{wilson(b, n)[1]:.1%}, n={n})")
    evl, arx = scored("eval_v3"), scored("arxiv_v1")
    old, new = (mixed(papers, evl, arx, r, quiet=True) for r in (None, rule))
    print("\nAI passages put into the biomedical papers: share of papers flagged")
    for k in old:
        res["mixed"][k] = [old[k]["paper"], new[k]["paper"]]
        print(f"  {k:<58} {old[k]['paper']:6.1%} -> {new[k]['paper']:6.1%}")
    bio, ax = res["human"]["biomedical"], res["human"]["arXiv"]
    change = lambda dose: [b - a for k, (a, b) in res["mixed"].items() if k.endswith(dose)]  # noqa: E731
    look = bio["flagged, or headline 'passages to check'"]
    res["pass_marks"] = {
        "1. at most 5% of human biomedical papers flagged": bio["flagged"][1] / bio["n"] <= 0.05,
        "2. at most 2 more human arXiv papers flagged": ax["flagged"][1] <= ax["flagged"][0] + 2,
        "3. Elevated papers unchanged": bio["Elevated"][0] == bio["Elevated"][1] and ax["Elevated"][0] == ax["Elevated"][1],
        "4. 10% AI passages: at least 15 points more, all three kinds": min(change(": 10% of passages, scattered")) >= 0.15,
        "5. one whole AI section: at most 1 point less, all three kinds": min(change(": one whole section")) >= -0.01,
        "6. human papers marked in any way: down by a quarter": look[1] <= 0.75 * look[0],
    }
    print()
    for k, ok in res["pass_marks"].items():
        print(f"  {'PASSED' if ok else 'FAILED'}  {k}")
    save("paper", res)


def type_check() -> dict:
    """The type test set holds only passages the detector flags. Rates are given per true type, so they do not depend on
    how many of each the set happens to hold; the last lines show how far a label can be trusted for other mixes."""
    lo, hi = 0.066, 0.568  # TYPE_LIMITS of ai-type-sci-v1-modernbert
    rows = read(AI / "eval" / "type_v1" / SYSTEM / "test.jsonl")
    says = lambda p: "polished" if p <= lo else "written" if p >= hi else "unclear"  # noqa: E731
    out: dict = {"n": len(rows)}
    rate = {}
    for t in ("written", "polished"):
        part = [says(r["p"]) for r in rows if r["truth"] == t]
        rate[t] = {s: part.count(s) / len(part) for s in ("written", "polished", "unclear")}
        out[t] = rate[t] | {"n": len(part)}
        print(f"  truth {t:<9} n={len(part):<6} " + ", ".join(f"called {s} {v:.1%}" for s, v in rate[t].items()))
    for mix in (0.2, 0.5, 0.8):
        w = mix * rate["written"]["written"] / (mix * rate["written"]["written"] + (1 - mix) * rate["polished"]["written"])
        p = (1 - mix) * rate["polished"]["polished"] / ((1 - mix) * rate["polished"]["polished"] + mix * rate["written"]["polished"])
        out[f"mix {mix}"] = {"written_label_right": w, "polished_label_right": p}
        print(f"  if {mix:.0%} of flagged AI text is written: 'written' right {w:.1%}, 'polished' right {p:.1%}")
    return out


# ------------------------------------------------------------------------------------------------------------ leak
def leak() -> None:
    """Independent of the builders: same paper, same text, or shared 8-word runs between the training and test sets."""
    norm = lambda t: re.findall(r"[a-z0-9]+", t.lower())  # noqa: E731
    pid = lambda g: re.sub(r"v\d+$", "", str(g).lower().removeprefix("arxiv:"))  # noqa: E731

    def runs(t: str) -> set[int]:  # a fixed eighth of all 8-word runs, so the sets fit in memory
        w = norm(t)
        return {h for i in range(len(w) - 7) if (h := hash(tuple(w[i:i + 8]))) % 8 == 0}

    train_runs: set[int] = set()
    train_ids, train_text = set(), set()
    for name in ("train", "val"):
        for r in read(TRAIN / f"{name}.jsonl"):
            train_ids.add(pid(r["group"]))
            train_text.add(hash(" ".join(norm(r["text"]))))
            train_runs |= runs(r["text"])
    res = {}
    print(f"training passages: {len(train_text)} different texts, {len(train_ids)} papers")
    for devset in ("arxiv_v1", "eval_v3", "pmc_sections_v2"):
        by: dict[str, list] = defaultdict(list)
        for r in scored(devset):
            mine = runs(r["text"])
            r["overlap"] = len(mine & train_runs) / len(mine) if mine else 0.0
            r["same_paper"] = pid(r.get("group")) in train_ids
            r["same_text"] = hash(" ".join(norm(r["text"]))) in train_text
            by[f"{r['source']} | {r.get('kind') or ('AI' if r['label'] else 'human')}"].append(r)
        for name, rows in sorted(by.items()):
            clean, near = [r for r in rows if r["overlap"] < 0.5], [r for r in rows if r["overlap"] >= 0.5]
            res[f"{devset} | {name}"] = d = {
                "n": len(rows), "same_paper": sum(r["same_paper"] for r in rows), "same_text": sum(r["same_text"] for r in rows),
                "half_shared": len(near), "flagged_all": share(rows), "flagged_clean": share(clean)}
            print(f"  {devset:<16} {name:<26} n={len(rows):<6} same paper {d['same_paper']:<5} same text {d['same_text']:<5} "
                  f"half or more shared {d['half_shared']:<5} flagged {d['flagged_all']['share']:.1%}, without those "
                  + (f"{d['flagged_clean']['share']:.1%}" if clean else "-"))
    save("leak", res)


# ---------------------------------------------------------------------------------------------------------- robust
def typos(text: str, rng: random.Random, rate: float) -> str:
    out = []
    for w in text.split(" "):
        if len(w) > 4 and w.isalpha() and rng.random() < rate:
            i = rng.randrange(1, len(w) - 2)
            w = w[:i] + w[i + 1] + w[i] + w[i + 2:]
        out.append(w)
    return " ".join(out)


def wrap(text: str, rng: random.Random, numbers: bool) -> str:
    """What a bad PDF extraction leaves behind: words split by a hyphen, and line numbers inside the text."""
    out, n = [], rng.randrange(1, 300)
    for i, w in enumerate(text.split()):
        if i and i % 12 == 0:
            n += 1
            if numbers:
                out.append(str(n))
            elif len(w) > 7 and w.isalpha():
                w = w[:4] + "- " + w[4:]
        out.append(w)
    return " ".join(out)


def first_words(text: str, n: int) -> str:
    out: list[str] = []
    for s in sentences(text):
        out.append(s)
        if word_count(" ".join(out)) >= n:
            break
    return " ".join(out)


def robust(per_side: int) -> None:
    import torch

    from backend.services.ai_detection.runners.local import LocalEncoderRunner

    rng = random.Random(5)
    arx, evl, pmc = scored("arxiv_v1"), scored("eval_v3"), scored("pmc_sections_v2")
    long = lambda r: r["words"] >= 150  # noqa: E731
    half = per_side // 2
    human = rng.sample([r for r in pmc if long(r)], half) + rng.sample(
        [r for r in arx if r["kind"] == "human" and long(r)], half)
    ai = rng.sample([r for r in evl if r["source"] in ("gen", "ai_polish") and long(r)], half) + rng.sample(
        [r for r in arx if r["label"] == 1 and r["kind"] in ("written", "polished") and long(r)], half)
    rows = human + ai
    by_type: dict[str, list[str]] = defaultdict(list)
    for r in pmc:
        by_type[r["section_type"]].append(r["text"])
    human_text = [t for v in by_type.values() for t in v]

    def blend(r: dict, keep: float) -> str:
        """Every few sentences replaced by human ones from the same kind of section; ``keep`` of the words stay."""
        ss = sentences(r["text"])
        other = sentences(rng.choice(by_type.get(r["section_type"]) or human_text)) or [""]
        return " ".join(s if rng.random() < keep else other[i % len(other)] for i, s in enumerate(ss))

    look = str.maketrans({"a": "\u0430", "e": "\u0435", "o": "\u043e"})
    conditions = {
        "as is": lambda r: r["text"],
        "first 50 words": lambda r: first_words(r["text"], 50),
        "first 100 words": lambda r: first_words(r["text"], 100),
        "first 150 words": lambda r: first_words(r["text"], 150),
        "typos in 3% of words": lambda r: typos(r["text"], rng, 0.03),
        "typos in 10% of words": lambda r: typos(r["text"], rng, 0.10),
        "citations and numbers in brackets removed": lambda r: re.sub(r"\s*[\[(][^\])]*\d[^\])]*[\])]", "", r["text"]),
        "sentences in random order": lambda r: " ".join(rng.sample(s := sentences(r["text"]), len(s))),
        "PDF noise: words split by hyphens": lambda r: wrap(r["text"], rng, False),
        "PDF noise: line numbers in the text": lambda r: wrap(r["text"], rng, True),
        "all lower case": lambda r: r["text"].lower(),
        "invisible characters inserted": lambda r: re.sub(r"(\w{3})(?=\w)", "\\1\u200b", r["text"]),
        "look-alike letters in 10% of words": lambda r: " ".join(
            w.translate(look) if rng.random() < 0.10 else w for w in r["text"].split(" ")),
        "75% kept, 25% human sentences mixed in": lambda r: blend(r, 0.75),
        "50% kept, 50% human sentences mixed in": lambda r: blend(r, 0.50),
        "25% kept, 75% human sentences mixed in": lambda r: blend(r, 0.25),
    }
    jobs = [(name, r, scoring_view(normalize_whitespace(f(r)))) for name, f in conditions.items() for r in rows]
    jobs.sort(key=lambda j: len(j[2]))
    run, t0 = LocalEncoderRunner(DETECTOR, device="cuda", batch_size=32, max_tokens=TOKENS), time.time()
    with torch.autocast("cuda", dtype=torch.float16):  # about twice as fast; checked against the stored scores below
        got = run.run([j[2] for j in jobs])
    secs = time.time() - t0
    score: dict[str, dict[str, float]] = defaultdict(dict)
    for (name, r, _), g in zip(jobs, got):
        score[name][r["id"]] = fused(g["p_ai"])
    res: dict = {"n": {"human": len(human), "ai": len(ai)}, "conditions": {}}
    print(f"{len(jobs)} texts scored in {secs:.0f}s\n\n== Changed text: AI caught / human flagged ({len(ai)} + {len(human)} passages)")
    for name in conditions:
        d = {}
        for side, part in (("ai", ai), ("human", human)):
            x = [{"id": r["id"], "group": r.get("group"), "flag": score[name][r["id"]] >= cut(r["section_type"])} for r in part]
            base = [score["as is"][r["id"]] >= cut(r["section_type"]) for r in part]
            lost, won = sum(b and not y["flag"] for b, y in zip(base, x)), sum(y["flag"] and not b for b, y in zip(base, x))
            d[side] = share(x) | {"lost": lost, "won": won, "p": mcnemar(lost, won)}
        h, a = (np.array([score[name][r["id"]] for r in part]) for part in (human, ai))
        d["auroc"] = auroc(h, a)
        res["conditions"][name] = d
        print(f"  {name:<44} AI {d['ai']['share']:6.1%} (p={d['ai']['p']:.3f})   human {d['human']['share']:5.1%} "
              f"(p={d['human']['p']:.3f})   AUROC {d['auroc']:.3f}")

    diff = np.array([abs(score["as is"][r["id"]] - r["s"]) for r in rows])
    res["half_precision"] = {"max_diff": float(diff.max()), "flips": int(sum(
        (score["as is"][r["id"]] >= cut(r["section_type"])) != r["flag"] for r in rows))}
    print(f"\nhalf precision against the stored full-precision scores: {res['half_precision']}")
    save("robust", res)


def repeat() -> None:
    from backend.services.ai_detection.runners.local import LocalEncoderRunner

    rng, res = random.Random(6), {}
    pool = scored("arxiv_v1") + scored("eval_v3")
    # mostly passages the model is unsure about: near 0 and 1 any difference would be rounded away
    rows = rng.sample([r for r in pool if 0.02 < r["raw"] < 0.98], 45) + rng.sample(pool, 15)
    run = LocalEncoderRunner(DETECTOR, device="cpu", threads=6, max_tokens=TOKENS)
    got = run.run([scoring_view(normalize_whitespace(r["text"])) for r in rows])
    diff = np.array([abs(g["p_ai"] - r["raw"]) for g, r in zip(got, rows)])
    flips = sum((fused(g["p_ai"]) >= cut(r["section_type"])) != r["flag"] for g, r in zip(got, rows))
    res["repeat"] = {"n": len(rows), "max_diff": float(diff.max()), "median_diff": float(np.median(diff)), "flips": int(flips)}
    print("== CPU now, against the scores stored from the graphics card:", res["repeat"])
    sample = rng.sample(scored("pmc_sections_v2"), 3000)
    size = np.array([len(e) for e in run._tok([scoring_view(r["text"]) for r in sample], add_special_tokens=False)["input_ids"]])
    unread = np.maximum(0, size - (TOKENS - 2))
    res["truncation"] = {"n": len(sample), "passages_cut": float((size > TOKENS - 2).mean()), "tokens_unread": float(unread.sum() / size.sum()),
                         "unread_when_cut": float((unread[size > TOKENS - 2] / size[size > TOKENS - 2]).mean())}
    print(f"== The model reads at most {TOKENS} tokens of a passage:", res["truncation"])
    save("repeat", res)


def save(name: str, res: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(f"\nsaved {OUT / f'{name}.json'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("part", choices=("stats", "leak", "robust", "repeat", "paper"))
    ap.add_argument("--per-side", type=int, default=200, help="robust: human and AI passages, this many of each")
    args = ap.parse_args()
    {"stats": stats, "leak": leak, "repeat": repeat, "paper": paper_rule, "robust": lambda: robust(args.per_side)}[args.part]()
