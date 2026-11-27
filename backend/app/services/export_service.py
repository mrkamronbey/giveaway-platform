"""CSV / XLSX / PDF exports."""
from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Sequence

from app.services.rules import format_local

PARTICIPANT_COLUMNS = [
    ("participant_id", "ID"),
    ("telegram_id", "Telegram ID"),
    ("username", "Username"),
    ("first_name", "Ism (Telegram)"),
    ("last_name", "Familiya (Telegram)"),
    ("full_name", "Ism-familiya"),
    ("phone", "Telefon"),
    ("registered_at", "Ro'yxatdan o'tgan"),
    ("referral_code", "Referal kod"),
    ("referral_link", "Referal havola"),
    ("total_invited", "Jami taklif"),
    ("valid_referrals", "Haqiqiy taklif"),
    ("invalid_referrals", "Bekor taklif"),
    ("is_eligible", "Da'vogar"),
    ("is_subscribed", "Obuna"),
    ("status", "Holat"),
]


def _cell(value) -> object:
    if isinstance(value, bool):
        return "Ha" if value else "Yo'q"
    if value is None:
        return ""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        # CSV/Excel formula injection protection (phone numbers start with '+')
        return "'" + value
    return value


def rows_to_csv(columns: Sequence[tuple[str, str]], rows: Iterable[dict]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([title for _, title in columns])
    for row in rows:
        writer.writerow([_cell(row.get(key)) for key, _ in columns])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def rows_to_xlsx(columns: Sequence[tuple[str, str]], rows: Iterable[dict], sheet_title: str = "Ishtirokchilar") -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook(write_only=False)
    ws = wb.active
    ws.title = sheet_title[:31]
    ws.append([title for _, title in columns])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4F46E5")
    for row in rows:
        ws.append([_cell(row.get(key)) for key, _ in columns])
    for idx, (_, title) in enumerate(columns, start=1):
        ws.column_dimensions[ws.cell(1, idx).column_letter].width = max(12, len(title) + 4)
    ws.freeze_panes = "A2"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


WINNER_COLUMNS = [
    ("position", "#"),
    ("full_name", "Ism-familiya"),
    ("username", "Username"),
    ("telegram_id", "Telegram ID"),
    ("phone", "Telefon"),
    ("valid_referrals", "Haqiqiy takliflar"),
]


def winners_pdf(contest_title: str, draw: dict, winners: list[dict], tz: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f"G'oliblar — {contest_title}")
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"G'oliblar: {contest_title}", styles["Title"]),
        Paragraph(
            f"Draw #{draw['id']} | {format_local(draw['drawn_at'], tz)} | "
            f"Da'vogarlar: {draw['eligible_count']} | Minimal taklif: {draw['min_referrals_at_draw']}",
            styles["Normal"],
        ),
        Paragraph(f"Algoritm: {draw['algorithm']} | Snapshot SHA-256: {draw['snapshot_hash']}", styles["Code"]),
        Spacer(1, 12),
    ]
    data = [[title for _, title in WINNER_COLUMNS]]
    for w in winners:
        data.append([str(w.get(k) if w.get(k) is not None else "") for k, _ in WINNER_COLUMNS])
    table = Table(data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
            ]
        )
    )
    story.append(table)
    doc.build(story)
    return buf.getvalue()
