"""
Draws the filled Exit Interview as a PDF on the company letterhead.

Every position, size, line weight and colour below was measured from the company's own Word form
(VVL Exit Interview), so the printed copy is the same form with the answers filled in. Distances
are in points, measured from the TOP of the page (the page is converted to PDF coordinates only
when something is drawn).

Layout: the form flows from block to block. A block is never cut in half; if it does not fit
above the letterhead footer, it starts the next page. With normal answers this gives exactly the
three pages of the original; very long answers simply run onto an extra page.
"""

import io
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from app.core.config import settings
from app.exit_interview import definition as form
from app.exit_interview import fonts as form_fonts

PAGE_W, PAGE_H = 595.3, 841.9
BACKGROUND = Path(__file__).resolve().parent.parent / "letters" / "assets" / "letterhead.png"
BACKGROUND_RECT = (-31.56, -10.56, 589.68, 835.8)  # x0, top, x1, bottom of the letterhead picture

LABEL = (0.275, 0.275, 0.275)   # form text
INK = (0.04, 0.07, 0.16)        # what was filled in
BORDER = (0.498, 0.498, 0.498)
RULE = (0.749, 0.749, 0.749)
SHADE = (0.929, 0.929, 0.929)
PICKED = (0.82, 0.82, 0.82)

SIZE, HEADING, TITLE_SIZE = 10.0, 11.0, 14.0   # Word reports these as 9.95 / 11.05 / 14.05 (rounding)
LEFT, RIGHT, TEXT_X = 56.70, 538.60, 62.04
CENTER = 297.65
TOP = 91.24                 # where content starts on every page
BOTTOM_LIMIT = 722.0        # the letterhead footer begins below this
BLOCK_GAP = 13.5

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def format_day(iso: Optional[str]) -> str:
    if not iso:
        return ""
    parsed = date.fromisoformat(str(iso)[:10])
    return f"{parsed.day:02d}-{_MONTHS[parsed.month - 1]}-{parsed.year}"


def file_name(header: Dict[str, str]) -> str:
    """e.g. 'Exit Interview - Sowmith - 25-Dec-2026.pdf' (safe on every file system)."""
    name = "".join(ch for ch in str(header.get("employee_name", "")) if ch.isalnum() or ch in " ._-").strip()
    parts = [form.TITLE, name, format_day(header.get("last_working_day"))]
    return " - ".join(p for p in parts if p) + ".pdf"


# ---------------------------------------------------------------- text helpers

def _width(text: str, font: str, size: float) -> float:
    return pdfmetrics.stringWidth(text, font, size)


def wrap(text: str, font: str, size: float, width: float) -> List[str]:
    """Greedy word wrap; blank lines are kept; a word longer than a line is cut."""
    lines: List[str] = []
    for paragraph in str(text).split("\n"):
        if not paragraph.strip():
            lines.append("")
            continue
        current = ""
        for word in paragraph.split(" "):
            trial = word if not current else f"{current} {word}"
            if _width(trial, font, size) <= width:
                current = trial
                continue
            if current:
                lines.append(current)
                current = ""
            while _width(word, font, size) > width:
                cut = 1
                while cut < len(word) and _width(word[: cut + 1], font, size) <= width:
                    cut += 1
                lines.append(word[:cut])
                word = word[cut:]
            current = word
        lines.append(current)
    return lines or [""]


def _fit(text: str, font: str, size: float, width: float, smallest: float = 6.5) -> Tuple[str, float]:
    """The text and the size to draw it at so it stays inside `width` (shrinks, then trims with ...)."""
    current = size
    while current > smallest and _width(text, font, current) > width:
        current = round(current - 0.25, 2)
    if _width(text, font, current) <= width:
        return text, current
    trimmed = text
    while trimmed and _width(trimmed + "...", font, current) > width:
        trimmed = trimmed[:-1]
    return trimmed.rstrip() + "...", current


