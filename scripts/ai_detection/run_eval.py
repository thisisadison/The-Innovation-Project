"""Score a labelled dev set with each detector and report AUROC / TPR at fixed FPR.

    python scripts/ai_detection/run_eval.py --systems stylometry,fakespot,e5-lora,openai-roberta,binoculars
    python scripts/ai_detection/run_eval.py --report-only          # re-print from cached scores

Scores are cached per system in data/ai_detection/eval/<devset>/<system>.jsonl, so a slow run (Binoculars is
~2-3 s per abstract on the laptop) can be stopped and resumed. The dev set comes from build_dev_set.py.

Labels: 1 = AI, 0 = human. Every system's score is "higher = more AI-like". Metrics:
  * AUROC with a 95% bootstrap CI that resamples papers (keeps the human/AI pair of a paper together);
  * TPR at 5% and 1% FPR, the thresholds the triage bands will be set at (stage 5), with the Clopper-Pearson upper
    bound on the FPR actually achieved, because 200 human texts can't pin down 1% precisely;
  * AUROC per generator (all human texts vs that generator's texts);
  * "fused-mean": the plain mean of the systems in --fuse, i.e. what the pipeline does before stage 5's fitted fusion.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.detectors.base import DetectorContext  # noqa: E402
from backend.services.ai_detection.textutils import scoring_view  # noqa: E402
from backend.services.ai_detection.evaluation import (  # noqa: E402
    auroc, bootstrap_auroc_ci, operating_point,
)
from backend.services.ai_detection.settings import load_settings  # noqa: E402

# name -> (detector kind, settings overrides). Model ids resolve to models/<name> first, then the HF cache/hub.
SYSTEMS: dict[str, tuple[str, dict]] = {
    "stylometry": ("stylometry", {}),
    "fakespot": ("encoder", {"encoder_model": "fakespot-ai/roberta-base-ai-text-detection-v1", "encoder_ai_label": ""}),
    "sci-v1": ("encoder", {"encoder_model": "ai-detector-sci-v1-modernbert", "encoder_ai_label": ""}),
    "sci-v2": ("encoder", {"encoder_model": "ai-detector-sci-v2-modernbert", "encoder_ai_label": ""}),
    "sci-l1": ("encoder", {"encoder_model": "ai-detector-sci-v3-full-modernbert", "encoder_ai_label": ""}),  # its name in training
    "e5-lora": ("encoder", {"encoder_model": "MayZhou/e5-small-lora-ai-generated-detector",
                            "encoder_ai_label": "LABEL_1"}),
    "openai-roberta": ("encoder", {"encoder_model": "openai-community/roberta-base-openai-detector",
                                   "encoder_ai_label": ""}),
    "binoculars": ("binoculars", {}),  # uses the active profile's pair (AI_PROFILE / AI_BINOCULARS_*)
}
# Candidates from model_watch.py: models/ai-detector-sci-v3-modernbert is "sci-v3".
for _folder in (Path(__file__).resolve().parents[2] / "models").glob("ai-detector-sci-*-modernbert"):
    SYSTEMS.setdefault(_folder.name.removeprefix("ai-detector-").removesuffix("-modernbert"),
                       ("encoder", {"encoder_model": _folder.name, "encoder_ai_label": ""}))
FUSE_DEFAULT = "stylometry,fakespot,binoculars"


def build_detector(name: str):
    kind, overrides = SYSTEMS[name]
    settings = dataclasses.replace(load_settings(), detectors=(kind,), encoder_int8=False, **overrides)
    from backend.services.ai_detection.detectors.registry import _build

    det = _build(kind, settings)
    ok, reason = det.availability()
    if not ok:
        raise SystemExit(f"{name}: unavailable ({reason})")
    return det


def load_cache(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue  # half-written last line from a stopped run: that chunk is simply rescored
            out[r["id"]] = r
    return out


def score_system(name: str, rows: list[dict], cache_path: Path, batch: int) -> None:
    done = load_cache(cache_path)
    todo = [r for r in rows if r["id"] not in done]
    if not todo:
        print(f"{name}: all {len(rows)} cached")
        return
    det = build_detector(name)
    ctx = DetectorContext(section_type="abstract")
    print(f"{name}: scoring {len(todo)} texts ({len(done)} cached)", flush=True)
    t0 = time.perf_counter()
    with cache_path.open("a", encoding="utf-8") as fh:
        for i in range(0, len(todo), batch):
            part = todo[i : i + batch]
            t = time.perf_counter()
            results = det.score([scoring_view(r["text"]) for r in part], ctx)
            per = (time.perf_counter() - t) / len(part)
            for r, res in zip(part, results):
                feats = {k: v for k, v in res.features.items() if isinstance(v, (int, float))}
                fh.write(json.dumps({"id": r["id"], "score": res.score, "features": feats, "sec": round(per, 3)}) + "\n")
            fh.flush()
            n = i + len(part)
            if n % max(batch, 20) < batch or n == len(todo):
                el = time.perf_counter() - t0
                print(f"  {n}/{len(todo)}  {el:.0f}s elapsed, ~{el / n * (len(todo) - n):.0f}s left", flush=True)


def metrics(rows: list[dict], scores: dict[str, float | None]) -> dict:
    keep = [r for r in rows if scores.get(r["id"]) is not None]
    labels = [r["label"] for r in keep]
    vals = [scores[r["id"]] for r in keep]
    groups = [r.get("paper_id") or r.get("group") or r["id"] for r in keep]
    lo, hi = bootstrap_auroc_ci(labels, vals, groups)
    out = {
        "n": len(keep), "skipped": len(rows) - len(keep),
        "auroc": round(auroc(labels, vals) or 0, 4), "auroc_ci95": [lo, hi],
        "at_5pct_fpr": dataclasses.asdict(operating_point(labels, vals, 0.05)),
        "at_1pct_fpr": dataclasses.asdict(operating_point(labels, vals, 0.01)),
        "per_generator": {},
    }
    human = [(0, v) for r, v in zip(keep, vals) if r["label"] == 0]
    for g in sorted({r["generator"] for r in keep if r["label"] == 1}):
        ai = [(1, v) for r, v in zip(keep, vals) if r["generator"] == g]
        pairs = human + ai
        out["per_generator"][g] = round(auroc([p[0] for p in pairs], [p[1] for p in pairs]) or 0, 4)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dev", type=Path,
                    default=PROJECT_ROOT / "data" / "ai_detection" / "devsets" / "m4_arxiv_dev.jsonl")
    ap.add_argument("--systems", default="stylometry,fakespot,e5-lora,openai-roberta,binoculars")
    ap.add_argument("--fuse", default=FUSE_DEFAULT, help="Systems averaged into 'fused-mean' (if all are scored)")
    ap.add_argument("--limit", type=int, default=0, help="Only the first N rows (smoke test)")
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--no-report", action="store_true", help="Only score (large sets are analysed by fit_calibration.py)")
    ap.add_argument("--subset-field", default="", help="Score only rows where this field is true, e.g. 'bino'")
    ap.add_argument("--splits", default="", help="Score only these splits, e.g. 'calib,test'")
    ap.add_argument("--out-dir", type=Path, default=None)
    args = ap.parse_args()

    rows = [json.loads(line) for line in args.dev.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.limit:
        rows = rows[: args.limit]
    out_dir = args.out_dir or PROJECT_ROOT / "data" / "ai_detection" / "eval" / args.dev.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    systems = [s.strip() for s in args.systems.split(",") if s.strip()]
    unknown = [s for s in systems if s not in SYSTEMS]
    if unknown:
        raise SystemExit(f"unknown systems {unknown}; choose from {list(SYSTEMS)}")

    if not args.report_only:
        for name in systems:
            todo = [r for r in rows if r.get(args.subset_field)] if args.subset_field else rows
            if args.splits:
                todo = [r for r in todo if r.get("split") in args.splits.split(",")]
            score_system(name, todo, out_dir / f"{name}.jsonl", args.batch)
    if args.no_report:
        return

    all_scores: dict[str, dict[str, float | None]] = {}
    secs: dict[str, float] = {}
    for name in SYSTEMS:
        cache = load_cache(out_dir / f"{name}.jsonl")
        if cache and all(r["id"] in cache for r in rows):
            all_scores[name] = {k: v["score"] for k, v in cache.items()}
            secs[name] = sum(cache[r["id"]].get("sec", 0) for r in rows) / len(rows)
    fuse = [s.strip() for s in args.fuse.split(",") if s.strip()]
    if fuse and all(f in all_scores for f in fuse):
        fused = {}
        for r in rows:
            vals = [all_scores[f][r["id"]] for f in fuse if all_scores[f].get(r["id"]) is not None]
            fused[r["id"]] = sum(vals) / len(vals) if vals else None
        all_scores["fused-mean"] = fused

    report = {"devset": str(args.dev.name), "n_rows": len(rows), "fused": fuse, "systems": {}}
    print(f"\n{'system':<16}{'AUROC':>7}  {'95% CI':<15}{'TPR@5%':>7}{'TPR@1%':>8}{'FPR95ub@1%':>11}{'s/text':>8}  "
          "per-generator AUROC")
    for name, scores in all_scores.items():
        m = metrics(rows, scores)
        m["sec_per_text"] = round(secs.get(name, 0.0), 3)
        report["systems"][name] = m
        ci = f"[{m['auroc_ci95'][0]}, {m['auroc_ci95'][1]}]"
        gens = "  ".join(f"{g}={a:.3f}" for g, a in m["per_generator"].items())
        print(f"{name:<16}{m['auroc']:>7.3f}  {ci:<15}{m['at_5pct_fpr']['tpr']:>7.2f}{m['at_1pct_fpr']['tpr']:>8.2f}"
              f"{m['at_1pct_fpr']['fpr_upper_95']:>11.3f}{m['sec_per_text']:>8.2f}  {gens}")
    (out_dir / "report.json").write_text(json.dumps(report, indent=2))
    print(f"\nreport: {out_dir / 'report.json'}")


if __name__ == "__main__":
    main()
