"""Stage 6: drive the real API server with the whole-system test set, or soak the worker queue.

    python scripts/ai_detection/run_stage6.py e2e      # 50 files from manifest.jsonl, one at a time
    python scripts/ai_detection/run_stage6.py soak     # 100 PDFs queued at once (citation lookups off)

Starts its own uvicorn server (port 8010) with a separate database and storage folder under
data/ai_detection/stage6/, so the dev database is untouched and the packaged baseline is what gets used. Uploads go
through POST /api/ai-detection/analyses exactly as the dashboard will send them; results are read back with
GET /analyses/{id}. The server process's memory (RSS, including its model-loading children) is sampled throughout.
Writes results_<mode>.jsonl and summary_<mode>.json next to the test files.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import psutil

ROOT = Path(__file__).resolve().parents[2]
S6 = ROOT / "data" / "ai_detection" / "stage6"
API = "/api/ai-detection"
DONE = {"done", "failed"}


class Server:
    def __init__(self, port: int, run_dir: Path, extra_env: dict[str, str]) -> None:
        env = os.environ | {
            "DATABASE_PATH": str(run_dir / "stage6.db"), "AI_STORAGE_DIR": str(run_dir / "storage"),
            "HF_HUB_OFFLINE": "1", "PYTHONIOENCODING": "utf-8", **extra_env,
        }
        self.log = (run_dir / "server.log").open("w", encoding="utf-8")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(port), "--log-level", "warning"],
            cwd=ROOT, env=env, stdout=self.log, stderr=subprocess.STDOUT)
        self.base = f"http://127.0.0.1:{port}"
        self.samples: list[tuple[float, float]] = []
        self._stop = threading.Event()
        for _ in range(120):
            try:
                if httpx.get(f"{self.base}{API}/health/models", timeout=5).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        else:
            raise RuntimeError("server did not start; see server.log")
        threading.Thread(target=self._sample, daemon=True).start()

    def rss_mb(self) -> float:
        try:
            p = psutil.Process(self.proc.pid)
            return sum(q.memory_info().rss for q in [p, *p.children(recursive=True)]) / 1e6
        except psutil.Error:
            return 0.0

    def _sample(self) -> None:
        t0 = time.time()
        while not self._stop.is_set():
            self.samples.append((round(time.time() - t0, 1), round(self.rss_mb(), 1)))
            time.sleep(2)

    def stop(self) -> None:
        self._stop.set()
        self.proc.terminate()
        try:
            self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.close()


def submit(client: httpx.Client, path: Path) -> tuple[int, dict]:
    ctype = {".pdf": "application/pdf", ".tex": "application/x-tex", ".txt": "text/plain"}.get(path.suffix, "")
    r = client.post(f"{API}/analyses", files={"file": (path.name, path.read_bytes(), ctype)}, timeout=120)
    return r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") else {})


def wait(client: httpx.Client, aid: int, timeout: float) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = client.get(f"{API}/analyses/{aid}", timeout=60).json()
        if d.get("status") in DONE:
            return d
        time.sleep(1)
    return {"status": "timeout"}


def summarise(path: Path, d: dict, http: int, err: dict, secs: float, kind: str = "", expect: str = "") -> dict:
    s = d  # the detail response is flat: summary fields sit next to sections and citations
    secs_scored = [x for x in d.get("sections", []) if x.get("scored")]
    return {
        "file": path.name, "kind": kind, "expect": expect, "http": http, "status": d.get("status"),
        "error": d.get("error_message") or err.get("detail"), "seconds": round(secs, 1),
        "overall_band": s.get("overall_band"), "overall_score": s.get("overall_score"),
        "calibrated": s.get("baseline_version") is not None, "baseline_version": s.get("baseline_version"),
        "word_count": s.get("word_count"), "scored_words": s.get("scored_word_count"),
        "sections": [(x["section_type"], x.get("band"), x.get("score")) for x in secs_scored],
        "n_sections": len(d.get("sections", [])), "references": s.get("reference_count"),
        "citation_counts": s.get("citation_counts"), "citation_flag": s.get("citation_flag"),
        "warnings": s.get("warnings") or [],
        "section_warnings": sorted({w for x in d.get("sections", []) for w in (x.get("warnings") or [])}),
        "parser": s.get("parser"),
    }


def run_e2e(args: argparse.Namespace) -> None:
    manifest = [json.loads(line) for line in (S6 / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if line]
    run_dir = S6 / "run_e2e"
    run_dir.mkdir(exist_ok=True)
    srv = Server(args.port, run_dir, {"AI_CITATION_LOOKUPS": "1" if args.lookups else "0"})
    out = []
    try:
        with httpx.Client(base_url=srv.base) as c:
            for i, m in enumerate(manifest, 1):
                path = S6 / "files" / m["file"]
                t0 = time.time()
                http, body = submit(c, path)
                d = wait(c, body["id"], args.timeout) if http == 202 else {"status": "rejected"}
                row = summarise(path, d, http, body, time.time() - t0, m["kind"], m["expect"])
                out.append(row)
                print(f"[{i:>2}/{len(manifest)}] {m['kind']:<12} {m['file'][:34]:<34} {row['status']:<9} "
                      f"{row['seconds']:>6}s band={row['overall_band']} refs={row['references']} "
                      f"err={(row['error'] or '')[:60]}", flush=True)
    finally:
        srv.stop()
    write(run_dir, "e2e", out, srv)


def run_soak(args: argparse.Namespace) -> None:
    names = [n for n in (S6 / "soak.txt").read_text(encoding="utf-8").split() if n]
    run_dir = S6 / "run_soak"
    run_dir.mkdir(exist_ok=True)
    srv = Server(args.port, run_dir, {"AI_CITATION_LOOKUPS": "0"})
    out = []
    try:
        with httpx.Client(base_url=srv.base) as c:
            t0 = time.time()
            ids = {}
            for n in names:
                http, body = submit(c, S6 / "soak" / n)
                ids[n] = (http, body)
            print(f"queued {len(ids)} in {time.time() - t0:.0f}s; rss {srv.rss_mb():.0f} MB", flush=True)
            for i, (n, (http, body)) in enumerate(ids.items(), 1):
                d = wait(c, body["id"], args.timeout * len(names)) if http == 202 else {"status": "rejected"}
                out.append(summarise(S6 / "soak" / n, d, http, body, time.time() - t0, "soak"))
                if i % 10 == 0:
                    print(f"  {i}/{len(names)} done after {time.time() - t0:.0f}s; rss {srv.rss_mb():.0f} MB", flush=True)
            total = time.time() - t0
    finally:
        srv.stop()
    write(run_dir, "soak", out, srv, total=total)


def write(run_dir: Path, mode: str, out: list[dict], srv: Server, total: float | None = None) -> None:
    (run_dir / f"results_{mode}.jsonl").write_text("\n".join(json.dumps(r) for r in out) + "\n", encoding="utf-8")
    rss = [m for _, m in srv.samples if m]
    status: dict[str, int] = {}
    for r in out:
        status[r["status"]] = status.get(r["status"], 0) + 1
    done = [r for r in out if r["status"] == "done"]
    summary = {
        "mode": mode, "n": len(out), "status": status,
        "bands": {b: sum(r["overall_band"] == b for r in done) for b in ("low", "moderate", "elevated", None)},
        "uncalibrated": sum(1 for r in done if not r["calibrated"]),
        "rss_mb": {"first": rss[0] if rss else None, "after_warmup": rss[min(len(rss) - 1, 15)] if rss else None,
                   "peak": max(rss) if rss else None, "last": rss[-1] if rss else None},
        "rss_samples": srv.samples[::5],
    }
    if total is not None:
        summary["total_seconds"] = round(total, 1)
        summary["papers_per_minute"] = round(len(done) / (total / 60), 2)
        summary["words_per_second"] = round(sum(r["scored_words"] or 0 for r in done) / total, 1)
    (run_dir / f"summary_{mode}.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "rss_samples"}, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["e2e", "soak"])
    ap.add_argument("--port", type=int, default=8010)
    ap.add_argument("--timeout", type=float, default=600, help="Seconds to wait for one analysis")
    ap.add_argument("--no-lookups", dest="lookups", action="store_false", help="e2e without citation lookups")
    args = ap.parse_args()
    (run_e2e if args.mode == "e2e" else run_soak)(args)


if __name__ == "__main__":
    main()
