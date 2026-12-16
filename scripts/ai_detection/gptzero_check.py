"""Record GPTZero's verdict on the ChatGPT / Claude test passages by hand, and compare it with our detector.

For each passage this puts the text on the clipboard. Paste it into https://gptzero.me, scan, then type what it shows:

    3 97 0      the three chances, in GPTZero's order: AI, Mixed, Human. The highest one is the verdict.
    p 3 97 0    the same, when the label says "AI Polished" (GPTZero files this under Mixed)
    100 0 0     also for "Possible AI Paraphrasing" (GPTZero files this under AI)

A letter alone also works (a = AI, p = polished, m = mixed, h = human). Other keys: c = copy the passage again, s = skip, u = undo the last
answer, q = quit. Answers are saved one by one, so it can be stopped and restarted. You do the scanning yourself:
no GPTZero API (paid) and no automation of their site.

    .venv/Scripts/python scripts/ai_detection/gptzero_check.py                  # all passages (ChatGPT, then Claude)
    .venv/Scripts/python scripts/ai_detection/gptzero_check.py --app claude     # one app only
    .venv/Scripts/python scripts/ai_detection/gptzero_check.py --report         # only show the comparison
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend.config import PROJECT_ROOT  # noqa: E402
from collect_frontier import FRONTIER, set_clip, single_instance  # noqa: E402

EVAL = PROJECT_ROOT / "data" / "ai_detection" / "eval" / "frontier"
VERDICTS = {"a": "AI", "p": "polished", "m": "mixed", "h": "human"}
# Our detector's scores on the same passages; a file that does not exist yet is left out of the report.
OURS = {"old model": EVAL / "old_model_scores.json", "new model": EVAL / "new_model_scores.json"}


def parse_answer(raw: str) -> dict | None:
    """'3 97 0' or 'p 3 97 0' -> verdict and the three chances; 'h' -> verdict only; anything else -> None."""
    m = re.fullmatch(r"([apmh])?\s*(?:(\d{1,3})\D+(\d{1,3})\D+(\d{1,3})\s*%?)?", raw.strip(), re.IGNORECASE)
    if not m or not raw.strip():
        return None
    letter = VERDICTS.get((m.group(1) or "").lower())
    if m.group(2) is None:
        return {"verdict": letter, "ai": None, "mixed": None, "human": None}
    ai, mixed, human = (int(x) for x in m.group(2, 3, 4))
    if not 97 <= ai + mixed + human <= 103:  # rounding aside, the three chances add up to 100
        return None
    top = max((ai, "AI"), (mixed, "mixed"), (human, "human"), key=lambda x: x[0])[1]
    if letter and letter != top and not (letter == "polished" and top == "mixed"):
        return None  # the letter contradicts the numbers: a typo
    return {"verdict": letter or top, "ai": ai, "mixed": mixed, "human": human}


def load_answers(path: Path) -> dict[str, dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_answers(path: Path, answers: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(answers, indent=1), encoding="utf-8")


def report(answers: dict[str, dict], meta: dict[str, dict]) -> None:
    if not answers:
        print("No GPTZero answers recorded yet.")
        return
    ours = {}
    for name, path in OURS.items():
        if path.exists():
            ours[name] = {f"{r['source']}/{r['n']}": r for r in json.loads(path.read_text(encoding="utf-8"))}
    print(f"\n{'passage':<12} {'task':<9} {'section':<13} {'GPTZero':<20}" + "".join(f" {n:<16}" for n in ours))
    for key in sorted(answers):
        m, a = meta.get(key.split("/")[1], {}), answers[key]
        pct = "" if a["ai"] is None else f" {a['ai']}/{a['mixed']}/{a['human']}"
        cells = [f"{r[key]['band']} {r[key]['score']:.2f}" if key in r else "-" for r in ours.values()]
        print(f"{key:<12} {m.get('task', ''):<9} {m.get('section_type', ''):<13} {a['verdict'] + pct:<20}"
              + "".join(f" {c:<16}" for c in cells))

    print("GPTZero numbers: chance of AI / mixed / human, in %.")

    # Every passage here was written or edited by AI, so "flagged" is the right answer.
    print("\nFlagged as AI (GPTZero: AI, polished or mixed; ours: Moderate or Elevated). All of these passages are AI text.")
    tasks = ["generate", "polish", "humanise"]
    print(f"  {'':<10}" + "".join(f"{t:>10}" for t in [*tasks, "total"]))
    flags = {"GPTZero": {k: a["verdict"] != "human" for k, a in answers.items()}}
    for name, r in ours.items():
        flags[name] = {k: r[k]["band"] in ("moderate", "elevated") for k in answers if k in r}
    for name, f in flags.items():
        row = []
        for t in [*tasks, None]:
            hit = [v for k, v in f.items() if t is None or meta.get(k.split("/")[1], {}).get("task") == t]
            row.append(f"{sum(hit)}/{len(hit)}" if hit else "-")
        print(f"  {name:<10}" + "".join(f"{c:>10}" for c in row))
    for name in ours:
        same = [flags["GPTZero"][k] == v for k, v in flags[name].items()]
        if same:
            print(f"  {name} agrees with GPTZero on {sum(same)}/{len(same)} ({sum(same) / len(same):.0%})")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", default="all", choices=["all", "chatgpt", "claude", "gemini"])
    ap.add_argument("--only", help="Comma-separated passage numbers, e.g. 01,02,07")
    ap.add_argument("--report", action="store_true", help="Only show the comparison")
    ap.add_argument("--out", type=Path, default=EVAL / "gptzero.json")
    args = ap.parse_args()

    meta = {m["n"]: m for m in map(json.loads, (FRONTIER / "prompts.jsonl").read_text(encoding="utf-8").splitlines())}
    answers = load_answers(args.out)
    if args.report:
        report(answers, meta)
        return
    _lock = single_instance()  # noqa: F841  (a running collector would save these passages as replies)

    apps = ["chatgpt", "claude", "gemini"] if args.app == "all" else [args.app]
    files = [f for app in apps for f in sorted((FRONTIER / app).glob("[0-9][0-9].txt"))]
    if args.only:
        wanted = {x.strip().zfill(2) for x in args.only.split(",")}
        files = [f for f in files if f.stem in wanted]
    todo = [f for f in files if f"{f.parent.name}/{f.stem}" not in answers]
    total_words = sum(len(f.read_text(encoding="utf-8").split()) for f in todo)
    print(f"{args.app}: {len(files)} passages, {len(files) - len(todo)} already done, {len(todo)} to go "
          f"({total_words} words).")
    if todo:
        print("Paste each one into https://gptzero.me and type its three chances in order, AI Mixed Human, e.g.  3 97 0\n"
              "If the label says AI Polished, put p in front:  p 3 97 0   (AI Paraphrasing needs no letter:  100 0 0)\n"
              "c = copy again, s = skip, u = undo last answer, q = quit")

    i = 0
    done_now: list[int] = []
    while i < len(todo):
        f = todo[i]
        key, text = f"{f.parent.name}/{f.stem}", f.read_text(encoding="utf-8").strip()
        set_clip(text)
        print(f"\n[{i + 1}/{len(todo)}] {key}  {len(text.split())} words, copied. Starts: \"{text[:60]}...\"")
        step = None
        while step is None:
            try:
                raw = input("  AI Mixed Human: ").strip()
            except EOFError:
                raw = "q"
            cmd, parsed = raw.lower(), parse_answer(raw)
            if parsed:
                answers[key] = {**parsed, "words": len(text.split())}
                save_answers(args.out, answers)
                done_now.append(i)
                step = i + 1
            elif cmd == "c":
                set_clip(text)
                print("  copied again")
            elif cmd == "s":
                step = i + 1
            elif cmd == "u" and done_now:
                step = done_now.pop()
                del answers[f"{todo[step].parent.name}/{todo[step].stem}"]
                save_answers(args.out, answers)
            elif cmd == "q":
                step = len(todo)
            else:
                print("  type three numbers that add up to 100 (3 97 0), with p in front if it says polished, or c / s / u / q")
        i = step
    report(answers, meta)


if __name__ == "__main__":
    main()
