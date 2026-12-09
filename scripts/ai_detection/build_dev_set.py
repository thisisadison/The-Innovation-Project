"""Build the stage 3 development set from the public M4 benchmark (arXiv abstracts).

    python scripts/ai_detection/build_dev_set.py --per-generator 50

M4 (Wang et al., EACL 2024, https://github.com/mbzuai-nlp/M4) pairs each human-written arXiv abstract with an AI
abstract generated from the same paper title. We take *disjoint* papers per generator and keep both versions of each
paper, so topic is held constant between the classes. Downloaded files stay in data/ (gitignored); M4 has no stated
licence, so it is used for internal research evaluation only and never committed.

Notes / known limits (recorded in the manifest):
  * Generators are 2023-era: gpt-3.5-turbo, text-davinci-003, Cohere command-xlarge, Dolly-v2-12b.
  * Abstracts are physics/CS/maths arXiv papers from ~2007, not The Innovation's life/earth-science mix.
  * The fakespot encoder was trained on RAID and other sets but not M4; e5-small-lora on RAID + tweets.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.textutils import word_count  # noqa: E402

M4_URL = "https://raw.githubusercontent.com/mbzuai-nlp/M4/main/data/arxiv_{gen}.jsonl"
DEFAULT_GENERATORS = ("chatGPT", "davinci", "cohere", "dolly")


def clean(text: str) -> str:
    """Same normalisation for both classes, so formatting can't give the label away (M4 human abstracts keep
    arXiv's hard line wraps and leading spaces; machine text doesn't)."""
    t = re.sub(r"\s+", " ", text or "").strip()
    t = re.sub(r"^(?:title:.*?(?:abstract:)|abstract[:.]\s*)", "", t, flags=re.IGNORECASE).strip()
    return t


def load_rows(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        pid = str(r.get("source_ID") or r.get("source_id") or "").strip()
        if pid and r.get("human_text") and r.get("machine_text"):
            rows.append({"paper_id": pid, "human": clean(r["human_text"]), "machine": clean(r["machine_text"]),
                         "model": r.get("model", "")})
    return rows


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--m4-dir", type=Path, default=PROJECT_ROOT / "data" / "ai_detection" / "datasets" / "m4")
    ap.add_argument("--generators", default=",".join(DEFAULT_GENERATORS))
    ap.add_argument("--per-generator", type=int, default=50, help="Papers per generator (each gives 1 human + 1 AI)")
    ap.add_argument("--min-words", type=int, default=80)
    ap.add_argument("--max-words", type=int, default=380)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path, default=PROJECT_ROOT / "data" / "ai_detection" / "devsets" / "m4_arxiv_dev.jsonl")
    args = ap.parse_args()

    gens = [g.strip() for g in args.generators.split(",") if g.strip()]
    args.m4_dir.mkdir(parents=True, exist_ok=True)
    by_gen: dict[str, dict[str, dict]] = {}
    sources = {}
    for g in gens:
        path = args.m4_dir / f"arxiv_{g}.jsonl"
        if not path.exists():
            print(f"downloading {M4_URL.format(gen=g)}")
            urllib.request.urlretrieve(M4_URL.format(gen=g), path)
        sources[g] = {"file": path.name, "sha256": sha256(path)}
        ok = {}
        for r in load_rows(path):
            if args.min_words <= word_count(r["human"]) <= args.max_words and \
               args.min_words <= word_count(r["machine"]) <= args.max_words:
                ok[r["paper_id"]] = r
        by_gen[g] = ok
        print(f"{g}: {len(ok)} usable papers")

    rng = random.Random(args.seed)
    used: set[str] = set()
    out_rows = []
    for g in gens:
        candidates = sorted(set(by_gen[g]) - used)
        rng.shuffle(candidates)
        picked = candidates[: args.per_generator]
        if len(picked) < args.per_generator:
            sys.exit(f"only {len(picked)} unused papers for {g}")
        used.update(picked)
        for pid in picked:
            r = by_gen[g][pid]
            out_rows.append({"id": f"{g}:{pid}:human", "paper_id": pid, "label": 0, "generator": "human",
                             "pair_generator": g, "words": word_count(r["human"]), "text": r["human"]})
            out_rows.append({"id": f"{g}:{pid}:ai", "paper_id": pid, "label": 1, "generator": g, "model": r["model"],
                             "pair_generator": g, "words": word_count(r["machine"]), "text": r["machine"]})

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as fh:
        for row in out_rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    manifest = {
        "dataset": "M4 arXiv abstracts (Wang et al., EACL 2024)", "source": "https://github.com/mbzuai-nlp/M4",
        "sources": sources, "generators": gens, "per_generator": args.per_generator, "seed": args.seed,
        "word_range": [args.min_words, args.max_words], "n_rows": len(out_rows),
        "n_human": sum(r["label"] == 0 for r in out_rows), "n_ai": sum(r["label"] == 1 for r in out_rows),
        "limits": ["2023-era generators", "arXiv physics/CS/maths abstracts, not The Innovation's discipline mix",
                   "abstract-length texts only (one chunk each)"],
    }
    args.out.with_suffix(".manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"wrote {len(out_rows)} rows ({manifest['n_human']} human / {manifest['n_ai']} AI) to {args.out}")


if __name__ == "__main__":
    main()
