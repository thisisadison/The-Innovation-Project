"""Collect frontier-app passages for bench_v1 by hand, through the clipboard.

For each prompt in data/ai_detection/devsets/frontier/PROMPTS.md this:
  1. puts the prompt on the clipboard (paste it into a NEW chat in the app),
  2. waits until you click the app's "copy" button under its reply,
  3. cleans the reply (intro line, headings, bold, trailing notes) and saves it as <app>/<NN>.txt,
     keeping the raw copy as <app>/raw/<NN>.md for checking.

You do the chatting yourself in the app, so the app's own terms of use are respected. Prompts with a saved .txt
are skipped, so the script can be stopped and restarted. Keys while waiting: S = skip prompt, Q = quit.

    .venv/Scripts/python scripts/ai_detection/collect_frontier.py --app chatgpt
"""

from __future__ import annotations

import argparse
import json
import msvcrt
import re
import sys
import ctypes
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.textutils import word_count  # noqa: E402
from generate_ai_set import clean_output  # noqa: E402

FRONTIER = PROJECT_ROOT / "data" / "ai_detection" / "devsets" / "frontier"
MIN_WORDS = 60
# Closing offers chat apps add after the passage ("Let me know if...", "Would you like me to...").
_CLOSING = re.compile(r"\n+\s*(?:let me know|would you like|i can also|if you(?:'d| would) like|feel free|want me to)"
                      r"[^\n]*$", re.IGNORECASE)

_INTRO = re.compile(r"(?:here(?:'s| is| are)|sure|certainly|of course|below is|i(?:'ve| have|'ll| will)\b)[^\n]{0,150}$",
                    re.IGNORECASE)
_OUTRO = re.compile(r"(?:editorial note|notes?\b|sources?:|word count|changes made|key changes|summary of changes|"
                    r"besides\b|a few (?:notes|points|changes)|(?:two|three|four|five|several|some) "
                    r"(?:points|changes|notes|things)|i (?:changed|made|kept|replaced|removed|also|tightened|"
                    r"restructured|did not|didn't)\b|[^\n]*worth flagging)", re.IGNORECASE)


def clean_reply(reply: str, section_type: str) -> str:
    # Apps may wrap the passage in separator lines: intro --- passage --- notes / sources. Keep the longest block.
    blocks = re.split(r"\n\s*(?:-{3,}|\*{3,}|_{3,})\s*\n", "\n" + reply.strip() + "\n")
    reply = max(blocks, key=lambda b: len(b.split()))
    text = clean_output(reply, section_type)
    text = re.sub(r"(?<![*\w])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![*\w])", r"\1", text)  # *italic* -> italic
    prev = None
    while prev != text:
        prev, text = text, _CLOSING.sub("", text).strip()
    paras = [x for x in re.split(r"\n\s*\n", text) if x.strip()]
    while len(paras) > 1 and (_INTRO.match(paras[0].strip()) or len(paras[0].split()) <= 3):
        paras.pop(0)  # "Here is the revised text.", app labels such as "Writing"
    while len(paras) > 1 and _OUTRO.match(paras[-1].strip()):
        paras.pop()  # the app's comments on its own edits
    return "\n\n".join(paras).strip()


