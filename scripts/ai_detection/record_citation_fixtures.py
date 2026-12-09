"""Re-record the API responses that the citation tests replay (run only when the matcher's queries change).

    python scripts/ai_detection/record_citation_fixtures.py

Reads tests/fixtures/ai_detection/citations/references.json, checks every reference live against CrossRef,
OpenAlex, Semantic Scholar and doi.org, and saves each response to recorded_lookups.json. No contact address or API
key is sent, so none ends up in the fixtures. Prints each reference's status next to the expected one.
"""

from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.config import PROJECT_ROOT  # noqa: E402
from backend.services.ai_detection.citations.checker import check_references  # noqa: E402
from backend.services.ai_detection.citations.extract import parse_reference  # noqa: E402
from backend.services.ai_detection.citations.lookup import requests_get  # noqa: E402
from backend.services.ai_detection.settings import load_settings  # noqa: E402

FIX = PROJECT_ROOT / "tests" / "fixtures" / "ai_detection" / "citations"


def fixture_key(url: str, params: dict) -> str:
    keep = sorted((k, str(v)) for k, v in params.items() if k not in ("mailto", "api_key"))
    return url + ("?" + "&".join(f"{k}={v}" for k, v in keep) if keep else "")


def _trim(body):
    """Keep fixtures small: only the fields the parsers read, and at most 8 authors per record."""
    if not isinstance(body, dict):
        return body
    def cr(m):
        return {k: (v[:8] if k == "author" else v) for k, v in m.items()
                if k in ("DOI", "title", "subtitle", "author", "issued", "container-title", "type", "published-print",
                         "published-online")}
    def oa(w):
        out = {k: w.get(k) for k in ("doi", "display_name", "publication_year", "type")}
        out["authorships"] = [{"author": {"display_name": (a.get("author") or {}).get("display_name")}}
                              for a in (w.get("authorships") or [])[:8]]
        src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name")
        out["primary_location"] = {"source": {"display_name": src}}
        return out
    msg = body.get("message")
    if isinstance(msg, dict) and "items" in msg:
        return {"message": {"items": [cr(m) for m in msg["items"]]}}
    if isinstance(msg, dict):
        return {"message": cr(msg)}
    if "results" in body:
        return {"results": [oa(w) for w in body["results"]]}
    if "display_name" in body:
        return oa(body)
    if "data" in body:
        return {"data": [{k: (v[:8] if k == "authors" else v) for k, v in d.items()} for d in body["data"]]}
    if "title" in body and "externalIds" in body:
        return {k: (v[:8] if k == "authors" else v) for k, v in body.items()}
    return body


def main() -> None:
    cases = json.loads((FIX / "references.json").read_text(encoding="utf-8"))
    recorded: dict[str, list] = {}

    def recording_get(url, params, headers, timeout):
        status, body = requests_get(url, params, headers, timeout)
        recorded[fixture_key(url, params)] = [status, _trim(body)]
        return status, body

    settings = dataclasses.replace(load_settings(), citation_contact_email="", openalex_api_key="",
                                   semantic_scholar_api_key="", citation_workers=1)
    refs = [parse_reference(i, c["text"]) for i, c in enumerate(cases)]
    results = check_references(refs, settings, http_get=recording_get)
    bad = 0
    for case, res in zip(cases, results):
        ok = res["status"] == case["expect"] or (case["expect"] == "not_mismatch" and res["status"] != "mismatch")
        bad += not ok
        print(f"{'ok ' if ok else 'BAD'} {res['status']:<10} (want {case['expect']:<12}) {case['note']:<40} {res['reason'][:90]}")
    (FIX / "recorded_lookups.json").write_text(json.dumps(recorded, indent=0, ensure_ascii=False), encoding="utf-8")
    print(f"\n{len(recorded)} responses recorded; {bad} unexpected statuses")


if __name__ == "__main__":
    main()
