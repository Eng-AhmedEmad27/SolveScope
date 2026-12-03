-- SolveScope Authentication & User Progress Schema (idempotent)

CREATE TABLE IF NOT EXISTS app_users (
    user_id SERIAL PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS user_problem_progress (
    user_id INTEGER NOT NULL REFERENCES app_users(user_id) ON DELETE CASCADE,
    problem_id INTEGER NOT NULL REFERENCES dim_problem(problem_id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'solved' CHECK (status IN ('solved', 'bookmarked')),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, problem_id, status)
);

CREATE INDEX IF NOT EXISTS idx_user_problem_progress_user_status
    ON user_problem_progress (user_id, status);
