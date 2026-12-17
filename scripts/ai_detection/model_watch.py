"""A new AI model is out: is the detector still good enough, and if not, update it quickly.

    # 50 or more passages by the new model: a .jsonl with "text" per line, or a folder of .txt files
    .venv/Scripts/python scripts/ai_detection/model_watch.py check passages.jsonl --name "Claude Sonnet 5"

    # training passages of one model from the downloaded datasets (their train splits only)
    .venv-train/Scripts/python scripts/ai_detection/model_watch.py extract --model sonnet --out sonnet.jsonl

    # a candidate detector that also knows it; the current one is never changed
    .venv-train/Scripts/python -u scripts/ai_detection/model_watch.py update sonnet.jsonl --out ai-detector-sci-v3-modernbert

check   share caught at the dashboard's cut-offs, next to the models we know, and which writing patterns it shows.
        Below 80% caught: "update needed".
update  1. refits only the last step of the network, starting from what it does now, on the new passages, validation
           passages the network never trained on;
        2. if that misses the pass marks, a short training run from the current weights (train_classifier.py). The result
           is averaged with the old weights (100%, 75% or 50% new) where that keeps the known models.
        Pass marks, on passages kept apart, at the same share of human text wrongly flagged (2%): the new model is caught
        at least 10 points more often, the known models at most 1 point less.
        Human abstracts translated by AI are only measured, never trained on as human: in the Sonnet trial (17 Dec 2026)
        that cost 15 points on AI-polished text, and catching AI-polished text matters more.
        Aim for 200-300 passages from each new model. Variety of models helps more than thousands from one.

A candidate still needs its own cut-offs (run_eval.py, fit_calibration.py) and reason weights (fit_reasons.py), and a check
on whole human papers (eval_arxiv_papers.py), before anyone sets it as AI_ENCODER_MODEL.

Passages copied from a chat app (collect_frontier.py) are for "check". Read the provider's terms before training on them.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection import reasons as rs  # noqa: E402
from backend.services.ai_detection.textutils import normalize_whitespace, scoring_view, word_count  # noqa: E402

AI = PROJECT_ROOT / "data" / "ai_detection"
MODELS = PROJECT_ROOT / "models"
MIN_WORDS, MIN_PASSAGES = 50, 50
NEEDED = 0.80
FPR, MIN_GAIN, MAX_LOSS = 0.02, 0.10, 0.01
NEW_SHARE, TRANSLATED_SHARE = 0.25, 0.15  # of the AI weight, and of the human weight
PENALTIES = (3e-1, 1e-1, 3e-2, 1e-2, 3e-3, 1e-3)
N_TRANSLATED, N_REPLAY = 600, 24000
MIXES = (1.0, 0.75, 0.5)


def read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").split("\n") if x.strip()]


def load_passages(path: Path) -> list[dict]:
    """Passages of at least 50 words, without repeats, each with the text as the detector sees it."""
    rows = ([{"id": p.stem, "text": p.read_text(encoding="utf-8")} for p in sorted(path.glob("*.txt"))]
            if path.is_dir() else read(path))
    out, seen = [], set()
    for i, r in enumerate(rows):
        view = scoring_view(normalize_whitespace(r["text"]))
        if word_count(view) >= MIN_WORDS and view not in seen:
            seen.add(view)
            rid = str(r.get("id", i))
            out.append({"section_type": "body", "source": "new", "generator": "new model", "group": rid, "label": 1} | r
                       | {"id": rid, "view": view})
    return out


def wilson(k: int, n: int) -> tuple[float, float]:
    """95% interval of a share."""
    if not n:
        return 0.0, 1.0
    p, z = k / n, 1.96
    mid, half = p + z * z / (2 * n), z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    return max(0.0, (mid - half) / (1 + z * z / n)), min(1.0, (mid + half) / (1 + z * z / n))


def verdict(k: int, n: int) -> str:
    if n < MIN_PASSAGES:
        return f"too few passages to say: {n}, at least {MIN_PASSAGES} needed"
    lo, hi = wilson(k, n)
    text = "still covered" if k / n >= NEEDED else "update needed"
    return text + (f" (close to the {NEEDED:.0%} mark: more passages would make this surer)" if lo < NEEDED < hi else "")


def patterns(rows: list[dict], weights: dict | None) -> list[tuple[str, float]]:
    """Share of passages in which each writing pattern is unusually strong for a human paper."""
    if not weights:
        return []
    usual, got, out = weights["usual"], [rs.measure(r["view"]) for r in rows], []
    for key in weights["weights"]:
        hits = sum(rs.is_unusual(key, m[key], (usual.get(r["section_type"]) or usual["body"])[key]) for r, m in zip(rows, got))
        out.append((key, hits / len(rows)))
    return sorted(out, key=lambda x: -x[1])


# --------------------------------------------------------------------------------------------------------------- check
def check(args) -> str:
    from backend.services.ai_detection.detectors.base import DetectorContext
    from backend.services.ai_detection.detectors.registry import get_detectors
    from backend.services.ai_detection.pipeline import packaged_baseline
    from backend.services.ai_detection.settings import load_settings

    rows = load_passages(args.passages)
    if not rows:
        raise SystemExit(f"no passages of {MIN_WORDS}+ words in {args.passages}")
    settings, base = load_settings(), packaged_baseline()
    encoder = next(d for d in get_detectors(settings) if d.name == "encoder")
    ok, why = encoder.availability()
    if not ok:
        raise SystemExit(f"detector unavailable: {why}")
    got = encoder.score([r["view"] for r in rows], DetectorContext("body"))

    def caught(p_ai: float, section: str) -> bool:
        return base.fusion.predict({"encoder.p_ai": p_ai}) >= base.thresholds(None, section, settings).moderate

    hits = [caught(g.features["p_ai"], r["section_type"]) for g, r in zip(got, rows)]
    k, n = sum(hits), len(hits)
    lo, hi = wilson(k, n)
    print(f"{args.name}: {k} of {n} passages caught = {k / n:.0%} (95% interval {lo:.0%} to {hi:.0%})")
    print(f"detector {encoder.version}, cut-offs {base.version}")

    from run_eval import SYSTEMS

    system = next((s for s, (_, o) in SYSTEMS.items() if o.get("encoder_model") == encoder.version), "")
    cache = AI / "eval" / "arxiv_v1" / f"{system}.jsonl"
    if system and cache.is_file():
        p = {r["id"]: r["features"]["p_ai"] for r in read(cache)}
        known = defaultdict(list)
        for r in read(AI / "devsets" / "arxiv_v1.jsonl"):
            if r["label"] == 1 and r["id"] in p:
                known[r["generator"]].append(caught(p[r["id"]], r["section_type"]))
        share = {g: sum(v) / len(v) for g, v in known.items() if len(v) >= MIN_PASSAGES}
        print(f"for comparison, {len(share)} models in our test set (with reworded text): {sum(share.values()) / len(share):.0%} "
              "caught on average. The hardest:")
        for g, x in sorted(share.items(), key=lambda i: i[1])[:8]:
            print(f"  {g:<32} {x:4.0%} of {len(known[g])}")
    found = patterns(rows, rs.load_weights(encoder.version))
    if found:
        print("writing patterns, share of its passages where they stand out (human papers: about 10% or less):")
        for key, share in found:
            print(f"  {key:<16} {share:4.0%}")
    out = verdict(k, n)
    print(f"\n{out}")
    return out


# ------------------------------------------------------------------------------------------------------------- extract
def extract(args) -> None:
    import build_train_set_v2 as b2

    b2.HELD_OUT_V2 = ()  # the model asked for may be one that was held out
    reserved, rng = b2.reserved_papers(), random.Random(21)
    rows = [r for r in b2.snapjudge(reserved, rng) + b2.slop(reserved, rng)
            if r["label"] == 1 and args.model.lower() in r["generator"].lower()]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(len(rows), "passages:", Counter((r["source"], r["generator"], r["task"]) for r in rows).most_common(), "->", args.out)


def translated(n: int) -> list[dict]:
    """Human abstracts translated there and back by AI, to measure how often they are flagged. Not for training: taught
    as human, they make the detector miss AI-reworded and AI-polished text, which reads alike."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    import build_train_set_v2 as b2

    reserved = b2.reserved_papers()
    t = pq.read_table(b2.RAW / "slop" / "train.parquet", filters=[("dataset_id", "==", "arxiv")])
    t = t.filter(pc.match_substring(t["sample_id"], "#pivot")).to_pylist()
    rows = [b2.row("translated", r["sample_id"], 0, r["model"], "pivot", b2.arxiv_key(r["doc_id"]), "abstract", r["text"])
            for r in t if b2.arxiv_key(r["doc_id"]) not in reserved]
    return random.Random(5).sample(rows, min(n, len(rows)))


