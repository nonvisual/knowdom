from io import BytesIO

import pytest
from PIL import Image, ImageDraw

from app.benchmarks.worksheet.dataset import dense_cases
from app.benchmarks.worksheet.dense_review import check_dense_review
from app.benchmarks.worksheet.report import CaseEvidence
from app.benchmarks.worksheet.scoring import Observation
from app.services.llm.provider import SanitizedPage
from app.services.llm.worksheet_image import reader_page


def test_dense_review_catches_missing_sections_and_agreed_inventions() -> None:
    case, = dense_cases("dense-photo/v1")
    rows = tuple(Observation(
        kind=row.kind, numbers=row.numbers, answer=row.answer, mark=row.mark, usable=True,
    ) for row in case.labels.rows if row.answer is not None)
    blank, = (row for row in case.labels.rows if row.answer_status == "blank")
    invented = Observation(kind=blank.kind, numbers=blank.numbers, answer="<", usable=True, sign_status="visible")

    def check(actual: tuple[Observation, ...]) -> None:
        page = CaseEvidence(
            input=case.identity, expected=case.labels, outcome="extracted", coverage="complete",
            actual=actual, reads=(actual, actual), issues=(), seconds=1,
        )
        check_dense_review((page,))

    check(tuple(reversed(rows)))
    for wrong in (rows + (invented,), rows + rows[:1], rows[:-8], rows[14:]):
        with pytest.raises(ValueError, match="Dense review failed"):
            check(wrong)


def test_reader_keeps_clean_pages_and_all_four_edges() -> None:
    clean, = dense_cases("dense-tune/v1")
    assert reader_page(clean.page)[0] is clean.page
    image = Image.new("RGB", (850, 1200), (160, 160, 160))
    draw = ImageDraw.Draw(image)
    for box in ((0, 0, 20, 20), (830, 0, 849, 20), (0, 1180, 20, 1199), (830, 1180, 849, 1199)):
        draw.rectangle(box, fill="black")
    output = BytesIO()
    image.save(output, "PNG")
    original = SanitizedPage("image/png", output.getvalue())
    with Image.open(BytesIO(reader_page(original)[0].content)) as prepared:
        assert prepared.size == image.size
        gray = prepared.convert("L")
        for x in (0, prepared.width - 1):
            for y in (0, prepared.height - 1):
                assert gray.getpixel((x, y)) != gray.getpixel((425, 600))
