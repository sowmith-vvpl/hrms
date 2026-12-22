"""
Fill the designed Asset Handover templates.

Phone/SIM → Excel (openpyxl keeps the original sheet layout).
Other     → PDF overlay on the official Laptop Asset Handover form.
"""

from __future__ import annotations

import io
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List

from openpyxl import load_workbook
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
PHONE_XLSX = TEMPLATE_DIR / "phone_sim_handover.xlsx"
OTHER_PDF = TEMPLATE_DIR / "other_asset_handover.pdf"

PHONE_SHEET = "Asset Hand Over SIMs"
OTHER_MAX_ITEMS = 8  # matches printable rows on the official PDF


def _safe_name(text: str, limit: int = 40) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", (text or "").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return (cleaned or "Employee")[:limit]


def _fmt_date(value: date | datetime | str) -> str:
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.strftime("%d-%b-%Y")
    return str(value or "")


def phone_sim_filename(employee_name: str, handover_date: date) -> str:
    return f"Phone_SIM_Handover_{_safe_name(employee_name)}_{handover_date.strftime('%Y%m%d')}.xlsx"


def other_asset_filename(employee_name: str, handover_date: date) -> str:
    return f"Other_Asset_Handover_{_safe_name(employee_name)}_{handover_date.strftime('%Y%m%d')}.pdf"


def _patch_name_placeholders(ws, name: str) -> None:
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row or 1, max_col=ws.max_column or 1):
        for cell in row:
            if not isinstance(cell.value, str):
                continue
            text = cell.value
            if "Ms./Mr." in text and "...." in text:
                cell.value = re.sub(
                    r"Ms\./Mr\.\s*\.{3,}",
                    f"Ms./Mr. {name}",
                    text,
                    count=1,
                )
                continue
            if "Ms/Mr" in text and ("…" in text or "...." in text or "……" in text):
                cell.value = re.sub(
                    r"Ms/Mr[.…\s]+",
                    f"Ms/Mr {name} ",
                    text,
                    count=1,
                )


def _fill_phone_sheet(ws, data: Dict[str, Any]) -> None:
    name = data["employee_name"]
    code = data["employee_code"]
    dept = data.get("department") or "—"
    transfer = data.get("transfer_no") or ""
    handed = data.get("handed_over_by") or ""
    handover_date = data["handover_date"]
    mobile = data.get("mobile_number") or ""
    sim = data.get("sim_number") or ""
    asset_code = data.get("asset_code") or ""
    particulars = data.get("particulars") or "Mobile Phone + SIM"
    remarks = data.get("remarks") or ""

    ws["C8"] = name
    ws["C9"] = code
    ws["C10"] = dept
    ws["F8"] = transfer
    ws["F9"] = _fmt_date(handover_date)
    ws["F10"] = handed

    ws["B15"] = 1
    ws["C15"] = particulars
    ws["D15"] = asset_code or "—"
    ws["E15"] = 1
    ws["F15"] = f"SIM No: {sim}" if sim else "SIM No: —"

    ws["B16"] = 2
    ws["C16"] = "Company Mobile Number"
    ws["D16"] = "—"
    ws["E16"] = 1
    ws["F16"] = f"Mobile No: {mobile}" if mobile else "Mobile No: —"

    if remarks:
        ws["B17"] = 3
        ws["C17"] = "Remarks"
        ws["D17"] = "—"
        ws["E17"] = "—"
        ws["F17"] = remarks

    ws["B23"] = name
    _patch_name_placeholders(ws, name)