# -------------------------------------------------------------------------------------------------------------- update
def held_back(group: str, share: float) -> bool:
    """The same paper always lands on the same side, also its human and its AI version."""
    return int(hashlib.sha1(("watch:" + group).encode()).hexdigest(), 16) % 1000 < 1000 * share


def refit(h, offset, y, w, penalty: float):
    """Change of the last step (delta, bias): logistic regression that starts from the current decision (``offset``)."""
    import torch

    h, offset, y, w = (torch.as_tensor(v, dtype=torch.float64) for v in (h, offset, y, w))
    w = w / w.sum()
    d = torch.zeros(h.shape[1], dtype=torch.float64, requires_grad=True)
    b = torch.zeros(1, dtype=torch.float64, requires_grad=True)
    opt = torch.optim.LBFGS([d, b], max_iter=300, line_search_fn="strong_wolfe")

    def loss():
        opt.zero_grad()
        z = offset + h @ d + b
        out = (w * torch.nn.functional.binary_cross_entropy_with_logits(z, y, reduction="none")).sum() + penalty * d @ d / 2
        out.backward()
        return out

    opt.step(loss)
    return d.detach().numpy(), float(b.detach())


def row_weights(rows: list[dict]) -> list[float]:
    """Human and AI text weigh the same; the new model and the translations get a fixed share of their side."""
    def part(r: dict) -> tuple[str, float]:
        if r["label"] == 1:
            return ("new", NEW_SHARE) if r.get("new") else ("known", 1 - NEW_SHARE)
        return ("translated", TRANSLATED_SHARE) if r["source"] == "translated" else ("human", 1 - TRANSLATED_SHARE)

    n = Counter(part(r)[0] for r in rows)
    return [part(r)[1] / n[part(r)[0]] for r in rows]


