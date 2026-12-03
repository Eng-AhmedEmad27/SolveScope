"""Centralized PostgreSQL data access and transaction helpers for SolveScope."""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import hmac
import os
import tomllib
from pathlib import Path
import secrets
from typing import Any

import pandas as pd
import psycopg2
from psycopg2 import errors
from psycopg2.extras import RealDictCursor, execute_batch

DIFFICULTY_TIERS = [
    "Beginner (<1400)",
    "Intermediate (1400-1799)",
    "Advanced (1800-2199)",
    "Expert (2200+)",
]

RATING_SOURCES = [
    "actual_official",
    "imputed",
]

TOPIC_FLAG_COLUMNS = {
    "math": "is_math",
    "greedy": "is_greedy",
    "dynamic programming": "is_dynamic_programming",
    "combinatorics": "is_combinatorics",
    "geometry": "is_geometry",
    "data structures": "is_data_structures",
    "strings": "is_strings",
    "trees": "is_trees",
    "graphs": "is_graphs",
    "bitwise operations": "is_bitwise_operations",
    "number theory": "is_number_theory",
}

_PBKDF2_ITERATIONS = 200_000


def _load_dotenv_if_present() -> None:
    """Load key=value pairs from a local .env file without overriding existing env vars."""
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.is_file():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key:
                os.environ.setdefault(key, value)
    except OSError:
        pass


def _read_streamlit_secrets() -> dict[str, Any]:
    """Safely read Streamlit secrets when running inside Streamlit, else return {}."""
    try:
        import streamlit as st

        secrets_obj = st.secrets
        if hasattr(secrets_obj, "to_dict"):
            return secrets_obj.to_dict()
        return dict(secrets_obj)
    except Exception:
        return {}


def _pick_setting(
    secrets_map: dict[str, Any],
    pg_section: dict[str, Any],
    *keys: str,
    default: Any = None,
) -> Any:
    """Resolve a setting in priority: st.secrets['postgres'] -> st.secrets -> os.environ -> default."""
    for key in keys:
        if key in pg_section and pg_section[key] not in (None, ""):
            return pg_section[key]
    for key in keys:
        if key in secrets_map and secrets_map[key] not in (None, ""):
            return secrets_map[key]
    for key in keys:
        env_val = os.environ.get(key)
        if env_val not in (None, ""):
            return env_val
    return default

def _read_local_secrets_toml() -> dict[str, Any]:
    secrets_path = Path(__file__).resolve().parent / ".streamlit" / "secrets.toml"
    if not secrets_path.is_file():
        return {}
    try:
        with secrets_path.open("rb") as f:
            data = tomllib.load(f)
        return dict(data) if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_db_config() -> dict[str, Any]:
    """Return PostgreSQL connection kwargs from st.secrets, secrets.toml, or env vars."""
    _load_dotenv_if_present()
    secrets_map = _read_streamlit_secrets()
    if not secrets_map:
        secrets_map = _read_local_secrets_toml()

    raw_pg_section = secrets_map.get("postgres", {})
    pg_section = dict(raw_pg_section) if isinstance(raw_pg_section, dict) else {}

    database_url = _pick_setting(secrets_map, pg_section, "DATABASE_URL", "url", "dsn")
    if database_url:
        config: dict[str, Any] = {"dsn": str(database_url), "connect_timeout": 5}
        sslmode = _pick_setting(secrets_map, pg_section, "PGSSLMODE", "sslmode")
        if sslmode:
            config["sslmode"] = str(sslmode)
        return config

    config = {
        "host": str(_pick_setting(secrets_map, pg_section, "PGHOST", "host", default="127.0.0.1")),
        "port": int(_pick_setting(secrets_map, pg_section, "PGPORT", "port", default=5432)),
        "dbname": str(
            _pick_setting(
                secrets_map,
                pg_section,
                "PGDATABASE",
                "dbname",
                "database",
                default="solvescope_dw",
            )
        ),
        "user": str(_pick_setting(secrets_map, pg_section, "PGUSER", "user", default="postgres")),
        "password": str(_pick_setting(secrets_map, pg_section, "PGPASSWORD", "password", default="")),
        "connect_timeout": 5,
    }
    sslmode = _pick_setting(secrets_map, pg_section, "PGSSLMODE", "sslmode")
    if sslmode:
        config["sslmode"] = str(sslmode)
    return config