# Windows clipboard, used directly (tkinter's clipboard can serve its own stale copy after another app copies).
_u32 = ctypes.WinDLL("user32", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_u32.OpenClipboard.argtypes = [wintypes.HWND]
_u32.GetClipboardData.restype = wintypes.HANDLE
_u32.GetClipboardData.argtypes = [wintypes.UINT]
_u32.SetClipboardData.restype = wintypes.HANDLE
_u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
_u32.GetClipboardSequenceNumber.restype = wintypes.DWORD
_k32.GlobalAlloc.restype = wintypes.HGLOBAL
_k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
_k32.GlobalLock.restype = ctypes.c_void_p
_k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
_k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
CF_UNICODETEXT, GMEM_MOVEABLE = 13, 0x0002


def _open_clipboard() -> bool:
    for _ in range(50):  # another app may hold it for a moment
        if _u32.OpenClipboard(None):
            return True
        time.sleep(0.02)
    return False


def get_clip() -> str:
    if not _open_clipboard():
        return ""
    try:
        h = _u32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ""
        ptr = _k32.GlobalLock(h)
        try:
            return ctypes.wstring_at(ptr) if ptr else ""
        finally:
            _k32.GlobalUnlock(h)
    finally:
        _u32.CloseClipboard()


def set_clip(text: str) -> None:
    data = ctypes.create_unicode_buffer(text)
    size = ctypes.sizeof(data)
    h = _k32.GlobalAlloc(GMEM_MOVEABLE, size)
    ctypes.memmove(_k32.GlobalLock(h), data, size)
    _k32.GlobalUnlock(h)
    if not _open_clipboard():
        raise RuntimeError("clipboard is busy")
    try:
        _u32.EmptyClipboard()
        _u32.SetClipboardData(CF_UNICODETEXT, h)
    finally:
        _u32.CloseClipboard()


def clip_seq() -> int:
    return _u32.GetClipboardSequenceNumber()


def single_instance() -> object:
    """Two collectors at once would each save the other's prompt as a reply, so allow only one."""
    _k32.CreateMutexW.restype = wintypes.HANDLE
    handle = _k32.CreateMutexW(None, False, "Local\\innovation-collect-frontier")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        sys.exit("Another collect_frontier.py is already running (maybe in another terminal tab). "
                 "Press Q there first, then start this one.")
    return handle


def load_prompts() -> list[tuple[str, str]]:
    """(NN, prompt text) in order, from the grey boxes of PROMPTS.md."""
    md = (FRONTIER / "PROMPTS.md").read_text(encoding="utf-8")
    return re.findall(r"^## (\d\d)\b[^\n]*\n+```\n(.*?)\n```", md, re.MULTILINE | re.DOTALL)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", required=True, choices=["chatgpt", "claude", "gemini"])
    ap.add_argument("--only", help="Comma-separated prompt numbers, e.g. 01,02,07")
    args = ap.parse_args()
    _lock = single_instance()  # noqa: F841  (held until the script exits)

    meta = {m["n"]: m for m in map(json.loads, (FRONTIER / "prompts.jsonl").read_text(encoding="utf-8").splitlines())}
    out_dir = FRONTIER / args.app
    (out_dir / "raw").mkdir(parents=True, exist_ok=True)
    prompts = load_prompts()
    prompt_heads = {p.strip()[:200] for _, p in prompts}
    if args.only:
        wanted = {x.strip().zfill(2) for x in args.only.split(",")}
        prompts = [p for p in prompts if p[0] in wanted]

    models = out_dir / "models.txt"
    if not models.exists():
        name = input(f"Model name shown in {args.app} (Enter to skip): ").strip()
        if name:
            models.write_text(name + "\n", encoding="utf-8")

    saved = 0
    for n, prompt in prompts:
        target = out_dir / f"{n}.txt"
        if target.exists():
            continue
        m = meta.get(n, {})
        set_clip(prompt)
        seq = clip_seq()
        print(f"\n[{n}] {m.get('task')} / {m.get('section_type')}: prompt copied. Paste it into a NEW chat, "
              f"then click the copy button under the reply.  (S = skip, Q = quit)")
        while True:
            if msvcrt.kbhit():
                key = msvcrt.getwch().lower()
                if key == "q":
                    print(f"Stopped. {saved} saved this run.")
                    return
                if key == "s":
                    print("  skipped")
                    break
            if clip_seq() != seq:  # something new was copied
                seq = clip_seq()
                reply = get_clip()
                if not reply.strip() or reply.strip()[:200] in prompt_heads:
                    continue  # our own prompt, not a reply
                text = clean_reply(reply, m.get("section_type") or "body")
                if word_count(text) < MIN_WORDS:
                    print(f"  copied text has only {word_count(text)} words after cleaning; not saved. "
                          f"Copy the reply again (press S to skip).")
                    continue
                (out_dir / "raw" / f"{n}.md").write_text(reply, encoding="utf-8")
                target.write_text(text + "\n", encoding="utf-8")
                saved += 1
                print(f"  saved {target.relative_to(PROJECT_ROOT)} ({word_count(text)} words)")
                break
            time.sleep(0.3)

    done = len(list(out_dir.glob("[0-9][0-9].txt")))
    print(f"\nAll prompts handled. {saved} saved this run; {done}/20 in {out_dir.relative_to(PROJECT_ROOT)}.")


if __name__ == "__main__":
    main()
