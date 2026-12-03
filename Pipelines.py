from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import os
import time
import numpy as np
import pandas as pd
import psycopg2
from psycopg2.extras import execute_batch

from db import get_connection

MASTER_CSV = "ecpc_problems_warehouse_master.csv"
PROBS_CSV = "problems_clean.csv"
TOPICS_CSV = "topics_clean.csv"

REQUIRED_MASTER_COLS = {"problem_id", "contest", "contest_year", "title"}


def to_int(val):
  if pd.isna(val):
    return None
  try:
    return int(float(val))
  except (ValueError, TypeError):
    return None


def to_float(val):
  if pd.isna(val):
    return None
  try:
    num = float(val)
    return None if np.isnan(num) or np.isinf(num) else num
  except (ValueError, TypeError):
    return None


def to_str(val):
  if pd.isna(val):
    return None
  text = str(val).strip()
  return text if text != "" else None


def extract_and_validate() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
  for path in (MASTER_CSV, PROBS_CSV, TOPICS_CSV):
    if not os.path.exists(path):
      raise FileNotFoundError(f"Missing required CSV file: {path}")

  master = pd.read_csv(MASTER_CSV, encoding="utf-8")
  probs = pd.read_csv(PROBS_CSV, encoding="utf-8")
  topics = pd.read_csv(TOPICS_CSV, encoding="utf-8")

  missing_cols = REQUIRED_MASTER_COLS - set(master.columns)
  if missing_cols:
    raise ValueError(
        f"Master CSV missing required columns: {sorted(missing_cols)}"
    )

  return master, probs, topics


def transform_data(
    master: pd.DataFrame, probs: pd.DataFrame, topics: pd.DataFrame
) -> pd.DataFrame:
  df = master.copy()
  df["problem_id"] = df["problem_id"].apply(to_int)
  probs = probs.copy()
  probs["problem_id"] = probs["problem_id"].apply(to_int)

  df = df.dropna(subset=["problem_id", "title", "contest", "contest_year"]).copy()
  df["problem_id"] = df["problem_id"].astype(int)

  fill_cols = [
      "balloon_color",
      "sections_statement",
      "sections_input",
      "sections_output",
      "sections_notes",
      "problem_number",
      "difficulty",
      "time_limit_sec",
      "memory_limit_mb",
      "source_url",
  ]
  probs_idx = (
      probs.dropna(subset=["problem_id"])
      .drop_duplicates(subset=["problem_id"])
      .set_index("problem_id")
  )

  for col in fill_cols:
    if col in probs_idx.columns:
      fallback_map = probs_idx[col].to_dict()
      df[col] = df.apply(
          lambda r: r[col] if pd.notna(r[col]) else fallback_map.get(r["problem_id"], np.nan),
          axis=1,
      )

  extra_topics = defaultdict(list)
  if {"problem_id", "topic"}.issubset(topics.columns):
    for row in topics.dropna(subset=["problem_id", "topic"]).itertuples(index=False):
      pid_val = to_int(row.problem_id)
      topic_val = to_str(row.topic)
      if pid_val is not None and topic_val is not None:
        extra_topics[pid_val].append(topic_val)

  def combine_topics(row):
    found = set()
    raw_list = to_str(row.get("topics_list"))
    if raw_list:
      for part in raw_list.split(","):
        cleaned = part.strip()
        if cleaned:
          found.add(cleaned)
    pid_val = to_int(row.get("problem_id"))
    if pid_val is not None:
      for t in extra_topics.get(pid_val, []):
        found.add(t)
    return sorted(found)

  df["combined_topics"] = df.apply(combine_topics, axis=1)
  df["topics_list_clean"] = df["combined_topics"].apply(
      lambda lst: ", ".join(lst) if lst else None
  )
  df["topic_count_clean"] = df["combined_topics"].apply(len)
  return df


