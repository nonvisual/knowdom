"""Deterministic school-style worksheet recipes and their printable layout."""

from dataclasses import dataclass
from io import BytesIO
from re import split
from typing import Literal

from PIL import Image, ImageDraw, ImageFont

from app.benchmarks.worksheet.scoring import Reference
from app.core.arithmetic import BlankPosition, Layout, Operation
from app.services.llm.schemas import Mark

Mode = Literal["mental", "division", "addends", "stacked", "compare", "hundreds", "thousands", "place"]
Distractor = Literal["scratch", "doodle", "loose_digits", "example", "faint", "divider"]
PAGE_SIZE = (1060, 1500)
_PAPER = "#ffffff"
_INK = "#1f2733"
PEN = "#203b85"
TEACHER = "#b12638"
_FRAME = "#738095"
_TITLE = ImageFont.load_default(size=46)
_HEADING = ImageFont.load_default(size=28)
_PRINT = ImageFont.load_default(size=30)
_SMALL = ImageFont.load_default(size=19)
_PEN = ImageFont.load_default(size=30)
_DISTRACTORS: tuple[Distractor, ...] = ("doodle", "loose_digits", "example", "faint", "scratch", "divider")
_OPERATORS = {"addition": "+", "subtraction": "-", "multiplication": "×", "division": "÷"}
_HEADINGS = {
    "mental": "Rechne im Kopf.",
    "division": "Teile. Schreibe den Rest dazu, wenn es einen gibt.",
    "addends": "Setze die fehlende Zahl ein.",
    "stacked": "Rechne schriftlich.",
    "compare": "Vergleiche. Setze <, = oder > ein.",
    "hundreds": "Notiere die Nachbarhunderter.",
    "thousands": "Notiere die Nachbartausender.",
    "place": "Trage die Zahl in die Stellentafel ein.",
}


@dataclass(frozen=True)
class PrintedRow:
    reference: Reference
    superseded: str = ""
    place_value: int | None = None


@dataclass(frozen=True)
class Section:
    mode: Mode
    count: int
    first: tuple[PrintedRow, ...] = ()
    columns: Literal[1, 2] = 2
    boxed: bool = False


@dataclass(frozen=True)
class Sheet:
    number: int
    title: str
    sections: tuple[Section, ...]

    @property
    def distractor(self) -> Distractor:
        return _DISTRACTORS[(self.number - 1) % len(_DISTRACTORS)]

    @property
    def references(self) -> tuple[Reference, ...]:
        return tuple(cell.entry.reference for block in layout(self) for cell in block.cells)


@dataclass(frozen=True)
class Cell:
    entry: PrintedRow
    box: tuple[int, int, int, int]


@dataclass(frozen=True)
class Block:
    section: Section
    top: int
    cells: tuple[Cell, ...]


def _arithmetic(
    kind: Operation, numbers: tuple[int, ...], answer: str | None, *,
    mark: Mark = "unmarked", layout: Layout = "inline", blank: BlankPosition = "result",
    status: Literal["written", "blank", "ambiguous"] = "written", superseded: str = "",
) -> PrintedRow:
    return PrintedRow(Reference(
        kind=kind, numbers=numbers, layout=layout, blank=blank, answer=answer, mark=mark, answer_status=status,
    ), superseded)


def _compare(
    left: int, right: int, answer: str | None, *, mark: Mark = "unmarked",
    status: Literal["written", "blank", "ambiguous"] = "written",
) -> PrintedRow:
    return PrintedRow(Reference(
        kind="compare_natural", numbers=(left, right), answer=answer, mark=mark, answer_status=status,
    ))


def _neighbours(
    target: int, step: int, answer: str, status: Literal["written", "ambiguous"] = "written",
) -> PrintedRow:
    return PrintedRow(Reference(
        kind="neighbouring_multiples", numbers=(target, step), answer=answer, answer_status=status,
    ))


