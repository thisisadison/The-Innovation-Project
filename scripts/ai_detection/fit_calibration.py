"""Stage 5: fit the fusion model, set paper-level thresholds, evaluate on held-out papers, save a versioned baseline.

    python scripts/ai_detection/fit_calibration.py                 # compare variants, report, write baseline JSON
    python scripts/ai_detection/fit_calibration.py --install       # ... and make it the active baseline in the DB

Needs, scored with run_eval.py (stylometry + fakespot; binoculars optional on the ``bino`` subset):
  * eval_v1          (build_eval_set.py)     one chunk per section per paper + the AI datasets - fits the fusion
  * pmc_sections_v1  (build_section_set.py)  every chunk of every PMC paper - sets the thresholds

Why paper level: the pipeline bands a *section* by the word-weighted mean of its chunk scores and an *article* by its
highest section band. Chunk-level 5% / 1% would therefore not mean 5% / 1% of human papers flagged. Here the thresholds
are chosen so that, on human papers, **at most 5% of papers get a Moderate-or-higher band and at most 1% get Elevated**.

Steps
  1. Fusion variants, fitted on the eval_v1 *fit* split (chunk level): encoder / + stylometry / + Binoculars.
  2. Section scores for every PMC paper, computed exactly as the pipeline does.
  3. Thresholds per section type at a common per-section quantile q, with q searched so the paper-level false-positive
     rate on the fit + calib papers meets the target (Moderate 5%, Elevated 1%). Section types with fewer than
     ``MIN_SECTIONS`` sections use the pooled thresholds. The fit papers are usable here because the fusion only
     saw one chunk per section of them; a fit-vs-calib check is printed to show they score alike.
  4. Held-out *test* papers: paper-level FPR with Clopper-Pearson 95% upper bounds; section-level FPR by type;
     non-native vs native-English affiliations (Fisher exact); disciplines; share of human chunks highlighted.
  5. Recall on held-out AI texts, each treated as a one-chunk section of its type (the AI datasets are passages,
     not papers); leave-one-generator-out with refit and recalibration; reliability table.
  6. Baseline JSON in backend/services/ai_detection/baselines/<version>.json (numbers only, no text) and, with
     --install, rows in aid_baselines.

For our own encoder (trained on the fit papers) run it as build_calib_set.py says: --encoder sci-v2 --cal-splits calib,
so that the fusion and the thresholds only use papers the encoder has never seen. Add --body-humans
data/ai_detection/devsets/arxiv_calib_v1.jsonl (eval_arxiv.py build) so that sections without a standard heading are not
judged by a cut-off set on PMC papers alone: maths-heavy paragraphs were flagged too often by that.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.evaluation import auroc, clopper_pearson_upper  # noqa: E402
from backend.services.ai_detection.scoring import fusion  # noqa: E402
from backend.services.ai_detection.textutils import SCORING_INPUT_VERSION  # noqa: E402

STYLO = ["stylometry.sent_len_cv", "stylometry.sent_len_mean", "stylometry.mattr", "stylometry.mtld",
         "stylometry.marker_rate"]
VARIANTS = {
    "encoder": ["encoder.p_ai"],
    "encoder+stylometry": ["encoder.p_ai"] + STYLO,
    "encoder+stylometry+binoculars": ["encoder.p_ai"] + STYLO + ["binoculars.binoculars"],
    "encoder+binoculars": ["encoder.p_ai", "binoculars.binoculars"],
    "encoder+rules": ["encoder.p_ai", "rules.logit"],  # writing-habit rules at the fixed weight chosen by fit_style.py
}
MIN_SECTIONS = 150
TARGETS = {"moderate": 0.05, "elevated": 0.01}
DEVSETS = PROJECT_ROOT / "data" / "ai_detection" / "devsets"
EVAL_DIR = PROJECT_ROOT / "data" / "ai_detection" / "eval"


# --------------------------------------------------------------------------------------------------------- loading
def load(dev: Path, cache_dir: Path, encoder: str = "fakespot") -> list[dict]:
    rows = [json.loads(line) for line in dev.read_text(encoding="utf-8").splitlines() if line.strip()]
    caches = {}
    for system, prefix in (("stylometry", "stylometry"), (encoder, "encoder"), ("binoculars", "binoculars"),
                           ("rules", "rules")):
        path = cache_dir / f"{system}.jsonl"
        caches[prefix] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    try:
                        r = json.loads(line)
                    except json.JSONDecodeError:
                        continue  # half-written line from a stopped scoring run
                    caches[prefix][r["id"]] = r
    for r in rows:
        raw: dict = {}
        for prefix, cache in caches.items():
            c = cache.get(r["id"])
            if not c:
                continue
            if prefix == "stylometry" and c.get("score") is None:
                continue  # under 3 sentences: stylometry abstains
            for k, v in (c.get("features") or {}).items():
                raw[f"{prefix}.{k}"] = v
        r["raw"] = raw
    return rows


def has(r: dict, names: list[str]) -> bool:
    return all(r["raw"].get(n) is not None for n in names)


def fit_fusion(rows: list[dict], feats: list[str], l2: float) -> fusion.FusionModel:
    """As fusion.fit, but the rules keep their fixed weight: the generators here are ones the encoder knows, so a free
    fit would give the rules almost nothing, and their purpose is the models it does not know."""
    raws, labels = [r["raw"] for r in rows], [r["label"] for r in rows]
    if "rules.logit" not in feats:
        return fusion.fit(raws, labels, feats, l2=l2)
    w = json.loads((EVAL_DIR / "style" / "weight.json").read_text(encoding="utf-8"))["weight"]
    both = [{"sum": x[0] + w * x[1]} for x in (fusion.feature_vector(r, feats) for r in raws)]
    m = fusion.fit(both, labels, ["sum"], l2=l2)
    c = m.coef[0] / m.sds[0]
    return fusion.FusionModel(features=list(feats), means=[0.0, 0.0], sds=[1.0, 1.0], coef=[c, w * c],
                              intercept=m.intercept - c * m.means[0])


# ------------------------------------------------------------------------------------------------------ statistics
def fisher_two_sided(a: int, b: int, c: int, d: int) -> float:
    """Fisher exact test p-value for the 2x2 table [[a, b], [c, d]]."""
    n1, n2, k = a + b, c + d, a + c
    total = n1 + n2

    def pmf(x: int) -> float:
        return math.comb(n1, x) * math.comb(n2, k - x) / math.comb(total, k)

    p_obs = pmf(a)
    lo, hi = max(0, k - n2), min(k, n1)
    return min(1.0, sum(pmf(x) for x in range(lo, hi + 1) if pmf(x) <= p_obs * (1 + 1e-9)))


def cut(sorted_vals: list[float], q: float) -> float:
    """Threshold flagging (score >= t, as the pipeline does) at most floor(q * n) of these human scores."""
    n = len(sorted_vals)
    allowed = math.floor(q * n)
    if allowed <= 0:
        return sorted_vals[-1] + 1e-6
    if allowed >= n:
        return sorted_vals[0]
    lo, hi = sorted_vals[n - 1 - allowed], sorted_vals[n - allowed]
    return (lo + hi) / 2 if hi > lo else hi + 1e-9


def fmt(k: int, n: int) -> str:
    return f"{k}/{n} = {k / n:.1%}" if n else "-"


# -------------------------------------------------------------------------------------------- section/paper scores
def section_scores(sec_rows: list[dict], model: fusion.FusionModel) -> list[dict]:
    """Word-weighted mean of chunk fused scores per section, as the pipeline computes it."""
    acc: dict[str, dict] = {}
    for r in sec_rows:
        s = model.predict(r["raw"])
        if s is None:
            continue
        s = round(s, 4)
        a = acc.setdefault(r["section_key"], {
            "paper": r["paper"], "section_type": r["section_type"], "split": r["split"],
            "discipline": r["discipline"], "non_native": r["non_native"], "num": 0.0, "den": 0, "chunks": []})
        a["num"] += s * r["words"]
        a["den"] += r["words"]
        a["chunks"].append(s)
    out = []
    for a in acc.values():
        a["score"] = round(a.pop("num") / a.pop("den"), 4)
        out.append(a)
    return out


def thresholds_at(sections: list[dict], q: float) -> dict[str, float]:
    by_type: dict[str, list[float]] = defaultdict(list)
    for s in sections:
        by_type[s["section_type"]].append(s["score"])
    th = {"all": cut(sorted(s["score"] for s in sections), q)}
    for t, vals in by_type.items():
        if len(vals) >= MIN_SECTIONS:
            th[t] = cut(sorted(vals), q)
    return th


def thr(th: dict[str, float], section_type: str) -> float:
    return th.get(section_type, th["all"])


def papers_flagged(sections: list[dict], th: dict[str, float]) -> tuple[int, int, set]:
    papers: dict[str, bool] = {}
    for s in sections:
        papers[s["paper"]] = papers.get(s["paper"], False) or s["score"] >= thr(th, s["section_type"])
    flagged = {p for p, f in papers.items() if f}
    return len(flagged), len(papers), flagged


def calibrate(sections: list[dict]) -> tuple[dict[str, dict], dict[str, float]]:
    """Per level: the largest common section quantile q whose paper-level FPR stays within the target."""
    out: dict[str, dict] = {}
    qs: dict[str, float] = {}
    for level, target in TARGETS.items():
        lo, hi = 0.0, target
        for _ in range(40):
            mid = (lo + hi) / 2
            k, n, _ = papers_flagged(sections, thresholds_at(sections, mid))
            if k / n <= target:
                lo = mid
            else:
                hi = mid
        qs[level] = lo
        for t, v in thresholds_at(sections, lo).items():
            out.setdefault(t, {})[level] = v
    for t in out:  # elevated must never sit below moderate
        out[t]["elevated"] = max(out[t]["elevated"], out[t]["moderate"])
    return out, qs


def level_th(th: dict[str, dict], level: str) -> dict[str, float]:
    return {t: v[level] for t, v in th.items()}


def chunk_recall(rows: list[dict], scores: dict, th: dict[str, dict], level: str) -> tuple[int, int]:
    lt = level_th(th, level)
    k = sum(scores[r["id"]] >= thr(lt, r["section_type"]) for r in rows)
    return k, len(rows)


# ------------------------------------------------------------------------------------------------------------ main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dev", type=Path, default=DEVSETS / "eval_v1.jsonl")
    ap.add_argument("--sections", type=Path, default=DEVSETS / "pmc_sections_v1.jsonl")
    ap.add_argument("--variant", default="encoder+stylometry", choices=list(VARIANTS))
    ap.add_argument("--encoder", default="fakespot", help="run_eval.py system name of the encoder (e.g. sci-v1)")
    ap.add_argument("--cal-splits", default="fit,calib",
                    help="Papers that set the thresholds. Use 'calib' for an encoder trained on the fit papers")
    ap.add_argument("--body-humans", type=Path, default=None,
                    help="Human passages from other fields (arXiv): the 'all' cut-off, used for sections without a "
                         "standard heading, is raised until it flags no more of these than the section quantile allows")
    ap.add_argument("--l2", type=float, default=1.0)
    ap.add_argument("--version", default=f"pmc-{date.today():%Y%m%d}")
    ap.add_argument("--no-write", action="store_true", help="Only report; do not save a baseline")
    ap.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "backend" / "services" / "ai_detection" / "baselines",
                    help="The dashboard uses the newest file in the default folder: keep a candidate's baseline elsewhere")
    ap.add_argument("--install", action="store_true", help="Write the baseline into aid_baselines (active)")
    ap.add_argument("--db", type=Path, default=None)
    ap.add_argument("--scores", type=Path, default=EVAL_DIR, help="Folder with the score files of run_eval.py, one folder per set")
    args = ap.parse_args()
    rows = load(args.dev, args.scores / args.dev.stem, args.encoder)
    sec_rows = load(args.sections, args.scores / args.sections.stem, args.encoder)
    cal_splits = tuple(args.cal_splits.split(","))
    if cal_splits == ("calib",):  # the fit papers trained the encoder: leave them out completely
        sec_rows = [r for r in sec_rows if r["split"] != "fit"]
    report: dict = {"version": args.version, "variant": args.variant, "calibration_level": "paper",
                    "targets": TARGETS, "variants": {}}

    fit_rows = [r for r in rows if r["split"] == "fit"]
    test_rows = [r for r in rows if r["split"] == "test" and r["source"] != "apt_eval"]

    # 1. Variant comparison (chunk level, same Binoculars-subset rows for every variant)
    print("== fusion variants (chunk AUROC on test)")
    bino_test = [r for r in test_rows if has(r, VARIANTS["encoder+stylometry+binoculars"])]
    for name, feats in VARIANTS.items():
        fr = [r for r in fit_rows if has(r, feats)]
        if len(fr) < 50 or len({r["label"] for r in fr}) < 2:
            print(f"  {name:<32} not enough scored rows ({len(fr)})")
            continue
        m = fit_fusion(fr, feats, args.l2)
        full = [r for r in test_rows if has(r, feats)]
        a_full = auroc([r["label"] for r in full], [m.predict(r["raw"]) for r in full])
        a_bino = auroc([r["label"] for r in bino_test], [m.predict(r["raw"]) for r in bino_test]) if bino_test else None
        report["variants"][name] = {"fit_n": len(fr), "test_n": len(full), "auroc_test": a_full,
                                    "auroc_bino_subset": a_bino, "coef": dict(zip(feats, m.coef))}
        print(f"  {name:<32} fit n={len(fr):<6} test AUROC {a_full:.4f} (n={len(full)})"
              + (f" | on Binoculars subset {a_bino:.4f} (n={len(bino_test)})" if a_bino else ""))

    # 2. Chosen variant
    feats = VARIANTS[args.variant]
    usable = [r for r in rows if has(r, feats)]
    fr = [r for r in usable if r["split"] == "fit"]
    model = fit_fusion(fr, feats, args.l2)
    scores = {r["id"]: model.predict(r["raw"]) for r in usable}
    report["coef"] = dict(zip(feats, model.coef))
    print(f"\n== chosen: {args.variant}; coefficients (standardised): "
          + ", ".join(f"{k.split('.')[-1]}={v:+.2f}" for k, v in report["coef"].items()))

    sections = section_scores(sec_rows, model)
    missing = sum(1 for r in sec_rows if not has(r, feats))
    cal = [s for s in sections if s["split"] in cal_splits]
    test = [s for s in sections if s["split"] == "test"]
    both = {s["split"] for s in cal} == {"fit", "calib"}
    a_leak = auroc([1 if s["split"] == "fit" else 0 for s in cal], [s["score"] for s in cal]) if both else None
    print(f"   {len(sec_rows)} PMC chunks ({missing} unscorable), {len(sections)} sections, "
          f"{len({s['paper'] for s in sections})} papers")
    if both:
        print(f"   fit-vs-calib papers, section scores: AUROC {a_leak:.3f} (0.5 = the fit papers score like unseen ones)")
    report["fit_vs_calib_auroc"] = a_leak

    # 3. Paper-level calibration
    th, qs = calibrate(cal)
    if args.body_humans:
        other = load(args.body_humans, args.scores / args.body_humans.stem, args.encoder)
        vals = sorted(round(model.predict(r["raw"]), 4) for r in other if has(r, feats))
        for level in TARGETS:
            t = cut(vals, qs[level])
            print(f"   'all' cut-off, {level}: PMC sections {th['all'][level]:.4f}, "
                  f"{args.body_humans.stem} ({len(vals)} passages) {t:.4f} -> the higher one")
            th["all"][level] = max(th["all"][level], t)
        report["body_humans"] = {"set": args.body_humans.stem, "n": len(vals)}
    report["thresholds"] = th
    report["section_quantile"] = qs
    k_m, n_cal, _ = papers_flagged(cal, level_th(th, "moderate"))
    k_e, _, _ = papers_flagged(cal, level_th(th, "elevated"))
    print(f"\n== thresholds ({args.cal_splits} papers, n={n_cal}): per-section quantile Moderate {qs['moderate']:.4f}, "
          f"Elevated {qs['elevated']:.4f}; papers flagged {fmt(k_m, n_cal)} / {fmt(k_e, n_cal)}")
    n_type: dict[str, int] = defaultdict(int)
    for s in cal:
        n_type[s["section_type"]] += 1
    for t, v in sorted(th.items()):
        print(f"  {t:<18} Moderate {v['moderate']:.3f}  Elevated {v['elevated']:.3f}  (sections n={n_type.get(t, len(cal))})")

    # 4. Held-out test papers
    print("\n== test papers (held out): share of human papers given each band (target 5% / 1%; CP = 95% upper bound)")
    report["test"] = {}
    for level in TARGETS:
        k, n, _ = papers_flagged(test, level_th(th, level))
        report["test"][f"paper_{level}"] = {"fp": k, "n": n, "fpr": k / n, "cp_upper": clopper_pearson_upper(k, n)}
        print(f"  {level:<9} {fmt(k, n):<16} (≤{clopper_pearson_upper(k, n):.1%})")
    print("  by section type (share of human sections at Moderate / Elevated):")
    report["test"]["sections"] = {}
    for t in sorted({s["section_type"] for s in test}):
        ss = [s for s in test if s["section_type"] == t]
        m_ = sum(s["score"] >= thr(level_th(th, "moderate"), t) for s in ss)
        e_ = sum(s["score"] >= thr(level_th(th, "elevated"), t) for s in ss)
        report["test"]["sections"][t] = {"n": len(ss), "moderate": m_ / len(ss), "elevated": e_ / len(ss)}
        print(f"    {t:<18} n={len(ss):<5} {m_ / len(ss):6.1%} / {e_ / len(ss):6.1%}")
    hi_m = sum(c >= thr(level_th(th, "moderate"), s["section_type"]) for s in test for c in s["chunks"])
    hi_e = sum(c >= thr(level_th(th, "elevated"), s["section_type"]) for s in test for c in s["chunks"])
    n_ch = sum(len(s["chunks"]) for s in test)
    report["test"]["chunks_highlighted"] = {"n": n_ch, "moderate": hi_m / n_ch, "elevated": hi_e / n_ch}
    print(f"  human chunks highlighted (chunk-level band): {hi_m / n_ch:.1%} Moderate+, {hi_e / n_ch:.1%} Elevated")

    print("\n== test papers by affiliation (paper-level)")
    report["non_native"] = {}
    for level in TARGETS:
        _, _, flagged = papers_flagged(test, level_th(th, level))
        nn = {s["paper"] for s in test if s["non_native"] is True}
        na = {s["paper"] for s in test if s["non_native"] is False}
        a, c = len(nn & flagged), len(na & flagged)
        p = fisher_two_sided(a, len(nn) - a, c, len(na) - c) if nn and na else None
        report["non_native"][level] = {"non_native": [a, len(nn)], "native": [c, len(na)], "fisher_p": p}
        print(f"  {level:<9} non-native {fmt(a, len(nn)):<16} native-English {fmt(c, len(na)):<16} Fisher p = {p:.3f}")

    print("\n== test papers by discipline (Moderate / Elevated)")
    report["discipline"] = {}
    for d in sorted({s["discipline"] for s in test}):
        ss = [s for s in test if s["discipline"] == d]
        k, n, _ = papers_flagged(ss, level_th(th, "moderate"))
        k2, _, _ = papers_flagged(ss, level_th(th, "elevated"))
        report["discipline"][d] = {"n": n, "moderate": k / n, "elevated": k2 / n}
        print(f"  {d:<26} n={n:<4} {k / n:6.1%} / {k2 / n:6.1%}")

    # 5. Recall on held-out AI passages (one-chunk sections)
    print("\n== AI passages flagged (each as a one-chunk section of its type; Moderate / Elevated)")
    report["recall"] = {}
    ai_test = [r for r in usable if r["split"] == "test" and r["label"] == 1]
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in ai_test:
        groups[f"{r['source']} (all)"].append(r)
        groups[f"{r['source']} | {r['generator']}"].append(r)
        if r.get("polish_degree"):
            groups[f"{r['source']} | degree {r['polish_degree']}"].append(r)
    for key in sorted(groups):
        rs = groups[key]
        m_, n = chunk_recall(rs, scores, th, "moderate")
        e_, _ = chunk_recall(rs, scores, th, "elevated")
        report["recall"][key] = {"n": n, "moderate": m_ / n, "elevated": e_ / n}
        print(f"  {key:<44} n={n:<5} {m_ / n:6.1%} / {e_ / n:6.1%}")
    report["other_human"] = {}
    for src in ("ai_polish_human", "ai_ga", "apt_eval"):
        hs = [r for r in usable if r["split"] == "test" and r["source"] == src and r["label"] == 0]
        if hs:
            k, n = chunk_recall(hs, scores, th, "moderate")
            k2, _ = chunk_recall(hs, scores, th, "elevated")
            report["other_human"][src] = {"n": n, "moderate": k / n, "elevated": k2 / n}
            print(f"  [human] {src:<36} n={n:<5} {k / n:6.1%} / {k2 / n:6.1%}  (false positives)")

    print("\n== leave-one-generator-out (refit without it, recalibrate on papers, score the held-out generator)")
    report["logo"] = {}
    gens = sorted({r["generator"] for r in usable if r["label"] == 1 and r["split"] == "fit"
                   and r["source"] in ("ai_polish", "ai_ga", "gen")})
    for g in gens:
        fr_g = [r for r in fr if r["generator"] != g]
        m_g = fit_fusion(fr_g, feats, args.l2)
        sc_g = {r["id"]: m_g.predict(r["raw"]) for r in usable}
        th_g, _ = calibrate([s for s in section_scores(sec_rows, m_g) if s["split"] in cal_splits])
        held = [r for r in ai_test if r["generator"] == g]
        mm, n = chunk_recall(held, sc_g, th_g, "moderate")
        ee, _ = chunk_recall(held, sc_g, th_g, "elevated")
        seen_m, _ = chunk_recall(held, scores, th, "moderate")
        seen_e, _ = chunk_recall(held, scores, th, "elevated")
        report["logo"][g] = {"n": n, "moderate": mm / n, "elevated": ee / n,
                             "moderate_seen": seen_m / n, "elevated_seen": seen_e / n}
        print(f"  {g:<12} n={n:<4} held out {mm / n:6.1%} / {ee / n:6.1%}   seen {seen_m / n:6.1%} / {seen_e / n:6.1%}")

    cal_rows = [r for r in usable if r["split"] == "test" and r["source"] in ("pmc", "ai_polish", "ai_polish_human", "ai_ga")]
    bins = defaultdict(lambda: [0, 0, 0.0])
    for r in cal_rows:
        s = scores[r["id"]]
        b = min(9, int(s * 10))
        bins[b][0] += 1
        bins[b][1] += r["label"]
        bins[b][2] += s
    report["reliability"] = {f"{b / 10:.1f}-{(b + 1) / 10:.1f}": {"n": v[0], "mean_pred": v[2] / v[0], "frac_ai": v[1] / v[0]}
                             for b, v in sorted(bins.items())}
    print("\n== reliability (test chunks; class-balanced fit, so read as a ranking more than a probability)")
    for k, v in report["reliability"].items():
        print(f"  {k}  n={v['n']:<5} predicted {v['mean_pred']:.2f}  observed AI share {v['frac_ai']:.2f}")

    # 6. Baseline
    from scripts.ai_detection.run_eval import SYSTEMS, build_detector  # noqa: E402  (versions only, no model load)

    det_versions = {}
    for feat in feats:
        det = feat.split(".")[0]
        if det == "encoder":
            det_versions["encoder"] = SYSTEMS[args.encoder][1]["encoder_model"]
        elif det == "binoculars":
            det_versions["binoculars"] = build_detector("binoculars").version
        elif det == "stylometry":
            det_versions["stylometry"] = "stylometry-v1"
        elif det == "rules":
            det_versions["rules"] = json.loads((EVAL_DIR / "style" / "style_rules.json").read_text(encoding="utf-8"))["version"]
    det_versions["input"] = SCORING_INPUT_VERSION  # scores came from run_eval.py, which scores scoring_view(text)
    model.detectors = det_versions
    model.version = args.version
    priors: dict[str, dict] = defaultdict(dict)
    fit_h = [r for r in usable if r["split"] == "fit" and r["source"] == "pmc"]
    for sec in ["all"] + sorted(th):
        rs = fit_h if sec == "all" else [r for r in fit_h if r["section_type"] == sec]
        for f in ("sent_len_cv", "marker_rate", "mattr", "mtld", "sent_len_mean"):
            vals = [r["raw"][f"stylometry.{f}"] for r in rs if r["raw"].get(f"stylometry.{f}") is not None]
            if len(vals) >= 30:
                mu = sum(vals) / len(vals)
                sd = (sum((v - mu) ** 2 for v in vals) / (len(vals) - 1)) ** 0.5
                priors[sec][f] = {"mean": round(mu, 4), "sd": round(sd, 4)}
    baseline_rows = []
    for sec, t in sorted(th.items()):
        baseline_rows.append({
            "version": args.version, "discipline": "all", "section_type": sec, "n_docs": n_cal,
            "n_chunks": n_type.get(sec, len(cal)),
            "thresholds": {"moderate": round(t["moderate"], 6), "elevated": round(t["elevated"], 6),
                           "level": "paper", "target_paper_fpr": TARGETS, "section_quantile": qs,
                           "test_paper_fpr": {lvl: report["test"][f"paper_{lvl}"] for lvl in TARGETS},
                           "test_section_fpr": report["test"]["sections"].get(sec)},
            "stats": {"fusion": model.to_dict(), "stylometry": priors.get(sec) or priors["all"]},
        })
    if args.no_write:
        print("\n(--no-write: baseline not saved)")
        return
    out_json = args.out_dir / f"{args.version}.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({"version": args.version, "rows": baseline_rows}, indent=1), encoding="utf-8")
    rep_path = args.scores / args.dev.stem / f"calibration_{args.version}.json"
    rep_path.write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    print(f"\nbaseline: {out_json}\nreport:   {rep_path}")
    if args.install:
        from backend.db.database import DEFAULT_DB_PATH
        from backend.services.ai_detection.repository import save_baseline

        save_baseline(baseline_rows, db_path=args.db or DEFAULT_DB_PATH)
        print(f"installed as active baseline {args.version}")


if __name__ == "__main__":
    main()
