"""
Fonts for letter PDFs.

The company letters are set in Aptos (a Microsoft font). The real font is found automatically, in
this order:
    1. LETTER_FONT_REGULAR / LETTER_FONT_BOLD in backend/.env, if set
    2. backend/app/letters/fonts/Aptos.ttf and Aptos-Bold.ttf
    3. Aptos installed on the machine, or downloaded by Microsoft 365 (Word, Excel...) into its
       font cache. On a PC like that, `python install_letter_fonts.py` copies the two files into
       step 2 so a server without Microsoft 365 can use them too.

Only if none exist is the closest installed font used, sized so each line holds the same amount of
text as the original. The screen then says the font is a substitute.
"""

import logging
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Tuple

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from app.core.config import settings

logger = logging.getLogger(__name__)

FONT_DIR = Path(__file__).resolve().parent / "fonts"
EXACT_REGULAR = "Aptos.ttf"
EXACT_BOLD = "Aptos-Bold.ttf"

# Closest look-alikes, tried in order. Calibri ships with Windows / Microsoft Office; Carlito is
# its free, metric-identical twin on Linux.
_SUBSTITUTES: List[Tuple[str, str]] = [
    ("calibri.ttf", "calibrib.ttf"),
    ("Carlito-Regular.ttf", "Carlito-Bold.ttf"),
    ("segoeui.ttf", "segoeuib.ttf"),
    ("Arimo-Regular.ttf", "Arimo-Bold.ttf"),
    ("arial.ttf", "arialbd.ttf"),
    ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf"),
    ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
]


def _system_font_dirs() -> List[Path]:
    dirs: List[Path] = []
    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if windir:
        dirs.append(Path(windir) / "Fonts")
    for base in ("/usr/share/fonts", "/usr/local/share/fonts", str(Path.home() / ".fonts"),
                 "/Library/Fonts", "/System/Library/Fonts/Supplemental"):
        p = Path(base)
        if p.is_dir():
            dirs.append(p)
    return dirs


def _find(name: str, dirs: List[Path]) -> Optional[Path]:
    for base in dirs:
        direct = base / name
        if direct.is_file():
            return direct
        try:
            for hit in base.rglob(name):
                if hit.is_file():
                    return hit
        except OSError:
            continue
    return None


def _microsoft_cache_dirs() -> List[Path]:
    """Where Microsoft 365 keeps the fonts it downloads (Aptos is one of them)."""
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return []
    root = Path(local) / "Microsoft" / "FontCache"
    try:
        return [p for p in root.glob("*/CloudFonts/Aptos") if p.is_dir()]
    except OSError:
        return []


def _font_identity(path: Path) -> Optional[Tuple[str, str, float]]:
    """(family, style, version) read from the font file itself, or None if it is not a font."""
    try:
        from fontTools.ttLib import TTFont as _Reader

        reader = _Reader(str(path), lazy=True, fontNumber=0)
        names = reader["name"]
        family = (names.getDebugName(1) or "").strip()
        style = (names.getDebugName(2) or "").strip()
        match = re.search(r"(\d+(?:\.\d+)?)", names.getDebugName(5) or "")
        reader.close()
        return family, style, float(match.group(1)) if match else 0.0
    except Exception:
        return None


def find_aptos() -> Optional[Tuple[Path, Path]]:
    """The real Aptos Regular and Bold, if this machine has them (installed or in the Microsoft 365 cache)."""
    best = {"Regular": (-1.0, None), "Bold": (-1.0, None)}  # style -> (version, path)
    folders = _microsoft_cache_dirs() + _system_font_dirs()
    for folder in folders:
        try:
            files = list(folder.glob("*.ttf")) if folder.name == "Aptos" else list(folder.glob("[Aa]ptos*.ttf"))
        except OSError:
            continue
        for path in files:
            identity = _font_identity(path)
            if not identity:
                continue
            family, style, version = identity
            if family == "Aptos" and style in best and version > best[style][0]:
                best[style] = (version, path)
    regular, bold = best["Regular"][1], best["Bold"][1]
    return (regular, bold) if regular and bold else None


@dataclass(frozen=True)
class LetterFonts:
    regular: str  # registered font names (ReportLab)
    bold: str
    exact: bool  # True only for the real company font
    label: str


def _register(name: str, path: Path) -> str:
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(name, str(path)))
    return name


