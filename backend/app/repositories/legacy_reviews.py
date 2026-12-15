from sqlalchemy import Connection, text


def reconcile_0016_active_reviews(connection: Connection) -> None:
    connection.execute(text("""
        WITH affected_kids AS (
            SELECT DISTINCT m.kid_id
            FROM public.missions m
            JOIN public.mission_exercises e ON e.mission_id = m.id
            JOIN public.mission_attempts a ON a.exercise_id = e.id
            WHERE m.status = 'started' AND (a.phase = 2 OR a.verdict = 'correct')
              AND (a.submitted_at AT TIME ZONE 'Europe/Berlin')::date <> m.practice_date
        ), resolved AS (
            SELECT m.kid_id, d.curriculum_id, d.taxonomy_version,
                CASE e.parameters->>'topic_id'
                    WHEN 'A2' THEN 'A2:' || left(e.parameters->>'operation', 3)
                    WHEN 'A3' THEN CASE WHEN e.answer_key LIKE '%R0' THEN 'A3:exact' ELSE 'A3:remainder' END
                    ELSE COALESCE(e.parameters->>'topic_id', m.topic_id)
                END AS topic_id,
                (a.submitted_at AT TIME ZONE 'Europe/Berlin')::date AS legacy_date,
                CASE WHEN m.status = 'started' THEN m.practice_date
                    ELSE (a.submitted_at AT TIME ZONE 'Europe/Berlin')::date END AS review_date,
                CASE WHEN a.verdict = 'incorrect' THEN 1 WHEN a.phase = 2 THEN 2 ELSE 3 END AS severity,
                a.id AS attempt_id, a.submitted_at, m.started_at, e.ordinal
            FROM affected_kids k
            JOIN public.missions m ON m.kid_id = k.kid_id
            JOIN public.mission_exercises e ON e.mission_id = m.id
            JOIN public.mission_attempts a ON a.exercise_id = e.id
            JOIN public.worksheet_receipts r ON r.id = m.source_receipt_id
            JOIN public.documents d ON d.id = r.document_id
            WHERE a.phase = 2 OR a.verdict = 'correct'
        ), affected AS (
            SELECT kid_id, curriculum_id, taxonomy_version, topic_id, legacy_date AS review_date
            FROM resolved WHERE legacy_date <> review_date
            UNION
            SELECT kid_id, curriculum_id, taxonomy_version, topic_id, review_date
            FROM resolved WHERE legacy_date <> review_date
        ), winners AS (
            SELECT DISTINCT ON (kid_id, curriculum_id, taxonomy_version, topic_id, review_date)
                kid_id, curriculum_id, taxonomy_version, topic_id, review_date, attempt_id,
                CASE severity WHEN 1 THEN 'again' WHEN 2 THEN 'hard' ELSE 'good' END AS rating
            FROM resolved JOIN affected USING (kid_id, curriculum_id, taxonomy_version, topic_id, review_date)
            ORDER BY kid_id, curriculum_id, taxonomy_version, topic_id, review_date,
                severity, submitted_at, started_at, ordinal, attempt_id
        ), remove_empty AS (
            DELETE FROM public.mission_topic_reviews r USING affected k
            WHERE (r.kid_id, r.curriculum_id, r.taxonomy_version, r.topic_id, r.review_date) =
                  (k.kid_id, k.curriculum_id, k.taxonomy_version, k.topic_id, k.review_date)
              AND NOT EXISTS (
                  SELECT 1 FROM winners w
                  WHERE (w.kid_id, w.curriculum_id, w.taxonomy_version, w.topic_id, w.review_date) =
                        (k.kid_id, k.curriculum_id, k.taxonomy_version, k.topic_id, k.review_date)
              )
        )
        INSERT INTO public.mission_topic_reviews (
            kid_id, curriculum_id, taxonomy_version, topic_id, review_date, attempt_id, rating
        )
        SELECT kid_id, curriculum_id, taxonomy_version, topic_id, review_date, attempt_id, rating FROM winners
        ON CONFLICT (kid_id, curriculum_id, taxonomy_version, topic_id, review_date)
        DO UPDATE SET attempt_id = EXCLUDED.attempt_id, rating = EXCLUDED.rating
    """))
