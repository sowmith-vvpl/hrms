"""Letter templates: loading, validating what the user typed, and producing the PDF."""

import json
import re
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

from app.core.config import settings
from app.core.dates import today_local
from app.letters import fonts as letter_fonts
from app.letters import renderer
from app.letters.numbers import amount_in_words, format_indian

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
_KEY = re.compile(r"^[a-z0-9_]{1,40}$")
# Letters, digits, spaces and the punctuation that appears in names and job titles. No markup
# characters ({ } * < >) and no control characters can get through.
_TEXT = re.compile(r"^[\w .,&()'’/\-–]+$", re.UNICODE)
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_MONTHS_SPOKEN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sept", "Oct", "Nov", "Dec")
_DATE_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class LetterInputError(ValueError):
    """What the user typed cannot be used. The message is safe to show on screen."""


@lru_cache(maxsize=None)
def _load(key: str) -> dict:
    path = TEMPLATE_DIR / f"{key}.json"
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def get_template(key: str) -> dict:
    if not isinstance(key, str) or not _KEY.match(key) or not (TEMPLATE_DIR / f"{key}.json").is_file():
        raise LetterInputError("Unknown letter type")
    return _load(key)


def list_templates() -> List[dict]:
    keys = sorted(p.stem for p in TEMPLATE_DIR.glob("*.json") if _KEY.match(p.stem))
    return [get_template(k) for k in keys]


def _describe_field(field: dict) -> dict:
    """What the screen needs to draw one input."""
    return {k: field[k] for k in (
        "key", "label", "type", "required", "max_length", "default", "hint", "prefill", "min", "max",
        "min_days", "max_days",
    ) if k in field}


def describe(template: dict) -> dict:
    return {
        "key": template["key"],
        "title": template["title"],
        "description": template.get("description", ""),
        "fields": [_describe_field(f) for f in template["fields"]],
        "font": template_font_status(template),
    }


def font_status() -> dict:
    fonts = letter_fonts.resolve_fonts()
    return {"exact": fonts.exact, "font": fonts.label}


def template_font_status(template: dict) -> dict:
    """The font this template is set in: {exact, font (what is used), family (what the letter is meant to use)}."""
    family = letter_fonts.family_name(template)
    fonts = letter_fonts.resolve_family(family)
    return {"exact": fonts.exact, "font": fonts.label, "family": family}


# ---------------------------------------------------------------- validation

def _clean_text(field: dict, value) -> str:
    text = " ".join(str(value if value is not None else "").split())
    if not text:
        raise LetterInputError(f"{field['label']} is required")
    if len(text) > field.get("max_length", 100):
        raise LetterInputError(f"{field['label']} is too long (at most {field.get('max_length', 100)} characters)")
    if not _TEXT.match(text):
        raise LetterInputError(f"{field['label']} can only use letters, numbers, spaces and . , & ( ) ' / -")
    return text


def _clean_date(field: dict, value) -> str:
    text = str(value or "").strip()
    if not _DATE_ISO.match(text):
        raise LetterInputError(f"Choose a valid date for {field['label']}")
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        raise LetterInputError(f"Choose a valid date for {field['label']}")
    today = today_local()
    if parsed < today + timedelta(days=field.get("min_days", -366)):
        raise LetterInputError(f"{field['label']} is too far in the past")
    if parsed > today + timedelta(days=field.get("max_days", 366)):
        raise LetterInputError(f"{field['label']} is too far in the future")
    return parsed.isoformat()


def _clean_money(field: dict, value) -> int:
    whole = f"Enter a whole number of rupees for {field['label']}"
    if isinstance(value, str):
        value = value.replace(",", "").strip()
        if not value.isdigit():
            raise LetterInputError(whole)
    elif isinstance(value, bool) or not isinstance(value, (int, float)) or (
        isinstance(value, float) and not value.is_integer()
    ):
        raise LetterInputError(whole)
    number = int(value)
    if number < field.get("min", 1):
        raise LetterInputError(f"{field['label']} must be at least {field.get('min', 1)}")
    if number > field.get("max", 99999999):
        raise LetterInputError(f"{field['label']} is too large")
    return number


_CLEANERS = {"text": _clean_text, "date": _clean_date, "money": _clean_money}


