"""
Fonts for the Exit Interview PDF.

The company form is set in Verdana. The font files travel with the project
(backend/app/exit_interview/fonts/Verdana.ttf and Verdana-Bold.ttf), so every machine prints the
same form. If they are missing, Verdana installed on the machine is used, and only then the
closest installed look-alike (the screen then says the font is a substitute).

Text typed into the form is checked against the font, so a letter the printed form cannot show is
refused with a clear message instead of turning into an empty box on paper.
"""

import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Tuple

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from app.letters.fonts import _find, _system_font_dirs

logger = logging.getLogger(__name__)

FONT_DIR = Path(__file__).resolve().parent / "fonts"
EXACT_REGULAR = "Verdana.ttf"
EXACT_BOLD = "Verdana-Bold.ttf"

_SYSTEM_VERDANA = ("verdana.ttf", "verdanab.ttf")
_SUBSTITUTES: List[Tuple[str, str]] = [
    ("segoeui.ttf", "segoeuib.ttf"),
    ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
    ("arial.ttf", "arialbd.ttf"),
    ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf"),
    ("Arimo-Regular.ttf", "Arimo-Bold.ttf"),
]


@dataclass(frozen=True)
class FormFonts:
    regular: str  # registered ReportLab font names
    bold: str
    exact: bool  # True only for the real Verdana
    label: str


def _register(name: str, path: Path) -> str:
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(name, str(path)))
    return name


@lru_cache(maxsize=1)
def resolve_fonts() -> FormFonts:
    candidates: List[Tuple[Optional[Path], Optional[Path], bool, str]] = [
        (FONT_DIR / EXACT_REGULAR, FONT_DIR / EXACT_BOLD, True, "Verdana"),
    ]
    dirs = _system_font_dirs()
    regular, bold = _find(_SYSTEM_VERDANA[0], dirs), _find(_SYSTEM_VERDANA[1], dirs)
    if regular and bold:
        candidates.append((regular, bold, True, "Verdana"))
    for regular_name, bold_name in _SUBSTITUTES:
        regular, bold = _find(regular_name, dirs), _find(bold_name, dirs)
        if regular and bold:
            candidates.append((regular, bold, False, regular.stem.title()))
            break

    for regular, bold, exact, label in candidates:
        if regular and bold and regular.is_file() and bold.is_file():
            try:
                return FormFonts(
                    _register(f"Exit-{regular.stem}", regular),
                    _register(f"Exit-{bold.stem}", bold),
                    exact,
                    label,
                )
            except Exception as exc:  # corrupt / unsupported file: try the next one
                logger.warning(f"Exit interview font {regular} could not be loaded: {exc}")

    logger.warning("No TrueType font found for the exit interview; falling back to Helvetica")
    return FormFonts("Helvetica", "Helvetica-Bold", False, "Helvetica")


def font_status() -> dict:
    fonts = resolve_fonts()
    return {"exact": fonts.exact, "font": fonts.label}


def unsupported_characters(text: str) -> List[str]:
    """Characters in `text` that the form's font cannot draw (empty list = all fine)."""
    fonts = resolve_fonts()
    face = getattr(pdfmetrics.getFont(fonts.regular), "face", None)
    bold_face = getattr(pdfmetrics.getFont(fonts.bold), "face", None)
    bad: List[str] = []
    for ch in text:
        if ch in ("\n", " "):
            continue
        if face is not None and hasattr(face, "charToGlyph"):
            ok = ord(ch) in face.charToGlyph and (bold_face is None or ord(ch) in bold_face.charToGlyph)
        else:  # Helvetica: Latin-1 only
            try:
                ch.encode("latin-1")
                ok = True
            except UnicodeEncodeError:
                ok = False
        if not ok and ch not in bad:
            bad.append(ch)
    return bad