def rates(rows: list[dict], scores) -> dict[str, float]:
    """Shares caught at the same human false-flag rate in every source. New passages from a source without human text of
    its own are judged by the cut-off over all human text."""
    human = defaultdict(list)
    for r, s in zip(rows, scores):
        if r["label"] == 0 and r["source"] != "translated":
            human[r["source"]].append(s)
            human["all"].append(s)

    def cut(vals: list[float]) -> float:
        vals = sorted(vals, reverse=True)
        return vals[min(int(FPR * len(vals)), len(vals) - 1)]

    cuts = {k: cut(v) for k, v in human.items() if len(v) >= 100 or k == "all"}
    hit = defaultdict(list)
    for r, s in zip(rows, scores):
        kind = "new" if r.get("new") else "known" if r["label"] else "translated" if r["source"] == "translated" else "human"
        hit[kind].append(s > cuts.get(r["source"], cuts["all"]))
    return {k: sum(v) / len(v) for k, v in hit.items()}


def passed(before: dict[str, float], after: dict[str, float]) -> bool:
    return bool(after["new"] - before["new"] >= MIN_GAIN and before["known"] - after["known"] <= MAX_LOSS)


def line(name: str, r: dict[str, float]) -> str:
    return f"  {name:<24}" + "  ".join(f"{k} {r[k]:.1%}" for k in ("new", "known", "translated") if k in r)