class _Sheet:
    """A page-by-page canvas that works in distances from the top of the page."""

    def __init__(self, title: str, author: str):
        self.fonts = form_fonts.resolve_fonts()
        self.buffer = io.BytesIO()
        self.pdf = canvas.Canvas(self.buffer, pagesize=(PAGE_W, PAGE_H), pageCompression=1)
        self.pdf.setTitle(title)
        self.pdf.setAuthor(author)
        self.pdf.setSubject(form.TITLE)
        self.background = ImageReader(str(BACKGROUND))
        self.pages = 1
        self.y = TOP
        self._paint_background()

    # ---- pages
    def _paint_background(self) -> None:
        x0, y0, x1, y1 = BACKGROUND_RECT
        self.pdf.drawImage(self.background, x0, PAGE_H - y1, width=x1 - x0, height=y1 - y0, mask="auto")
        self.y = TOP

    def new_page(self) -> None:
        self.pdf.showPage()
        self.pages += 1
        self._paint_background()

    def ensure(self, height: float) -> None:
        """Start a new page unless `height` fits on this one (a page's first block always stays)."""
        if self.y > TOP + 0.01 and self.y + height > BOTTOM_LIMIT:
            self.new_page()

    def finish(self) -> bytes:
        self.pdf.showPage()
        self.pdf.save()
        return self.buffer.getvalue()

    # ---- drawing (y is measured from the top of the page)
    def text(self, x: float, baseline: float, value: str, *, bold: bool = False, size: float = SIZE,
             color=LABEL, align: str = "left", char_space: float = 0.0) -> None:
        font = self.fonts.bold if bold else self.fonts.regular
        if align == "center":
            x -= (_width(value, font, size) + char_space * len(value)) / 2
        self.pdf.setFillColorRGB(*color)
        text = self.pdf.beginText(x, PAGE_H - baseline)
        text.setFont(font, size)
        text.setCharSpace(char_space)
        text.textOut(value)
        self.pdf.drawText(text)

    def width(self, value: str, *, bold: bool = False, size: float = SIZE) -> float:
        return _width(value, self.fonts.bold if bold else self.fonts.regular, size)

    def line(self, x0: float, y0: float, x1: float, y1: float, color=BORDER, weight: float = 0.48) -> None:
        self.pdf.setStrokeColorRGB(*color)
        self.pdf.setLineWidth(weight)
        self.pdf.line(x0, PAGE_H - y0, x1, PAGE_H - y1)

    def fill(self, x0: float, y0: float, x1: float, y1: float, color=SHADE) -> None:
        self.pdf.setFillColorRGB(*color)
        self.pdf.rect(x0, PAGE_H - y1, x1 - x0, y1 - y0, stroke=0, fill=1)

    def tick(self, cx: float, cy: float, size: float = 9.0) -> None:
        """A check mark centred on (cx, cy)."""
        self.pdf.setStrokeColorRGB(*INK)
        self.pdf.setLineWidth(1.5)
        self.pdf.setLineCap(1)
        self.pdf.setLineJoin(1)
        path = self.pdf.beginPath()
        path.moveTo(cx - size * 0.48, PAGE_H - (cy + size * 0.02))
        path.lineTo(cx - size * 0.12, PAGE_H - (cy + size * 0.4))
        path.lineTo(cx + size * 0.5, PAGE_H - (cy - size * 0.42))
        self.pdf.drawPath(path, stroke=1, fill=0)
        self.pdf.setLineCap(0)
        self.pdf.setLineJoin(0)

    def ring(self, cx: float, cy: float, radius: float) -> None:
        self.pdf.setStrokeColorRGB(*INK)
        self.pdf.setLineWidth(1.1)
        self.pdf.circle(cx, PAGE_H - cy, radius, stroke=1, fill=0)

    def checkbox(self, x_open: float, x_close: float, baseline: float, checked: bool) -> None:
        """'[ ]' exactly as on the form, with a tick inside when chosen."""
        self.text(x_open, baseline, "[")
        self.text(x_close, baseline, "]")
        if checked:
            centre = (x_open + self.width("[") + x_close) / 2
            self.tick(centre, baseline - 3.7)

    def value(self, x: float, baseline: float, value: str, width: float, *, size: float = SIZE) -> None:
        """Filled-in text that must stay inside `width` (it shrinks a little, then is trimmed)."""
        if not value:
            return
        shown, used = _fit(value, self.fonts.regular, size, width)
        self.text(x, baseline, shown, size=used, color=INK)


