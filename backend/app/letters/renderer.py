"""
Draws a letter from a template (see templates/*.json) onto the letterhead as a one-page PDF.

The text layout follows Word's rules so the result matches a letter typed in Word: greedy line
filling, justified paragraphs (only the spaces stretch, never the last line), and line breaks
allowed after a hyphen that sits between two letters (so "non-acceptance" can wrap but a date
like 29-10-2026 never does).
"""

import io
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.letters import fonts as letter_fonts

ASSET_DIR = Path(__file__).resolve().parent / "assets"
_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")
_EPSILON = 0.01
_MAX_SQUEEZE_STEPS = 6
_MIN_SQUEEZE = 0.85


@lru_cache(maxsize=16)
def _image(path: str) -> ImageReader:
    """Letterhead / signature files are reused across every letter — do not re-decode them each time."""
    return ImageReader(path)


def _background_image(filename: str) -> ImageReader:
    """Prefer the print JPEG (much faster to embed) when the template still names the PNG letterhead."""
    path = ASSET_DIR / filename
    print_jpg = path.with_name(f"{path.stem}_print.jpg")
    if print_jpg.is_file():
        return _image(str(print_jpg))
    return _image(str(path))


class LetterLayoutError(ValueError):
    """The letter cannot be laid out on one page as designed."""


# ---------------------------------------------------------------- text model

@dataclass(frozen=True)
class Piece:
    text: str
    bold: bool


@dataclass
class Fragment:
    """An unbreakable run of text. `space_after` means a word space follows it."""
    pieces: List[Piece]
    space_after: bool
    break_after: bool = False  # the template forces a new line here (a "\n" in the text)


# A line that ends in a forced break is only stretched to the full width when it is already
# nearly full; a short line is left as it is.
FORCED_BREAK_MIN_FILL = 0.85


def _substitute(text: str, values: Dict[str, str]) -> str:
    def replace(match: "re.Match[str]") -> str:
        key = match.group(1)
        if key not in values:
            raise LetterLayoutError(f"The template uses '{key}' but no value was given")
        return values[key]

    return _PLACEHOLDER.sub(replace, text)


def parse_rich(text: str, values: Dict[str, str], force_bold: bool = False) -> List[Piece]:
    """'a **bold {{x}}** b' -> pieces. ** only comes from the template; values are never parsed."""
    pieces: List[Piece] = []
    for index, chunk in enumerate(text.split("**")):
        if chunk:
            pieces.append(Piece(_substitute(chunk, values), force_bold or index % 2 == 1))
    return pieces


def _split_hyphen_breaks(pieces: List[Piece]) -> List[List[Piece]]:
    """Cut a word after each hyphen that has a letter on both sides."""
    flat = "".join(p.text for p in pieces)
    cuts = [
        i + 1 for i, ch in enumerate(flat)
        if ch == "-" and 0 < i < len(flat) - 1 and flat[i - 1].isalpha() and flat[i + 1].isalpha()
    ]
    if not cuts:
        return [pieces]
    result: List[List[Piece]] = []
    current: List[Piece] = []
    position = 0
    cut_set = set(cuts)
    for piece in pieces:
        buffer = ""
        for ch in piece.text:
            buffer += ch
            position += 1
            if position in cut_set:
                current.append(Piece(buffer, piece.bold))
                result.append(current)
                current, buffer = [], ""
        if buffer:
            current.append(Piece(buffer, piece.bold))
    if current:
        result.append(current)
    return result


def to_fragments(pieces: List[Piece]) -> List[Fragment]:
    words: List[Tuple[List[Piece], bool, bool]] = []  # (pieces, space_after, break_after)
    current: List[Piece] = []
    for piece in pieces:
        # A non-breaking space (\u00a0) does not separate words, so "29 Aug 2026" stays on one line
        for part in re.split(r"(\n|[^\S\n\u00a0]+)", piece.text):
            if not part:
                continue
            if part == "\n":
                if current:
                    words.append((current, False, True))
                    current = []
                elif words:
                    words[-1] = (words[-1][0], False, True)
            elif part.isspace():
                if current:
                    words.append((current, True, False))
                    current = []
                elif words:
                    words[-1] = (words[-1][0], True, words[-1][2])
            else:
                current.append(Piece(part, piece.bold))
    if current:
        words.append((current, False, False))

    fragments: List[Fragment] = []
    for word_pieces, space_after, break_after in words:
        parts = _split_hyphen_breaks(word_pieces)
        for i, part in enumerate(parts):
            last = i == len(parts) - 1
            fragments.append(Fragment(part, space_after if last else False, break_after if last else False))
    return fragments