class Net:
    """A detector folder: the 768 numbers before its last step, and its decision (AI minus human logit)."""

    def __init__(self, name: str) -> None:
        from backend.services.ai_detection.runners.local import LocalEncoderRunner

        self.r = LocalEncoderRunner(name, device="cuda")
        self.r._load()
        self._h = None
        self.r._model.classifier.register_forward_pre_hook(lambda _m, x: setattr(self, "_h", x[0]))

    def __call__(self, texts: list[str]):
        import numpy as np
        import torch

        m, ai = self.r._model, self.r._ai_idx
        h, z = np.zeros((len(texts), m.classifier.in_features)), np.zeros(len(texts))
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
            for i in range(0, len(order), 16):
                at = order[i: i + 16]
                enc = self.r._tok([texts[j] for j in at], return_tensors="pt", padding=True, truncation=True, max_length=512)
                lg = m(**enc.to("cuda")).logits.float()
                h[at], z[at] = self._h.float().cpu().numpy(), (lg[:, ai] - lg[:, 1 - ai]).cpu().numpy()
        return h, z

    def save(self, out: Path, d, b: float) -> None:
        import torch

        m, ai = self.r._model, self.r._ai_idx
        with torch.no_grad():
            step = torch.as_tensor(d, dtype=m.classifier.weight.dtype, device=m.classifier.weight.device) / 2
            for idx, sign in ((ai, 1), (1 - ai, -1)):
                m.classifier.weight[idx] += sign * step
                m.classifier.bias[idx] += sign * b / 2
        m.save_pretrained(out, safe_serialization=True)
        self.r._tok.save_pretrained(out)


def update(args) -> None:
    import numpy as np

    out = MODELS / args.out
    if out.exists():
        raise SystemExit(f"{out} exists already: choose a new name")
    new = [r | {"new": True} for r in load_passages(args.passages)]
    old = [r | {"view": scoring_view(normalize_whitespace(r["text"]))} for r in read(args.data / "val.jsonl")]
    trans = [r | {"view": scoring_view(normalize_whitespace(r["text"]))} for r in translated(N_TRANSLATED)]
    if len(new) < MIN_PASSAGES:
        raise SystemExit(f"{len(new)} usable passages; at least {MIN_PASSAGES} needed")
    if args.limit:
        new = random.Random(0).sample(new, min(args.limit, len(new)))
    rows = new + old + trans
    test = np.array([held_back(r["group"], 0.4) or r["source"] == "translated" for r in rows])
    fit_rows, test_rows = [r for r, t in zip(rows, test) if not t], [r for r, t in zip(rows, test) if t]
    print(f"new passages: {sum(1 for r in fit_rows if r.get('new'))} to learn from, {sum(1 for r in test_rows if r.get('new'))} "
          f"kept apart; known and human: {len(fit_rows)} / {len(test_rows)} in all", flush=True)

    net = Net(args.base)
    h, z = net([r["view"] for r in rows])
    before = rates(test_rows, z[test])
    print(f"caught at {FPR:.0%} of human text wrongly flagged (translated: human text translated by AI, wrongly flagged)")
    print(line("now", before))
    mean, sd = h[~test].mean(0), h[~test].std(0) + 1e-6
    hs, y, w = (h - mean) / sd, np.array([float(r["label"]) for r in fit_rows]), np.array(row_weights(fit_rows))
    best = None
    for penalty in PENALTIES:
        d, b = refit(hs[~test], z[~test], y, w, penalty)
        after = rates(test_rows, z[test] + hs[test] @ d + b)
        print(line(f"last step, penalty {penalty:g}", after), flush=True)
        if before["known"] - after["known"] <= MAX_LOSS and (best is None or after["new"] > best[0]["new"]):
            best = (after, d, b, penalty)
    if best and passed(before, best[0]):
        net.save(out, best[1] / sd, best[2] - float((best[1] / sd) @ mean))
        done, how = best[0], f"last step refitted, penalty {best[3]:g}"
    else:
        print("the last step alone misses the pass marks: short training run from the current weights", flush=True)
        train_run(args, out, [r for r in fit_rows if r.get("new")], [r for r in test_rows if r.get("new")],
                  [])
        del net
        done, how = mix(args.base, out, test_rows, before)
    ok = passed(before, done)
    print(f"{'PASSED' if ok else 'FAILED'} on passages kept apart: new {done['new'] - before['new']:+.1%}, "
          f"known {done['known'] - before['known']:+.1%}  ({how})")
    (out / "UPDATE.json").write_text(json.dumps({"base": args.base, "how": how, "passages": str(args.passages), "passed": ok,
                                                 "new_passages": len(new), "before": before, "after": done}, indent=1), encoding="utf-8")
    print(f"candidate: {out}\nnext: its cut-offs, its reason weights and the whole-paper check (see the top of this file)")


