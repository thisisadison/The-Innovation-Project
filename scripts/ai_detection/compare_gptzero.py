"""The 39 ChatGPT/Claude passages: our result next to GPTZero's (typed in by hand with gptzero_check.py).

    .venv/Scripts/python scripts/ai_detection/compare_gptzero.py [--no-headings]

Each passage goes through the whole engine under its real section heading, as it would inside a paper. --no-headings
gives the bare passage, as if pasted on its own: the stricter general cut-off then applies. Test only:
these passages never set a cut-off or a limit. GPTZero has not been run on human text, so this says nothing about its
false flags.
"""

from __future__ import annotations

import json
import sys
import tempfile
from collections import Counter
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.pipeline import analyze_document, packaged_baseline  # noqa: E402
from backend.services.ai_detection.settings import load_settings  # noqa: E402

AI = PROJECT_ROOT / "data" / "ai_detection"
TRUTH = {"generate": "written", "polish": "polished", "humanise": "polished"}


def main(headings: bool) -> None:
    folder = AI / "devsets" / "frontier"
    prompts = {p["n"]: p for p in map(json.loads, (folder / "prompts.jsonl").read_text(encoding="utf-8").split("\n")[:-1])}
    gptzero = json.loads((AI / "eval" / "frontier" / "gptzero.json").read_text(encoding="utf-8"))
    settings = replace(load_settings(), citation_lookups=False)
    base = packaged_baseline(settings.encoder_model)  # AI_ENCODER_MODEL=... runs an earlier detector with its own cut-offs
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for key, g in sorted(gptzero.items()):
            app, n = key.split("/")
            p = prompts[n]
            f = Path(tmp) / "p.txt"
            f.write_text((f"{p['section_type'].capitalize()}\n\n" if headings else "") + (folder / app / f"{n}.txt").read_text(encoding="utf-8"),
                         encoding="utf-8")
            out = analyze_document(f, "text", settings=settings, baseline=base)
            s = out.summary
            ours = "human" if s["overall_band"] in (None, "low") else s["verdict_type"] or "AI, unclear"
            rows.append({"key": key, "app": app, "task": p["task"], "section": p["section_type"], "truth": TRUTH[p["task"]],
                         "ours": ours, "band": s["overall_band"], "verdict": s["verdict"],
                         "ai_score": max((x.get("ai_score") or 0 for x in out.sections), default=None),
                         "gptzero": {"AI": "written", "human": "human", "polished": "polished"}[g["verdict"]]})
    if headings:
        (AI / "eval" / "frontier" / "compare_gptzero.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(f"{'passage':<12}{'what it is':<24}{'section':<14}{'ours':<24}{'GPTZero':<10}")
    for r in rows:
        print(f"{r['key']:<12}{r['task']:<24}{r['section']:<14}{str(r['ai_score']) + ' ' + r['band'] + ', ' + r['ours']:<24}{r['gptzero']:<10}")
    for name, pick in (("all", lambda r: True), ("ChatGPT", lambda r: r["app"] == "chatgpt"), ("Claude", lambda r: r["app"] == "claude"),
                       *((t, lambda r, t=t: r["task"] == t) for t in TRUTH)):
        part = [r for r in rows if pick(r)]
        for who in ("ours", "gptzero"):
            caught = [r for r in part if r[who] != "human"]
            right = sum(r[who] == r["truth"] for r in part)
            print(f"{name:<10}{who:<9} caught {len(caught)}/{len(part)}  exact type right {right}/{len(part)}")
    print("caught by:", Counter((r["ours"] != "human", r["gptzero"] != "human") for r in rows), "(ours, GPTZero)")
    for who in ("ours", "gptzero"):
        print(who, "by truth:", sorted(Counter((r["truth"], r[who]) for r in rows).items()))


if __name__ == "__main__":
    main("--no-headings" not in sys.argv)
