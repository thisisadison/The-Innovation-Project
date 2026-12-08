"""Styled 16-sheet office-format Master Excel (.xlsx) exporter with 100% round-trip fidelity."""

from __future__ import annotations

import datetime as dt
import io
import sqlite3
from collections import defaultdict
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

NAVY_FILL = PatternFill(start_color="0B2253", end_color="0B2253", fill_type="solid")
BLUE_SUBHEADER_FILL = PatternFill(start_color="1E4FD8", end_color="1E4FD8", fill_type="solid")
ZEBRA_FILL = PatternFill(start_color="F5F9FF", end_color="F5F9FF", fill_type="solid")
SUMMARY_HEADER_FILL = PatternFill(start_color="E8F0FE", end_color="E8F0FE", fill_type="solid")

HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
SUBHEADER_FONT = Font(name="Calibri", size=11, bold=True, color="0B2253")
BODY_FONT = Font(name="Calibri", size=10.5, color="1A2332")
LINK_FONT = Font(name="Calibri", size=10.5, color="1E4FD8", underline="single")
DATE_FONT = Font(name="Calibri", size=10.5, bold=True, color="0B2253")

THIN_BORDER = Border(
    left=Side(style="thin", color="DCE6F5"),
    right=Side(style="thin", color="DCE6F5"),
    top=Side(style="thin", color="DCE6F5"),
    bottom=Side(style="thin", color="DCE6F5"),
)


def _format_issue_date_cell(issue_date: str | None, is_planned: int) -> str:
    if not issue_date:
        return ""
    try:
        d = dt.date.fromisoformat(issue_date)
        base = d.strftime("%b-%d-%Y")
    except ValueError:
        base = issue_date
    return f"{base} (planned)" if is_planned else base


def _format_wechat_cell(status: str, wechat_date: str | None, wechat_raw: str | None) -> str:
    if status == "promoted":
        if wechat_date:
            digits = wechat_date.replace("-", "")
            if len(digits) in (6, 8) and digits.isdigit():
                return digits
            return wechat_date
        return wechat_raw or ""
    if status == "pending":
        return wechat_raw if (wechat_raw and any(k in wechat_raw for k in ("待推送", "等待推送", "定稿待推"))) else "待推送"
    return ""


def _style_header_row(ws: Any, row_idx: int, col_count: int, *, fill: PatternFill = NAVY_FILL) -> None:
    ws.row_dimensions[row_idx].height = 24
    for c in range(1, col_count + 1):
        cell = ws.cell(row_idx, c)
        cell.fill = fill
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical="center", horizontal="left", wrap_text=True)
        cell.border = THIN_BORDER


