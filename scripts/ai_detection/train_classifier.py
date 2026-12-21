"""Fine-tune the scientific-manuscript AI-text classifier (step C of the plan). Runs in .venv-train on the GPU.

    .venv-train/Scripts/python -u scripts/ai_detection/train_classifier.py --base microsoft/deberta-v3-base \
        --out models/ai-detector-sci-v1-deberta
    .venv-train/Scripts/python -u scripts/ai_detection/train_classifier.py --base answerdotai/ModernBERT-base \
        --out models/ai-detector-sci-v1-modernbert
    # add --resume to continue a stopped run from its last checkpoint
    # ModernBERT-large on an 8 GB card: --optim adamw8bit --grad-checkpointing --batch 4 --accum 8 --lr 1e-5

Data: data/ai_detection/train/v1/{train,val}.jsonl from build_train_set.py (run its shortcut probe first).

Every training example is re-cut each epoch so that where a passage starts and ends, and how a PDF mangled it, carry
no information about its label (both classes get the same treatment):
  * a window of a random 100-400 words (drawn the same way for both classes) that may start and end mid-sentence;
  * PDF noise (15%): a word split by a line-break hyphen, or a running head / page number dropped mid-text;
  * then exactly what production scores: normalize_whitespace + scoring_view (input-v2).

The model with the best validation recall at 1% false positives is kept, saved as a Hugging Face folder with labels
{0: human, 1: ai}, which runners/local.py loads as AI_ENCODER_MODEL.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.textutils import normalize_whitespace, scoring_view  # noqa: E402

DATA = PROJECT_ROOT / "data" / "ai_detection" / "train" / "v1"
RUNNING_HEADS = ["Page {n} of {m}", "{j} {y}; {v}: {n}", "{n}", "doi: 10.{v}/{j2}.{y}.{n}",
                 "© {y} The Authors", "Received: {d} {mo} {y}"]
MONTHS = ["January", "March", "June", "September", "November"]


def crop(text: str, rng: random.Random) -> str:
    """A window of a random length (100-400 words) drawn the same way for both classes, so length says little."""
    words = text.split()
    n = rng.randint(100, 400)
    if len(words) > n:
        start = rng.randint(0, len(words) - n)
        words = words[start: start + n]
    return " ".join(words)


def pdf_noise(text: str, rng: random.Random) -> str:
    if rng.random() >= 0.15:
        return text
    words = text.split()
    if rng.random() < 0.5:
        long = [i for i, w in enumerate(words) if len(w) >= 8 and w.isalpha()]
        if long:
            i = rng.choice(long)
            cut = rng.randint(3, len(words[i]) - 3)
            words[i] = words[i][:cut] + "- " + words[i][cut:]
    else:
        head = rng.choice(RUNNING_HEADS).format(
            n=rng.randint(1, 400), m=rng.randint(5, 30), j=rng.choice(["J Clin Med", "Sci Rep", "PLoS One", "Nutrients"]),
            j2=rng.choice(["jcm", "srep", "pone"]), y=rng.randint(2015, 2025), v=rng.randint(1, 999),
            d=rng.randint(1, 28), mo=rng.choice(MONTHS))
        words.insert(rng.randint(0, len(words)), head)
    return " ".join(words)


def view(text: str, rng: random.Random | None) -> str:
    if rng is not None:
        text = pdf_noise(crop(text, rng), rng)
    return scoring_view(normalize_whitespace(text))


def load(name: str, data: Path = DATA) -> list[dict]:
    return [json.loads(x) for x in (data / f"{name}.jsonl").read_text(encoding="utf-8").split("\n") if x]


def metrics(labels: list[int], scores: list[float], gens: list[str]) -> dict:
    from sklearn.metrics import roc_auc_score

    human = sorted((s for s, y in zip(scores, labels) if y == 0), reverse=True)
    thr = human[max(0, math.ceil(0.01 * len(human)) - 1)] if human else 0.5  # 1% of human passages at or above
    ai = [(s, g) for s, y, g in zip(scores, labels, gens) if y == 1]
    out = {"auroc": round(roc_auc_score(labels, scores), 4), "thr_1pct": round(thr, 4),
           "tpr_1pct": round(sum(s > thr for s, _ in ai) / max(len(ai), 1), 4)}
    for g in sorted({g for _, g in ai}):
        sub = [s for s, gg in ai if gg == g]
        out[f"tpr_1pct:{g}"] = round(sum(s > thr for s in sub) / len(sub), 3)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="microsoft/deberta-v3-base")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--data", type=Path, default=DATA, help="Folder with train.jsonl and val.jsonl")
    ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--accum", type=int, default=4, help="Gradient accumulation (effective batch = batch x accum)")
    ap.add_argument("--max-len", type=int, default=512)
    ap.add_argument("--eval-every", type=int, default=500, help="Optimizer steps between validations")
    ap.add_argument("--val-limit", type=int, default=6000)
    ap.add_argument("--labels", default="human,ai", help="Names of classes 0 and 1")
    ap.add_argument("--select", choices=["tpr_1pct", "auroc"], default="tpr_1pct", help="Validation figure to keep the best step by")
    ap.add_argument("--row-weights", action="store_true", help='Use each row\'s "weight" (build_train_set_v3.py) in the loss')
    ap.add_argument("--optim", choices=["adamw", "adamw8bit"], default="adamw", help="adamw8bit needs a quarter of the memory")
    ap.add_argument("--grad-checkpointing", action="store_true", help="Less memory, about a third slower")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--max-steps", type=int, default=0, help="Stop early (smoke tests)")
    args = ap.parse_args()
    dev = args.device
    neg, pos = args.labels.split(",")

    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

    torch.manual_seed(args.seed)
    rng = random.Random(args.seed)
    train, val = load("train", args.data), load("val", args.data)
    val = random.Random(0).sample(val, min(args.val_limit, len(val)))
    val_text = [view(r["text"], None) for r in val]
    n_pos = sum(r["label"] for r in train)
    row_w = [float(r.get("weight", 1.0)) if args.row_weights else 1.0 for r in train]
    w_pos, w_all = sum(w for w, r in zip(row_w, train) if r["label"]), sum(row_w)  # both classes count the same in total
    weight = torch.tensor([w_all / (2 * (w_all - w_pos)), w_all / (2 * w_pos)], device=dev)
    print(f"train {len(train)} ({n_pos} {pos})  val {len(val)}  base {args.base}", flush=True)

    ckpt = args.out / "checkpoint"
    src = ckpt if args.resume and ckpt.exists() else args.base
    tok = AutoTokenizer.from_pretrained(src)
    model = AutoModelForSequenceClassification.from_pretrained(
        src, num_labels=2, id2label={0: neg, 1: pos}, label2id={neg: 0, pos: 1},
        dtype=torch.float32,  # DeBERTa's checkpoint is fp16; training on fp16 weights is unstable
        use_kernels=False,  # hub kernels call Hugging Face at every eval()/train(): a network drop kills the run
    ).to(dev)
    if args.grad_checkpointing:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    if args.optim == "adamw8bit":
        import bitsandbytes

        opt = bitsandbytes.optim.AdamW8bit(model.parameters(), lr=args.lr, weight_decay=0.01)
    else:
        opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    steps_per_epoch = len(train) // (args.batch * args.accum)
    total = int(steps_per_epoch * args.epochs)
    if args.max_steps:
        total = min(total, args.max_steps)
    sched = get_linear_schedule_with_warmup(opt, int(0.06 * total), total)
    state = {"step": 0, "best": -1.0, "history": []}
    if src == ckpt:
        state = json.loads((ckpt / "state.json").read_text())
        opt.load_state_dict(torch.load(ckpt / "optim.pt"))
        sched.load_state_dict(torch.load(ckpt / "sched.pt"))
        rng.seed(f"{args.seed}:{state['step']}")
        print(f"resumed at step {state['step']}/{total}", flush=True)

    def evaluate() -> dict:
        model.eval()
        scores = [0.0] * len(val_text)
        by_len = sorted(range(len(val_text)), key=lambda i: len(val_text[i]))  # little padding: faster, less memory
        if dev.startswith("cuda"):
            torch.cuda.empty_cache()
        with torch.inference_mode(), torch.autocast(dev.split(":")[0], dtype=torch.bfloat16):
            for i in range(0, len(by_len), 16):  # 64 spills out of 8 GB
                idx = by_len[i: i + 16]
                enc = tok([val_text[j] for j in idx], return_tensors="pt", padding=True, truncation=True,
                          max_length=args.max_len).to(dev)
                for j, p_ai in zip(idx, torch.softmax(model(**enc).logits.float(), -1)[:, 1].tolist()):
                    scores[j] = p_ai
        if dev.startswith("cuda"):
            torch.cuda.empty_cache()
        model.train()
        return metrics([r["label"] for r in val], scores, [r["generator"] for r in val])

    def save(path: Path, full: bool) -> None:
        path.mkdir(parents=True, exist_ok=True)
        model.save_pretrained(path, safe_serialization=True)
        tok.save_pretrained(path)
        if full:
            torch.save(opt.state_dict(), path / "optim.pt")
            torch.save(sched.state_dict(), path / "sched.pt")
            (path / "state.json").write_text(json.dumps(state, indent=1))

    model.train()
    t0, loss_sum, n_loss = time.time(), 0.0, 0
    start = state["step"]
    order: list[int] = []
    while state["step"] < total:
        if len(order) < args.batch * args.accum:
            order += rng.sample(range(len(train)), len(train))
        for _ in range(args.accum):
            idx, order = order[: args.batch], order[args.batch:]
            batch = [train[i] for i in idx]
            enc = tok([view(r["text"], rng) for r in batch], return_tensors="pt", padding=True, truncation=True,
                      max_length=args.max_len).to(dev)
            y = torch.tensor([r["label"] for r in batch], device=dev)
            with torch.autocast(dev.split(":")[0], dtype=torch.bfloat16):
                logits = model(**enc).logits.float()
            w = weight[y] * torch.tensor([row_w[i] for i in idx], device=dev)
            loss = (torch.nn.functional.cross_entropy(logits, y, reduction="none") * w).sum() / w.sum() / args.accum
            loss.backward()
            loss_sum, n_loss = loss_sum + loss.item() * args.accum, n_loss + 1
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
        opt.zero_grad(set_to_none=True)
        state["step"] += 1
        if state["step"] % 50 == 0:
            el = time.time() - t0
            print(f"  step {state['step']}/{total}  loss {loss_sum / n_loss:.4f}  "
                  f"{el / 60:.0f} min  ~{(total - state['step']) * el / (state['step'] - start) / 3600:.1f} h left"
                  + (f"  peak {torch.cuda.max_memory_allocated() / 2**30:.1f} GB" if dev.startswith("cuda") else ""), flush=True)
            loss_sum, n_loss = 0.0, 0
        if state["step"] % args.eval_every == 0 or state["step"] == total:
            m = evaluate()
            m["step"] = state["step"]
            state["history"].append(m)
            print("  val", {k: v for k, v in m.items() if not k.startswith("tpr_1pct:")}, flush=True)
            if m[args.select] > state["best"]:
                state["best"] = m[args.select]
                save(args.out, full=False)
                print(f"  new best ({args.select} {m[args.select]:.3f}) saved", flush=True)
            save(ckpt, full=True)

    best = max(state["history"], key=lambda m: m[args.select])
    card = [f"# {args.out.name}", "", f"Base: {args.base}. Fine-tuned to tell {neg} from {pos} text in scientific manuscripts.",
            f"Labels: 0 = {neg}, 1 = {pos}. Input: scoring_view() text (input-v2), up to {args.max_len} tokens.", "",
            f"Training rows: {len(train)} ({n_pos} {pos}); validation rows: {len(val)}.",
            f"Settings: epochs {args.epochs}, lr {args.lr}, effective batch {args.batch * args.accum}, seed {args.seed}, "
            f"{args.optim}{', row weights' if args.row_weights else ''}. Data: {args.data.name}.",
            "", "## Best validation step", "", "```", json.dumps(best, indent=1), "```"]
    (args.out / "README.md").write_text("\n".join(card) + "\n", encoding="utf-8")
    print("done; best", {k: v for k, v in best.items() if not k.startswith("tpr_1pct:")}, flush=True)


if __name__ == "__main__":
    main()
