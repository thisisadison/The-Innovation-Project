"""Time and memory budget check for one paper on this machine.

Stage 2 gate on the 32 GB target laptop: <= 120 s warm inference; peak RAM <= 8 GB (`laptop`) or <= 14 GB
(`laptop-large`).

    python scripts/ai_detection/benchmark_laptop.py tests/fixtures/ai_detection/human_style.txt --scale-to-words 8000
    python scripts/ai_detection/benchmark_laptop.py paper.pdf --detectors encoder,binoculars --json out.json

Reports per-detector model-load time, inference time and peak process RAM, using the current AI_PROFILE settings.
``--scale-to-words`` repeats the paper's paragraphs to simulate a longer manuscript.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import psutil  # noqa: E402

from backend.services.ai_detection.chunker import chunk_section  # noqa: E402
from backend.services.ai_detection.detectors.base import DetectorContext  # noqa: E402
from backend.services.ai_detection.detectors.registry import get_detectors  # noqa: E402
from backend.services.ai_detection.ingest import extract, source_type_for  # noqa: E402
from backend.services.ai_detection.sections import split_sections  # noqa: E402
from backend.services.ai_detection.settings import load_settings  # noqa: E402
from backend.services.ai_detection.textutils import word_count  # noqa: E402


class PeakRSS:
    """Samples this process's resident memory in the background."""

    def __init__(self, interval: float = 0.1) -> None:
        self.proc = psutil.Process()
        self.interval = interval
        self.peak = self.proc.memory_info().rss
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            self.peak = max(self.peak, self.proc.memory_info().rss)
            time.sleep(self.interval)

    def __enter__(self) -> "PeakRSS":
        self._t.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._t.join()
        self.peak = max(self.peak, self.proc.memory_info().rss)


def gb(n: int) -> float:
    return round(n / 2**30, 2)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paper", type=Path)
    ap.add_argument("--detectors", default=None, help="Comma list; default = AI_DETECTORS from settings")
    ap.add_argument("--scale-to-words", type=int, default=0)
    ap.add_argument("--json", type=Path, default=None, help="Also write results to this JSON file")
    ap.add_argument("--max-seconds", type=float, default=120.0, help="Warm-inference time budget")
    ap.add_argument("--max-gb", type=float, default=None, help="Peak RAM budget (default: 8 laptop, 14 laptop-large)")
    args = ap.parse_args()

    settings = load_settings()
    if args.detectors:
        settings = replace(settings, detectors=tuple(d.strip() for d in args.detectors.split(",") if d.strip()))
    source_type = source_type_for(args.paper.name)
    if source_type is None:
        sys.exit("paper must be .pdf, .tex or .txt")

    doc = extract(args.paper, source_type)
    sections = [s for s in split_sections(doc.blocks, doc.headings) if s.scored_type]
    if args.scale_to_words:
        base_words = sum(s.word_count for s in sections) or 1
        reps = max(1, round(args.scale_to_words / base_words))
        for s in sections:
            s.paragraphs = s.paragraphs * reps
    work: list[tuple[str, list[str]]] = []
    for s in sections:
        chunks = chunk_section(s.paragraphs, target_words=settings.chunk_target_words,
                               max_words=settings.chunk_max_words, min_words=settings.chunk_min_words)
        work.append((s.section_type, [c.text for c in chunks if c.scored]))
    n_chunks = sum(len(t) for _, t in work)
    n_words = sum(word_count(t) for _, ts in work for t in ts)

    proc = psutil.Process()
    print(f"profile={settings.profile} device={settings.device} threads={settings.torch_threads} "
          f"| {n_words} scored words in {n_chunks} chunks | baseline RSS {gb(proc.memory_info().rss)} GB")
    results = {"profile": settings.profile, "threads": settings.torch_threads, "words": n_words,
               "chunks": n_chunks, "detectors": {}}
    total_start = time.perf_counter()
    with PeakRSS() as overall:
        for det in get_detectors(settings):
            ok, reason = det.availability()
            if not ok:
                print(f"  {det.name:<11} unavailable: {reason}")
                results["detectors"][det.name] = {"available": False, "reason": reason}
                continue
            with PeakRSS() as peak:
                t0 = time.perf_counter()
                det.score([work[0][1][0]] if work and work[0][1] else ["warm up text."], DetectorContext("body"))
                load_s = time.perf_counter() - t0  # first call includes model load
                t1 = time.perf_counter()
                for section_type, texts in work:
                    det.score(texts, DetectorContext(section_type))
                infer_s = time.perf_counter() - t1
            row = {"available": True, "version": det.version, "load_s": round(load_s, 2),
                   "infer_s": round(infer_s, 2), "s_per_chunk": round(infer_s / max(1, n_chunks), 3),
                   "peak_rss_gb": gb(peak.peak)}
            results["detectors"][det.name] = row
            print(f"  {det.name:<11} load+first {row['load_s']:>6}s | {n_chunks} chunks {row['infer_s']:>7}s "
                  f"({row['s_per_chunk']}s/chunk) | peak RSS {row['peak_rss_gb']} GB | {det.version}")
    total = time.perf_counter() - total_start
    inference_only = sum(r.get("infer_s", 0) for r in results["detectors"].values())
    results.update(total_s=round(total, 1), inference_s=round(inference_only, 1), peak_rss_gb=gb(overall.peak))
    max_gb = args.max_gb if args.max_gb is not None else {"laptop": 8.0, "laptop-large": 14.0}.get(settings.profile, 8.0)
    verdict = "PASS" if inference_only <= args.max_seconds and overall.peak <= max_gb * 2**30 else "OVER BUDGET"
    results.update(budget=verdict, max_seconds=args.max_seconds, max_gb=max_gb)
    print(f"total {results['total_s']}s (warm inference {results['inference_s']}s) | peak RSS {results['peak_rss_gb']} GB"
          f" | budget (<={args.max_seconds:g} s warm, <={max_gb:g} GB): {verdict}")
    if args.json:
        args.json.write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
