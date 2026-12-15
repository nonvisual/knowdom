from sqlalchemy import Connection, text


def reconcile_0016_legacy_reviews(connection: Connection) -> None:
    connection.execute(text("""
        WITH anchored_kids AS (
            SELECT DISTINCT kid_id FROM public.missions WHERE review_date_anchored
        ), resolved AS (
            SELECT m.kid_id, d.curriculum_id, d.taxonomy_version,
                CASE e.parameters->>'topic_id'
                    WHEN 'A2' THEN 'A2:' || left(e.parameters->>'operation', 3)
                    WHEN 'A3' THEN CASE WHEN e.answer_key LIKE '%R0' THEN 'A3:exact' ELSE 'A3:remainder' END
                    ELSE COALESCE(e.parameters->>'topic_id', m.topic_id)
                END AS topic_id,
                (a.submitted_at AT TIME ZONE 'Europe/Berlin')::date AS submitted_date,
                CASE WHEN m.review_date_anchored THEN m.practice_date
                    ELSE (a.submitted_at AT TIME ZONE 'Europe/Berlin')::date END AS review_date,
                m.review_date_anchored AS anchored,
                CASE WHEN a.verdict = 'incorrect' THEN 1 WHEN a.phase = 2 THEN 2 ELSE 3 END AS severity,
                a.id AS attempt_id, a.submitted_at, m.started_at, e.ordinal
            FROM anchored_kids k JOIN public.missions m ON m.kid_id = k.kid_id
            JOIN public.mission_exercises e ON e.mission_id = m.id
            JOIN public.mission_attempts a ON a.exercise_id = e.id
            JOIN public.worksheet_receipts r ON r.id = m.source_receipt_id
            JOIN public.documents d ON d.id = r.document_id
            WHERE a.phase = 2 OR a.verdict = 'correct'
        ), displaced AS (
            SELECT r.kid_id, r.curriculum_id, r.taxonomy_version, r.topic_id, r.review_date
            FROM public.mission_topic_reviews r
            JOIN resolved a ON a.attempt_id = r.attempt_id AND a.kid_id = r.kid_id
            WHERE a.anchored AND a.review_date <> r.review_date
        ), affected AS (
            SELECT kid_id, curriculum_id, taxonomy_version, topic_id, review_date FROM displaced
            UNION
            SELECT kid_id, curriculum_id, taxonomy_version, topic_id, review_date
            FROM resolved WHERE anchored AND submitted_date <> review_date
        ), candidates AS (
            SELECT kid_id, curriculum_id, taxonomy_version, topic_id, review_date,
                severity, attempt_id, submitted_at, started_at, ordinal, false AS incumbent
            FROM resolved
            JOIN affected USING (kid_id, curriculum_id, taxonomy_version, topic_id, review_date)
            WHERE anchored
            UNION ALL
            SELECT kid_id, curriculum_id, taxonomy_version, topic_id, review_date,
                severity, attempt_id, submitted_at, started_at, ordinal, false
            FROM resolved
            JOIN displaced USING (kid_id, curriculum_id, taxonomy_version, topic_id, review_date)
            WHERE NOT anchored
            UNION ALL
            SELECT r.kid_id, r.curriculum_id, r.taxonomy_version, r.topic_id, r.review_date,
                CASE r.rating WHEN 'again' THEN 1 WHEN 'hard' THEN 2 ELSE 3 END,
                r.attempt_id, a.submitted_at, m.started_at, e.ordinal, true
            FROM public.mission_topic_reviews r
            JOIN affected USING (kid_id, curriculum_id, taxonomy_version, topic_id, review_date)
            LEFT JOIN displaced x USING (kid_id, curriculum_id, taxonomy_version, topic_id, review_date)
            JOIN public.mission_attempts a ON a.id = r.attempt_id
            JOIN public.mission_exercises e ON e.id = a.exercise_id
            JOIN public.missions m ON m.id = e.mission_id AND m.kid_id = r.kid_id
            WHERE x.kid_id IS NULL
        ), winners AS (
            SELECT DISTINCT ON (kid_id, curriculum_id, taxonomy_version, topic_id, review_date)
                kid_id, curriculum_id, taxonomy_version, topic_id, review_date, attempt_id,
                CASE severity WHEN 1 THEN 'again' WHEN 2 THEN 'hard' ELSE 'good' END AS rating
            FROM candidates
            ORDER BY kid_id, curriculum_id, taxonomy_version, topic_id, review_date,
                severity, incumbent DESC, submitted_at, started_at, ordinal, attempt_id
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
