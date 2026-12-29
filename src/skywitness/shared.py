"""Pictures of a finished check for other sites and for articles, with dates and credits on them.

Every number and every word comes from the evidence card. Nothing is measured or decided here.
"""

import re
import unicodedata
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from skywitness.card import OUTCOMES, card, with_long_days

Record = dict[str, Any]
Font = tuple[tuple[str, int], ...]  # files with a weight, the first one that has a letter draws it
Colour = tuple[int, int, int]

PREVIEW_PX = (1200, 630)  # the shape that chat apps and social networks ask for
PANELS_PX = 352  # how tall the two images are in it
CARD_PX = 1600

# As in web/src/styles.css, by day
INK, SOFT, PAPER, LINE = (29, 38, 87), (77, 86, 128), (241, 244, 240), (201, 209, 207)
CLAIMED, MEASURED, WHITE = (255, 217, 26), (214, 0, 110), (255, 255, 255)


def _besley(weight: int) -> Font:
    return ("besley-latin-wght-normal", weight), ("besley-latin-ext-wght-normal", weight)


WORDS, HEADING = _besley(500), _besley(800)
# B612 has no letters such as ł, ğ and č, so Besley draws those.
EVIDENCE: Font = (("b612-latin-400-normal", 0), *_besley(400))
BOLD: Font = (("b612-latin-700-normal", 0), *_besley(700))


