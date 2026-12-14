# Solve Scope

Here is the complete overview of our DEPI graduation project, SolveScope, covering the project idea, presentation and execution plan, architecture diagram, team roles in our exact speaking order, and project links.

====================================================================
1. PROJECT OVERVIEW — SOLVESCOPE
====================================================================
SolveScope is a structured PostgreSQL (Neon) data warehouse and interactive Streamlit analytics platform for ECPC Finals (2022–2026). It unifies problem metadata, difficulty ratings, algorithmic topic tags, and contest statistics in one place, transparently separates actual_official ratings from imputed ratings, and provides user progress tracking alongside an admin dashboard.

Current Warehouse Scope & Metrics:
- 58 curated problems across 4 ECPC Finals editions (2022, 2024, 2025, 2026)
- 27 unique algorithmic topics and 151 problem-topic mappings
- 1845.2 average difficulty rating (15 actual_official ratings vs. 43 imputed benchmarks)

====================================================================
2. ARCHITECTURE & DATA FLOW DIAGRAM
====================================================================
+-------------------------------------------------------------------+
|                  1. DATA SOURCING & CLEANING                     |
| ECPC Finals Archives (2022-2026) -> Cleaned CSVs & 11 Topic Flags |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                 2. ETL PIPELINE & AUDIT LOGS                      |
| Extract & Validate -> Transform & SHA-256 Hash -> Batch Upsert  |
|      Atomic Transactions + Auto Rollback + etl_run_log          |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|            3. STAR SCHEMA WAREHOUSE (NEON POSTGRESQL)             |
| Dimensions: dim_contest, dim_problem, dim_topic                   |
| Bridge (M:N): bridge_problem_topic                                |
| Facts & Views: fact_contest_statistics, fact_problems             |
| Auth & Progress: app_users (PBKDF2-SHA256), user_problem_progress |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|            4. FULL-STACK WEB APP (STREAMLIT & ALTAIR)             |
| Main | Catalog/Explore | Analytics | Profile | Auth | Admin Dash  |
| @st.cache_data TTL Caching + Instant Invalidation + Atomic Add    |
+-------------------------------------------------------------------+

====================================================================
3. PRESENTATION & EXECUTION FLOW (SPEAKING ORDER)
====================================================================
1. Opening & Intro (Ahmed Emad): Introduce SolveScope, the problem statement (scattered PDFs, missing official ratings, inconsistent topic tags, and no unified progress workspace), dataset benchmarks, user journey, and personas.
2. Data Collection & Sourcing (Osama Ahmed): Collect ECPC Finals archives and prepare source problem metadata, statements, time/memory limits, and contest details.
3. Cleaning & Preprocessing (Youssef El-Shazly): Prepare the master CSV (58 rows x 43 columns), normalize topic names, engineer the 11 binary topic flags, and preserve transparency between official and imputed ratings.
4. Data Warehouse & Storage (Ahmed Ayman): Design the Star Schema with bridge_problem_topic to prevent many-to-many fan-out, pre-aggregated fact_contest_statistics, fact_problems view, foreign keys/cascades, and auth/progress/audit tables.
5. Pipelines & Logs (Mohamed Refaat): Implement the 4-stage ETL pipeline (Extract, Transform, Load, Audit), idempotent upserts via ON CONFLICT, SHA-256 row hashes, execute_batch, etl_run_log auditing, and automatic rollback on failure.
6. Closing — Full-Stack & Web App (Ahmed Emad): Connect PostgreSQL to the Streamlit and Altair UI, explain @st.cache_data TTL caching and instant cache invalidation, PBKDF2-HMAC-SHA256 password security with hmac.compare_digest, atomic problem insertion + contest stats refresh from Admin Dashboard, and present the roadmap (SCD Type 2 history, submission fact table, ACPC/qualifiers expansion, and Codeforces API sync).

====================================================================
4. TEAM ROLES & RESPONSIBILITIES
====================================================================
- Ahmed Emad (Team Leader & Python Full-Stack Developer): Project leadership, introduction and problem framing, full-stack web application, security/caching/admin workflows, and closing.
- Osama Ahmed (Data Engineer — Data Collection & Sourcing): Collecting and sourcing ECPC Finals problem data and metadata.
- Youssef El-Shazly (Data Analyst — Cleaning & Preprocessing): Data cleaning, feature engineering and binary topic flags, and official vs. imputed rating balance.
- Ahmed Ayman (DWH Architect — Star Schema, Data Load & Auth): Data warehouse schema design, relational constraints, data loading, and auth/progress schema.
- Mohamed Refaat (ETL Engineer — Pipelines, ETL Logs & Auth): ETL pipeline execution, idempotency and transaction rollback, and ETL run logging.

====================================================================
5. PROJECT LINKS
====================================================================
- Live App: https://solvescope-s9e9qbehfg8b3efw65yhaw.streamlit.app/
- GitHub: https://github.com/Eng-AhmedEmad27/SolveScope
```[cite: 32, 33, 34, 35, 42, 43, 44, 45, 46, 47, 48, 49, 51, 52, 53, 54, 55, 56, 59, 60, 62, 63]