# ---------------------------------------------------------------- blocks

def _title_and_details(sheet: _Sheet, header: Dict[str, str]) -> None:
    top = sheet.y
    # The Word form sets its title slightly condensed (0.5 pt tighter per letter)
    sheet.text(CENTER, top + 12.85, form.TITLE, bold=True, size=TITLE_SIZE, align="center", char_space=-0.5)

    left = (("Employee Name", "employee_name"), ("Employee ID No", "employee_id"),
            ("Reports to", "reports_to"), ("Job Title", "job_title"))
    right = (("Last Working Day", "last_working_day"), ("Resigned Date", "resignation_date"),
             ("Department", "department"))
    for index in range(4):
        baseline = top + 50.65 + index * 27.48
        rule_y = top + 55.0 + index * 27.5
        label, key = left[index]
        sheet.text(59.64, baseline, label)
        sheet.line(156.70, rule_y, 276.70, rule_y, color=(0.275, 0.275, 0.275))
        sheet.value(159.0, rule_y - 3.4, header.get(key, ""), 116.0)
        if index < len(right):
            label, key = right[index]
            value = header.get(key, "")
            if key in ("last_working_day", "resignation_date"):
                value = format_day(value)
            sheet.text(294.72, baseline, label)
            sheet.line(401.70, rule_y, 538.60, rule_y, color=(0.275, 0.275, 0.275))
            sheet.value(404.0, rule_y - 3.4, value, 133.0)
    sheet.y = top + 152.77


def _underline_for_other(sheet: _Sheet, x: float, baseline: float, length: float, text: str) -> None:
    sheet.line(x, baseline + 1.6, x + length, baseline + 1.6, color=(0.275, 0.275, 0.275), weight=0.5)
    sheet.value(x + 2.0, baseline, text, length - 4.0)


def _reason_block(sheet: _Sheet, reason: Dict[str, str]) -> None:
    top = sheet.y
    table = top + 21.63
    sheet.text(CENTER, top + 12.0, "Reason for Separation", bold=True, size=HEADING, align="center")

    sheet.fill(56.85, table + 0.11, 297.80, table + 21.36)
    sheet.fill(297.55, table + 0.11, 538.50, table + 21.36)
    sheet.line(56.46, table, 538.84, table)
    sheet.line(56.46, table + 21.5, 538.84, table + 21.5)
    sheet.line(56.46, table + 169.0, 538.84, table + 169.0)
    sheet.line(LEFT, table - 0.24, LEFT, table + 169.24)
    sheet.line(RIGHT, table + 0.24, RIGHT, table + 169.24)
    sheet.line(297.65, table + 21.26, 297.65, table + 168.76, color=RULE)
    sheet.text(177.2, table + 14.61, "Voluntary", bold=True, align="center")
    sheet.text(418.1, table + 14.61, "Involuntary", bold=True, align="center")

    columns = ((62.04, 77.16, 90.12, 121.92), (303.00, 318.12, 331.08, 362.88))
    for column, group in zip(columns, form.REASON_GROUPS):
        x_open, x_close, x_label, x_other = column
        for index, (key, label) in enumerate(group["reasons"]):
            baseline = table + 36.21 + index * 21.0
            picked = reason.get("group") == group["key"] and reason.get("key") == key
            sheet.checkbox(x_open, x_close, baseline, picked)
            sheet.text(x_label, baseline, label)
            if key == form.OTHER_REASON:
                _underline_for_other(sheet, x_other, baseline, 154.2, reason.get("other_text", "") if picked else "")
    sheet.y = table + 169.0 + BLOCK_GAP