def clean_fields(template: dict, raw: Optional[dict]) -> Dict[str, object]:
    """Validate every input against the template. Unknown inputs are refused, not ignored."""
    if not isinstance(raw, dict):
        raise LetterInputError("The letter details are missing")
    specs = {f["key"]: f for f in template["fields"]}
    unknown = sorted(set(raw) - set(specs))
    if unknown:
        raise LetterInputError(f"Unknown detail: {unknown[0]}")
    return {key: _CLEANERS[spec["type"]](spec, raw.get(key)) for key, spec in specs.items()}


# ---------------------------------------------------------------- output

def _format_date(iso: str, display: str) -> str:
    parsed = date.fromisoformat(iso)
    if display == "dd-Mon-yyyy":
        return f"{parsed.day:02d}-{_MONTHS[parsed.month - 1]}-{parsed.year}"
    if display == "d Mon yyyy":
        # "22 Sept 2026", as the relieving letter writes it. The spaces are non-breaking so a date
        # is never split across two lines.
        return f"{parsed.day}\u00a0{_MONTHS_SPOKEN[parsed.month - 1]}\u00a0{parsed.year}"
    return f"{parsed.day:02d}-{parsed.month:02d}-{parsed.year}"


def build_values(template: dict, clean: Dict[str, object]) -> Dict[str, str]:
    values: Dict[str, str] = dict(template.get("constants", {}))
    for spec in template["fields"]:
        raw = clean[spec["key"]]
        if spec["type"] == "date":
            values[spec["key"]] = _format_date(str(raw), spec.get("display", "dd-mm-yyyy"))
        elif spec["type"] == "money":
            values[f"{spec['key']}"] = str(raw)
            values["amount_figure"] = format_indian(int(raw))
            try:
                values["amount_words"] = amount_in_words(int(raw))
            except ValueError as exc:
                raise LetterInputError(str(exc))
        else:
            values[spec["key"]] = str(raw)
    return values


def file_name(template: dict, clean: Dict[str, object]) -> str:
    """e.g. 'Internship Letter - Sowmith - 29-Oct-2026.pdf' (safe on every file system)."""
    date_spec = next(f for f in template["fields"] if f["key"] == "letter_date")
    display = date_spec.get("display", "dd-mm-yyyy")
    stamp = _format_date(str(clean["letter_date"]), "dd-Mon-yyyy" if display == "d Mon yyyy" else display)  # file names stay plain
    name = re.sub(r"[^A-Za-z0-9 ._-]", "", str(clean.get("recipient_name", ""))).strip()
    parts = [template.get("filename_prefix", template["title"]), name, stamp]
    return " - ".join(p for p in parts if p) + ".pdf"


def validate_layout(template: dict, clean: Dict[str, object]) -> None:
    """Confirm the letter fits on one page without building the full PDF (much faster)."""
    values = build_values(template, clean)
    fonts = letter_fonts.resolve_family(letter_fonts.family_name(template))
    scale_regular, scale_bold = letter_fonts.size_scales(fonts, template["metric_reference"])
    style = renderer.Style(fonts.regular, fonts.bold, scale_regular, scale_bold)
    try:
        renderer.fit(template, values, style)
    except renderer.LetterLayoutError as exc:
        raise LetterInputError(str(exc))


def render(template: dict, clean: Dict[str, object]) -> bytes:
    values = build_values(template, clean)
    title = f"{template['title']} - {clean.get('recipient_name', '')}".strip(" -")
    try:
        return renderer.render_pdf(template, values, title=title, author=settings.COMPANY_NAME)
    except renderer.LetterLayoutError as exc:
        raise LetterInputError(str(exc))


def pdf_cache_path(letter_id: int) -> Path:
    root = Path(__file__).resolve().parents[2] / "uploads" / "letter-pdfs"
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{int(letter_id)}.pdf"


def cached_pdf(letter_id: int, template: dict, fields: dict) -> bytes:
    """Return a previously drawn PDF when present; otherwise draw once and keep it for reprints."""
    path = pdf_cache_path(letter_id)
    if path.is_file() and path.stat().st_size > 0:
        return path.read_bytes()
    content = render(template, fields)
    try:
        path.write_bytes(content)
    except OSError:
        pass  # still return the PDF even if the cache file could not be written
    return content
