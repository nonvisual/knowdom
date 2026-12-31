from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sqlalchemy import Column, Engine, Integer, MetaData, Table, select
from sqlalchemy.dialects.postgresql import insert

from app.comparison_practice_integration import verify_comparison_practice
from app.curriculum_integration import verify_curriculum
from app.curriculum_migration_integration import verify_curriculum_migration
from app.daily_practice_integration import verify_daily_practice
from app.family_data_integration import verify_family_data_postgres
from app.family_plan_integration import verify_family_plan, verify_family_plan_migration
from app.integration_support import require
from app.kid_auth_integration import verify_kid_auth_postgres
from app.kingdom_integration import (
    verify_kingdom_migration,
    verify_kingdom_postgres,
    verify_starter_budget_migration,
)
from app.legacy_repeat_practice_integration import verify_legacy_repeat_practice
from app.legacy_review_migration_integration import (
    verify_legacy_review_completion_under_rollback,
    verify_legacy_review_reupgrade_after_completion,
    verify_legacy_review_settled_collision,
    verify_legacy_review_upgrade,
)
from app.mental_arithmetic_integration import verify_mental_arithmetic
from app.mission_slots_integration import verify_mission_slots, verify_stopped_main
from app.mission_slots_migration_integration import verify_mission_slots_migration
from app.neighbour_practice_integration import verify_neighbour_practice
from app.onboarding_integration import verify_onboarding_postgres
from app.optional_rounds_integration import verify_optional_rounds
from app.optional_rounds_migration_integration import verify_optional_rounds_migration
from app.photo_extraction_integration import (
    verify_photo_extraction_postgres,
    verify_photo_retention_upgrade,
)
from app.photo_retry_integration import verify_expired_photo_retry
from app.photo_retry_migration_integration import verify_photo_retry_migration
from app.photo_upload_integration import (
    verify_photo_backup,
    verify_photo_upload_postgres,
)
from app.postgres_fixture import isolated_postgres
from app.practice_advice_integration import (
    verify_practice_advice,
    verify_resumed_practice_advice,
)
from app.practice_advice_migration_integration import verify_practice_advice_migration
from app.practice_focus_integration import (
    verify_practice_focus,
    verify_practice_focus_migration,
)
from app.practice_routine_integration import (
    verify_practice_routine,
    verify_practice_routine_migration,
)
from app.progress_integration import verify_progress_upgrade, verify_progress_window
from app.recovery_integration import verify_recovery_fortnight
from app.recovery_migration_integration import verify_recovery_migration
from app.remote_vision_integration import verify_remote_vision_postgres
from app.repeat_practice_integration import verify_repeat_practice
from app.repeat_practice_migration_integration import verify_repeat_practice_roundtrip
from app.services.test_economy import run_economy_postgres
from app.split_division_attempt_integration import verify_split_division_attempts
from app.split_worksheet_integration import verify_split_worksheet_journey
from app.teacher_objective_integration import verify_teacher_paired_histories
from app.teacher_pool_integration import verify_teacher_pool_postgres
from app.teacher_start_integration import verify_teacher_start_fences
from app.teaching_audit_integration import verify_teaching_audit
from app.test_api import verify_parent_auth_postgres
from app.tomorrow_practice_integration import verify_tomorrow_practice
from app.topic_pause_integration import (
    verify_topic_pause_calendar,
    verify_topic_pause_return_only,
    verify_topic_pause_schoolwork,
)
from app.topic_pause_migration_integration import verify_topic_pause_migration
from app.valley_integration import verify_valley_migration, verify_valley_postgres
from app.worksheet_review_integration import verify_worksheet_review_postgres


def claim_marker(engine: Engine, marker: Table, concurrent: Barrier) -> int | None:
    with engine.begin() as connection:
        concurrent.wait()
        statement = insert(marker).values(id=23).on_conflict_do_nothing().returning(marker.c.id)
        return connection.execute(statement).scalar_one_or_none()


def run_postgres_smoke() -> None:
    marker = Table("harness_marker", MetaData(), Column("id", Integer, primary_key=True))
    with isolated_postgres() as (first, first_env), isolated_postgres() as (second, second_env):
        marker.create(first)
        marker.create(second)
        concurrent = Barrier(2, timeout=5)
        with ThreadPoolExecutor(max_workers=2) as pool:
            claims = [pool.submit(claim_marker, first, marker, concurrent) for _ in range(2)]
            outcomes = [claim.result() for claim in claims]
        require(outcomes.count(23) == outcomes.count(None) == 1, "Expected exactly one insert")
        with first.connect() as connection:
            require(connection.execute(select(marker.c.id)).scalars().all() == [23], "Insert lost")
        with second.connect() as connection:
            require(not connection.execute(select(marker.c.id)).first(), "Fixture data leaked")
        verify_parent_auth_postgres(first.url.render_as_string(hide_password=False))
        run_economy_postgres(first)
        verify_onboarding_postgres(first)
        verify_kid_auth_postgres(first)
        verify_family_data_postgres(first)
        verify_kingdom_migration(first)
        verify_starter_budget_migration(first)
        verify_valley_migration(first)
        verify_kingdom_postgres(first)
        verify_valley_postgres(first)
        verify_practice_routine(first)
        verify_family_plan(first)
        verify_worksheet_review_postgres(first)
        verify_split_division_attempts(first)
        verify_split_worksheet_journey(first)
        verify_practice_focus(first)
        verify_curriculum(first)
        verify_mental_arithmetic(first)
        verify_comparison_practice(first)
        verify_neighbour_practice(first)
        verify_repeat_practice(first)
        verify_daily_practice(first)
        verify_optional_rounds(first)
        verify_mission_slots(first)
        verify_stopped_main(first)
        verify_recovery_migration(first)
        verify_recovery_fortnight(first)
        verify_teaching_audit(first)
        verify_topic_pause_calendar(first)
        verify_topic_pause_schoolwork(first)
        verify_topic_pause_return_only(first)
        verify_tomorrow_practice(first)
        verify_teacher_start_fences(first)
        verify_teacher_pool_postgres(first)
        verify_teacher_paired_histories(first)
        verify_photo_upload_postgres(first)
        verify_photo_extraction_postgres(first, first_env)
        verify_remote_vision_postgres(first)
        verify_expired_photo_retry(first)
        verify_photo_retention_upgrade(second)
        verify_repeat_practice_roundtrip(second)
        verify_legacy_repeat_practice(second)
        verify_legacy_review_upgrade(second)
        verify_legacy_review_reupgrade_after_completion(second)
        verify_legacy_review_settled_collision(second)
        verify_legacy_review_completion_under_rollback(second)
        verify_progress_upgrade(second)
        verify_practice_advice_migration(second)
        verify_progress_window(second)
        verify_practice_advice(second)
        verify_resumed_practice_advice(second)
        verify_photo_retry_migration(second)
        verify_practice_routine_migration(second)
        verify_family_plan_migration(second)
        verify_optional_rounds_migration(second)
        verify_practice_focus_migration(second)
        verify_topic_pause_migration(second)
        verify_curriculum_migration(second)
        verify_mission_slots_migration(second)
        verify_photo_backup(first, first_env, second, second_env)
    print("PASS: real Postgres concurrent writes and isolated fixture data; projects removed")