def get_connection():
    """Create and return a new PostgreSQL connection."""
    return psycopg2.connect(**get_db_config())


@contextmanager
def db_session(dict_cursor: bool = False):
    """Yield (conn, cur) inside a transaction and always close the connection."""
    conn = get_connection()
    cursor_factory = RealDictCursor if dict_cursor else None
    try:
        with conn:
            with conn.cursor(cursor_factory=cursor_factory) as cur:
                yield conn, cur
    finally:
        conn.close()


def ensure_warehouse_schema() -> None:
    """Create the warehouse and auth-independent tables if they do not exist."""
    schema_path = Path(__file__).resolve().parent / "warehouse_schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")
    with db_session() as (_, cur):
        cur.execute(schema_sql)


def ensure_auth_schema() -> None:
    """Idempotently ensure app_users and user_problem_progress tables exist."""
    ensure_warehouse_schema()
    schema_sql = """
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
    """
    with db_session() as (_, cur):
        cur.execute(schema_sql)


def _clean_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _clean_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


def _clean_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    return float(value)


def infer_difficulty_tier(rating: float | None) -> str:
    """Map a numeric rating onto one of the canonical SolveScope difficulty tiers."""
    if rating is None or rating < 1400:
        return "Beginner (<1400)"
    if rating < 1800:
        return "Intermediate (1400-1799)"
    if rating < 2200:
        return "Advanced (1800-2199)"
    return "Expert (2200+)"


def normalize_rating_source(source: str | None) -> str:
    """Normalize raw warehouse rating_source into 'actual_official' or 'imputed'."""
    return "actual_official" if source == "actual_official" else "imputed"


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt_hex = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt_hex.encode("utf-8"),
        _PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        algo, iter_str, salt_hex, expected_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
    except ValueError:
        return False

    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt_hex.encode("utf-8"),
        iterations,
    )
    return hmac.compare_digest(dk.hex(), expected_hex)


def get_overview_counts() -> dict[str, Any]:
    """Fetch top-level KPI counts from the SolveScope data warehouse."""
    query = """
    SELECT
        (SELECT COUNT(*) FROM dim_problem)::int AS total_problems,
        (SELECT COUNT(*) FROM dim_contest)::int AS total_contests,
        (SELECT COUNT(*) FROM dim_topic)::int AS total_topics,
        (SELECT ROUND(AVG(final_rating)::numeric, 1) FROM dim_problem) AS avg_rating,
        (SELECT COUNT(*) FROM dim_problem WHERE rating_source = 'actual_official')::int AS official_count,
        (SELECT COUNT(*) FROM dim_problem WHERE COALESCE(rating_source, '') <> 'actual_official')::int AS imputed_count;
    """
    with db_session(dict_cursor=True) as (_, cur):
        cur.execute(query)
        row = dict(cur.fetchone() or {})
    if row.get("avg_rating") is not None:
        row["avg_rating"] = float(row["avg_rating"])
    return row


def get_contests() -> list[dict[str, Any]]:
    """Return all contests ordered chronologically."""
    query = """
    SELECT contest_id, contest, contest_year
    FROM dim_contest
    ORDER BY contest_year ASC, contest ASC;
    """
    with db_session(dict_cursor=True) as (_, cur):
        cur.execute(query)
        return [dict(r) for r in cur.fetchall()]


def get_topics() -> list[dict[str, Any]]:
    """Return all topics ordered alphabetically."""
    query = """
    SELECT topic_id, topic_name
    FROM dim_topic
    ORDER BY topic_name ASC;
    """
    with db_session(dict_cursor=True) as (_, cur):
        cur.execute(query)
        return [dict(r) for r in cur.fetchall()]