# ---------------------------------------------------------------- layout

@dataclass
class Style:
    regular: str
    bold: str
    scale_regular: float
    scale_bold: float

    def font(self, bold: bool) -> str:
        return self.bold if bold else self.regular

    def size(self, base: float, bold: bool) -> float:
        return base * (self.scale_bold if bold else self.scale_regular)


@dataclass
class Placed:
    x: float
    y: float  # baseline, measured from the top of the page
    text: str
    font: str
    size: float
    color: str


def _fragment_width(fragment: Fragment, style: Style, base: float) -> float:
    return sum(
        letter_fonts.width(p.text, style.font(p.bold), style.size(base, p.bold)) for p in fragment.pieces
    )


def _space_width(fragment: Fragment, style: Style, base: float) -> float:
    last = fragment.pieces[-1]
    return letter_fonts.width(" ", style.font(last.bold), style.size(base, last.bold))


def wrap(fragments: List[Fragment], style: Style, base: float, width: float,
         shrink: float = 0.0) -> List[List[Fragment]]:
    """Greedy line breaking; a fragment with break_after ends its line.

    Like Word, a justified line may take one more word if its spaces can be squeezed by at most
    `shrink` (a fraction, e.g. 0.2 = 20%) to make it fit.
    """
    lines: List[List[Fragment]] = []
    line: List[Fragment] = []
    used = 0.0
    spaces = 0.0  # total width of the word spaces already on this line
    for fragment in fragments:
        w = _fragment_width(fragment, style, base)
        gap = _space_width(line[-1], style, base) if line and line[-1].space_after else 0.0
        if line and used + gap + w - shrink * (spaces + gap) > width + _EPSILON:
            lines.append(line)
            line, used, spaces, gap = [], 0.0, 0.0, 0.0
        used += gap + w
        spaces += gap
        line.append(fragment)
        if fragment.break_after:
            lines.append(line)
            line, used, spaces = [], 0.0, 0.0
    if line:
        lines.append(line)
    return lines


def place_line(line: List[Fragment], x: float, y: float, width: float, justify: bool, style: Style,
               base: float, color: str, shrink: float = 0.0) -> List[Placed]:
    gaps = [i for i in range(len(line) - 1) if line[i].space_after]
    space_total = sum(_space_width(line[i], style, base) for i in gaps)
    natural = sum(_fragment_width(f, style, base) for f in line) + space_total
    if line and line[-1].break_after and natural < FORCED_BREAK_MIN_FILL * width:
        justify = False
    extra = 0.0
    if justify and gaps:
        # Stretch the spaces to fill the line; squeeze them (never below 1 - shrink) if it is too long
        extra = max((width - natural) / len(gaps), -shrink * space_total / len(gaps))

    placed: List[Placed] = []
    cursor = x
    for i, fragment in enumerate(line):
        for piece in fragment.pieces:
            font = style.font(piece.bold)
            size = style.size(base, piece.bold)
            placed.append(Placed(cursor, y, piece.text, font, size, color))
            cursor += letter_fonts.width(piece.text, font, size)
        if i < len(line) - 1 and fragment.space_after:
            cursor += _space_width(fragment, style, base) + extra
    return placed


def _plain_width(text: str, bold: bool, base: float, style: Style) -> float:
    return letter_fonts.width(text, style.font(bold), style.size(base, bold))


@dataclass(frozen=True)
class PlacedImage:
    file: str
    x: float
    y_top: float  # measured from the top of the page
    width: float
    height: float


