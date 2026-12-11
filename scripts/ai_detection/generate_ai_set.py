"""Generate AI-written scientific passages from PMC papers with local open models (step B of the new classifier).

    # one model at a time with llama.cpp (models/bin/llama.cpp, GGUF in models/gen/<model>/); resumable
    python scripts/ai_detection/generate_ai_set.py --model Qwen3-8B --split fit --shard 0/4
    python scripts/ai_detection/generate_ai_set.py --model Qwen3-8B --split fit --dry-run 3   # show prompts only

Every job is (paper, section, task), built from the PMC baseline papers (data/ai_detection/datasets/pmc_baseline).
The PMC split (fit / calib / test by PMC id) is the same one the human side uses, so a paper's AI and human text
always land in the same split. ``--shard k/N`` gives this model the jobs whose hash falls in shard k of N, so
several models share a split without overlap.

Tasks (all keep citation markers, figure/table references and numbers, as a real author's AI draft would; the
human side has them in about half its passages, and a model must not learn "citations = human"):
  generate   write the section from the paper's abstract (or, for an abstract, from its results and discussion)
  polish     rewrite a human passage as a careful academic editor
  humanise   rewrite a human passage to sound natural and unlike typical AI writing
  continue   continue from the opening of a human passage (the human prefix is stored apart from the output)

Output: data/ai_detection/gen/<split>/<model>.jsonl, one line per job (append-only; finished job ids are skipped).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_eval_set import chunks_of, norm, split_of  # noqa: E402

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.textutils import sentences, word_count  # noqa: E402

PAPERS = PROJECT_ROOT / "data" / "ai_detection" / "datasets" / "pmc_baseline" / "papers.jsonl"
GEN_DIR = PROJECT_ROOT / "data" / "ai_detection" / "gen"
MODELS_DIR = PROJECT_ROOT / "models" / "gen"  # one folder per model, holding its GGUF
PMC_PLAN = [("fit", 0.5), ("calib", 0.25), ("test", 0.25)]  # same as build_section_set.py
SECTIONS = ("abstract", "introduction", "methods", "results", "discussion", "conclusion")
TASKS = ("generate", "polish", "humanise", "continue")
HEADING = {"abstract": "Abstract", "introduction": "Introduction", "methods": "Methods", "results": "Results",
           "discussion": "Discussion", "conclusion": "Conclusion"}
DISCIPLINES = {"microbiology_immunology": "microbiology and immunology", "ecology_environment": "ecology and environmental science",
               "agriculture_plants": "agriculture and plant science", "materials_chemistry": "materials science and chemistry",
               "physics_engineering": "physics and engineering"}
KEEP = ("Keep every citation marker (such as [12] or (Smith et al., 2019)), every figure and table reference and "
        "every number exactly as they are.")

SYSTEMS = [
    "You are a helpful assistant for researchers.",
    "You are an experienced scientific writer helping authors prepare journal manuscripts.",
    "You help scientists write and edit papers. Reply with the requested text only.",
]
PROMPTS = {
    "generate": [
        "Below is the abstract of {a_discipline} research article published in {journal}. Write the {heading} "
        "section of this article, about {words} words, as continuous prose without subheadings. Use in-text citations "
        "in numbered square-bracket style (e.g. [4], [7,8]) where the literature would be cited, and refer to figures "
        "or tables where natural. Include specific quantitative details consistent with the abstract.\n\n{source}",
        "Draft the {heading} for {a_discipline} paper in {journal} based on this summary. Aim for roughly {words} "
        "words of plain paragraphs, no headings or bullet points. Cite prior work with numbered references like [3] "
        "and mention figures or tables where appropriate.\n\nSummary:\n{source}",
        "I'm writing up my study for {journal}. Using the abstract below, write my {heading} section (about {words} "
        "words). Write it the way a researcher in {discipline} would, with numbered citations [n] and concrete "
        "numbers.\n\n{source}",
    ],
    "generate_abstract": [
        "Below are the results and discussion of {a_discipline} research article published in {journal}. Write the "
        "abstract for this article in about {words} words, as one or two paragraphs without headings.\n\n{source}",
        "Write a journal abstract (roughly {words} words, no subheadings) for {a_discipline} paper with these "
        "findings:\n\n{source}",
    ],
    "polish": [
        "Polish the following passage from the {heading} section of {a_discipline} paper to improve clarity, flow "
        "and academic style. " + KEEP + " Return only the revised passage.\n\n{source}",
        "Please edit this paragraph for a journal submission: fix grammar, improve wording and make it read more "
        "professionally. " + KEEP + " Output the edited text only.\n\n{source}",
        "Act as a native-English academic editor. Revise the text below so it reads fluently and precisely. "
        + KEEP + "\n\n{source}",
    ],
    "humanise": [
        "Rewrite the following passage from {a_discipline} paper so that it sounds natural and written by a human "
        "researcher, not by an AI: vary sentence length, avoid stock phrases such as 'moreover', 'crucial', "
        "'delve' or 'in conclusion', and do not over-polish. " + KEEP + " Return only the rewritten passage.\n\n{source}",
        "Paraphrase this text in your own words so that AI detectors would not flag it. It should read like a real "
        "scientist wrote it, a little plain and direct. " + KEEP + "\n\n{source}",
        "Rewrite this {heading} text in a relaxed but still scientific voice, the way an experienced researcher "
        "writes a first draft: concrete, sometimes terse, no flowery transitions. " + KEEP + "\n\n{source}",
    ],
    "continue": [
        "Here is the beginning of the {heading} section of {a_discipline} paper. Continue it with about {words} more "
        "words in the same style, with numbered citations [n] where needed. Return only the continuation.\n\n{source}",
        "Continue writing this {discipline} manuscript text for about {words} words. Keep the same voice and level "
        "of detail and do not repeat what is already written. Output only the new text.\n\n{source}",
    ],
}


def stable_hash(*parts: str) -> int:
    return int(hashlib.sha256("|".join(parts).encode()).hexdigest()[:12], 16)


def load_jobs(split: str) -> list[dict]:
    jobs = []
    for line in PAPERS.read_text(encoding="utf-8").splitlines():
        p = json.loads(line)
        if split_of(p["pmcid"], PMC_PLAN) != split:
            continue
        secs = {s["type"]: norm(s["text"]) for s in p["sections"] if s["type"] in SECTIONS and s["text"].strip()}
        for st, text in secs.items():
            chunks = chunks_of(text)
            if not chunks:
                continue
            for task in TASKS:
                jobs.append({"id": f"{p['pmcid']}:{st}:{task}", "paper": p["pmcid"], "split": split,
                             "section_type": st, "task": task, "discipline": p["discipline"],
                             "journal": p.get("journal") or "a peer-reviewed journal", "non_native": p["non_native"],
                             "_chunks": chunks, "_abstract": secs.get("abstract", ""),
                             "_results": (secs.get("results", "") + "\n\n" + secs.get("discussion", "")).strip()})
    return jobs


def clip_words(text: str, n: int) -> str:
    ss, out, k = sentences(text), [], 0
    for s in ss:
        out.append(s)
        k += word_count(s)
        if k >= n:
            break
    return " ".join(out)


def build_prompt(job: dict, rng: random.Random) -> dict | None:
    task, st = job["task"], job["section_type"]
    chunk = job["_chunks"][rng.randrange(len(job["_chunks"]))]
    target = max(180, min(420, word_count(chunk)))
    prefix = None
    if task == "generate":
        if st == "abstract":
            source, key = clip_words(job["_results"], 600), "generate_abstract"
        else:
            source, key = job["_abstract"], "generate"
        if word_count(source) < 80:
            return None
    elif task in ("polish", "humanise"):
        source, key = chunk, task
    else:  # continue: the first ~35% of a human chunk, whole sentences
        ss = sentences(chunk)
        cut, k = [], 0
        for s in ss:
            if k >= max(60, 0.35 * word_count(chunk)):
                break
            cut.append(s)
            k += word_count(s)
        if len(cut) >= len(ss):
            return None
        prefix = " ".join(cut)
        source, key, target = prefix, "continue", max(150, word_count(chunk) - k)
    tmpl = rng.choice(PROMPTS[key])
    disc = DISCIPLINES.get(job["discipline"], job["discipline"].replace("_", " "))
    a_disc = ("an " if disc[:1].lower() in "aeiou" else "a ") + disc
    prompt = tmpl.format(discipline=disc, a_discipline=a_disc, journal=job["journal"], heading=HEADING[st],
                         words=target, source=source)
    return {"system": rng.choice(SYSTEMS), "prompt": prompt, "template": PROMPTS[key].index(tmpl), "target": target,
            "human_source": chunk if task in ("polish", "humanise") else None, "prefix": prefix,
            "temperature": rng.choice((0.7, 0.8, 0.9, 1.0)), "top_p": rng.choice((0.9, 0.95, 1.0))}


_PREAMBLE_RE = re.compile(r"^(?:sure|certainly|here(?:'s| is| are)|below is|of course)[^\n]*:\s*\n+", re.IGNORECASE)


def clean_output(text: str, section_type: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    text = _PREAMBLE_RE.sub("", text.strip())
    lines = []
    for ln in text.splitlines():
        s = ln.strip()
        if re.fullmatch(r"#+\s*.*|\*\*[^*]{1,60}\*\*:?|(?:" + HEADING[section_type] + r"|Abstract):?", s, re.IGNORECASE):
            continue  # a heading the model added
        lines.append(re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), ln))
    text = "\n".join(lines).strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    return tidy(text)


_TRAILING_META = re.compile(
    r"\n+\s*(?:[(\[]?\s*(?:word count|note)\b[^\n]*|---+[\s\S]*|references?:?\s*\n[\s\S]*|\[author[\s\S]*)$",
    re.IGNORECASE)


def tidy(text: str) -> str:
    """Drop trailing meta paragraphs ("(Note: ...)", "[Note: ...]", "Word count: 250", placeholder reference lists).
    Also used by the set builders on passages generated before a rule was added."""
    prev = None
    while prev != text:
        prev, text = text, _TRAILING_META.sub("", text).strip()
    return text


def is_degenerate(text: str) -> bool:
    """A generation stuck in a loop: more than a fifth of its sentences are repeats."""
    ss = [x.strip() for x in re.split(r"(?<=[.!?])\s+", text) if len(x.split()) > 4]
    return len(ss) >= 3 and 1 - len(set(ss)) / len(ss) > 0.2


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True, help="Folder name under models/gen/")
    ap.add_argument("--split", choices=["fit", "calib", "test"], required=True)
    ap.add_argument("--shard", default="0/1", help="k/N: this model takes shard k of N")
    ap.add_argument("--tasks", default=",".join(TASKS))
    ap.add_argument("--limit", type=int, default=0, help="Cap on total outputs for this model and split (resume-safe)")
    ap.add_argument("--parallel", type=int, default=0, help="Concurrent requests (llama.cpp slots); 0 = model default")
    ap.add_argument("--n-cpu-moe", type=int, default=0, help="MoE layers kept in system RAM; 0 = model default")
    ap.add_argument("--dry-run", type=int, default=0, help="Print N prompts and exit")
    args = ap.parse_args()
    k, n = (int(x) for x in args.shard.split("/"))
    tasks = set(args.tasks.split(","))

    jobs = [j for j in load_jobs(args.split) if j["task"] in tasks and stable_hash(j["id"]) % n == k]
    random.Random(f"order:{args.split}:{args.shard}").shuffle(jobs)
    out_path = GEN_DIR / args.split / f"{args.model}.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out_path.exists():
        for line in out_path.read_text(encoding="utf-8").splitlines():
            try:
                done.add(json.loads(line)["id"])
            except Exception:
                continue  # half-written line from a stopped run
    todo = []
    for j in jobs:
        if j["id"] in done:
            continue
        p = build_prompt(j, random.Random(f"{j['id']}:{args.model}"))
        if p:
            todo.append({**j, **p})
    if args.limit:
        todo = todo[: max(0, args.limit - len(done))]
    print(f"{args.model} {args.split} shard {args.shard}: {len(jobs)} jobs, {len(done)} done, {len(todo)} to run",
          flush=True)
    if args.dry_run:
        for j in todo[: args.dry_run]:
            print("-" * 80, f"\n[{j['id']}] T={j['temperature']} top_p={j['top_p']}\nSYSTEM: {j['system']}\n{j['prompt'][:1500]}")
        return

    if todo:  # nothing left: do not start the server (lets the plan skip finished jobs quickly)
        run_llamacpp(args, todo, out_path)


# llama.cpp server settings per model. MoE models keep some expert layers in system RAM (--n-cpu-moe) so the rest
# fits the 8 GB GPU; "system" False folds the system prompt into the user turn (templates without a system role).
LLAMA_BIN = PROJECT_ROOT / "models" / "bin" / "llama.cpp" / "llama-server.exe"
MODEL_OPTS = {
    "Qwen3-8B": {"chat_kwargs": {"enable_thinking": False}},
    "Qwen3-30B-A3B-Instruct-2507": {"n_cpu_moe": 36, "parallel": 4},
    "gpt-oss-20b": {"n_cpu_moe": 14, "parallel": 4, "chat_kwargs": {"reasoning_effort": "low"}},
    "Mistral-7B-Instruct-v0.3": {"system": False},
    "OLMo-2-1124-7B-Instruct": {"parallel": 4},  # no grouped-query attention: 8 slots of KV cache overflow 8 GB
}


def run_llamacpp(args, todo: list[dict], out_path: Path) -> None:
    import concurrent.futures as cf
    import subprocess
    import urllib.request

    opts = MODEL_OPTS.get(args.model, {})
    gguf = next((MODELS_DIR / args.model).glob("*.gguf"))
    parallel = args.parallel or opts.get("parallel", 8)
    port = 8090
    cmd = [str(LLAMA_BIN), "-m", str(gguf), "--jinja", "-np", str(parallel), "-c", str(2560 * parallel),
           "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "--port", str(port), "--host", "127.0.0.1", "--no-webui"]
    cmd += ["-ngl", "99"]
    if args.n_cpu_moe or opts.get("n_cpu_moe"):  # measured with llama-bench on the 3070: fewer spills into shared memory
        cmd += ["--n-cpu-moe", str(args.n_cpu_moe or opts["n_cpu_moe"])]
    log = (out_path.parent / f"{args.model}.server.log").open("w", encoding="utf-8")
    server = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(600):
            if server.poll() is not None:
                raise SystemExit(f"llama-server exited ({server.returncode}); see {log.name}")
            try:
                with urllib.request.urlopen(base + "/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(1)

        def call(j: dict) -> dict:
            msgs = ([{"role": "system", "content": j["system"]}, {"role": "user", "content": j["prompt"]}]
                    if opts.get("system", True) else [{"role": "user", "content": j["system"] + "\n\n" + j["prompt"]}])
            max_new = int(min(1200, max(400, j["target"] * 2.6)))  # some tokenizers spend ~2 tokens per word here
            body = {"messages": msgs, "temperature": j["temperature"], "top_p": j["top_p"], "max_tokens": max_new,
                    "chat_template_kwargs": opts.get("chat_kwargs", {})}
            t = time.time()
            req = urllib.request.Request(base + "/v1/chat/completions", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=1800) as r:
                resp = json.loads(r.read())
            ch = resp["choices"][0]
            text = clean_output(ch["message"].get("content") or "", j["section_type"])
            rec = {k2: v for k2, v in j.items() if not k2.startswith("_")}
            rec.update({"model": args.model, "label": 1, "text": text, "words": word_count(text),
                        "truncated": ch.get("finish_reason") == "length", "max_new_tokens": max_new,
                        "tokens": resp.get("usage", {}).get("completion_tokens"), "sec": round(time.time() - t, 2)})
            return rec

        t0, n_out, n_tok = time.time(), 0, 0
        with out_path.open("a", encoding="utf-8") as fh, cf.ThreadPoolExecutor(parallel) as pool:
            for fut in cf.as_completed([pool.submit(call, j) for j in todo]):
                try:
                    rec = fut.result()
                except Exception as exc:  # one failed request is retried on the next run
                    print(f"  request failed: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
                    continue
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                n_out += 1
                n_tok += rec.get("tokens") or 0
                if n_out % 20 == 0 or n_out == len(todo):
                    el = time.time() - t0
                    print(f"  {n_out}/{len(todo)}  {el:.0f}s  {n_tok / el:.0f} tok/s  "
                          f"~{(len(todo) - n_out) * el / n_out / 3600:.1f} h left", flush=True)
    finally:
        server.terminate()
        try:
            server.wait(timeout=30)
        except Exception:
            server.kill()
        log.close()

if __name__ == "__main__":
    main()
