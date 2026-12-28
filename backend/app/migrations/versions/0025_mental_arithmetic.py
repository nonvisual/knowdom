"""Extend focus and pauses without rewriting existing practice."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

revision = "0025_mental_arithmetic"
down_revision = "0024_curriculum_skills"

_OLD = ("multiplication", "division", "comparison", "hundreds", "thousands")
_NEW = ("addition", "subtraction", "tens")


def _literal_list(skills: tuple[str, ...]) -> str:
    return ", ".join(f"'{skill}'" for skill in skills)


def _checks(skills: tuple[str, ...]) -> None:
    ordered = " || ".join(
        f"CASE WHEN '{skill}' = ANY(topics) THEN ARRAY['{skill}'] ELSE ARRAY[]::text[] END"
        for skill in skills
    )
    for table, constraint, condition in (
        ("practice_focus", "practice_focus_supported_topics", f"cardinality(topics) > 0 AND topics = ({ordered})"),
        ("topic_pauses", "topic_pause_supported_topic", f"topic IN ({_literal_list(skills)})"),
    ):
        op.drop_constraint(constraint, table, type_="check", schema="public")
        op.create_check_constraint(constraint, table, condition, schema="public")


def upgrade() -> None:
    _checks((*_OLD, *_NEW))


def downgrade() -> None:
    # Legacy code can replay ordinary worksheet +/- but not the new daily
    # guides or tens tasks. Keep finished and retired questions as well.
    focus = sa.table("practice_focus", sa.column("topics", ARRAY(sa.Text)), schema="public")
    pauses = sa.table("topic_pauses", sa.column("topic"), schema="public")
    exercises = sa.table(
        "mission_exercises", sa.column("help_facts", JSONB), sa.column("parameters", JSONB), schema="public",
    )
    incompatible = op.get_bind().scalar(sa.select(sa.or_(
        sa.exists().where(focus.c.topics.overlap(list(_NEW))),
        sa.exists().where(pauses.c.topic.in_(_NEW)),
        sa.exists().where(sa.or_(
            exercises.c.help_facts["skill"].astext.in_(_NEW),
            sa.and_(exercises.c.parameters["kind"].astext == "neighbouring_multiples",
                    exercises.c.parameters["step"].astext == "10"),
        )),
    )))
    if incompatible:
        raise RuntimeError("Cannot downgrade with mental arithmetic skills without losing lesson history or settings.")
    _checks(_OLD)