def layout(template: dict, values: Dict[str, str], style: Style, squeeze: float
           ) -> Tuple[List[Placed], List[Tuple[float, float, float, float, str]], float, List[PlacedImage]]:
    """Returns (text runs, underline rectangles (x, y_top, w, h, color), last baseline, images)."""
    frame = template["frame"]
    left, right = frame["left"], frame["right"]
    base_size = template["type"]["size"]
    shrink = template["type"].get("space_shrink", 0.0)
    leading = template["type"]["leading"] * squeeze
    list_pitch = template["type"]["list_pitch"] * squeeze

    placed: List[Placed] = []
    rules: List[Tuple[float, float, float, float, str]] = []
    images: List[PlacedImage] = []
    current_y = 0.0

    for block in template["blocks"]:
        kind = block["type"]
        color = block.get("color", "#000000")

        if kind == "line":
            size = block.get("size", base_size)
            bold = block.get("bold", False)
            text = _substitute(block["text"], values)
            if "y" in block:
                current_y = block["y"]
            else:
                current_y += block["gap"] * squeeze
            text_width = _plain_width(text, bold, size, style)
            if block.get("align") == "center":
                x = frame["center_x"] - text_width / 2
            elif block.get("align") == "right":
                x = block["right_x"] - text_width
            else:
                x = block["x"]
            placed.append(Placed(x, current_y, text, style.font(bold), style.size(size, bold), color))
            underline = block.get("underline")
            if underline:
                rules.append((x, current_y + underline["offset"], underline.get("width", text_width),
                              underline["thickness"], color))

        elif kind == "paragraph":
            current_y += block["gap"] * squeeze
            fragments = to_fragments(parse_rich(block["text"], values))
            lines = wrap(fragments, style, base_size, right - left, shrink)
            justified = block.get("justify", True)  # a template can ask for left-aligned text
            for i, line in enumerate(lines):
                if i:
                    current_y += leading
                placed.extend(place_line(line, left, current_y, right - left, justified and i < len(lines) - 1,
                                         style, base_size, color, shrink))

        elif kind == "list":
            current_y += block["gap"] * squeeze
            text_x, number_x = block["text_x"], block["number_x"]
            first = True
            for number, item in enumerate(block["items"], start=1):
                if not first:
                    current_y += list_pitch
                first = False
                fragments = to_fragments(parse_rich(item, values))
                lines = wrap(fragments, style, base_size, right - text_x, shrink)
                placed.append(Placed(number_x, current_y, f"{number}.", style.regular,
                                     style.size(base_size, False), color))
                for i, line in enumerate(lines):
                    if i:
                        current_y += list_pitch
                    placed.extend(place_line(line, text_x, current_y, right - text_x, i < len(lines) - 1,
                                             style, base_size, color, shrink))
        elif kind == "image":
            # Hangs from the current line (for example a signature under "For the Company");
            # it does not move the text that follows.
            images.append(PlacedImage(block["file"], block["x"], current_y + block["dy"], block["width"], block["height"]))
        else:
            raise LetterLayoutError(f"Unknown block type '{kind}'")

    return placed, rules, current_y, images


def fit(template: dict, values: Dict[str, str], style: Style):
    """Lay the letter out; if it runs into the footer, tighten the spacing a little, then give up."""
    limit = template["frame"]["bottom_limit"]
    for step in range(_MAX_SQUEEZE_STEPS + 1):
        squeeze = 1.0 - step * (1.0 - _MIN_SQUEEZE) / _MAX_SQUEEZE_STEPS
        placed, rules, last_y, images = layout(template, values, style, squeeze)
        if last_y <= limit:
            return placed, rules, images
    raise LetterLayoutError(
        "This letter is too long to fit on one page. Shorten the role, duration or location."
    )


# ---------------------------------------------------------------- PDF

def _rgb(hex_color: str) -> Tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def render_pdf(template: dict, values: Dict[str, str], title: str, author: str) -> bytes:
    fonts = letter_fonts.resolve_family(letter_fonts.family_name(template))
    scale_regular, scale_bold = letter_fonts.size_scales(fonts, template["metric_reference"])
    style = Style(fonts.regular, fonts.bold, scale_regular, scale_bold)
    placed, rules, images = fit(template, values, style)

    page = template["page"]
    height = page["height"]
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(page["width"], height), pageCompression=1)
    pdf.setTitle(title)
    pdf.setAuthor(author)
    pdf.setCreator("HRMS")

    x0, y0, x1, y1 = page["background_rect"]  # measured from the top-left of the page
    # JPEG letterhead embeds ~3× faster than the RGBA PNG (same look on the page)
    pdf.drawImage(_background_image(page["background"]), x0, height - y1, width=x1 - x0, height=y1 - y0)

    for run in placed:
        pdf.setFillColorRGB(*_rgb(run.color))
        pdf.setFont(run.font, run.size)
        pdf.drawString(run.x, height - run.y, run.text.replace("\u00a0", " "))

    for x, y_top, w, h, color in rules:
        pdf.setFillColorRGB(*_rgb(color))
        pdf.rect(x, height - y_top - h, w, h, stroke=0, fill=1)

    for image in images:
        # Signature PNGs are opaque RGB — skip mask scanning
        pdf.drawImage(_image(str(ASSET_DIR / image.file)), image.x, height - image.y_top - image.height,
                      width=image.width, height=image.height)

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