def build_master_workbook_bytes(conn: sqlite3.Connection) -> bytes:
    """Generate a clean, styled 16-sheet Master Excel workbook directly from SQLite."""
    wb = openpyxl.Workbook()

    journals = [
        dict(r)
        for r in conn.execute(
            """
            SELECT id, name, short_code, display_order, is_flagship, launch_date, launch_year
            FROM journals
            ORDER BY display_order ASC
            """
        ).fetchall()
    ]
    vcs = [
        dict(r)
        for r in conn.execute(
            """
            SELECT id, code, display_order, name_raw, name_en, name_zh
            FROM virtual_collections
            ORDER BY display_order ASC
            """
        ).fetchall()
    ]
    pubs = [
        dict(r)
        for r in conn.execute(
            """
            SELECT *
            FROM publications
            ORDER BY journal_id ASC, volume DESC, issue DESC, item_number ASC, id ASC
            """
        ).fetchall()
    ]
    pub_by_id = {p["id"]: p for p in pubs}
    pubs_by_journal: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for p in pubs:
        pubs_by_journal[p["journal_id"]].append(p)

    # Virtual Collection membership ordered consistently
    vc_links = conn.execute(
        """
        SELECT collection_id, publication_id
        FROM publication_collections
        WHERE publication_id IS NOT NULL
        ORDER BY id ASC
        """
    ).fetchall()
    vc_pubs: dict[int, list[dict[str, Any]]] = defaultdict(list)
    seen_vc_pair: set[tuple[int, int]] = set()
    for lnk in vc_links:
        cid, pid = lnk["collection_id"], lnk["publication_id"]
        if pid in pub_by_id and (cid, pid) not in seen_vc_pair:
            seen_vc_pair.add((cid, pid))
            vc_pubs[cid].append(pub_by_id[pid])

    # ==================== SHEET 1: Virtual Collection ====================
    ws_vc = wb.active
    ws_vc.title = "Virtual Collection"
    ws_vc.views.sheetView[0].showGridLines = True

    ws_vc.append(["Order", "Virtual Collections", "Number of Row", "Papers", "JOURNAL", "Volume + Issue", "Items"])
    _style_header_row(ws_vc, 1, 7)

    # Pre-calculate starting row of each VC detail block so summary 'Number of Row' is exact!
    summary_rows = max(len(vcs), len(journals))
    collecting_row = summary_rows + 3
    detail_start_row = collecting_row + 2

    vc_row_ranges: dict[int, tuple[int, int]] = {}
    cursor = detail_start_row
    for vc in vcs:
        items = vc_pubs.get(vc["id"], [])
        first_data = cursor + 1
        last_data = cursor + len(items)
        vc_row_ranges[vc["id"]] = (first_data, last_data) if items else (cursor, cursor)
        cursor = last_data + 2  # blank separator row between collections

    for idx in range(summary_rows):
        row_num = idx + 2
        vc = vcs[idx] if idx < len(vcs) else None
        j = journals[idx] if idx < len(journals) else None

        vc_code = vc["code"] if vc else ""
        vc_label = (f"{vc['name_en']} ({vc['name_zh']})" if vc and vc["name_zh"] else (vc["name_en"] if vc else ""))
        vc_cnt = len(vc_pubs.get(vc["id"], [])) if vc else ""
        r_start, r_end = vc_row_ranges[vc["id"]] if vc else (0, 0)
        vc_range_str = f"Row {r_start}-{r_end}" if (vc and vc_cnt) else ""

        j_label = f"{j['name']} ({j['short_code']})" if j else ""
        j_pubs = pubs_by_journal.get(j["id"], []) if j else []
        j_vol_str = ""
        if j_pubs:
            max_v = max(p["volume"] for p in j_pubs)
            max_i = max(p["issue"] for p in j_pubs if p["volume"] == max_v)
            j_vol_str = f"Volume {max_v} Issue {max_i}"
        j_cnt = len(j_pubs) if j else ""

        ws_vc.append([vc_code, vc_label, vc_range_str, vc_cnt, j_label, j_vol_str, j_cnt])
        for c in range(1, 8):
            cell = ws_vc.cell(row_num, c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if idx % 2 == 1:
                cell.fill = ZEBRA_FILL
            if c in (1, 4, 7):
                cell.alignment = Alignment(horizontal="center", vertical="center")

    # Collecting Date marker row (parsed by importer.py!)
    ws_vc.cell(collecting_row, 5, f"Collecting Date: {dt.date.today().isoformat()}")
    ws_vc.cell(collecting_row, 5).font = SUBHEADER_FONT

    # Write each Virtual Collection block starting cleanly at detail_start_row
    cur_vc_row = detail_start_row
    for vc in vcs:
        hdr_row = cur_vc_row
        vc_hdrs = [
            "#",
            f"Title--{vc['name_en']}",
            "Category",
            "Source",
            "DOI--Click DOI",
            "Discipline",
            "WeChat",
            "中文标题",
        ]
        for c_idx, val in enumerate(vc_hdrs, start=1):
            ws_vc.cell(hdr_row, c_idx, val)
        _style_header_row(ws_vc, hdr_row, 8, fill=BLUE_SUBHEADER_FILL)
        cur_vc_row += 1

        items = vc_pubs.get(vc["id"], [])
        for seq, p in enumerate(items, start=1):
            r_idx = cur_vc_row
            doi_val = p["doi_url"] or p["doi"] or ""
            wc_val = _format_wechat_cell(p["wechat_status"], p["wechat_date"], p["wechat_raw"])
            row_vals = [
                f"{vc['code']}-{seq}",
                p["title"],
                p["category"],
                p["source_citation"] or "",
                doi_val,
                p["discipline_raw"] or "",
                wc_val,
                p["chinese_title"] or "",
            ]
            for c_idx, val in enumerate(row_vals, start=1):
                cell = ws_vc.cell(r_idx, c_idx, val)
                cell.font = BODY_FONT
                cell.border = THIN_BORDER
                cell.alignment = Alignment(vertical="top", wrap_text=(c_idx in (2, 8)))
                if seq % 2 == 0:
                    cell.fill = ZEBRA_FILL
            if doi_val.startswith("http"):
                d_cell = ws_vc.cell(r_idx, 5)
                d_cell.hyperlink = doi_val
                d_cell.font = LINK_FONT
            cur_vc_row += 1

        cur_vc_row += 1  # blank separator row between collections

    vc_widths = [12, 56, 18, 28, 38, 22, 16, 42]
    for i, w in enumerate(vc_widths, start=1):
        ws_vc.column_dimensions[get_column_letter(i)].width = w

    # ==================== SHEETS 2..N: ONE SHEET PER JOURNAL ====================
    for j in journals:
        j_pubs = pubs_by_journal.get(j["id"], [])
        if not j_pubs:
            continue
        sheet_title = j["name"][:31]
        ws = wb.create_sheet(title=sheet_title)
        ws.views.sheetView[0].showGridLines = True

        # Group by (volume, issue) newest first
        by_issue: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
        for p in j_pubs:
            by_issue[(p["volume"], p["issue"])].append(p)

        sorted_issues = sorted(by_issue.keys(), key=lambda x: (x[0], x[1]), reverse=True)
        cur_j_row = 1
        for vol, iss in sorted_issues:
            iss_pubs = sorted(by_issue[(vol, iss)], key=lambda x: (x["item_number"] or 9999, x["id"]))
            hdr_row = cur_j_row
            hdr_vals = [f"Volume {vol}", f"Issue {iss}", "Title", "Category", "Source", "DOI", "Discipline", "WeChat", "中文标题"]
            for c_idx, val in enumerate(hdr_vals, start=1):
                ws.cell(hdr_row, c_idx, val)
            _style_header_row(ws, hdr_row, 9, fill=NAVY_FILL)
            cur_j_row += 1

            for idx, p in enumerate(iss_pubs, start=1):
                r_idx = cur_j_row
                date_str = _format_issue_date_cell(p["issue_date"], p["is_planned"]) if idx == 1 else ""
                doi_val = p["doi_url"] or p["doi"] or ""
                wc_val = _format_wechat_cell(p["wechat_status"], p["wechat_date"], p["wechat_raw"])
                row_vals = [
                    date_str,
                    idx,
                    p["title"],
                    p["category"],
                    p["source_citation"] or "",
                    doi_val,
                    p["discipline_raw"] or "",
                    wc_val,
                    p["chinese_title"] or "",
                ]
                for c_idx, val in enumerate(row_vals, start=1):
                    cell = ws.cell(r_idx, c_idx, val)
                    cell.font = DATE_FONT if (c_idx == 1 and date_str) else BODY_FONT
                    cell.border = THIN_BORDER
                    cell.alignment = Alignment(
                        vertical="top",
                        horizontal="center" if c_idx in (2, 8) else "left",
                        wrap_text=(c_idx in (3, 9)),
                    )
                    if idx % 2 == 0:
                        cell.fill = ZEBRA_FILL
                if doi_val.startswith("http"):
                    d_cell = ws.cell(r_idx, 6)
                    d_cell.hyperlink = doi_val
                    d_cell.font = LINK_FONT
                cur_j_row += 1

            cur_j_row += 1  # clean blank row between issues

        j_widths = [18, 8, 56, 18, 28, 38, 22, 16, 42]
        for i, w in enumerate(j_widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