def _comment_box(sheet: _Sheet, title: str, text: str, *, rehire: Optional[str] = None, with_rehire: bool = False) -> None:
    lines = wrap(text, sheet.fonts.regular, SIZE, RIGHT - TEXT_X - 6.0) if text else []
    rows = max(4, len(lines))
    height = 22.5 + 23.5 * rows
    sheet.ensure(height)
    top = sheet.y

    sheet.fill(56.85, top + 0.11, 538.50, top + 22.36)
    sheet.line(56.46, top, 538.84, top)
    for index in range(rows):
        sheet.line(56.46, top + 22.5 + 23.5 * index, 538.84, top + 22.5 + 23.5 * index, color=RULE)
    sheet.line(56.46, top + height, 538.84, top + height)
    sheet.line(LEFT, top - 0.24, LEFT, top + height + 0.24)
    sheet.line(RIGHT, top - 0.24, RIGHT, top + height + 0.24)

    sheet.text(TEXT_X, top + 15.11, title, bold=True)
    if with_rehire:
        sheet.text(320.28, top + 15.19, "Eligible for Rehire", bold=True)
        sheet.checkbox(438.48, 453.60, top + 15.19, rehire == "yes")
        sheet.text(461.64, top + 15.19, "Yes")
        sheet.checkbox(496.44, 511.56, top + 15.19, rehire == "no")
        sheet.text(519.60, top + 15.19, "No")
    for index, line in enumerate(lines):
        if line:
            sheet.text(TEXT_X, top + 22.5 + 23.5 * (index + 1) - 6.8, line, color=INK)
    sheet.y = top + height + BLOCK_GAP


def _question_block(sheet: _Sheet, number: int, label: str, text: str) -> None:
    lines = wrap(text, sheet.fonts.regular, SIZE, RIGHT - TEXT_X - 6.0) if text else []
    rows = max(4, len(lines))
    height = 22.5 + 19.5 * rows
    sheet.ensure(height)
    top = sheet.y

    sheet.fill(56.85, top + 0.16, 538.50, top + 22.41)
    sheet.line(56.46, top, 538.84, top)
    for index in range(rows):
        sheet.line(56.46, top + 22.5 + 19.5 * index, 538.84, top + 22.5 + 19.5 * index, color=RULE)
    sheet.line(56.46, top + height, 538.84, top + height)
    sheet.line(LEFT, top - 0.24, LEFT, top + height + 0.24)
    sheet.line(RIGHT, top - 0.24, RIGHT, top + height + 0.24)

    sheet.text(TEXT_X, top + 15.25, f"{number}.")
    sheet.text(82.08, top + 15.25, label)
    for index, line in enumerate(lines):
        if line:
            sheet.text(TEXT_X, top + 22.5 + 19.5 * (index + 1) - 5.8, line, color=INK)
    sheet.y = top + height


SATISFACTION_HEIGHT = 422.2
SIGNATURE_HEIGHT = 118.0


