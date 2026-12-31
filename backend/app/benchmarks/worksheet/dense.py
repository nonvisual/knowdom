"""Synthetic mixed pages and division controls, separate from the original 18 pages."""

from io import BytesIO

from PIL import Image, ImageChops, ImageDraw

from app.benchmarks.worksheet.scoring import Reference
from app.benchmarks.worksheet.synthetic import (
    PAGE_SIZE,
    PEN,
    Cell,
    PrintedRow,
    _compare,
    _neighbours,
    _regular,
    render_cell,
)
from app.core.arithmetic import SPLIT_DIVISION_LAYOUT


def _png(image: Image.Image) -> bytes:
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def photographed(*, held_out: bool) -> tuple[bytes, tuple[Reference, ...]]:
    """Keep all four edges visible while reducing the fraction occupied by the sheet."""
    data, labels = mixed(held_out=held_out)
    with Image.open(BytesIO(data)) as original:
        page = original.resize((742, 1050), Image.Resampling.LANCZOS)
    page = page.rotate(-4 if held_out else 5, Image.Resampling.BICUBIC, expand=True, fillcolor="#aaa69f")
    frame = Image.new("RGB", PAGE_SIZE, "#aaa69f")
    frame.paste(page, ((frame.width - page.width) // 2, (frame.height - page.height) // 2))
    return _png(frame), labels


def shadowed(*, validation: bool = False) -> tuple[bytes, tuple[Reference, ...]]:
    """Full-frame phone photo with dim paper and uneven light across the lower rows."""
    data, labels = mixed(held_out=validation, offset_seed=489 if validation else 363)
    with Image.open(BytesIO(data)) as original:
        page = original.resize((2304, 3072), Image.Resampling.BICUBIC)
    illumination = Image.new("L", (2, 2))
    illumination.putdata([191, 157, 168, 130] if validation else [169, 180, 124, 170])
    light = illumination.resize(page.size, Image.Resampling.BILINEAR).convert("RGB")
    return _png(ImageChops.multiply(page, light)), labels


def mixed(*, held_out: bool, grid_only: bool = False, offset_seed: int = 0) -> tuple[bytes, tuple[Reference, ...]]:
    image = Image.new("RGB", PAGE_SIZE, "white")
    draw = ImageDraw.Draw(image)
    labels: list[Reference] = []
    shift = offset_seed or (217 if held_out else 0)

    def heading(y: int, title: str) -> None:
        draw.text((50, y), title, fill="black", font_size=29)

    def place(entry: PrintedRow, x: int, y: int, width: int = 410, height: int = 60) -> None:
        render_cell(image, Cell(entry, (x, y, x + width, y + height)), boxed=not held_out)
        labels.append(entry.reference)

    heading(36, "1   Trage die Ziffern in die Stellentafel ein.")
    for i in range(4):
        place(_regular("place", 104 + i * 139 + shift), 65 + 485 * (i // 2), 90 + 90 * (i % 2), height=84)
    if grid_only:
        return _png(image), tuple(labels)

    heading(295, "2   Vergleiche. Setze <, = oder > ein.")
    for i in range(15):
        left = 1213 + i * 491 + shift
        offset = (80, -110, 0, 27, -18)[i % 5]
        sign = "<" if offset > 0 else ">" if offset < 0 else "="
        if i == (9 if held_out else 1):
            sign = "<"  # Deliberately wrong.
        blank = i == (2 if held_out else 8)
        row = _compare(left, left + offset, None if blank else sign, status="blank" if blank else "written")
        place(row, 32 + 340 * (i // 5), 350 + 63 * (i % 5), width=310)

    for index, step in enumerate((1000, 100) if held_out else (100, 1000)):
        top = 708 + 375 * index
        name = "Nachbarhunderter" if step == 100 else "Nachbartausender"
        heading(top, f"{index + 3}   Schreibe die {name} auf.")
        for i in range(8):
            target = 1321 + i * 1003 + shift + 121 * index
            lower = target // step * step
            upper = lower + step
            answer = f"{upper}|{lower}" if i == (6 if held_out else 2) else f"{lower}|{upper}"
            place(_neighbours(target, step, answer), 70 + 480 * (i // 4), top + 55 + 73 * (i % 4))
    return _png(image), tuple(labels)


def division(*, linked: bool) -> tuple[bytes, tuple[Reference, ...]]:
    image = Image.new("RGB", (920, 650), "white")
    draw = ImageDraw.Draw(image)
    draw.text((70, 38), "Dividiere mit Zerlegung." if linked else "Dividiere.", fill="black", font_size=36)
    if linked:
        draw.rectangle((70, 105, 840, 585), outline="black")
        draw.text((130, 130), "96 : 4\n96 = 80 + 16", fill="black", font_size=50, spacing=20)
    rows = ((80, "20"), (16, "4"), (96, "24"))
    for i, (number, written) in enumerate(rows):
        y = 303 + i * 90
        draw.text((180, y), f"{number} : 4 =", fill="black", font_size=50)
        draw.text((480, y), written, fill=PEN, font_size=50)
    if linked:
        return _png(image), (Reference(kind=SPLIT_DIVISION_LAYOUT, numbers=(96, 4, 80, 16), answer="20|4|24"),)
    return _png(image), tuple(Reference(
        kind="division", numbers=(n, 4), layout="inline", blank="result", answer=answer,
    ) for n, answer in rows)
