"""Prepare a full photograph for the local reader without changing stored pixels."""

from io import BytesIO
from typing import Literal

from PIL import Image, ImageChops, ImageFilter

from app.services.llm.provider import SanitizedPage

Preparation = Literal["original", "levelled", "shaded"]


def _tilt(gray: Image.Image) -> float:
    # Printed lines and rows of digits concentrate dark pixels on fewer scan
    # lines when level. Require a clear improvement over the original.
    sample = gray.copy()
    sample.thumbnail((640, 800))
    histogram = sample.histogram()
    paper = max(range(256), key=histogram.__getitem__)
    ink = sample.point(lambda x: 255 if x < paper * 0.65 else 0)

    def score(angle: float) -> int:
        rotated = ink.rotate(angle, expand=True)
        profile = rotated.resize((1, rotated.height), Image.Resampling.BOX)
        return sum(n * n for n in profile.tobytes())

    best = max(range(-7, 8), key=score)
    angle = max((best + delta / 5 for delta in range(-3, 4)), key=score)
    return angle if score(angle) > score(0) * 1.15 else 0.0


def reader_page(page: SanitizedPage) -> tuple[SanitizedPage, Preparation]:
    with Image.open(BytesIO(page.content)) as source:
        if source.width < 600 or not source.width < source.height <= source.width * 2:
            return page, "original"
        if source.getpixel((0, 0)) == source.getpixel((source.width - 1, source.height - 1)) == (255, 255, 255):
            return page, "original"
        image = source.convert("RGB")
    gray = image.convert("L")
    # Only remove a uniform surround. Every differing pixel, including
    # anything touching a camera edge, must remain inside the rotated frame.
    background = image.getpixel((0, 0))
    angle = _tilt(gray)
    bounds = None
    if angle and image.getpixel((image.width - 1, image.height - 1)) == background:
        difference = ImageChops.difference(image, Image.new("RGB", image.size, background))
        box = difference.getbbox()
        if box:
            x, y, right, bottom = box
            if (0 < x < right < image.width and 0 < y < bottom < image.height
                    and right - x > image.width // 2 and bottom - y > image.height // 2):
                bounds = difference.rotate(angle, expand=True).getbbox()
        del difference
    if angle:
        image = image.rotate(angle, Image.Resampling.BICUBIC, expand=True, fillcolor=background)
    if bounds:
        x, y, right, bottom = bounds
        image = image.crop((max(0, x - 4), max(0, y - 4), min(image.width, right + 4), min(image.height, bottom + 4)))
    peak = gray.getextrema()[1]
    preparation: Preparation
    if isinstance(peak, (int, float)) and 100 < peak < 220:
        # Estimate illumination from nearby paper, not the ink in each cell.
        image.thumbnail((1800, 2200), Image.Resampling.LANCZOS)
        paper = image.convert("L").resize((96, 128), Image.Resampling.BOX).filter(ImageFilter.MaxFilter(5))
        light = paper.resize(image.size, Image.Resampling.BICUBIC).convert("RGB")
        image = ImageChops.subtract(image, light, offset=248)
        preparation = "shaded"
    elif not angle:
        return page, "original"
    else:
        image = image.resize((round(image.width * 1500 / image.height), 1500), Image.Resampling.LANCZOS)
        preparation = "levelled"
    buffer = BytesIO()
    image.save(buffer, "PNG")
    return SanitizedPage("image/png", buffer.getvalue()), preparation