def _satisfaction_block(sheet: _Sheet, answers: Dict[str, object]) -> None:
    sheet.ensure(SATISFACTION_HEIGHT + SIGNATURE_HEIGHT)  # the signature lines never sit alone on a page
    top = sheet.y
    sheet.text(CENTER, top + 10.81, "Job Satisfaction", bold=True, size=HEADING, align="center")
    sheet.text(56.64, top + 35.17, f"Overall Job Satisfaction Rating ({form.RATING_MIN}-{form.RATING_MAX})", bold=True)

    # ---- rating row
    row_top, row_bottom = top + 43.5, top + 72.0
    cell = (RIGHT - LEFT) / (form.RATING_MAX - form.RATING_MIN + 1)
    rating = answers.get("rating")
    for index, number in enumerate(range(form.RATING_MIN, form.RATING_MAX + 1)):
        x0 = LEFT + cell * index
        if rating == number:
            sheet.fill(x0 + 0.3, row_top + 0.3, x0 + cell - 0.3, row_bottom - 0.3, color=PICKED)
    sheet.line(56.46, row_top, 538.84, row_top)
    sheet.line(56.46, row_bottom, 538.84, row_bottom)
    for index in range(form.RATING_MAX - form.RATING_MIN + 2):
        x = LEFT + cell * index
        sheet.line(x, row_top - 0.24, x, row_bottom + 0.24)
    for index, number in enumerate(range(form.RATING_MIN, form.RATING_MAX + 1)):
        centre = LEFT + cell * index + cell / 2
        sheet.text(centre, top + 61.69, str(number), bold=True, align="center")
        if rating == number:
            sheet.ring(centre, top + 57.8, 10.5)

    # ---- issues table
    sheet.text(56.64, top + 100.33, "Impact of Issues on Job Satisfaction", bold=True)
    table = top + 108.7
    col2, col3 = 318.60, 428.60
    sheet.fill(56.85, table + 0.11, 318.50, table + 28.36)
    sheet.fill(318.75, table + 0.11, 428.50, table + 28.36)
    sheet.fill(428.75, table + 0.11, 538.50, table + 28.36)
    rows = len(form.ISSUES) + 1
    for index in range(rows + 1):
        sheet.line(56.46, table + 28.5 * index, 538.84, table + 28.5 * index)
    for x in (LEFT, col2, col3, RIGHT):
        sheet.line(x, table - 0.24, x, table + 28.5 * rows + 0.24)
    sheet.text(TEXT_X, table + 18.15, "Issue", bold=True)
    sheet.text((col2 + col3) / 2, table + 18.15, "Negative Impact", bold=True, align="center")
    sheet.text((col3 + RIGHT) / 2, table + 18.15, "Positive Impact", bold=True, align="center")

    issues = answers.get("issues") or {}
    for index, (key, label) in enumerate(form.ISSUES):
        row = table + 28.5 * (index + 1)
        baseline = row + 18.21
        sheet.text(TEXT_X, baseline, label)
        if key == form.OTHER_REASON:
            start = TEXT_X + sheet.width("Other ") + 0.0
            _underline_for_other(sheet, start, baseline, 209.0, str(answers.get("issues_other_text") or ""))
        impact = issues.get(key)
        if impact == "negative":
            sheet.tick((col2 + col3) / 2, row + 14.25, 11)
        elif impact == "positive":
            sheet.tick((col3 + RIGHT) / 2, row + 14.25, 11)
    sheet.y = table + 28.5 * rows


def _signature_block(sheet: _Sheet) -> None:
    sheet.ensure(SIGNATURE_HEIGHT)
    top = sheet.y
    for offset, label in ((66.09, "Employee\u2019s Signature"), (106.53, "HR Signature")):
        sheet.text(59.64, top + offset, label, bold=True)
        sheet.line(206.70, top + offset + 4.41, 331.70, top + offset + 4.41, color=LABEL)
        sheet.text(349.68, top + offset, "Date:", bold=True)
        sheet.line(386.70, top + offset + 4.41, 538.60, top + offset + 4.41, color=LABEL)
    sheet.y = top + SIGNATURE_HEIGHT


# ---------------------------------------------------------------- entry point

def render(header: Dict[str, str], answers: Dict[str, object]) -> bytes:
    """The filled form as PDF bytes.

    `header` holds employee_name, employee_id, reports_to, job_title, department, resignation_date,
    last_working_day; `answers` is definition.combined(employee, hr).
    """
    name = header.get("employee_name", "")
    sheet = _Sheet(f"{form.TITLE} - {name}".strip(" -"), settings.COMPANY_NAME)

    _title_and_details(sheet, header)
    _reason_block(sheet, answers.get("reason") or form.empty_reason())
    _comment_box(sheet, "Employee Comments:", str(answers.get("employee_comments") or ""))
    _comment_box(sheet, "HR Comments:", str(answers.get("hr_comments") or ""),
                 rehire=answers.get("eligible_for_rehire"), with_rehire=True)

    sheet.y -= BLOCK_GAP  # questions form one table: no gap before the first one
    sheet.ensure(120.0)
    given = answers.get("answers") or {}
    for number, (key, label) in enumerate(form.QUESTIONS, start=1):
        _question_block(sheet, number, label, str(given.get(key) or ""))

    if sheet.y > TOP + 0.01:
        sheet.y += 20.0  # leave a little air if the satisfaction page shares a sheet with answers
    _satisfaction_block(sheet, answers)
    _signature_block(sheet)
    return sheet.finish()