def _regular(mode: Mode, seed: int) -> PrintedRow:
    if mode == "place":
        return PrintedRow(
            Reference(kind="excluded", numbers=(), mark=None, answer_status="excluded"),
            place_value=1700 + seed,
        )
    if mode == "compare":
        left = 2470 + 3 * seed
        offset = (-57, 0, 68)[seed % 3]
        return _compare(left, left + offset, "<" if offset > 0 else ">" if offset < 0 else "=")
    if mode in ("hundreds", "thousands"):
        step = 100 if mode == "hundreds" else 1000
        low = step * (2 + seed % 6)
        return _neighbours(low + 17 + seed % 64, step, f"{low}|{low + step}")
    if mode == "addends":
        addend, missing = 18 + seed % 63, 11 + seed % 24
        return _arithmetic(
            "addition", (addend, addend + missing), str(missing),
            blank="first_addend" if seed % 2 else "second_addend",
        )
    if mode == "division" or (mode == "mental" and seed % 4 == 3):
        divisor, quotient = 3 + seed % 7, 3 + seed % 8
        remainder = seed % divisor if mode == "division" else 0
        written = f"{quotient}R{remainder}" if remainder else str(quotient)
        return _arithmetic("division", (divisor * quotient + remainder, divisor), written)
    if mode == "stacked":
        a, b = 240 + seed % 600, 105 + seed % 120
        if seed % 3 == 0:
            return _arithmetic("subtraction", (a, b), str(a - b), layout="column")
        if seed % 3 == 1:
            return _arithmetic("addition", (a, b), str(a + b), layout="column")
        a, b = 23 + seed % 37, 3 + seed % 6
        return _arithmetic("multiplication", (a, b), str(a * b), layout="column")
    if seed % 4 == 0:
        a, b = 41 + seed % 86, 19 + seed % 31
        return _arithmetic("addition", (a, b), str(a + b))
    if seed % 4 == 1:
        a, b = 69 + seed % 127, 14 + seed % 47
        return _arithmetic("subtraction", (a, b), str(a - b))
    a, b = 3 + seed % 7, 4 + seed % 6
    return _arithmetic("multiplication", (a, b), str(a * b))


# Layouts alternate the exercise focus, size and order of teaching blocks.
# Explicit rows supply non-computed learner observations; only filler attempts
# are generated as straightforward legible answers.
SHEETS = (
    Sheet(1, "Teilen und vergleichen", (
        Section("division", 6, (
            _arithmetic("division", (48, 6), "6", mark="incorrect"),
            _arithmetic("division", (63, 7), "9"),
        )),
        Section("compare", 4, boxed=True), Section("stacked", 4),
    )),
    Sheet(2, "Kopfrechnen und Nachbarzahlen", (
        Section("mental", 8, (
            _arithmetic("addition", (64, 21), None, status="ambiguous"),
            _arithmetic("addition", (59, 23), "82"),
        )),
        Section("hundreds", 4, columns=1), Section("addends", 4, boxed=True),
    )),
    Sheet(3, "Das Einmaleins im Zahlenmix", (
        Section("mental", 8, (
            _arithmetic("multiplication", (6, 7), "42", mark="correct"),
            _arithmetic("multiplication", (6, 8), "48"),
        ), boxed=True),
        Section("stacked", 6), Section("compare", 4, columns=1),
    )),
    Sheet(4, "Rechnen mit Kontrollrunde", (
        Section("mental", 6, (
            _arithmetic("addition", (8, 7), "14", mark="incorrect"),
            _arithmetic("addition", (8, 7), "15"),
        )),
        Section("addends", 4, columns=1, boxed=True), Section("thousands", 4),
    )),
    Sheet(5, "Erst rechnen, dann vergleichen", (
        Section("mental", 5, (
            _arithmetic("addition", (18, 27), "46", superseded="45"),
            _arithmetic("addition", (12, 38), "50"),
        ), columns=1),
        Section("compare", 4), Section("division", 5, boxed=True),
    )),
    Sheet(6, "Freie Felder und Ergebnisse", (
        Section("mental", 6, (
            _arithmetic("subtraction", (88, 42), None, status="blank"),
            _arithmetic("subtraction", (81, 37), "44"),
        ), boxed=True),
        Section("stacked", 4), Section("hundreds", 4),
    )),
    Sheet(7, "Den Rest nicht vergessen", (
        Section("division", 8, (
            _arithmetic("division", (29, 6), "4R4", mark="incorrect"),
            _arithmetic("division", (31, 6), "5R1"),
        ), boxed=True),
        Section("thousands", 4), Section("mental", 6),
    )),
    Sheet(8, "Welche Zahl fehlt?", (
        Section("addends", 4, (
            _arithmetic("addition", (23, 61), "37", blank="first_addend"),
            _arithmetic("addition", (42, 70), "29", blank="second_addend"),
        ), columns=1, boxed=True),
        Section("compare", 4), Section("mental", 4),
    )),
    Sheet(9, "Zahlen untereinander", (
        Section("stacked", 6, (
            _arithmetic("addition", (123, 256), "378", layout="column"),
            _arithmetic("addition", (214, 125), "339", layout="column", mark="correct"),
        )),
        Section("mental", 6), Section("thousands", 4, boxed=True),
    )),
    Sheet(10, "Schriftlich rechnen und einsetzen", (
        Section("stacked", 4, (
            _arithmetic("subtraction", (761, 234), "527", layout="column"),
            _arithmetic("subtraction", (632, 415), "217", layout="column", mark="correct"),
        )),
        Section("addends", 4, boxed=True), Section("compare", 5),
    )),
    Sheet(11, "Plusaufgaben und Zahlenpaare", (
        Section("mental", 8, (
            _arithmetic("addition", (321, 124, 14), "460"),
            _arithmetic("addition", (73, 28), "101", mark="correct"),
        )),
        Section("compare", 4, boxed=True), Section("hundreds", 4, columns=1),
    )),
    Sheet(12, "Malnehmen und Teilen", (
        Section("stacked", 4, (
            _arithmetic("multiplication", (36, 4), "144", layout="column"),
            _arithmetic("multiplication", (22, 3), "66", layout="column"),
        )),
        Section("division", 4, columns=1), Section("thousands", 4, boxed=True),
    )),
    Sheet(13, "Welche Zahl ist kleiner?", (
        Section("compare", 5, (
            _compare(6203, 6023, "<", mark="incorrect"),
            _compare(6203, 6023, ">"),
        ), columns=1, boxed=True),
        Section("mental", 7), Section("hundreds", 4),
    )),
    Sheet(14, "Vergleich und fehlende Zahlen", (
        Section("compare", 6, (_compare(5000, 5000, "="), _compare(8750, 8130, None, status="blank"))),
        Section("addends", 5, boxed=True), Section("stacked", 4),
    )),
    Sheet(15, "Rund um die Tausender", (
        Section("thousands", 4, (
            _neighbours(3467, 1000, "4000|3000"), _neighbours(4231, 1000, "4000|5000"),
        ), columns=1),
        Section("mental", 6, boxed=True), Section("compare", 4), Section("division", 4),
    )),
    Sheet(16, "Hunderter und Rechenwege", (
        Section("hundreds", 6, (
            _neighbours(4320, 100, "4300|?", "ambiguous"), _neighbours(4720, 100, "4700|4800"),
        ), boxed=True),
        Section("stacked", 4), Section("mental", 6),
    )),
    Sheet(17, "Zahlen in der Stellentafel", (
        Section("division", 5, (_arithmetic("division", (65, 8), "8R1", mark="correct"),)),
        Section("place", 2, columns=1),
        Section("compare", 4, boxed=True), Section("mental", 4),
    )),
    Sheet(18, "Gemischte Wiederholung", (
        Section("mental", 8, (
            _arithmetic("addition", (15, 12), "27"),
            _arithmetic("subtraction", (33, 15), "17", mark="incorrect"),
            _arithmetic("multiplication", (3, 7), "21", mark="uncertain"),
            _arithmetic("division", (18, 9), "2"),
        )),
        Section("addends", 4, boxed=True), Section("thousands", 4), Section("stacked", 4),
    )),
)


