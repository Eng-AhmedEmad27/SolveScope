-- SolveScope Star Schema, Bridge, Audit Log & View (idempotent)

CREATE TABLE IF NOT EXISTS dim_contest (
    contest_id SERIAL PRIMARY KEY,
    contest TEXT UNIQUE NOT NULL,
    contest_year INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_topic (
    topic_id SERIAL PRIMARY KEY,
    topic_name TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_problem (
    problem_id INTEGER PRIMARY KEY,
    contest_id INTEGER NOT NULL REFERENCES dim_contest(contest_id) ON DELETE RESTRICT,
    problem_letter TEXT,
    problem_number INTEGER,
    title TEXT NOT NULL,
    balloon_color TEXT,
    source_url TEXT,
    final_rating DOUBLE PRECISION,
    difficulty TEXT,
    difficulty_tier TEXT,
    hard_to_easy_rank INTEGER,
    easy_to_hard_rank INTEGER,
    contest_hard_rank INTEGER,
    rating_source TEXT,
    confidence_level TEXT,
    has_official_difficulty INTEGER,
    primary_topic TEXT,
    topics_list TEXT,
    topic_count INTEGER,
    topics_source TEXT,
    has_official_topics INTEGER,
    is_math INTEGER,
    is_greedy INTEGER,
    is_dynamic_programming INTEGER,
    is_combinatorics INTEGER,
    is_geometry INTEGER,
    is_data_structures INTEGER,
    is_strings INTEGER,
    is_trees INTEGER,
    is_graphs INTEGER,
    is_bitwise_operations INTEGER,
    is_number_theory INTEGER,
    time_limit_sec DOUBLE PRECISION,
    memory_limit_mb DOUBLE PRECISION,
    max_constraint_log10 DOUBLE PRECISION,
    statement_word_count INTEGER,
    input_word_count INTEGER,
    has_notes INTEGER,
    sections_statement TEXT,
    sections_input TEXT,
    sections_output TEXT,
    sections_notes TEXT,
    row_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bridge_problem_topic (
    problem_id INTEGER NOT NULL REFERENCES dim_problem(problem_id) ON DELETE CASCADE,
    topic_id INTEGER NOT NULL REFERENCES dim_topic(topic_id) ON DELETE CASCADE,
    PRIMARY KEY (problem_id, topic_id)
);

CREATE TABLE IF NOT EXISTS fact_contest_statistics (
    contest_id INTEGER PRIMARY KEY REFERENCES dim_contest(contest_id) ON DELETE CASCADE,
    total_problems INTEGER NOT NULL,
    beginner_count INTEGER NOT NULL,
    intermediate_count INTEGER NOT NULL,
    advanced_count INTEGER NOT NULL,
    expert_count INTEGER NOT NULL,
    avg_rating DOUBLE PRECISION,
    avg_official_rating DOUBLE PRECISION,
    official_rating_count INTEGER NOT NULL,
    imputed_rating_count INTEGER NOT NULL,
    imputed_ratio DOUBLE PRECISION,
    refreshed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS etl_run_log (
    run_id SERIAL PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,
    status TEXT NOT NULL,
    contests_upserted INTEGER DEFAULT 0,
    topics_upserted INTEGER DEFAULT 0,
    problems_upserted INTEGER DEFAULT 0,
    bridge_rows_inserted INTEGER DEFAULT 0,
    error_message TEXT
);

CREATE OR REPLACE VIEW fact_problems AS
SELECT
    problem_id,
    contest_id,
    problem_letter,
    title,
    final_rating,
    difficulty_tier,
    rating_source,
    hard_to_easy_rank,
    easy_to_hard_rank,
    primary_topic,
    topics_list,
    topics_source,
    time_limit_sec,
    memory_limit_mb,
    sections_statement,
    sections_input,
    sections_output
FROM dim_problem;