@lru_cache(maxsize=200)
def _file(name: str, weight: int, size: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(Path(__file__).parent / "fonts" / f"{name}.woff2", size)
    if weight:
        font.set_variation_by_axes([weight])
    return font


@lru_cache(maxsize=5000)
def _has(name: str, letter: str) -> bool:
    """Whether a font file has a letter. Without it, it draws the same box as for no letter."""

    def drawn(text: str) -> bytes:
        image = Image.new("L", (80, 80))
        ImageDraw.Draw(image).text((10, 10), text, 255, _file(name, 0, 40))
        return image.tobytes()

    return letter.isspace() or drawn(letter) != drawn("\uffff")


def can_write(font: Font, letter: str) -> bool:
    return any(_has(name, letter) for name, _ in font)


def legible(text: str, font: Font) -> str:
    """Words in other scripts become "[…]", so that a reader sees that something is missing."""
    text = unicodedata.normalize("NFC", text)
    letters = "".join(letter if can_write(font, letter) else "\0" for letter in text)
    return re.sub(r"\0(?:[\0\s]*\0)?", "[…]", letters)


def _pieces(text: str, font: Font, size: int) -> list[tuple[str, ImageFont.FreeTypeFont]]:
    """The text, cut wherever another font file has to go on."""
    pieces: list[tuple[str, ImageFont.FreeTypeFont]] = []
    for letter in text:
        name, weight = next((file for file in font if _has(file[0], letter)), font[0])
        file = _file(name, weight, size)
        if pieces and pieces[-1][1] is file:
            pieces[-1] = (pieces[-1][0] + letter, file)
        else:
            pieces.append((letter, file))
    return pieces


def length(text: str, font: Font, size: int) -> float:
    return sum(file.getlength(piece) for piece, file in _pieces(text, font, size))


class Sheet:
    """Paper that is written on from top to bottom. `y` is where the next thing goes."""

    def __init__(self, wide: int, tall: int, margin: int = 0) -> None:
        self.image = Image.new("RGB", (wide, tall), PAPER)
        self.draw = ImageDraw.Draw(self.image)
        self.margin, self.y = margin, 0

    def wrap(
        self, text: str, font: Font, size: int, wide: float, most: int | None = None
    ) -> list[str]:
        """Lines that fit. If there are more than `most`, the last one ends with an ellipsis."""
        lines = [""]
        for word in text.split():
            longer = f"{lines[-1]} {word}".strip()
            if length(longer, font, size) <= wide:
                lines[-1] = longer
                continue
            if lines[-1]:
                lines.append("")
            for letter in word:  # letter by letter only matters for a word wider than the line
                if length(lines[-1] + letter, font, size) > wide:
                    lines.append("")
                lines[-1] += letter
        if most and len(lines) > most:
            last = lines[most - 1]
            while length(last + "…", font, size) > wide:
                last = last[:-1]
            lines = [*lines[: most - 1], last.rstrip(" .,") + "…"]
        return lines

    def line(
        self, text: str, x: float, baseline: float, font: Font, size: int, ink: Colour
    ) -> None:
        for piece, file in _pieces(text, font, size):
            self.draw.text((x, baseline), piece, ink, file, anchor="ls")
            x += file.getlength(piece)

    def write(
        self,
        text: str,
        font: Font,
        size: int,
        ink: Colour = INK,
        most: int | None = None,
        gap: int = 0,
    ) -> None:
        """A paragraph below the last one. `gap` is the space after it."""
        wide = self.image.width - 2 * self.margin
        for line in self.wrap(legible(text, font), font, size, wide, most):
            self.line(line, self.margin, self.y + size, font, size, ink)
            self.y += round(size * 1.4)
        self.y += gap

    def label(
        self, text: str, x: int, y: int, size: int, ink: Colour, paper: Colour, side: str
    ) -> None:
        """A small sign on an image. `side` says whether x is its left or its right end."""
        wide = round(length(text, BOLD, size)) + size
        left = x if side == "left" else x - wide
        self.draw.rectangle((left, y, left + wide, y + round(size * 1.7)), paper)
        self.line(text, left + size / 2, y + size * 1.2, BOLD, size, ink)

    def verdict(self, outcome: str, size: int, gap: int) -> None:
        """The same sign and word as on the website, see web/src/Sign.tsx."""
        name, side = OUTCOMES[outcome], round(size * 0.82)
        top = round(self.y + size * 0.22)
        self.image.paste(INK, (self.margin, top), _sign(outcome, side))
        self.line(name, self.margin + side * 1.3, self.y + size, HEADING, size, INK)
        self.y += round(size * 1.25) + gap

    def jpeg(self) -> bytes:
        file = BytesIO()
        self.image.save(file, "JPEG", quality=88, subsampling=0, optimize=True)
        return file.getvalue()


def _sign(outcome: str, side: int) -> Image.Image:
    """Drawn four times as large and then made smaller, for smooth edges."""
    scale = side * 4 / 24
    mask = Image.new("L", (side * 4, side * 4))
    draw, thick = ImageDraw.Draw(mask), round(2.4 * scale)

    def stroke(*points: tuple[float, float]) -> None:
        scaled = [(x * scale, y * scale) for x, y in points]
        draw.line(scaled, 255, thick, joint="curve")
        for x, y in scaled:  # round ends
            draw.circle((x, y), thick / 2, 255)

    draw.circle((12 * scale, 12 * scale), 11.7 * scale, outline=255, width=thick)
    if outcome == "supported":
        stroke((6, 12.5), (10, 16.5), (18, 7.5))
    elif outcome == "contradicted":
        stroke((7, 7), (17, 17))
        stroke((17, 7), (7, 17))
    elif outcome == "partly_checked":
        stroke((12, 6), (12, 18))
        box = [v * scale for v in (4.8, 4.8, 19.2, 19.2)]
        draw.arc(box, 90, 270, 255, thick)
    else:  # cannot_tell. A declined claim has no measurement, so it never gets here.
        file = _file("b612-latin-700-normal", 0, round(15 * scale))
        draw.text((12 * scale, 12 * scale), "?", 255, file, anchor="mm")
    return mask.resize((side, side), Image.Resampling.LANCZOS)


def _cut(drawn: Record, wide: int, tall: int) -> tuple[float, float, float, float]:
    """Which part of the map to show: the measured area with some ground around it."""
    (west, north), _, (east, south), _ = drawn["corners"]
    across, down = drawn["size_px"]
    x = [(lon - west) / (east - west) * across for lon in drawn["area"][::2]]
    y = [(north - lat) / (north - south) * down for lat in drawn["area"][:0:-2]]
    cut = max(1.35 * (x[1] - x[0]), 1.35 * (y[1] - y[0]) * wide / tall, 300.0)
    cut = min(cut, across, down * wide / tall)
    left = min(max(0.0, sum(x) / 2 - cut / 2), across - cut)
    top = min(max(0.0, sum(y) / 2 - cut * tall / wide / 2), down - cut * tall / wide)
    return left, top, left + cut, top + cut * tall / wide


def _panels(
    sheet: Sheet, shown: Record, drawn: Record, folder: Path, box: tuple[int, int, int, int]
):
    """Both images side by side, with their dates. The measured area is only on the second one."""
    left, top, right, bottom = box
    wide, tall = (right - left - 4) // 2, bottom - top
    part, size = _cut(drawn, wide, tall), min(28, tall // 17)
    for name, x in (("before", left), ("after", right - wide)):
        with Image.open(folder / f"{name}.webp") as file:
            image = file.convert("RGB").resize((wide, tall), Image.Resampling.LANCZOS, part)
        if name == "after":
            with Image.open(folder / "measured.png") as file:
                over = file.convert("RGBa").resize((wide, tall), Image.Resampling.BOX, part)
            image.paste(over.convert("RGBA"), (0, 0), over.getchannel("a"))
        sheet.image.paste(image, (x, top))
        day = with_long_days(", ".join(shown[name].get("days", [shown[name]["day"]])))
        sheet.label(f"{name.capitalize()} {day}", x + size, top + size, size, INK, WHITE, "left")
    measured = f"Measured {shown['measured']}"
    y = bottom - round(size * 2.7)
    sheet.label(measured, right - size, y, size, WHITE, MEASURED, "right")


# As in web/src/EvidenceCard.tsx
_WATER = (
    " The coloured area on the map is water that is gone. The measured number also counts new "
    "water elsewhere, so it can be smaller."
)


def _claimed(check: Record, shown: Record) -> str | None:
    return shown["claimed"] or ("dried up" if check["claim"].get("dried_up") else None)


def _seen(shown: Record) -> str:
    """What the reader must know about the images and the measured area."""
    metres = shown["resolution_m"]
    text = (
        f"One pixel covers {metres} by {metres} metres ({metres} m resolution). "
        f"{int(shown['visible_share'] * 100)}% of the searched area is visible in both images."
    )
    if shown["cut_off"]:
        text += " The change goes on outside this area, so it may be larger."
    if shown["region"]:
        text += f" The claim is about {shown['region']}. We checked only this place."
    return text


def preview(check: Record, drawn: Record, folder: Path) -> bytes:
    """For a link in a chat or on a social network."""
    shown, sheet = card(check), Sheet(*PREVIEW_PX, margin=36)
    _panels(sheet, shown, drawn, folder, (0, 0, PREVIEW_PX[0], PANELS_PX))
    sheet.line(
        "Skywitness",
        PREVIEW_PX[0] - 36 - length("Skywitness", HEADING, 28),
        PANELS_PX + 50,
        HEADING,
        28,
        INK,
    )
    sheet.y = PANELS_PX + 10
    sheet.verdict(shown["verdict"]["outcome"], 54, 2)
    sheet.write(f"“{check['text']}”", WORDS, 30, most=2, gap=4)
    claimed = _claimed(check, shown)
    size = f"Claimed: {claimed}. " if claimed else ""
    low, high = shown["range"]
    size += f"Measured: {shown['measured']}, likely between {low} and {high}."
    sheet.write(size, BOLD, 19, most=1)
    sheet.write(_seen(shown), EVIDENCE, 16, SOFT, most=2)
    sheet.write(". ".join(shown["credits"]) + ".", EVIDENCE, 13, SOFT, most=2)
    return sheet.jpeg()


def _bars(sheet: Sheet, check: Record, shown: Record) -> None:
    """The claimed and the measured size on one scale, see web/src/Ruler.tsx."""
    measured, claim = check["measurement"], check["claim"]
    size = claim["claimed"] or (100 if claim.get("dried_up") else 0)
    end = 100 if measured["unit"] == "percent" else max(size, measured["high"]) * 1.04 or 1
    wide = sheet.image.width - 2 * sheet.margin

    def at(value: float) -> int:
        return sheet.margin + round(min(value, end) / end * wide)

    def bar(value: float, colour: Colour) -> None:
        sheet.draw.rectangle(
            (sheet.margin, sheet.y, max(at(value), sheet.margin + 3), sheet.y + 34), colour
        )

    if claimed := _claimed(check, shown):
        sheet.write(f"Claimed: {claimed}", BOLD, 28, gap=2)
        bar(size, CLAIMED)
        sheet.y += 50
    sheet.write(f"Measured: {shown['measured']}", BOLD, 28, gap=2)
    bar(measured["best"], MEASURED)
    low, high, middle = at(measured["low"]), at(measured["high"]), sheet.y + 17
    sheet.draw.line((low, middle, high, middle), INK, 3)
    for x in (low, high):
        sheet.draw.line((x, middle - 10, x, middle + 10), INK, 3)
    sheet.y += 42
    sheet.write(
        f"Likely between {shown['range'][0]} and {shown['range'][1]}", EVIDENCE, 24, SOFT, gap=28
    )


def _scenes(shown: Record) -> list[str]:
    scenes = [("Before", shown["before"]), *(("Between", s) for s in shown["between"])]
    if look := shown["first_look"]:
        scenes.append(("First look, not enough to decide", look["after"]))
    scenes.append(("After", shown["after"]))
    return [
        f"{name}: {with_long_days(', '.join(scene.get('days', [scene['day']])))}, "
        f"{int(scene['visible_share'] * 100)}% visible. {', '.join(scene['ids'])}"
        for name, scene in scenes
    ]


def card_picture(check: Record, drawn: Record, folder: Path) -> bytes:
    """The whole evidence card, for an article or a report."""
    shown = card(check)
    # Taller than any card, and cut off below the last line.
    sheet = Sheet(CARD_PX, 9000, margin=70)

    def part(name: str, lines: list[str]) -> None:
        sheet.write(name, BOLD, 28, gap=4)
        for line in lines:
            sheet.write(line, EVIDENCE, 24, gap=4)
        sheet.y += 24

    sheet.y = 50
    sheet.write("Skywitness", HEADING, 32, gap=20)
    sheet.write(f"“{check['text']}”", WORDS, 48, gap=24)
    sheet.verdict(shown["verdict"]["outcome"], 92, 0)
    sure = shown["verdict"]["confidence"]
    sheet.write(f"with {sure} confidence" if sure else "", EVIDENCE, 26, gap=20)
    _bars(sheet, check, shown)
    _panels(sheet, shown, drawn, folder, (0, sheet.y, CARD_PX, sheet.y + 760))
    sheet.y += 800
    sheet.write(with_long_days(shown["explanation"]), EVIDENCE, 28, gap=30)
    part("The satellite images", [*_scenes(shown), _seen(shown)])
    coloured = _WATER if check["claim"]["type"] == "water_loss" else ""
    part("What this does not show", [f"{shown['limit']} {shown['what_is_measured']}{coloured}"])
    place = shown["place"]
    method = ", ".join(
        str(value) if name == "name" else f"{name.replace('_', ' ')} {value}"
        for name, value in shown["method"].items()
    )
    marked = "Marked on the map by hand" if place["source"] == "user" else place["name"]
    west_to_north = ", ".join(f"{degrees:.3f}" for degrees in place["searched"])
    part(
        "Repeat this check",
        [
            f"Place: {marked}",
            f"Searched area: {west_to_north} (west, south, east, north)",
            f"Method: {method}",
            f"Checked on {with_long_days(check['changed'][:10])}, "
            f"code version {shown['code_version']}",
            f"Check: {check['id']}",
        ],
    )
    part("Sources and credits", [f"{line}." for line in shown["credits"]])
    sheet.image = sheet.image.crop((0, 0, CARD_PX, sheet.y + 30))
    return sheet.jpeg()