def refresh_contest_stats(cur, df: pd.DataFrame, contest_map: dict[str, int]):
  refreshed_at = datetime.now(timezone.utc)
  for contest_name, cid in contest_map.items():
    sub = df[df["contest"].astype(str).str.strip() == contest_name]
    total_p = len(sub)
    beg = int((sub["difficulty_tier"] == "Beginner (<1400)").sum())
    inter = int((sub["difficulty_tier"] == "Intermediate (1400-1799)").sum())
    adv = int((sub["difficulty_tier"] == "Advanced (1800-2199)").sum())
    exp = int((sub["difficulty_tier"] == "Expert (2200+)").sum())

    avg_r = (
        float(sub["final_rating"].mean())
        if total_p > 0 and sub["final_rating"].notna().any()
        else None
    )
    off_sub = sub[sub["rating_source"] == "actual_official"]
    avg_off = (
        float(off_sub["final_rating"].mean())
        if len(off_sub) > 0 and off_sub["final_rating"].notna().any()
        else None
    )
    off_cnt = int(len(off_sub))
    imp_cnt = int(total_p - off_cnt)
    imp_ratio = float(imp_cnt / total_p) if total_p > 0 else 0.0

    cur.execute(
        """
        INSERT INTO fact_contest_statistics (
            contest_id, total_problems, beginner_count, intermediate_count,
            advanced_count, expert_count, avg_rating, avg_official_rating,
            official_rating_count, imputed_rating_count, imputed_ratio, refreshed_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
        (
            cid,
            total_p,
            beg,
            inter,
            adv,
            exp,
            avg_r,
            avg_off,
            off_cnt,
            imp_cnt,
            imp_ratio,
            refreshed_at,
        ),
    )


def run_pipeline():
  start_ts = time.perf_counter()
  started_at = datetime.now(timezone.utc)
  conn = get_connection()
  run_id = None

  try:
    with conn:
      with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO etl_run_log (started_at, status)
            VALUES (%s, 'RUNNING')
            RETURNING run_id;
            """,
            (started_at,),
        )
        run_id = cur.fetchone()[0]

    master, probs, topics = extract_and_validate()
    df = transform_data(master, probs, topics)

    contests_count = 0
    topics_count = 0
    problems_count = 0
    bridge_count = 0

    with conn:
      with conn.cursor() as cur:
        contests_df = (
            df[["contest", "contest_year"]]
            .dropna(subset=["contest", "contest_year"])
            .drop_duplicates()
        )
        for _, r in contests_df.iterrows():
          c_name = to_str(r["contest"])
          c_year = to_int(r["contest_year"])
          if c_name and c_year is not None:
            cur.execute(
                """
                INSERT INTO dim_contest (contest, contest_year)
                VALUES (%s, %s)
                ON CONFLICT (contest) DO UPDATE
                SET contest_year = EXCLUDED.contest_year;
                """,
                (c_name, c_year),
            )
            contests_count += 1

        all_topics = sorted({t for lst in df["combined_topics"] for t in lst})
        if all_topics:
          execute_batch(
              cur,
              """
              INSERT INTO dim_topic (topic_name)
              VALUES (%s)
              ON CONFLICT (topic_name) DO NOTHING;
              """,
              [(t,) for t in all_topics],
          )
          topics_count = len(all_topics)

        cur.execute("SELECT contest, contest_id FROM dim_contest;")
        contest_map = {name: cid for name, cid in cur.fetchall()}

        cur.execute("SELECT topic_name, topic_id FROM dim_topic;")
        topic_map = {name: tid for name, tid in cur.fetchall()}

        bridge_rows = []
        for _, r in df.iterrows():
          pid = int(r["problem_id"])
          c_name = to_str(r["contest"])
          cid = contest_map[c_name]

          hash_payload = "|".join([
              str(pid),
              str(c_name),
              str(to_int(r["contest_year"])),
              str(to_str(r["problem_letter"])),
              str(to_str(r["title"])),
              str(to_float(r["final_rating"])),
              str(to_str(r["difficulty_tier"])),
              str(to_str(r["topics_list_clean"])),
          ])
          row_hash = hashlib.sha256(hash_payload.encode("utf-8")).hexdigest()[:16]

          problem_tuple = (
              pid,
              cid,
              to_str(r.get("problem_letter")),
              to_int(r.get("problem_number")),
              to_str(r.get("title")),
              to_str(r.get("balloon_color")),
              to_str(r.get("source_url")),
              to_float(r.get("final_rating")),
              to_str(r.get("difficulty")),
              to_str(r.get("difficulty_tier")),
              to_int(r.get("hard_to_easy_rank")),
              to_int(r.get("easy_to_hard_rank")),
              to_int(r.get("contest_hard_rank")),
              to_str(r.get("rating_source")),
              to_str(r.get("confidence_level")),
              to_int(r.get("has_official_difficulty")),
              to_str(r.get("primary_topic")),
              to_str(r.get("topics_list_clean")),
              int(r["topic_count_clean"]),
              to_str(r.get("topics_source")),
              to_int(r.get("has_official_topics")),
              to_int(r.get("is_math")),
              to_int(r.get("is_greedy")),
              to_int(r.get("is_dynamic_programming")),
              to_int(r.get("is_combinatorics")),
              to_int(r.get("is_geometry")),
              to_int(r.get("is_data_structures")),
              to_int(r.get("is_strings")),
              to_int(r.get("is_trees")),
              to_int(r.get("is_graphs")),
              to_int(r.get("is_bitwise_operations")),
              to_int(r.get("is_number_theory")),
              to_float(r.get("time_limit_sec")),
              to_float(r.get("memory_limit_mb")),
              to_float(r.get("max_constraint_log10")),
              to_int(r.get("statement_word_count")),
              to_int(r.get("input_word_count")),
              to_int(r.get("has_notes")),
              to_str(r.get("sections_statement")),
              to_str(r.get("sections_input")),
              to_str(r.get("sections_output")),
              to_str(r.get("sections_notes")),
              row_hash,
          )

          cur.execute(
              """
              INSERT INTO dim_problem (
                  problem_id, contest_id, problem_letter, problem_number, title,
                  balloon_color, source_url, final_rating, difficulty, difficulty_tier,
                  hard_to_easy_rank, easy_to_hard_rank, contest_hard_rank, rating_source,
                  confidence_level, has_official_difficulty, primary_topic, topics_list,
                  topic_count, topics_source, has_official_topics, is_math, is_greedy,
                  is_dynamic_programming, is_combinatorics, is_geometry, is_data_structures,
                  is_strings, is_trees, is_graphs, is_bitwise_operations, is_number_theory,
                  time_limit_sec, memory_limit_mb, max_constraint_log10,
                  statement_word_count, input_word_count, has_notes,
                  sections_statement, sections_input, sections_output, sections_notes,
                  row_hash
              )
              VALUES (
                  %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                  %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                  %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                  %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                  %s, %s, %s
              )
              ON CONFLICT (problem_id) DO UPDATE SET
                  contest_id = EXCLUDED.contest_id,
                  problem_letter = EXCLUDED.problem_letter,
                  problem_number = EXCLUDED.problem_number,
                  title = EXCLUDED.title,
                  balloon_color = EXCLUDED.balloon_color,
                  source_url = EXCLUDED.source_url,
                  final_rating = EXCLUDED.final_rating,
                  difficulty = EXCLUDED.difficulty,
                  difficulty_tier = EXCLUDED.difficulty_tier,
                  hard_to_easy_rank = EXCLUDED.hard_to_easy_rank,
                  easy_to_hard_rank = EXCLUDED.easy_to_hard_rank,
                  contest_hard_rank = EXCLUDED.contest_hard_rank,
                  rating_source = EXCLUDED.rating_source,
                  confidence_level = EXCLUDED.confidence_level,
                  has_official_difficulty = EXCLUDED.has_official_difficulty,
                  primary_topic = EXCLUDED.primary_topic,
                  topics_list = EXCLUDED.topics_list,
                  topic_count = EXCLUDED.topic_count,
                  topics_source = EXCLUDED.topics_source,
                  has_official_topics = EXCLUDED.has_official_topics,
                  is_math = EXCLUDED.is_math,
                  is_greedy = EXCLUDED.is_greedy,
                  is_dynamic_programming = EXCLUDED.is_dynamic_programming,
                  is_combinatorics = EXCLUDED.is_combinatorics,
                  is_geometry = EXCLUDED.is_geometry,
                  is_data_structures = EXCLUDED.is_data_structures,
                  is_strings = EXCLUDED.is_strings,
                  is_trees = EXCLUDED.is_trees,
                  is_graphs = EXCLUDED.is_graphs,
                  is_bitwise_operations = EXCLUDED.is_bitwise_operations,
                  is_number_theory = EXCLUDED.is_number_theory,
                  time_limit_sec = EXCLUDED.time_limit_sec,
                  memory_limit_mb = EXCLUDED.memory_limit_mb,
                  max_constraint_log10 = EXCLUDED.max_constraint_log10,
                  statement_word_count = EXCLUDED.statement_word_count,
                  input_word_count = EXCLUDED.input_word_count,
                  has_notes = EXCLUDED.has_notes,
                  sections_statement = EXCLUDED.sections_statement,
                  sections_input = EXCLUDED.sections_input,
                  sections_output = EXCLUDED.sections_output,
                  sections_notes = EXCLUDED.sections_notes,
                  row_hash = EXCLUDED.row_hash;
              """,
              problem_tuple,
          )
          problems_count += 1

          cur.execute(
              "DELETE FROM bridge_problem_topic WHERE problem_id = %s;", (pid,)
          )
          for t in r["combined_topics"]:
            bridge_rows.append((pid, topic_map[t]))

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
          bridge_count = len(bridge_rows)

        refresh_contest_stats(cur, df, contest_map)

        if run_id is not None:
          cur.execute(
              """
              UPDATE etl_run_log
              SET finished_at = %s,
                  status = 'SUCCESS',
                  contests_upserted = %s,
                  topics_upserted = %s,
                  problems_upserted = %s,
                  bridge_rows_inserted = %s
              WHERE run_id = %s;
              """,
              (
                  datetime.now(timezone.utc),
                  contests_count,
                  topics_count,
                  problems_count,
                  bridge_count,
                  run_id,
              ),
          )

    elapsed = time.perf_counter() - start_ts
    print(
        f"Pipeline SUCCESS in {elapsed:.2f}s | contests={contests_count}, "
        f"topics={topics_count}, problems={problems_count}, bridge_rows={bridge_count}"
    )

  except Exception as exc:
    if run_id is not None:
      try:
        with conn:
          with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE etl_run_log
                SET finished_at = %s,
                    status = 'FAILED',
                    error_message = %s
                WHERE run_id = %s;
                """,
                (datetime.now(timezone.utc), str(exc)[:1000], run_id),
            )
      except Exception:
        pass
    raise
  finally:
    conn.close()


if __name__ == "__main__":
  run_pipeline()