def mix(base: str, out: Path, test_rows: list[dict], before: dict[str, float]) -> tuple[dict[str, float], str]:
    """Average the trained weights with the old ones, which brings back most of what the training run forgot. Keeps the
    share that catches the new model most while the known ones stay within the mark (else the plain trained model)."""
    texts = [r["view"] for r in test_rows]
    old, net = Net(base).r._model.state_dict(), Net(str(out))
    trained = {k: v.clone() for k, v in net.r._model.state_dict().items()}
    tried = {}
    for share in MIXES:
        net.r._model.load_state_dict({k: old[k] + share * (v - old[k]) if v.is_floating_point() else v for k, v in trained.items()})
        tried[share] = rates(test_rows, net(texts)[1])
        print(line(f"trained, {share:.0%} new", tried[share]), flush=True)
    kept = [s for s in MIXES if before["known"] - tried[s]["known"] <= MAX_LOSS]
    best = max(kept, key=lambda s: tried[s]["new"]) if kept else 1.0
    net.r._model.load_state_dict({k: old[k] + best * (v - old[k]) if v.is_floating_point() else v for k, v in trained.items()})
    net.r._model.save_pretrained(out, safe_serialization=True)
    return tried[best], f"short training run, {best:.0%} new weights"


def train_run(args, out: Path, new: list[dict], new_val: list[dict], trans: list[dict]) -> None:
    """Continue training on a sample of the old set plus the new passages, repeated so that the model sees them enough."""
    rng = random.Random(11)
    replay = read(args.data / "train.jsonl")
    replay = rng.sample(replay, min(N_REPLAY, len(replay)))
    n_ai = sum(r["label"] for r in replay)
    times = max(1, min(6, round(NEW_SHARE * n_ai / len(new))))
    keep = ("id", "label", "source", "generator", "group", "section_type", "text")
    clean = lambda rows: [{k: r[k] for k in keep} for r in rows]  # noqa: E731
    rows = clean(replay) + clean(new) * times + clean(trans)
    rng.shuffle(rows)
    data = AI / "train" / f"update_{args.out}"
    data.mkdir(parents=True, exist_ok=True)
    for name, part in (("train", rows), ("val", clean(read(args.data / "val.jsonl")) + clean(new_val))):
        (data / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in part), encoding="utf-8")
    print(f"training set: {len(replay)} old, {len(new)} new x{times}, {len(trans)} translated", flush=True)
    subprocess.run([sys.executable, "-u", str(Path(__file__).with_name("train_classifier.py")), "--base", str(MODELS / args.base),
                    "--out", str(out), "--data", str(data), "--epochs", "1", "--lr", "1e-5", "--eval-every", "200"], check=True)
    shutil.rmtree(out / "checkpoint", ignore_errors=True)  # only needed to resume


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    c = sub.add_parser("check")
    c.add_argument("passages", type=Path)
    c.add_argument("--name", default="new model")
    e = sub.add_parser("extract")
    e.add_argument("--model", required=True, help="Part of the model's name in the datasets, e.g. sonnet")
    e.add_argument("--out", type=Path, required=True)
    u = sub.add_parser("update")
    u.add_argument("passages", type=Path)
    u.add_argument("--out", required=True, help="Name of the new folder in models/")
    u.add_argument("--base", default="", help="Detector to start from (default: the current one)")
    u.add_argument("--data", type=Path, default=AI / "train" / "v2")
    u.add_argument("--limit", type=int, default=0, help="Use only this many of the new passages")
    args = ap.parse_args()
    if args.step == "update" and not args.base:
        from backend.services.ai_detection.settings import OWN_ENCODER

        args.base = OWN_ENCODER
    {"check": check, "extract": extract, "update": update}[args.step](args)


if __name__ == "__main__":
    main()
