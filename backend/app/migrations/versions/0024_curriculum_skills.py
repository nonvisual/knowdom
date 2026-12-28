"""Allow all five curriculum skills in focus and pause records."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0024_curriculum_skills"
down_revision = "0023_topic_pause"

_LEGACY = ("multiplication", "division")
_SKILLS = (*_LEGACY, "comparison", "hundreds", "thousands")
_FOCUS_CONSTRAINT = "practice_focus_supported_topics"
_PAUSE_CONSTRAINT = "topic_pause_supported_topic"


def _literal_list(skills: tuple[str, ...]) -> str:
    return ", ".join(f"'{skill}'" for skill in skills)


def _checks(focus: str, pause: str) -> None:
    for table, constraint, condition in (
        ("practice_focus", _FOCUS_CONSTRAINT, focus),
        ("topic_pauses", _PAUSE_CONSTRAINT, pause),
    ):
        op.drop_constraint(constraint, table, type_="check", schema="public")
        op.create_check_constraint(constraint, table, condition, schema="public")


def upgrade() -> None:
    values = _literal_list(_SKILLS)
    # Canonical order also rejects duplicate skills and NULL elements.
    ordered = " || ".join(
        f"CASE WHEN '{skill}' = ANY(topics) THEN ARRAY['{skill}'] ELSE ARRAY[]::text[] END"
        for skill in _SKILLS
    )
    _checks(f"cardinality(topics) > 0 AND topics = ({ordered})", f"topic IN ({values})")


def downgrade() -> None:
    values = _literal_list(_LEGACY)
    # Older code cannot display these focus/pause values or replay frozen
    # guides. Do not silently erase any history or settings to downgrade.
    focus = sa.table("practice_focus", sa.column("topics", ARRAY(sa.Text)), schema="public")
    pauses = sa.table("topic_pauses", sa.column("topic"), schema="public")
    exercises = sa.table("mission_exercises", sa.column("help_facts"), schema="public")
    incompatible = op.get_bind().scalar(sa.select(sa.or_(
        sa.exists().where(~focus.c.topics.contained_by(list(_LEGACY))),
        sa.exists().where(pauses.c.topic.not_in(_LEGACY)),
        sa.exists().where(sa.func.jsonb_typeof(exercises.c.help_facts) == "object"),
    )))
    if incompatible:
        raise RuntimeError("Cannot downgrade with new curriculum skills without losing lesson history or settings.")
    _checks(
        f"topics IN (ARRAY['multiplication'], ARRAY['division'], ARRAY[{values}])",
        f"topic IN ({values})",
    )