def layout(sheet: Sheet) -> tuple[Block, ...]:
    blocks = []
    top = 158
    sizes = tuple(
        ({"stacked": 132, "place": 88}.get(section.mode, 60),
         (section.count + section.columns - 1) // section.columns)
        for section in sheet.sections
    )
    used = sum(66 + rows * (height + 9) for height, rows in sizes)
    gap = min(70, (1350 - top - used) // max(1, len(sizes) - 1))
    if gap < 0:
        raise ValueError(f"Worksheet {sheet.number} does not leave room for its footer.")
    for index, section in enumerate(sheet.sections):
        width = 414
        left = 82 if section.columns == 2 else (PAGE_SIZE[0] - width) // 2
        height, rows_per_column = sizes[index]
        cells = []
        for position in range(section.count):
            column, row = divmod(position, rows_per_column)
            entry = (section.first[position] if position < len(section.first)
                     else _regular(section.mode, sheet.number * 27 + index * 13 + position))
            x, y = left + column * 482, top + 53 + row * (height + 9)
            cells.append(Cell(entry, (x, y, x + width, y + height)))
        blocks.append(Block(section, top, tuple(cells)))
        top += 66 + rows_per_column * (height + 9) + gap
    return tuple(blocks)


def _word(draw: ImageDraw.ImageDraw, x: int, y: int, value: str) -> int:
    # Pillow's bundled font has no multiplication or division glyphs.
    for fragment in split(r"([×÷])", value):
        if fragment == "×":
            draw.line((x + 3, y + 5, x + 16, y + 18), fill=_INK, width=2)
            draw.line((x + 3, y + 18, x + 16, y + 5), fill=_INK, width=2)
            x += 20
        elif fragment == "÷":
            draw.line((x + 3, y + 11, x + 17, y + 11), fill=_INK, width=2)
            for dy in (4, 18):
                draw.ellipse((x + 8, y + dy - 1, x + 11, y + dy + 2), fill=_INK)
            x += 20
        elif fragment:
            draw.text((x, y), fragment, fill=_INK, font=_PRINT, anchor="lt")
            x += int(draw.textlength(fragment, font=_PRINT))
    return x + 12


def _write(draw: ImageDraw.ImageDraw, x: int, y: int, answer: str) -> None:
    if answer == "?":
        draw.line(((x + 2, y + 19), (x + 18, y + 2), (x + 27, y + 22), (x + 7, y + 27),
                   (x + 16, y + 5), (x + 25, y + 19)), fill=PEN, width=3)
    else:
        for offset, character in enumerate(answer):
            draw.text((x + 17 * offset, y + (offset % 2) * 2), character, fill=PEN, font=_PEN, anchor="lt")


def _answer_box(
    draw: ImageDraw.ImageDraw, x: int, y: int, width: int, answer: str, boxed: bool, previous: str = "",
) -> int:
    if boxed:
        draw.rounded_rectangle((x, y, x + width, y + 38), radius=3, outline=_FRAME, width=2)
    else:
        draw.line((x, y + 37, x + width, y + 37), fill=_FRAME, width=2)
    pen_x = x + 7
    if previous:
        _write(draw, pen_x, y + 6, previous)
        across = len(previous) * 17
        draw.line((pen_x - 3, y + 29, pen_x + across, y + 4), fill=PEN, width=3)
        pen_x += across + 12
    _write(draw, pen_x, y + 6, answer)
    return x + width + 12


def _mark(draw: ImageDraw.ImageDraw, x: int, y: int, mark: Mark | None) -> None:
    if mark == "correct":
        draw.line(((x, y + 7), (x + 8, y + 15), (x + 23, y - 4)), fill=TEACHER, width=4)
    elif mark == "incorrect":
        draw.line((x, y, x + 17, y + 17), fill=TEACHER, width=4)
        draw.line((x, y + 17, x + 17, y), fill=TEACHER, width=4)
    elif mark == "uncertain":
        draw.line(((x, y + 7), (x + 7, y + 11), (x + 11, y + 8)), fill=TEACHER, width=3)


def _render_place(draw: ImageDraw.ImageDraw, target: int) -> None:
    _word(draw, 28, 26, str(target))
    for index, (heading, digit) in enumerate(zip("THZE", str(target), strict=True)):
        x = 139 + index * 47
        draw.rectangle((x, 5, x + 47, 71), outline=_FRAME, width=1)
        draw.line((x, 34, x + 47, 34), fill=_FRAME, width=1)
        draw.text((x + 23, 11), heading, fill=_INK, font=_SMALL, anchor="mt")
        _write(draw, x + 15, 39, digit)


def _render_exercise(draw: ImageDraw.ImageDraw, entry: PrintedRow, boxed: bool) -> None:
    row = entry.reference
    answer = row.answer or ("?" if row.answer_status == "ambiguous" else "")
    x, y, mark_y = 28, 12, 19
    if entry.place_value is not None:
        _render_place(draw, entry.place_value)
        return
    if row.kind == "compare_natural":
        _word(draw, x, y, str(row.numbers[0]))
        _answer_box(draw, 123, 5, 46, answer, boxed)
        mark_x = _word(draw, 190, y, str(row.numbers[1])) + 6
    elif row.kind == "neighbouring_multiples":
        left, _, right = answer.partition("|")
        _answer_box(draw, x, 5, 102, left, boxed)
        _word(draw, 151, y, str(row.numbers[0]))
        mark_x = _answer_box(draw, 240, 5, 102, right, boxed)
    else:
        operator = _OPERATORS[row.kind]
        a, b = row.numbers[:2]
        if row.layout == "column":
            right_edge = 199
            draw.text((right_edge, 6), str(a), fill=_INK, font=_PRINT, anchor="rt")
            draw.text((right_edge, 38), str(b), fill=_INK, font=_PRINT, anchor="rt")
            _word(draw, 95, 38, operator)
            draw.line((92, 67, 216, 67), fill=_INK, width=2)
            mark_x = _answer_box(draw, 113, 77, 103, answer, boxed)
            mark_y = 89
        elif row.blank == "first_addend":
            next_x = _answer_box(draw, x, 5, 72, answer, boxed)
            mark_x = _word(draw, next_x, y, f"{operator} {a} = {b}") + 10
        elif row.blank == "second_addend":
            next_x = _word(draw, x, y, f"{a} {operator}")
            end_x = _answer_box(draw, next_x, 5, 72, answer, boxed)
            mark_x = _word(draw, end_x, y, f"= {b}") + 10
        else:
            next_x = _word(draw, x, y, f" {operator} ".join(str(n) for n in row.numbers) + " =")
            width = 121 if entry.superseded else 88
            mark_x = _answer_box(draw, next_x, 5, width, answer, boxed, entry.superseded)
    _mark(draw, mark_x, mark_y, row.mark)


def render_cell(canvas: Image.Image, cell: Cell, boxed: bool) -> None:
    x, y, right, bottom = cell.box
    # A guard border detects content too close to another exercise before
    # compositing, rather than silently clipping at a tile or sheet edge.
    width, height = right - x, bottom - y
    tile = Image.new("RGB", (width + 100, height + 100), _PAPER)
    _render_exercise(ImageDraw.Draw(tile), cell.entry, boxed)
    bounds = tile.convert("L").point(lambda level: 255 - level).getbbox()
    if not bounds or not (8 <= bounds[0] < bounds[2] <= width - 8 and bounds[1] >= 5 and bounds[3] <= height - 5):
        raise ValueError(f"Worksheet task does not fit in its allotted cell: {cell.entry.reference.task}")
    canvas.paste(tile.crop((0, 0, width, height)), (x, y))


def draw_distractor(draw: ImageDraw.ImageDraw, sheet: Sheet) -> None:
    """Place non-exercise content outside the scored cells and section headings."""
    match sheet.distractor:
        case "scratch":
            draw.text((75, 1367), "Notizen:", fill=_FRAME, font=_SMALL)
            _write(draw, 167, 1363, "24+13=37")
            draw.line((162, 1390, 310, 1364), fill=PEN, width=2)
        case "doodle":
            x, y = 18, 293 + sheet.number * 21
            draw.ellipse((x, y, x + 30, y + 30), outline=PEN, width=2)
            draw.arc((x + 7, y + 8, x + 22, y + 24), 18, 163, fill=PEN, width=2)
            for dx in (9, 20):
                draw.ellipse((x + dx, y + 8, x + dx + 2, y + 10), fill=PEN)
        case "loose_digits":
            x = 880 - sheet.number * 7
            _write(draw, x, 1374, "17")
            draw.line((x - 4, 1397, x + 40, 1376), fill=PEN, width=2)
        case "example":
            draw.text((982, 47), "Beispiel: 24 + 15 = 39", fill=_FRAME, font=_SMALL, anchor="rt")
        case "faint":
            y = 540 + sheet.number * 14
            draw.arc((1004, y, 1036, y + 46), 75, 350, fill="#dadee5", width=3)
            draw.line((1009, y + 37, 1034, y + 42), fill="#e2e4ea", width=2)
        case "divider":
            draw.line((417, 1385, 497, 1385), fill="#b2bcc8", width=2)
            draw.polygon(((530, 1377), (536, 1385), (530, 1393), (524, 1385)), fill=_FRAME)
            draw.line((562, 1385, 642, 1385), fill="#b2bcc8", width=2)


def render(sheet: Sheet) -> bytes:
    canvas = Image.new("RGB", PAGE_SIZE, _PAPER)
    draw = ImageDraw.Draw(canvas)
    draw.text((73, 45), "MATHEMATIK  /  RECHENBLATT", fill=_FRAME, font=_SMALL)
    draw.text((73, 78), sheet.title, fill=_INK, font=_TITLE)
    draw.line((73, 137, 987, 137), fill=_FRAME, width=2)
    for index, block in enumerate(layout(sheet)):
        draw.text((73, block.top), f"{chr(65 + index)}   {_HEADINGS[block.section.mode]}",
                  fill=_INK, font=_HEADING)
        draw.line((73, block.top + 40, 987, block.top + 40), fill="#d2d9e1", width=1)
        for cell in block.cells:
            render_cell(canvas, cell, block.section.boxed)
    draw_distractor(draw, sheet)
    draw.line((73, 1427, 987, 1427), fill=_FRAME, width=1)
    draw.text((73, 1445), "Rechenmix", fill=_FRAME, font=_SMALL)
    draw.text((987, 1444), f"Blatt {sheet.number:02}", fill=_FRAME, font=_SMALL, anchor="ra")
    buffer = BytesIO()
    canvas.save(buffer, format="PNG")
    return buffer.getvalue()
