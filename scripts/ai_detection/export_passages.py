"""Export the scored passages (chunks) of finished analyses, for side-by-side checks against other detectors.

    python scripts/ai_detection/export_passages.py --db data/ai_detection/stage6/run_e2e/stage6.db \
        --files PMC7557077.pdf PMC7999470.pdf PMC9005395.pdf --out data/ai_detection/stage6/gptzero_compare

Writes, per run:
  passages.md   readable: each paper's flagged passages (Moderate/Elevated) first, then the unflagged ones
  passages.csv  one row per passage, with empty columns to record another detector's result
Each passage is exactly the text our detectors scored (the section text between the chunk's offsets).
"""

from __future__ import annotations

import argparse
import csv
import sqlite3
from pathlib import Path

ORDER = {"elevated": 0, "moderate": 1, "low": 2, None: 3}


def load(db: Path, filename: str) -> tuple[sqlite3.Row, list[dict]]:
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    a = conn.execute("SELECT * FROM aid_analyses WHERE filename = ? AND status = 'done' ORDER BY id DESC LIMIT 1",
                     (filename,)).fetchone()
    if a is None:
        raise SystemExit(f"{filename}: no finished analysis in {db}")
    rows = []
    for s in conn.execute("SELECT * FROM aid_sections WHERE analysis_id = ? AND scored = 1 ORDER BY position", (a["id"],)):
        for c in conn.execute("SELECT * FROM aid_chunks WHERE section_id = ? AND scored = 1 ORDER BY position", (s["id"],)):
            rows.append({
                "paper": filename, "analysis_id": a["id"], "paper_band": a["overall_band"],
                "section": s["section_type"], "section_band": s["band"], "section_score": s["score"],
                "passage": f"{s['section_type']}-{c['position'] + 1}", "band": c["band"], "score": c["fused_score"],
                "words": c["word_count"], "text": (s["text"] or "")[c["start_char"]: c["end_char"]].strip(),
            })
    return a, rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--files", nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    md = ["# Scored passages for comparison with other detectors", "",
          "Each passage is the exact text our detectors scored (200–400 words). Paste one passage at a time into the "
          "other detector, so both tools judge the same text. Bands: Elevated ≥ the section's Elevated threshold "
          "(about 1% of human papers), Moderate ≥ the Moderate threshold (about 5%), Low below. All papers here are "
          "human-written and published before ChatGPT (Nov 2022).", ""]
    table = []
    for f in args.files:
        a, rows = load(args.db, f)
        table += rows
        flagged = sorted([r for r in rows if r["band"] in ("moderate", "elevated")], key=lambda r: (ORDER[r["band"]], -r["score"]))
        clean = [r for r in rows if r["band"] not in ("moderate", "elevated")]
        md += [f"## {f} — paper band {a['overall_band'].title()} (highest section {a['overall_score']:.2f})", "",
               f"{len(rows)} scored passages: {len(flagged)} flagged, {len(clean)} not flagged.", ""]
        for title, group in (("Flagged passages", flagged), ("Not flagged", clean)):
            md += [f"### {title}", ""] if group else []
            for r in group:
                md += [f"**{r['passage']}** · {r['band'].title()} · score {r['score']:.2f} · {r['words']} words "
                       f"(section {r['section']}: {r['section_band']}, {r['section_score']:.2f})", "",
                       "\n>\n".join(f"> {ln}" for ln in r["text"].splitlines() if ln.strip()), ""]
    (args.out / "passages.md").write_text("\n".join(md), encoding="utf-8")

    with (args.out / "passages.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        cols = ["paper", "paper_band", "passage", "section", "band", "score", "words",
                "other_tool", "other_ai_probability", "other_label", "text"]
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in table:
            w.writerow({**r, "score": f"{r['score']:.3f}", "other_tool": "", "other_ai_probability": "", "other_label": ""})
    flagged = sum(r["band"] in ("moderate", "elevated") for r in table)
    print(f"{len(table)} passages ({flagged} flagged) -> {args.out}")


if __name__ == "__main__":
    main()