def fill_phone_sim_xlsx(data: Dict[str, Any]) -> bytes:
    """Fill every Asset Handover sheet and open on the Phone/SIM declaration sheet."""
    if not PHONE_XLSX.is_file():
        raise FileNotFoundError("Phone/SIM handover template is missing on the server")

    wb = load_workbook(PHONE_XLSX)

    for sheet_name in list(wb.sheetnames):
        if sheet_name.startswith("Asset Hand Over"):
            _fill_phone_sheet(wb[sheet_name], data)
        elif sheet_name in ("Sheet2", "Sheet3"):
            del wb[sheet_name]

    # Excel opens the active sheet — put SIMs first and mark it active
    if PHONE_SHEET in wb.sheetnames:
        current = wb.sheetnames.index(PHONE_SHEET)
        if current != 0:
            wb.move_sheet(wb[PHONE_SHEET], offset=-current)
        wb.active = wb[PHONE_SHEET]

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def fill_other_asset_pdf(data: Dict[str, Any], items: List[Dict[str, Any]]) -> bytes:
    """Stamp employee + line items onto the official Other Asset PDF."""
    if not OTHER_PDF.is_file():
        raise FileNotFoundError("Other Asset handover template is missing on the server")

    name = data["employee_name"]
    code = data["employee_code"]
    dept = data.get("department") or "—"
    handover_date = data["handover_date"]
    handed = data.get("handed_over_by") or ""

    packet = io.BytesIO()
    page_w, page_h = 792.0, 612.0
    c = canvas.Canvas(packet, pagesize=(page_w, page_h))
    c.setFillColorRGB(0.05, 0.12, 0.22)

    def fit(value: str, font_size: float, max_width: float) -> str:
        text = (value or "").strip()
        if not text:
            return ""
        c.setFont("Helvetica", font_size)
        while text and c.stringWidth(text) > max_width:
            text = text[:-1]
        return text

    def write(x: float, y_from_top: float, value: str, size: float = 9, max_width: float = 120):
        shown = fit(value, size, max_width)
        if not shown:
            return
        c.setFont("Helvetica", size)
        c.drawString(x, page_h - y_from_top, shown)

    write(120, 162, name, 10, max_width=230)
    write(430, 162, code, 10, max_width=90)
    write(610, 162, dept, 10, max_width=120)
    write(190, 247, _fmt_date(handover_date), 10, max_width=160)
    if handed:
        write(520, 247, f"By: {handed}", 8, max_width=200)

    PAD = 10.0
    COLS = {
        "sl": (51.8 + PAD, 114.0 - 51.8 - 2 * PAD),
        "particulars": (114.0 + PAD, 275.2 - 114.0 - 2 * PAD),
        "cft": (275.2 + PAD, 479.8 - 275.2 - 2 * PAD),
        "serial": (479.8 + PAD, 597.5 - 479.8 - 2 * PAD),
        "qty": (597.5 + PAD, 649.1 - 597.5 - 2 * PAD),
        "remarks": (649.1 + PAD, 738.8 - 649.1 - 2 * PAD),
    }
    ROW_TOPS = [287.6, 302.2, 316.7, 331.2, 345.7, 360.2, 374.8, 389.3]
    ROW_H = 14.5
    FONT = 7.5

    limited = list(items or [])[:OTHER_MAX_ITEMS]
    for i, item in enumerate(limited):
        y = ROW_TOPS[i] + (ROW_H * 0.84)
        write(COLS["sl"][0], y, str(i + 1), FONT, COLS["sl"][1])
        write(COLS["particulars"][0], y, str(item.get("particulars") or ""), FONT, COLS["particulars"][1])
        cft = item.get("cft_tag_no") or ""
        if cft in ("—", "-"):
            cft = ""
        write(COLS["cft"][0], y, str(cft), FONT, COLS["cft"][1])
        serial = item.get("serial_number") or ""
        if serial in ("—", "-"):
            serial = ""
        write(COLS["serial"][0], y, str(serial), FONT, COLS["serial"][1])
        write(COLS["qty"][0], y, str(item.get("qty") or "1"), FONT, COLS["qty"][1])
        write(COLS["remarks"][0], y, str(item.get("remarks") or ""), FONT, COLS["remarks"][1])

    write(118, 430, name, 10, max_width=280)

    c.save()
    packet.seek(0)

    base = PdfReader(str(OTHER_PDF))
    overlay = PdfReader(packet)
    writer = PdfWriter()
    page = base.pages[0]
    page.merge_page(overlay.pages[0])
    writer.add_page(page)

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