def search_problems(
    contest_filter: str | None = None,
    tier_filter: str | None = None,
    topic_filter: str | None = None,
    source_filter: str | None = None,
    search_text: str | None = None,
) -> pd.DataFrame:
    """Search problems using parameterized filters across contest, tier, topic, source, and text."""
    clauses: list[str] = []
    params: list[Any] = []

    if contest_filter and contest_filter != "All":
        clauses.append("c.contest = %s")
        params.append(contest_filter)

    if tier_filter and tier_filter != "All":
        clauses.append("p.difficulty_tier = %s")
        params.append(tier_filter)

    if topic_filter and topic_filter != "All":
        clauses.append(
            """
            EXISTS (
                SELECT 1
                FROM bridge_problem_topic b
                JOIN dim_topic t ON b.topic_id = t.topic_id
                WHERE b.problem_id = p.problem_id
                  AND t.topic_name = %s
            )
            """
        )
        params.append(topic_filter)

    if source_filter and source_filter != "All":
        if source_filter == "actual_official":
            clauses.append("p.rating_source = %s")
            params.append("actual_official")
        elif source_filter == "imputed":
            clauses.append("COALESCE(p.rating_source, '') <> %s")
            params.append("actual_official")
        else:
            clauses.append("p.rating_source = %s")
            params.append(source_filter)

    term = _clean_str(search_text)
    if term:
        like_term = f"%{term}%"
        clauses.append(
            """
            (
                p.title ILIKE %s
                OR COALESCE(p.topics_list, '') ILIKE %s
                OR COALESCE(p.primary_topic, '') ILIKE %s
                OR COALESCE(p.problem_letter, '') ILIKE %s
            )
            """
        )
        params.extend([like_term, like_term, like_term, like_term])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    query = f"""
    SELECT
        p.problem_id,
        c.contest_id,
        c.contest,
        c.contest_year,
        p.problem_letter,
        p.problem_number,
        p.title,
        p.balloon_color,
        p.final_rating,
        p.difficulty,
        p.difficulty_tier,
        p.rating_source,
        CASE
            WHEN p.rating_source = 'actual_official' THEN 'actual_official'
            ELSE 'imputed'
        END AS rating_source_group,
        p.confidence_level,
        p.primary_topic,
        p.topics_list,
        p.topic_count,
        p.time_limit_sec,
        p.memory_limit_mb,
        p.source_url,
        p.hard_to_easy_rank,
        p.easy_to_hard_rank,
        p.contest_hard_rank,
        p.sections_statement,
        p.sections_input,
        p.sections_output,
        p.sections_notes
    FROM dim_problem p
    JOIN dim_contest c ON p.contest_id = c.contest_id
    {where_sql}
    ORDER BY c.contest_year DESC, p.problem_letter ASC NULLS LAST, p.problem_id ASC;
    """

    with db_session(dict_cursor=True) as (_, cur):
        cur.execute(query, params)
        rows = [dict(r) for r in cur.fetchall()]
    return pd.DataFrame(rows)


def get_contest_statistics() -> pd.DataFrame:
    """Return pre-aggregated contest KPIs joined with contest metadata."""
    query = """
    SELECT
        c.contest_id,
        c.contest,
        c.contest_year,
        f.total_problems,
        f.beginner_count,
        f.intermediate_count,
        f.advanced_count,
        f.expert_count,
        ROUND(f.avg_rating::numeric, 1)::float AS avg_rating,
        ROUND(f.avg_official_rating::numeric, 1)::float AS avg_official_rating,
        f.official_rating_count,
        f.imputed_rating_count,
        ROUND((f.imputed_ratio * 100)::numeric, 1)::float AS imputed_pct,
        f.imputed_ratio,
        f.refreshed_at
    FROM fact_contest_statistics f
    JOIN dim_contest c ON f.contest_id = c.contest_id
    ORDER BY c.contest_year ASC, c.contest ASC;
    """
    with db_session(dict_cursor=True) as (_, cur):
        cur.execute(query)
        rows = [dict(r) for r in cur.fetchall()]
    return pd.DataFrame(rows)


