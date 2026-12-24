from itertools import combinations

from PIL import Image, ImageColor, ImageDraw

from app.benchmarks.worksheet.dataset import CORPUS_VERSION, Case
from app.benchmarks.worksheet.synthetic import (
    PAGE_SIZE,
    PEN,
    SHEETS,
    TEACHER,
    _word,
    draw_distractor,
    layout,
    render_cell,
)


def test_f002_expanded_corpus_mixes_exercises_in_nonoverlapping_print_order(
    generated_worksheet_cases: tuple[Case, ...],
) -> None:
    assert CORPUS_VERSION == "worksheet-review/v2"
    cases = generated_worksheet_cases
    assert len(SHEETS) == len(cases) == 18
    assert len({sheet.title for sheet in SHEETS}) == 18
    assert len({tuple((block.mode, block.columns) for block in sheet.sections) for sheet in SHEETS}) >= 12
    for sheet, case in zip(SHEETS, cases, strict=True):
        blocks = layout(sheet)
        cells = tuple(cell for block in blocks for cell in block.cells)
        assert 12 <= len(case.labels.rows) == len(cells) <= 20, sheet.title
        assert len({row.kind for row in case.labels.rows if row.kind != "excluded"}) >= 3, sheet.title
        assert case.labels.rows == tuple(cell.entry.reference for cell in cells)
        assert [block.top for block in blocks] == sorted(block.top for block in blocks)
        for block in blocks:
            origins = [(cell.box[0], cell.box[1]) for cell in block.cells]
            assert len(block.section.first) <= len(block.cells)
            assert origins == sorted(origins)
            for cell in block.cells:
                x, y, right, bottom = cell.box
                assert 70 <= x < right <= PAGE_SIZE[0] - 70 and block.top + 50 <= y < bottom <= 1350
        for first, second in combinations(cells, 2):
            l1, t1, r1, b1 = first.box
            l2, t2, r2, b2 = second.box
            assert r1 <= l2 or r2 <= l1 or b1 <= t2 or b2 <= t1


def test_f002_distractors_have_ink_on_every_page_but_never_in_an_exercise_cell() -> None:
    assert {sheet.distractor for sheet in SHEETS} == {"doodle", "loose_digits", "example", "faint", "scratch", "divider"}
    for sheet in SHEETS:
        decoration = Image.new("RGB", PAGE_SIZE, "white")
        draw_distractor(ImageDraw.Draw(decoration), sheet)
        assert decoration.convert("L").point(lambda level: 255 - level).getbbox() is not None
        for block in layout(sheet):
            for cell in block.cells:
                assert decoration.crop(cell.box).getextrema() == ((255, 255),) * 3


def test_f027_visual_challenges_distinguish_marks_written_ink_and_unsupported_tasks() -> None:
    def colors(page: int, section: int, index: int) -> set[tuple[int, ...]]:
        block = layout(SHEETS[page - 1])[section]
        cell = block.cells[index]
        sheet = Image.new("RGB", PAGE_SIZE, "white")
        render_cell(sheet, cell, block.section.boxed)
        return {color for _, color in sheet.crop(cell.box).getcolors(2000) or () if isinstance(color, tuple)}

    blue, red = ImageColor.getrgb(PEN), ImageColor.getrgb(TEACHER)
    assert red in colors(1, 0, 0) and red not in colors(1, 0, 1)
    assert blue in colors(2, 0, 0) and blue not in colors(6, 0, 0)
    assert red in colors(18, 0, 2) and SHEETS[17].references[2].mark == "uncertain"
    assert SHEETS[0].references[0].numbers == (48, 6) and SHEETS[0].references[0].answer == "6"
    first, second = SHEETS[3].references[:2]
    assert first.task == second.task and (first.answer, second.answer) == ("14", "15")
    replaced = layout(SHEETS[4])[0].cells[0].entry
    assert replaced.superseded == "45" and replaced.reference.answer == "46"
    assert [row.blank for row in SHEETS[7].references[:2]] == ["first_addend", "second_addend"]
    assert SHEETS[8].references[0].layout == "column"
    assert SHEETS[15].references[0].answer == "4300|?"
    assert SHEETS[16].sections[1].mode == "place"
    assert sum(row.kind == "excluded" for row in SHEETS[16].references) == 2
    assert all(row.kind != "excluded" for sheet in SHEETS if sheet.number != 17 for row in sheet.references)

    def operator_ink(operator: str) -> bytes:
        image = Image.new("RGB", (40, 38), "white")
        _word(ImageDraw.Draw(image), 5, 5, operator)
        return image.tobytes()

    assert len({operator_ink(glyph) for glyph in ("÷", "×", "-", "+", "\N{REPLACEMENT CHARACTER}")}) == 5
