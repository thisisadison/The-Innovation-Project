"""Command-line entry point. See README.md for usage."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # allow `python scripts/download_papers.py`

from dotenv import load_dotenv  # noqa: E402

from backend.services.papers import (  # noqa: E402
    OK,
    WRONG,
    DownloadResult,
    PaperDownloader,
    batch_summary,
    fetch_batch_rows,
    reset_paper,
    verify_pdf,
)

load_dotenv(ROOT / ".env")
warnings.filterwarnings("ignore", message="Unverified HTTPS request")  # verify=False is deliberate for flaky repos


def print_progress(idx: int, total: int, res: DownloadResult) -> None:
    print(f"[{idx:03d}/{total:03d}] {res.status.upper():<13} | {res.doi} | {(res.source or res.error or '')[:140]}", flush=True)


def print_summary(batch: str) -> None:
    summary = batch_summary(batch)
    total = sum(summary.values())
    done = sum(v for k, v in summary.items() if k.startswith("downloaded"))
    print(f"\nSummary: {summary}\nCoverage: {done}/{total} = {100 * done / total if total else 0:.1f}%")


def cmd_run(args: argparse.Namespace) -> None:
    dl = PaperDownloader(output_dir=args.out_dir, email=args.email, openalex_api_key=args.openalex_key,
                         wait_on_rate_limit=args.wait_on_limit, use_headless_browser=not args.no_browser)
    print(f"Batch '{args.batch}': {dl.import_excel(args.excel, batch_name=args.batch)} new DOIs loaded into SQLite.")
    statuses = ["pending", "rate_limited"] + (["needs_manual"] if args.retry_manual else [])
    dl.run_batch(args.batch, statuses=statuses, workers=args.workers, on_progress=print_progress)
    print(f"Updated spreadsheet saved to: {dl.export_excel(args.excel, args.out_excel, batch_name=args.batch)}")
    print_summary(args.batch)


def cmd_assist(args: argparse.Namespace) -> None:
    dl = PaperDownloader(output_dir=args.out_dir)
    dl.run_manual_assist(args.batch, browser_downloads_dir=args.watch_dir)
    print(f"Updated spreadsheet saved to: {dl.export_excel(args.excel, args.out_excel, batch_name=args.batch)}")
    print_summary(args.batch)


def cmd_report(args: argparse.Namespace) -> None:
    rows = fetch_batch_rows(args.batch, statuses=["needs_manual", "rate_limited", "pending", "manual_unavailable"])
    for r in sorted(rows, key=lambda r: (r.get("publisher") or "", r["doi"])):
        print(f"\n{r['doi']}  [{r.get('publisher') or '?'} / {r.get('oa_status') or '?'}]  {r['download_status']}")
        print(f"  why:  {r.get('error_message') or '-'}")
        print(f"  open: {r.get('manual_url') or r.get('landing_url') or 'https://doi.org/' + r['doi']}")
        if args.verbose and r.get("attempt_log"):
            for line in json.loads(r["attempt_log"]):
                print(f"        {line[:160]}")
    print_summary(args.batch)


def cmd_verify(args: argparse.Namespace) -> None:
    out_dir = Path(args.out_dir)
    rows = [r for r in fetch_batch_rows(args.batch) if str(r["download_status"]).startswith("downloaded")]
    counts: dict[str, int] = {}
    print(f"{'VERDICT':<11} {'PAGES':>5}  DOI  |  reason")
    for r in rows:
        path = out_dir / str(r.get("local_file") or "")
        if r.get("local_file") and path.is_file():
            v = verify_pdf(path, r["doi"], r.get("title"))
            verdict, reason, pages = v.verdict, v.reason, v.pages
        else:
            verdict, reason, pages = "MISSING", f"file not found: {path}", None
        counts[verdict] = counts.get(verdict, 0) + 1
        if verdict == OK and not args.all:
            continue
        print(f"{verdict:<11} {pages if pages is not None else '?':>5}  {r['doi']}  |  {reason}")
        if verdict != OK:
            print(f"{'':18}expected: {(r.get('title') or '')[:100]}\n{'':18}file:     {path}")
        if args.fix and verdict in (WRONG, "MISSING"):
            if path.is_file():
                (out_dir / "_rejected").mkdir(exist_ok=True)
                shutil.move(str(path), str(out_dir / "_rejected" / path.name))
            reset_paper(args.batch, r["doi"], reason=f"previous PDF was wrong: {reason}")
            print(f"{'':18}-> moved to _rejected/ and marked needs_manual")
    print(f"\nChecked {len(rows)} PDFs: {counts}")
    if counts.get(WRONG) and not args.fix:
        print("Run again with --fix to move the WRONG ones aside and re-queue them.")
    print("CHECK / UNREADABLE = open the PDF and confirm by eye.")
    print_summary(args.batch)


def cmd_export(args: argparse.Namespace) -> None:
    out = PaperDownloader(output_dir=args.out_dir).export_excel(args.excel, args.out_excel, batch_name=args.batch)
    print(f"Updated spreadsheet saved to: {out}")


def main() -> None:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--batch", default="paper1", help="Batch name in SQLite")
    common.add_argument("--out-dir", default="downloads/paper1", help="Folder for downloaded PDFs")
    excel = argparse.ArgumentParser(add_help=False)
    excel.add_argument("--excel", required=True, help="Input Excel file (e.g. 'Copy of paper1.xlsx')")
    excel.add_argument("--out-excel", default="downloads/paper1_updated.xlsx", help="Updated Excel output path")

    parser = argparse.ArgumentParser(description="DOI -> PDF batch downloader")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("run", parents=[common, excel], help="Download everything still missing")
    p.add_argument("--email", default=os.getenv("UNPAYWALL_EMAIL"), help="Your email (Unpaywall/NCBI polite pool)")
    p.add_argument("--openalex-key", default=os.getenv("OPENALEX_API_KEY"), help="Free OpenAlex API key")
    p.add_argument("--workers", type=int, default=4, help="Papers processed in parallel (HTTP phase)")
    p.add_argument("--no-browser", action="store_true", help="Skip the headless-browser fallback")
    p.add_argument("--retry-manual", action="store_true", help="Also retry rows previously marked needs_manual")
    p.add_argument("--wait-on-limit", action="store_true", help="Sleep 5 min if OpenAlex rate-limits the key")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("assist", parents=[common, excel], help="Download the rest by hand in your browser, guided")
    p.add_argument("--watch-dir", default=None, help="Browser Downloads folder (default ~/Downloads)")
    p.set_defaults(func=cmd_assist)

    p = sub.add_parser("report", parents=[common], help="Explain why each remaining paper failed")
    p.add_argument("-v", "--verbose", action="store_true", help="Show every URL attempted")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("verify", parents=[common], help="Check every downloaded PDF really is the right paper")
    p.add_argument("--all", action="store_true", help="List OK papers too, not just problems")
    p.add_argument("--fix", action="store_true", help="Move WRONG PDFs to _rejected/ and re-queue them")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("export", parents=[common, excel], help="Rebuild the Excel from the database")
    p.set_defaults(func=cmd_export)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