def get_topic_counts() -> pd.DataFrame:
    """Aggregate problem counts per topic across bridge_problem_topic."""
    query = """
    SELECT
        t.topic_id,
        t.topic_name,
        COUNT(b.problem_id)::int AS problem_count
    FROM dim_topic t
    LEFT JOIN bridge_problem_topic b ON t.topic_id = b.topic_id
    GROUP BY t.topic_id, t.topic_name
    ORDER BY problem_count DESC, t.topic_name ASC;
    """
    with db_session(dict_cursor=True) as (_, cur):
        cur.execute(query)
        rows = [dict(r) for r in cur.fetchall()]
    return pd.DataFrame(rows)


def get_etl_logs(limit: int = 25) -> pd.DataFrame:
    """Fetch recent ETL execution records from etl_run_log."""
    query = """
    SELECT
        run_id,
        started_at,
        finished_at,
        status,
        contests_upserted,
        topics_upserted,
        problems_upserted,
        bridge_rows_inserted,
        error_message
    FROM etl_run_log
    ORDER BY run_id DESC
    LIMIT %s;
    """
    with db_session(dict_cursor=True) as (_, cur):
        cur.execute(query, (limit,))
        rows = [dict(r) for r in cur.fetchall()]
    return pd.DataFrame(rows)


def register_user(username: str, password: str, role: str = "user") -> dict[str, Any]:
    """Register a new user with a salted PBKDF2 password hash."""
    clean_username = _clean_str(username)
    if not clean_username or len(clean_username) < 3:
        return {"ok": False, "error": "Username must be at least 3 characters."}
    if not password or len(password) < 4:
        return {"ok": False, "error": "Password must be at least 4 characters."}
    if role not in ("user", "admin"):
        return {"ok": False, "error": "Role must be 'user' or 'admin'."}

    password_hash = hash_password(password)
    try:
        with db_session(dict_cursor=True) as (_, cur):
            cur.execute(
                """
                INSERT INTO app_users (username, password_hash, role)
                VALUES (%s, %s, %s)
                RETURNING user_id, username, role, created_at;
                """,
                (clean_username, password_hash, role),
            )
            user = dict(cur.fetchone())
            return {"ok": True, "user": user}
    except errors.UniqueViolation:
        return {"ok": False, "error": f"Username '{clean_username}' is already taken."}


