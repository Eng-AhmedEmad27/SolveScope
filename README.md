# **Solve Scope**

Here is the complete overview of our DEPI graduation project, SolveScope, covering the project idea, presentation and execution plan, architecture diagram, team roles in our exact speaking order, and project links.

---

# **1. PROJECT OVERVIEW**

**SolveScope** is a structured PostgreSQL (Neon) data warehouse and interactive Streamlit analytics platform for **ECPC Finals (2022–2026)**. It unifies problem metadata, difficulty ratings, algorithmic topic tags, and contest statistics in one place, transparently separates `actual_official` ratings from `imputed` ratings, and provides user progress tracking alongside an admin dashboard.

**Current Warehouse Scope & Metrics:**
* **58** curated problems across **4** ECPC Finals editions (`2022`, `2024`, `2025`, `2026`)
* **27** unique algorithmic topics and **151** problem-topic mappings
* **1845.2** average difficulty rating (**15** `actual_official` ratings vs. **43** `imputed` benchmarks)[cite: 32, 33, 35, 42, 43, 44, 55]

---

# **2. ARCHITECTURE & DATA FLOW DIAGRAM**

Stage 1 — Data Sourcing & Cleaning:
ECPC Finals archives (2022–2026) are collected and cleaned into master and topic CSV files with 11 binary topic flags and transparent rating source tracking.

Stage 2 — ETL Pipeline & Audit Logs:
Extract and validate source CSVs, transform and generate deterministic SHA-256 row hashes, perform idempotent batch upserts via ON CONFLICT and execute_batch inside atomic transactions with automatic rollback on failure, and record every run in etl_run_log.

Stage 3 — Star Schema Warehouse (Neon PostgreSQL):
Dimensions: dim_contest, dim_problem, dim_topic.
Bridge (Many-to-Many): bridge_problem_topic.
Facts & Views: fact_contest_statistics and fact_problems.
Auth & Progress: app_users (PBKDF2-HMAC-SHA256) and user_problem_progress.

Stage 4 — Full-Stack Web App (Streamlit & Altair):
Multi-page interface (Main, Catalog/Explore, Analytics, Profile, Login/Register, Admin Dashboard) with @st.cache_data TTL caching, instant cache invalidation after writes, and atomic problem insertion with contest stats refresh.

--

# **3. PRESENTATION & EXECUTION FLOW (SPEAKING ORDER)**

* **1. Opening & Intro — Ahmed Emad:** Introduce SolveScope, the problem statement (scattered PDFs, missing official ratings, inconsistent topic tags, and no unified progress workspace), dataset benchmarks, user journey, and personas.
* **2. Data Collection & Sourcing — Osama Ahmed:** Collect ECPC Finals archives and prepare source problem metadata, statements, time/memory limits, and contest details.
* **3. Cleaning & Preprocessing — Youssef El-Shazly:** Prepare the master CSV (58 rows x 43 columns), normalize topic names, engineer the 11 binary topic flags, and preserve transparency between official and imputed ratings.
* **4. Data Warehouse & Storage — Ahmed Ayman:** Design the Star Schema with `bridge_problem_topic` to prevent many-to-many fan-out, pre-aggregated `fact_contest_statistics`, `fact_problems` view, foreign keys/cascades, and auth/progress/audit tables.
* **5. Pipelines & Logs — Mohamed Refaat:** Implement the 4-stage ETL pipeline (Extract, Transform, Load, Audit), idempotent upserts via `ON CONFLICT`, `SHA-256` row hashes, `execute_batch`, `etl_run_log` auditing, and automatic rollback on failure.
* **6. Closing (Full-Stack & Web App) — Ahmed Emad:** Connect PostgreSQL to the Streamlit and Altair UI, explain `@st.cache_data` TTL caching and instant cache invalidation, `PBKDF2-HMAC-SHA256` password security with `hmac.compare_digest`, atomic problem insertion + contest stats refresh from Admin Dashboard, and present the roadmap (SCD Type 2 history, submission fact table, ACPC/qualifiers expansion, and Codeforces API sync).[cite: 33, 34, 35, 37, 40, 42, 44, 45, 46, 47, 48, 52, 53, 54, 55, 56, 58, 59, 60]

---

# **4. TEAM ROLES & RESPONSIBILITIES**

* **Ahmed Emad (Team Leader & Python Full-Stack Developer):** Project leadership, introduction and problem framing, full-stack web application, security/caching/admin workflows, and closing.
* **Osama Ahmed (Data Engineer — Data Collection & Sourcing):** Collecting and sourcing ECPC Finals problem data and metadata.
* **Youssef El-Shazly (Data Analyst — Cleaning & Preprocessing):** Data cleaning, feature engineering and binary topic flags, and official vs. imputed rating balance.
* **Ahmed Ayman (DWH Architect — Star Schema, Data Load & Auth):** Data warehouse schema design, relational constraints, data loading, and auth/progress schema.
* **Mohamed Refaat (ETL Engineer — Pipelines, ETL Logs & Auth):** ETL pipeline execution, idempotency and transaction rollback, and ETL run logging.[cite: 46, 47, 48, 53, 55, 56, 59]

---

# **5. PROJECT LINKS**

* **Live App:** https://solvescope-s9e9qbehfg8b3efw65yhaw.streamlit.app/
* **GitHub:** https://github.com/Eng-AhmedEmad27/SolveScope[cite: 60, 62, 63]