@lru_cache(maxsize=1)
def resolve_fonts() -> LetterFonts:
    configured_regular = settings.LETTER_FONT_REGULAR.strip()
    configured_bold = settings.LETTER_FONT_BOLD.strip()

    # Prefer bundled / configured files first so we never scan the Microsoft font cache
    # (that scan alone can take close to a second on Windows).
    candidates: List[Tuple[Optional[Path], Optional[Path], bool, str]] = []
    if configured_regular and configured_bold:
        candidates.append((Path(configured_regular), Path(configured_bold), True, "Configured letter font"))
    candidates.append((FONT_DIR / EXACT_REGULAR, FONT_DIR / EXACT_BOLD, True, "Aptos"))

    def try_load(regular, bold, exact, label):
        if regular and bold and regular.is_file() and bold.is_file():
            try:
                return LetterFonts(
                    _register(f"Letter-{regular.stem}", regular),
                    _register(f"Letter-{bold.stem}", bold),
                    exact,
                    label,
                )
            except Exception as exc:  # corrupt / unsupported font file: try the next one
                logger.warning(f"Letter font {regular} could not be loaded: {exc}")
        return None

    for regular, bold, exact, label in candidates:
        loaded = try_load(regular, bold, exact, label)
        if loaded:
            return loaded

    found = find_aptos()
    if found:
        loaded = try_load(found[0], found[1], True, "Aptos")
        if loaded:
            return loaded

    dirs = _system_font_dirs()
    for regular_name, bold_name in _SUBSTITUTES:
        loaded = try_load(_find(regular_name, dirs), _find(bold_name, dirs), False, Path(regular_name).stem.title())
        if loaded:
            return loaded

    logger.warning("No TrueType font found for letters; falling back to Helvetica")
    return LetterFonts("Helvetica", "Helvetica-Bold", False, "Helvetica")


def family_name(template: dict) -> str:
    """The font family a template asks for ("Aptos" unless it says otherwise)."""
    return str(template.get("font") or "Aptos")


@lru_cache(maxsize=None)
def resolve_family(family: str) -> LetterFonts:
    """Fonts for one family. Aptos is resolved exactly as before (resolve_fonts); Calibri is the font
    of the relieving letter and is found in this order: backend/app/letters/fonts/Calibri*.ttf, then
    Calibri installed on the machine, then its metric twin Carlito, then the usual substitutes."""
    name = (family or "Aptos").strip().lower()
    if name == "aptos":
        return resolve_fonts()
    if name != "calibri":
        raise ValueError(f"Unknown letter font '{family}'")

    def try_load_family(regular, bold, exact, label):
        if regular and bold and regular.is_file() and bold.is_file():
            try:
                return LetterFonts(
                    _register(f"Letter-{regular.stem}", regular),
                    _register(f"Letter-{bold.stem}", bold),
                    exact,
                    label,
                )
            except Exception as exc:
                logger.warning(f"Letter font {regular} could not be loaded: {exc}")
        return None

    loaded = try_load_family(FONT_DIR / "Calibri.ttf", FONT_DIR / "Calibri-Bold.ttf", True, "Calibri")
    if loaded:
        return loaded

    dirs = _system_font_dirs()
    for regular_name, bold_name, exact, label in (
        ("calibri.ttf", "calibrib.ttf", True, "Calibri"),
        ("Carlito-Regular.ttf", "Carlito-Bold.ttf", False, "Carlito"),
    ):
        loaded = try_load_family(_find(regular_name, dirs), _find(bold_name, dirs), exact, label)
        if loaded:
            return loaded
    for regular_name, bold_name in _SUBSTITUTES:
        loaded = try_load_family(_find(regular_name, dirs), _find(bold_name, dirs), False, Path(regular_name).stem.title())
        if loaded:
            return loaded

    logger.warning("No TrueType font found for Calibri letters; falling back to Helvetica")
    return LetterFonts("Helvetica", "Helvetica-Bold", False, "Helvetica")


def width(text: str, font: str, size: float) -> float:
    # A non-breaking space (used to keep a date on one line) measures and draws as a normal space
    return pdfmetrics.stringWidth(text.replace("\u00a0", " "), font, size)


def size_scales(fonts: LetterFonts, reference: dict) -> Tuple[float, float]:
    """(regular, bold) multipliers for font sizes.

    1.0 for the exact font. For a substitute, the multiplier makes a reference line from the
    original letter measure the same as it did there, so wrapping lands on the same words.
    """
    if fonts.exact:
        return 1.0, 1.0

    def scale(font: str, key: str) -> float:
        # Longer reference lines count for more: total original width / total width in this font
        original = sum(ref["width"] for ref in reference[key])
        have = sum(width(ref["text"], font, ref["size"]) for ref in reference[key])
        return original / have if have else 1.0

    return scale(fonts.regular, "regular"), scale(fonts.bold, "bold")
