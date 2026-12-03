# SolveScope

**SolveScope** is an ECPC (2022–2026) competitive programming Data Warehouse & Interactive Analytics web application built with **Python**, **PostgreSQL**, **Streamlit**, and **Altair**.

---

## Features & Pages

- **Main:** Warehouse overview KPIs (total problems, contests covered, unique topics, average rating), official vs. imputed coverage, quick navigation, and a live contest snapshot from `fact_contest_statistics`.
- **Catalog / Explore:** Multi-filter problem explorer (Contest, Difficulty Tier, Topic via `bridge_problem_topic`, Rating Source `actual_official` / `imputed`, and keyword search) with a Problem Details panel displaying limits, tags, source link, Statement / Input / Output / Notes tabs, and **Solved** / **Bookmarked** toggles for signed-in users.
- **Analytics:** Contest comparison table (`fact_contest_statistics`) and interactive Altair charts for difficulty tiers per contest, `actual_official` vs. `imputed` rating counts, average rating by contest, and top problem topics.
- **Login / Register:** Salted PBKDF2-HMAC-SHA256 authentication backed by `app_users` supporting both `user` and `admin` roles, with sidebar session display and Logout.
- **Profile:** User account summary (username, role, member since, solved/bookmarked counts, average solved rating) and filterable **Solved Problems** and **Bookmarked Problems** tabs with quick catalog inspection and status removal.
- **Admin Dashboard:** Restricted to `role == "admin"`. Includes a form to add new problems into `dim_problem` (syncing `dim_contest`, `dim_topic`, `bridge_problem_topic`, and recalculating `fact_contest_statistics` atomically), an ETL pipeline runner (`Pipelines.py`), and a live `etl_run_log` viewer.

---

## Repository Structure

```text
SolveScope/
├── app.py                              # Streamlit web application
├── db.py                               # PostgreSQL connection & parameterized query/auth layer
├── Pipelines.py                        # Idempotent ETL pipeline with etl_run_log auditing
├── load.py                             # Standalone CSV-to-PostgreSQL loader
├── warehouse_schema.sql                # Star schema, bridge, view & ETL audit log DDL
├── auth_schema.sql                     # Auth & progress schema (app_users, user_problem_progress)
├── requirements.txt                    # Python dependencies
├── ecpc_problems_warehouse_master.csv  # Master problem warehouse dataset
├── problems_clean.csv                  # Cleaned problem metadata & statement sections
├── topics_clean.csv                    # Cleaned problem-to-topic mappings
├── .env.example                        # Template environment variables for local CLI runs
├── .streamlit/
│   └── secrets.toml.example            # Template Streamlit secrets config
└── .gitignore
```

---

## Local Setup (Windows PowerShell)

### 1. Create a virtual environment & install dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Database Credentials
`db.py` resolves PostgreSQL connection settings in the following priority order:
1. `st.secrets["postgres"]` (or top-level `st.secrets` keys) when running in Streamlit
2. Environment variables (`DATABASE_URL`, or `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `PGSSLMODE`) — also auto-loaded from a local `.env` file if present
3. Safe non-secret local defaults (`127.0.0.1`, `5432`, `solvescope_dw`, `postgres`, `""`)

Copy the example secrets or env template and fill in your local PostgreSQL password:
```powershell
Copy-Item .streamlit\secrets.toml.example .streamlit\secrets.toml
# Edit .streamlit\secrets.toml with your PostgreSQL credentials
```
For standalone CLI scripts (`Pipelines.py`, `load.py`), also copy `.env.example` to `.env` (or export `$env:PGPASSWORD`):
```powershell
Copy-Item .env.example .env
```

### 3. Initialize Warehouse & Auth Tables, then Run ETL Pipeline
Apply `warehouse_schema.sql` and `auth_schema.sql`, then run the ETL pipeline:
```powershell
# Apply warehouse & auth schemas (via psql, or via Python using db.get_connection())
psql -h 127.0.0.1 -p 5432 -U postgres -d solvescope_dw -f warehouse_schema.sql
psql -h 127.0.0.1 -p 5432 -U postgres -d solvescope_dw -f auth_schema.sql

# Run ETL pipeline to load/refresh CSV data into PostgreSQL
python Pipelines.py
```

### 4. Launch the Application
```powershell
streamlit run app.py
```

---

## Deploying to Streamlit Community Cloud (e.g., with Neon PostgreSQL)

1. Provision a cloud PostgreSQL database (such as **Neon**) and copy your `DATABASE_URL` into `.env` locally (never commit `.env`), then apply [warehouse_schema.sql](warehouse_schema.sql), [auth_schema.sql](auth_schema.sql), and run `python Pipelines.py`.
2. Push this repository to GitHub (`.streamlit/secrets.toml` and `.env` are excluded via `.gitignore`).
3. Create a new app on **Streamlit Community Cloud** pointing to `app.py`.
4. Open **App Settings -> Secrets** and paste your credentials matching `.streamlit/secrets.toml.example`:
   ```toml
   [postgres]
   PGHOST = "your-neon-host.neon.tech"
   PGPORT = 5432
   PGDATABASE = "solvescope_dw"
   PGUSER = "your_user"
   PGPASSWORD = "your_password"
   PGSSLMODE = "require"
   ```
   *(Alternatively, provide `DATABASE_URL = "postgresql://..."` under `[postgres]`.)*
