"""
Fill Best Employee / Best Performer Word certificates and export exact PDFs.

Templates keep every graphic, font and layout from the designed .docx files.
Placeholders are whole runs like [Employee Full Name]; we swap text inside the
DOCX XML, then Microsoft Word saves as PDF so the output matches the Word file.
"""

from __future__ import annotations

import calendar
import logging
import re
import shutil
import tempfile
import threading
import time
import uuid
from datetime import date
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
_WORD_LOCK = threading.Lock()

CERTIFICATE_TYPES: Dict[str, Dict[str, Any]] = {
    "best_employee": {
        "key": "best_employee",
        "title": "Best Employee of the Month",
        "description": "Excellence honor for ownership, reliability, and leadership impact.",
        "template": "best_employee.docx",
        "file_stem": "Best_Employee_of_the_Month",
    },
    "best_performer": {
        "key": "best_performer",
        "title": "Best Performer of the Month",
        "description": "Achievement award for target delivery and measurable results.",
        "template": "best_performer.docx",
        "file_stem": "Best_Performer_of_the_Month",
    },
}

_PLACEHOLDERS = (
    "[Employee Full Name]",
    "[EMP-ID]",
    "[DEPARTMENT / TEAM]",
    "[Month YYYY]",
    "[MONTH YYYY]",
)


class CertificateError(ValueError):
    """User-facing certificate input / generation problem."""


def list_types() -> list[dict]:
    return [
        {
            "key": meta["key"],
            "title": meta["title"],
            "description": meta["description"],
        }
        for meta in CERTIFICATE_TYPES.values()
    ]


def get_type(key: str) -> dict:
    meta = CERTIFICATE_TYPES.get((key or "").strip())
    if not meta:
        raise CertificateError("Unknown certificate type")
    path = TEMPLATE_DIR / meta["template"]
    if not path.is_file():
        raise CertificateError("Certificate template is missing on the server")
    return {**meta, "path": path}


def parse_award_month(value: str) -> Tuple[date, str]:
    """Accept YYYY-MM → (first-of-month date, 'March 2026')."""
    raw = (value or "").strip()
    match = re.fullmatch(r"(\d{4})-(\d{2})", raw)
    if not match:
        raise CertificateError("Pick the award month (YYYY-MM)")
    year, month = int(match.group(1)), int(match.group(2))
    if month < 1 or month > 12:
        raise CertificateError("Pick a valid award month")
    if year < 2000 or year > date.today().year + 1:
        raise CertificateError("Pick a valid award year")
    label = f"{calendar.month_name[month]} {year}"
    return date(year, month, 1), label


def _safe_token(text: str, limit: int = 40) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", (text or "").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return (cleaned or "Employee")[:limit]


def file_name(meta: dict, employee_name: str, month_label: str) -> str:
    month_token = _safe_token(month_label.replace(" ", "_"), 20)
    person = _safe_token(employee_name, 36)
    return f"{meta['file_stem']}_{person}_{month_token}.pdf"


def _xml_text(value: str) -> str:
    return escape((value or "").strip(), {"'": "&apos;", '"': "&quot;"})


def fill_docx(template_path: Path, output_path: Path, mapping: Dict[str, str]) -> None:
    """Copy the template zip and replace placeholder strings in document.xml only."""
    replacements = [(ph, _xml_text(mapping[ph])) for ph in _PLACEHOLDERS]
    with ZipFile(template_path, "r") as src, ZipFile(output_path, "w", compression=ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == "word/document.xml":
                xml = data.decode("utf-8")
                for placeholder, value in replacements:
                    if placeholder not in xml:
                        raise CertificateError(f"Template is missing {placeholder}")
                    xml = xml.replace(placeholder, value)
                leftover = [ph for ph in _PLACEHOLDERS if ph in xml]
                if leftover:
                    raise CertificateError("Could not fill every certificate field")
                data = xml.encode("utf-8")
            dst.writestr(info, data)


def _docx_to_pdf_word(docx_path: Path, pdf_path: Path) -> None:
    """Use installed Microsoft Word for a layout-identical PDF."""
    try:
        import pythoncom
        import win32com.client  # type: ignore
    except ImportError as exc:
        raise CertificateError(
            "Certificate PDF export needs Microsoft Word and pywin32 on this server"
        ) from exc

    docx_abs = str(docx_path.resolve())
    pdf_abs = str(pdf_path.resolve())
    if pdf_path.exists():
        pdf_path.unlink()

    with _WORD_LOCK:
        pythoncom.CoInitialize()
        word = None
        doc = None
        try:
            word = win32com.client.DispatchEx("Word.Application")
            word.Visible = False
            word.DisplayAlerts = 0
            doc = word.Documents.Open(docx_abs, ReadOnly=True)
            # 17 = wdFormatPDF
            doc.SaveAs(pdf_abs, FileFormat=17)
        except Exception as exc:
            logger.error(f"Word PDF export failed: {type(exc).__name__}: {exc}")
            raise CertificateError(
                "Could not convert the certificate to PDF. Is Microsoft Word available?"
            ) from None
        finally:
            try:
                if doc is not None:
                    doc.Close(False)
            except Exception:
                pass
            try:
                if word is not None:
                    word.Quit()
            except Exception:
                pass
            pythoncom.CoUninitialize()

    # Word sometimes returns before the file is fully flushed
    for _ in range(40):
        if pdf_path.is_file() and pdf_path.stat().st_size > 1000:
            return
        time.sleep(0.05)
    raise CertificateError("Word finished but the PDF file was not created")


def generate_pdf(
    *,
    certificate_key: str,
    full_name: str,
    employee_id: str,
    department: Optional[str],
    award_month: str,
) -> Tuple[bytes, str, str]:
    """
    Fill the designed DOCX and return (pdf_bytes, download_filename, title).
    """
    meta = get_type(certificate_key)
    _, month_label = parse_award_month(award_month)

    name = " ".join((full_name or "").split())
    emp_id = " ".join((employee_id or "").split())
    dept = " ".join((department or "").split()) or "—"
    if not name:
        raise CertificateError("Employee name is required")
    if not emp_id:
        raise CertificateError("Employee ID is required")
    if len(name) > 120 or len(emp_id) > 50 or len(dept) > 120:
        raise CertificateError("A certificate field is too long")

    mapping = {
        "[Employee Full Name]": name,
        "[EMP-ID]": emp_id,
        "[DEPARTMENT / TEAM]": dept,
        "[Month YYYY]": month_label,
        "[MONTH YYYY]": month_label,
    }

    work = Path(tempfile.mkdtemp(prefix="hrms-cert-"))
    try:
        filled = work / f"filled-{uuid.uuid4().hex}.docx"
        pdf_path = work / f"out-{uuid.uuid4().hex}.pdf"
        fill_docx(meta["path"], filled, mapping)
        _docx_to_pdf_word(filled, pdf_path)
        content = pdf_path.read_bytes()
        if len(content) < 1000:
            raise CertificateError("The generated PDF looks empty — please try again")
        return content, file_name(meta, name, month_label), meta["title"]
    finally:
        shutil.rmtree(work, ignore_errors=True)