def login_user(username: str, password: str) -> dict[str, Any]:
    """Authenticate an existing user and return user metadata on success."""
    clean_username = _clean_str(username)
    if not clean_username or not password:
        return {"ok": False, "error": "Username and password are required."}

    with db_session(dict_cursor=True) as (_, cur):
        cur.execute(
            """
            SELECT user_id, username, password_hash, role, created_at
            FROM app_users
            WHERE username = %s;
            """,
            (clean_username,),
        )
        row = cur.fetchone()

    if not row or not verify_password(password, row["password_hash"]):
        return {"ok": False, "error": "Invalid username or password."}

    return {
        "ok": True,
        "user": {
            "user_id": row["user_id"],
            "username": row["username"],
            "role": row["role"],
            "created_at": row["created_at"],
        },
    }


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    """Fetch user metadata by user_id, or None if not found."""
    with db_session(dict_cursor=True) as (_, cur):
        cur.execute(
            """
            SELECT user_id, username, role, created_at
            FROM app_users
            WHERE user_id = %s;
            """,
            (user_id,),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def toggle_user_progress(user_id: int, problem_id: int, status: str) -> dict[str, Any]:
    """Toggle a 'solved' or 'bookmarked' status for a user and problem."""
    if status not in ("solved", "bookmarked"):
        raise ValueError("status must be 'solved' or 'bookmarked'.")

    try:
        with db_session() as (_, cur):
            cur.execute(
                """
                SELECT 1
                FROM user_problem_progress
                WHERE user_id = %s AND problem_id = %s AND status = %s;
                """,
                (user_id, problem_id, status),
            )
            exists = cur.fetchone() is not None

            if exists:
                cur.execute(
                    """
                    DELETE FROM user_problem_progress
                    WHERE user_id = %s AND problem_id = %s AND status = %s;
                    """,
                    (user_id, problem_id, status),
                )
                return {"active": False, "status": status}

            cur.execute(
                """
                INSERT INTO user_problem_progress (user_id, problem_id, status)
                VALUES (%s, %s, %s)
                ON CONFLICT (user_id, problem_id, status) DO UPDATE
                SET updated_at = NOW();
                """,
                (user_id, problem_id, status),
            )
            return {"active": True, "status": status}
    except errors.ForeignKeyViolation as exc:
        raise ValueError("User or problem record no longer exists in database. Please log in again.") from exc


def get_user_progress(user_id: int) -> pd.DataFrame:
    """Return all solved and bookmarked problems for a given user."""
    query = """
    SELECT
        u.problem_id,
        u.status,
        u.updated_at,
        c.contest,
        c.contest_year,
        p.problem_letter,
        p.title,
        p.final_rating,
        p.difficulty_tier,
        p.rating_source,
        p.primary_topic,
        p.topics_list,
        p.source_url
    FROM user_problem_progress u
    JOIN dim_problem p ON u.problem_id = p.problem_id
    JOIN dim_contest c ON p.contest_id = c.contest_id
    WHERE u.user_id = %s
    ORDER BY u.updated_at DESC, u.problem_id ASC;
    """
    with db_session(dict_cursor=True) as (_, cur):
        cur.execute(query, (user_id,))
        rows = [dict(r) for r in cur.fetchall()]
    return pd.DataFrame(rows)


def _refresh_contest_statistics_for_contest(cur, contest_id: int) -> None:
    """Recompute and upsert fact_contest_statistics for one contest inside an open transaction."""
    cur.execute(
        """
        INSERT INTO fact_contest_statistics (
            contest_id,
            total_problems,
            beginner_count,
            intermediate_count,
            advanced_count,
            expert_count,
            avg_rating,
            avg_official_rating,
            official_rating_count,
            imputed_rating_count,
            imputed_ratio,
            refreshed_at
        )
        SELECT
            %s AS contest_id,
            COUNT(*)::int AS total_problems,
            COUNT(*) FILTER (WHERE difficulty_tier = 'Beginner (<1400)')::int AS beginner_count,
            COUNT(*) FILTER (WHERE difficulty_tier = 'Intermediate (1400-1799)')::int AS intermediate_count,
            COUNT(*) FILTER (WHERE difficulty_tier = 'Advanced (1800-2199)')::int AS advanced_count,
            COUNT(*) FILTER (WHERE difficulty_tier = 'Expert (2200+)')::int AS expert_count,
            AVG(final_rating) AS avg_rating,
            AVG(final_rating) FILTER (WHERE rating_source = 'actual_official') AS avg_official_rating,
            COUNT(*) FILTER (WHERE rating_source = 'actual_official')::int AS official_rating_count,
            COUNT(*) FILTER (WHERE COALESCE(rating_source, '') <> 'actual_official')::int AS imputed_rating_count,
            CASE
                WHEN COUNT(*) > 0 THEN
                    (COUNT(*) FILTER (WHERE COALESCE(rating_source, '') <> 'actual_official'))::double precision
                    / COUNT(*)::double precision
                ELSE 0.0
            END AS imputed_ratio,
            NOW() AS refreshed_at
        FROM dim_problem
        WHERE contest_id = %s
        ON CONFLICT (contest_id) DO UPDATE SET
            total_problems = EXCLUDED.total_problems,
            beginner_count = EXCLUDED.beginner_count,
            intermediate_count = EXCLUDED.intermediate_count,
            advanced_count = EXCLUDED.advanced_count,
            expert_count = EXCLUDED.expert_count,
            avg_rating = EXCLUDED.avg_rating,
            avg_official_rating = EXCLUDED.avg_official_rating,
            official_rating_count = EXCLUDED.official_rating_count,
            imputed_rating_count = EXCLUDED.imputed_rating_count,
            imputed_ratio = EXCLUDED.imputed_ratio,
            refreshed_at = EXCLUDED.refreshed_at;
        """,
        (contest_id, contest_id),
    )


def add_problem_and_refresh(payload: dict[str, Any]) -> dict[str, Any]:
    """Insert a new problem, sync dim_topic & bridge_problem_topic, and refresh contest stats atomically."""
    title = _clean_str(payload.get("title"))
    contest_name = _clean_str(payload.get("contest"))
    contest_year = _clean_int(payload.get("contest_year"))
    if not title:
        raise ValueError("Problem title is required.")
    if not contest_name or contest_year is None:
        raise ValueError("Contest name and contest year are required.")

    final_rating = _clean_float(payload.get("final_rating"))
    difficulty_tier = _clean_str(payload.get("difficulty_tier")) or infer_difficulty_tier(final_rating)
    if difficulty_tier not in DIFFICULTY_TIERS:
        raise ValueError(f"Invalid difficulty_tier '{difficulty_tier}'. Must be one of {DIFFICULTY_TIERS}.")

    rating_source = _clean_str(payload.get("rating_source")) or "actual_official"
    if rating_source not in RATING_SOURCES:
        raise ValueError(f"Invalid rating_source '{rating_source}'. Must be one of {RATING_SOURCES}.")

    raw_topics = payload.get("topics") or []
    if isinstance(raw_topics, str):
        raw_topics = [part.strip() for part in raw_topics.split(",")]
    extra_topics_str = _clean_str(payload.get("extra_topics"))
    if extra_topics_str:
        raw_topics = list(raw_topics) + [part.strip() for part in extra_topics_str.split(",")]

    normalized_topics = sorted({t.strip().lower() for t in raw_topics if t and t.strip()})
    primary_topic = _clean_str(payload.get("primary_topic"))
    if primary_topic:
        primary_topic = primary_topic.lower()
        if primary_topic not in normalized_topics:
            normalized_topics = sorted(set(normalized_topics) | {primary_topic})
    elif normalized_topics:
        primary_topic = normalized_topics[0]

    topics_list = ", ".join(normalized_topics) if normalized_topics else None
    topic_count = len(normalized_topics)

    problem_letter = _clean_str(payload.get("problem_letter"))
    if problem_letter:
        problem_letter = problem_letter.upper()
    problem_number = _clean_int(payload.get("problem_number"))
    balloon_color = _clean_str(payload.get("balloon_color"))
    source_url = _clean_str(payload.get("source_url"))
    difficulty = _clean_str(payload.get("difficulty")) or (
        str(int(round(final_rating))) if final_rating is not None else None
    )
    confidence_level = _clean_str(payload.get("confidence_level")) or (
        "high" if rating_source == "actual_official" else "medium"
    )
    has_official_difficulty = 1 if rating_source == "actual_official" else 0
    topics_source = _clean_str(payload.get("topics_source")) or "admin_manual"
    has_official_topics = 1 if topic_count > 0 else 0

    time_limit_sec = _clean_float(payload.get("time_limit_sec"))
    memory_limit_mb = _clean_float(payload.get("memory_limit_mb"))
    sections_statement = _clean_str(payload.get("sections_statement"))
    sections_input = _clean_str(payload.get("sections_input"))
    sections_output = _clean_str(payload.get("sections_output"))
    sections_notes = _clean_str(payload.get("sections_notes"))

    statement_word_count = len(sections_statement.split()) if sections_statement else 0
    input_word_count = len(sections_input.split()) if sections_input else 0
    has_notes = 1 if sections_notes else 0

    topic_set = set(normalized_topics)
    topic_flags = {
        col: (1 if topic_name in topic_set else 0)
        for topic_name, col in TOPIC_FLAG_COLUMNS.items()
    }

    requested_pid = _clean_int(payload.get("problem_id"))

    with db_session() as (_, cur):
        # 1. Upsert dim_contest
        cur.execute(
            """
            INSERT INTO dim_contest (contest, contest_year)
            VALUES (%s, %s)
            ON CONFLICT (contest) DO UPDATE
            SET contest_year = EXCLUDED.contest_year
            RETURNING contest_id;
            """,
            (contest_name, contest_year),
        )
        contest_id = cur.fetchone()[0]

        # 2. Resolve and validate problem_id
        if requested_pid is not None:
            if requested_pid <= 0:
                raise ValueError("problem_id must be a positive integer.")
            cur.execute("SELECT 1 FROM dim_problem WHERE problem_id = %s;", (requested_pid,))
            if cur.fetchone() is not None:
                raise ValueError(f"Problem ID {requested_pid} already exists in dim_problem.")
            problem_id = requested_pid
        else:
            cur.execute("SELECT COALESCE(MAX(problem_id), 0) + 1 FROM dim_problem;")
            problem_id = int(cur.fetchone()[0])

        # 3. Compute deterministic row_hash matching warehouse convention
        hash_payload = "|".join([
            str(problem_id),
            str(contest_name),
            str(contest_year),
            str(problem_letter),
            str(title),
            str(final_rating),
            str(difficulty_tier),
            str(topics_list),
        ])
        row_hash = hashlib.sha256(hash_payload.encode("utf-8")).hexdigest()[:16]

        # 4. Insert into dim_problem
        cur.execute(
            """
            INSERT INTO dim_problem (
                problem_id, contest_id, problem_letter, problem_number, title,
                balloon_color, source_url, final_rating, difficulty, difficulty_tier,
                rating_source, confidence_level, has_official_difficulty,
                primary_topic, topics_list, topic_count, topics_source, has_official_topics,
                is_math, is_greedy, is_dynamic_programming, is_combinatorics,
                is_geometry, is_data_structures, is_strings, is_trees,
                is_graphs, is_bitwise_operations, is_number_theory,
                time_limit_sec, memory_limit_mb,
                statement_word_count, input_word_count, has_notes,
                sections_statement, sections_input, sections_output, sections_notes,
                row_hash
            )
            VALUES (
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s,
                %s, %s,
                %s, %s, %s,
                %s, %s, %s, %s,
                %s
            );
            """,
            (
                problem_id,
                contest_id,
                problem_letter,
                problem_number,
                title,
                balloon_color,
                source_url,
                final_rating,
                difficulty,
                difficulty_tier,
                rating_source,
                confidence_level,
                has_official_difficulty,
                primary_topic,
                topics_list,
                topic_count,
                topics_source,
                has_official_topics,
                topic_flags["is_math"],
                topic_flags["is_greedy"],
                topic_flags["is_dynamic_programming"],
                topic_flags["is_combinatorics"],
                topic_flags["is_geometry"],
                topic_flags["is_data_structures"],
                topic_flags["is_strings"],
                topic_flags["is_trees"],
                topic_flags["is_graphs"],
                topic_flags["is_bitwise_operations"],
                topic_flags["is_number_theory"],
                time_limit_sec,
                memory_limit_mb,
                statement_word_count,
                input_word_count,
                has_notes,
                sections_statement,
                sections_input,
                sections_output,
                sections_notes,
                row_hash,
            ),
        )

        # 5. Upsert dim_topic and sync bridge_problem_topic
        if normalized_topics:
            execute_batch(
                cur,
                """
                INSERT INTO dim_topic (topic_name)
                VALUES (%s)
                ON CONFLICT (topic_name) DO NOTHING;
                """,
                [(t,) for t in normalized_topics],
            )
            cur.execute(
                "SELECT topic_name, topic_id FROM dim_topic WHERE topic_name = ANY(%s);",
                (normalized_topics,),
            )
            topic_map = {name: tid for name, tid in cur.fetchall()}
            bridge_rows = [(problem_id, topic_map[t]) for t in normalized_topics if t in topic_map]
            cur.execute("DELETE FROM bridge_problem_topic WHERE problem_id = %s;", (problem_id,))
            if bridge_rows:
                execute_batch(
                    cur,
                    """
                    INSERT INTO bridge_problem_topic (problem_id, topic_id)
                    VALUES (%s, %s)
                    ON CONFLICT (problem_id, topic_id) DO NOTHING;
                    """,
                    bridge_rows,
                )

        # 6. Recalculate fact_contest_statistics for affected contest_id
        _refresh_contest_statistics_for_contest(cur, contest_id)

    return {
        "problem_id": problem_id,
        "contest_id": contest_id,
        "contest": contest_name,
        "title": title,
        "topics": normalized_topics,
    }
