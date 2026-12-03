"""SolveScope: ECPC 2022-2026 Competitive Programming Data Warehouse & Analytics App."""

from __future__ import annotations

from datetime import datetime
import importlib
import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import db

st.set_page_config(
    page_title="SolveScope | ECPC Analytics & Warehouse",
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="expanded",
)

NAV_PAGES = [
    "Main",
    "Catalog / Explore",
    "Analytics",
    "Profile",
    "Login / Register",
    "Admin Dashboard",
]


@st.cache_data(ttl=300, show_spinner=False)
def cached_overview_counts() -> dict:
    return db.get_overview_counts()


@st.cache_data(ttl=300, show_spinner=False)
def cached_contest_statistics() -> pd.DataFrame:
    return db.get_contest_statistics()


@st.cache_data(ttl=300, show_spinner=False)
def cached_topic_counts() -> pd.DataFrame:
    return db.get_topic_counts()


@st.cache_data(ttl=300, show_spinner=False)
def cached_contests() -> list[dict]:
    return db.get_contests()


@st.cache_data(ttl=300, show_spinner=False)
def cached_topics() -> list[dict]:
    return db.get_topics()


@st.cache_data(ttl=60, show_spinner=False)
def cached_search_problems(
    contest_filter: str,
    tier_filter: str,
    topic_filter: str,
    source_filter: str,
    search_text: str,
) -> pd.DataFrame:
    return db.search_problems(
        contest_filter=contest_filter,
        tier_filter=tier_filter,
        topic_filter=topic_filter,
        source_filter=source_filter,
        search_text=search_text,
    )


@st.cache_data(ttl=30, show_spinner=False)
def cached_user_progress(user_id: int) -> pd.DataFrame:
    return db.get_user_progress(user_id)

TIER_COLORS = {
    "Beginner (<1400)": "#22c55e",
    "Intermediate (1400-1799)": "#3b82f6",
    "Advanced (1800-2199)": "#f59e0b",
    "Expert (2200+)": "#ef4444",
}


def init_session_state() -> None:
    """Initialize session state keys, apply pending navigation, and ensure auth schema."""
    if "user" not in st.session_state:
        st.session_state["user"] = None
    if "current_page" not in st.session_state:
        st.session_state["current_page"] = "Main"

    pending = st.session_state.pop("pending_page", None)
    if pending in NAV_PAGES:
        st.session_state["current_page"] = pending
        st.session_state["nav_radio"] = pending
    elif "nav_radio" not in st.session_state or st.session_state["nav_radio"] not in NAV_PAGES:
        st.session_state["nav_radio"] = st.session_state["current_page"]

    if "schema_checked" not in st.session_state:
        db.ensure_auth_schema()
        st.session_state["schema_checked"] = True


def set_page_callback(page: str, problem_id: int | None = None) -> None:
    """Button on_click callback to switch page cleanly before sidebar radio renders."""
    if page in NAV_PAGES:
        st.session_state["current_page"] = page
        st.session_state["nav_radio"] = page
    if problem_id is not None:
        st.session_state["selected_problem_id"] = int(problem_id)


def navigate_to(page: str, problem_id: int | None = None) -> None:
    """Imperatively navigate to a target page on the next rerun."""
    if page in NAV_PAGES:
        st.session_state["pending_page"] = page
    if problem_id is not None:
        st.session_state["selected_problem_id"] = int(problem_id)
    st.rerun()


def _sync_nav_from_radio() -> None:
    """Keep current_page synced when user clicks sidebar radio."""
    st.session_state["current_page"] = st.session_state["nav_radio"]


def _show_flash_messages() -> None:
    """Render and clear any one-time flash notifications."""
    msg = st.session_state.pop("flash_success", None)
    if msg:
        st.success(msg)
    err = st.session_state.pop("flash_error", None)
    if err:
        st.error(err)


def _format_member_since(created_at) -> str:
    """Format user created_at timestamp cleanly."""
    if created_at is None:
        return "N/A"
    if isinstance(created_at, datetime):
        return created_at.strftime("%Y-%m-%d")
    return str(created_at)[:10]


def _logout_user() -> None:
    """Clear active user session and redirect away from protected pages."""
    st.session_state["user"] = None
    st.session_state.pop("selected_problem_id", None)
    st.session_state["flash_success"] = "You have been logged out."
    target = (
        "Main"
        if st.session_state.get("current_page") in ("Profile", "Admin Dashboard")
        else st.session_state.get("current_page", "Main")
    )
    navigate_to(target)


def inject_custom_css() -> None:
    """Add subtle styling for cards, badges, and readable problem panels."""
    st.markdown(
        """
        <style>
        .hero-box {
            padding: 1.25rem 1.5rem;
            border-radius: 0.75rem;
            border: 1px solid rgba(128, 128, 128, 0.25);
            background: linear-gradient(135deg, rgba(59, 130, 246, 0.08), rgba(16, 185, 129, 0.06));
            margin-bottom: 1rem;
        }
        .badge-pill {
            display: inline-block;
            padding: 0.2rem 0.6rem;
            border-radius: 999px;
            font-size: 0.8rem;
            font-weight: 600;
            border: 1px solid rgba(128, 128, 128, 0.3);
            margin-right: 0.35rem;
            margin-bottom: 0.25rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar() -> str:
    """Render sidebar navigation and authentication status."""
    with st.sidebar:
        st.title("🧭 SolveScope")
        st.caption("ECPC 2022–2026 Data Warehouse")
        st.divider()

        user = st.session_state.get("user")
        if user:
            role_label = "Admin" if user["role"] == "admin" else "User"
            st.success(f"Signed in as **{user['username']}** (`{role_label}`)")
            if st.button("Logout", key="sidebar_logout_btn", width="stretch"):
                _logout_user()
        else:
            st.info("Browsing as **Guest**")

        st.divider()

        st.radio(
            "Navigation",
            NAV_PAGES,
            key="nav_radio",
            on_change=_sync_nav_from_radio,
        )

    return st.session_state["current_page"]


def render_main_page() -> None:
    """Render platform overview, warehouse KPIs, and quick navigation."""
    st.markdown(
        """
        <div class="hero-box">
            <h1 style="margin-bottom:0.25rem;">SolveScope — ECPC Problem Warehouse & Analytics</h1>
            <p style="margin-bottom:0;">
                Explore ECPC 2022–2026 competitive programming problems, difficulty distributions,
                topic coverage, and contest statistics backed by PostgreSQL (<code>solvescope_dw</code>).
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    counts = cached_overview_counts()
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Problems", counts.get("total_problems", 0))
    col2.metric("Contests Covered", counts.get("total_contests", 0))
    col3.metric("Unique Topics", counts.get("total_topics", 0))
    avg_rating = counts.get("avg_rating")
    col4.metric("Average Rating", f"{avg_rating:.1f}" if avg_rating is not None else "N/A")

    st.caption(
        f"Rating coverage: **{counts.get('official_count', 0)}** official (`actual_official`) "
        f"vs. **{counts.get('imputed_count', 0)}** imputed problems."
    )

    st.subheader("Quick Navigation")
    user = st.session_state.get("user")
    is_admin = bool(user and user.get("role") == "admin")
    nav_cols = st.columns(4 if is_admin else 3)

    with nav_cols[0]:
        st.button(
            "📚 Open Problem Catalog",
            key="main_nav_catalog",
            width="stretch",
            type="primary",
            on_click=set_page_callback,
            args=("Catalog / Explore",),
        )
    with nav_cols[1]:
        st.button(
            "📊 Explore Contest Analytics",
            key="main_nav_analytics",
            width="stretch",
            on_click=set_page_callback,
            args=("Analytics",),
        )
    with nav_cols[2]:
        if user:
            st.button(
                "👤 View My Profile",
                key="main_nav_profile",
                width="stretch",
                on_click=set_page_callback,
                args=("Profile",),
            )
        else:
            st.button(
                "🔐 Login / Register",
                key="main_nav_auth",
                width="stretch",
                on_click=set_page_callback,
                args=("Login / Register",),
            )
    if is_admin:
        with nav_cols[3]:
            st.button(
                "🛠️ Admin Dashboard",
                key="main_nav_admin",
                width="stretch",
                on_click=set_page_callback,
                args=("Admin Dashboard",),
            )

    st.divider()
    st.subheader("Contest Snapshot (`fact_contest_statistics`)")
    stats_df = cached_contest_statistics()
    if stats_df.empty:
        st.info("No contest statistics available yet.")
    else:
        display_df = stats_df[
            [
                "contest",
                "contest_year",
                "total_problems",
                "beginner_count",
                "intermediate_count",
                "advanced_count",
                "expert_count",
                "avg_rating",
                "official_rating_count",
                "imputed_rating_count",
            ]
        ].rename(
            columns={
                "contest": "Contest",
                "contest_year": "Year",
                "total_problems": "Problems",
                "beginner_count": "Beginner",
                "intermediate_count": "Intermediate",
                "advanced_count": "Advanced",
                "expert_count": "Expert",
                "avg_rating": "Avg Rating",
                "official_rating_count": "Official",
                "imputed_rating_count": "Imputed",
            }
        )
        st.dataframe(display_df, width="stretch", hide_index=True)


def render_catalog_page() -> None:
    """Render multi-filter problem catalog, results table, and problem details panel."""
    st.header("📚 Problem Catalog & Explorer")

    contests = [c["contest"] for c in cached_contests()]
    topics = [t["topic_name"] for t in cached_topics()]

    with st.container(border=True):
        f1, f2, f3, f4 = st.columns(4)
        with f1:
            contest_filter = st.selectbox("Contest", ["All"] + contests, key="cat_contest")
        with f2:
            tier_filter = st.selectbox(
                "Difficulty Tier", ["All"] + db.DIFFICULTY_TIERS, key="cat_tier"
            )
        with f3:
            topic_filter = st.selectbox("Topic", ["All"] + topics, key="cat_topic")
        with f4:
            source_filter = st.selectbox(
                "Rating Source", ["All"] + db.RATING_SOURCES, key="cat_source"
            )

        search_text = st.text_input(
            "Keyword Search (Title, Topics, or Problem Letter)",
            placeholder="e.g. dynamic programming, Graph, A...",
            key="cat_search",
        )

    df = cached_search_problems(
        contest_filter=contest_filter,
        tier_filter=tier_filter,
        topic_filter=topic_filter,
        source_filter=source_filter,
        search_text=search_text,
    )

    st.caption(f"Found **{len(df)}** matching problem(s).")

    if df.empty:
        st.warning("No problems match the current filters. Try broadening your selection.")
        return

    table_cols = [
        "problem_id",
        "contest",
        "problem_letter",
        "title",
        "final_rating",
        "difficulty_tier",
        "rating_source",
        "primary_topic",
        "topics_list",
    ]
    st.dataframe(
        df[table_cols].rename(
            columns={
                "problem_id": "ID",
                "contest": "Contest",
                "problem_letter": "Letter",
                "title": "Title",
                "final_rating": "Rating",
                "difficulty_tier": "Difficulty Tier",
                "rating_source": "Rating Source",
                "primary_topic": "Primary Topic",
                "topics_list": "Topics",
            }
        ),
        width="stretch",
        hide_index=True,
    )

    st.divider()
    st.subheader("🔎 Problem Details")

    options = [int(pid) for pid in df["problem_id"].tolist()]
    label_map = {
        int(row["problem_id"]): (
            f"[{row['contest']} - {row['problem_letter'] or '?'}] "
            f"{row['title']} (#{int(row['problem_id'])})"
        )
        for _, row in df.iterrows()
    }

    requested_pid = st.session_state.pop("selected_problem_id", None)
    if requested_pid in options:
        st.session_state["catalog_problem_select"] = requested_pid
    elif st.session_state.get("catalog_problem_select") not in options:
        st.session_state["catalog_problem_select"] = options[0]

    selected_pid = st.selectbox(
        "Select a problem to inspect",
        options=options,
        key="catalog_problem_select",
        format_func=lambda pid: label_map.get(int(pid), str(pid)),
    )

    matched_rows = df[df["problem_id"] == int(selected_pid)]
    problem = matched_rows.iloc[0] if not matched_rows.empty else df.iloc[0]
    pid = int(problem["problem_id"])

    with st.container(border=True):
        title_col, link_col = st.columns([4, 1])
        with title_col:
            letter = problem["problem_letter"] or "?"
            st.markdown(f"### {problem['contest']} · Problem {letter}: {problem['title']}")
            if pd.notna(problem.get("balloon_color")) and problem["balloon_color"]:
                st.caption(f"Balloon Color: `{problem['balloon_color']}`")
        with link_col:
            if pd.notna(problem.get("source_url")) and problem["source_url"]:
                st.link_button("Open Source ↗", str(problem["source_url"]), width="stretch")

        m1, m2, m3, m4, m5 = st.columns(5)
        rating_val = problem["final_rating"]
        m1.metric("Final Rating", f"{int(round(rating_val))}" if pd.notna(rating_val) else "N/A")
        m2.metric("Difficulty Tier", problem["difficulty_tier"] or "N/A")
        m3.metric("Rating Source", problem["rating_source_group"])
        tl = problem["time_limit_sec"]
        m4.metric("Time Limit", f"{tl:g} s" if pd.notna(tl) else "N/A")
        ml = problem["memory_limit_mb"]
        m5.metric("Memory Limit", f"{ml:g} MB" if pd.notna(ml) else "N/A")

        st.caption(
            f"Raw source: `{problem['rating_source'] or 'N/A'}` | "
            f"Confidence: `{problem['confidence_level'] or 'N/A'}` | "
            f"Primary topic: `{problem['primary_topic'] or 'N/A'}`"
        )

        if pd.notna(problem["topics_list"]) and problem["topics_list"]:
            pills = "".join(
                f'<span class="badge-pill">{t.strip()}</span>'
                for t in str(problem["topics_list"]).split(",")
                if t.strip()
            )
            st.markdown(f"**Topics:** {pills}", unsafe_allow_html=True)
        else:
            st.markdown("**Topics:** None listed")

        user = st.session_state.get("user")
        if user:
            progress_df = cached_user_progress(int(user["user_id"]))
            active_statuses = set()
            if not progress_df.empty:
                matched = progress_df[progress_df["problem_id"] == pid]
                active_statuses = set(matched["status"].tolist())

            b1, b2, _ = st.columns([1, 1, 3])
            with b1:
                is_solved = "solved" in active_statuses
                if st.button(
                    "✅ Solved" if is_solved else "Mark Solved",
                    key=f"solve_{pid}",
                    type="primary" if is_solved else "secondary",
                    width="stretch",
                ):
                    try:
                        res = db.toggle_user_progress(int(user["user_id"]), pid, "solved")
                        st.session_state["flash_success"] = (
                            f"Marked problem #{pid} as Solved."
                            if res["active"]
                            else f"Removed Solved mark from problem #{pid}."
                        )
                        cached_user_progress.clear()
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
            with b2:
                is_bookmarked = "bookmarked" in active_statuses
                if st.button(
                    "🔖 Bookmarked" if is_bookmarked else "Bookmark",
                    key=f"bookmark_{pid}",
                    type="primary" if is_bookmarked else "secondary",
                    width="stretch",
                ):
                    try:
                        res = db.toggle_user_progress(int(user["user_id"]), pid, "bookmarked")
                        st.session_state["flash_success"] = (
                            f"Bookmarked problem #{pid}."
                            if res["active"]
                            else f"Removed bookmark from problem #{pid}."
                        )
                        cached_user_progress.clear()
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
        else:
            info_col, btn_col = st.columns([3, 1])
            with info_col:
                st.info("Log in to mark problems as **Solved** or **Bookmarked**.")
            with btn_col:
                st.button(
                    "🔐 Login / Register",
                    key=f"cat_login_cta_{pid}",
                    width="stretch",
                    on_click=set_page_callback,
                    args=("Login / Register",),
                )

        tab_stmt, tab_in, tab_out, tab_notes = st.tabs(
            ["Statement", "Input", "Output", "Notes"]
        )
        with tab_stmt:
            st.write(problem["sections_statement"] or "Statement not available.")
        with tab_in:
            st.write(problem["sections_input"] or "Input specification not available.")
        with tab_out:
            st.write(problem["sections_output"] or "Output specification not available.")
        with tab_notes:
            st.write(problem["sections_notes"] or "No additional notes.")


def render_analytics_page() -> None:
    """Render contest comparison table and Altair charts across contests and topics."""
    st.header("📊 Warehouse Analytics")

    stats_df = cached_contest_statistics()
    topics_df = cached_topic_counts()

    if stats_df.empty:
        st.warning("No contest statistics available in `fact_contest_statistics`.")
        return

    st.subheader("Contest Comparison (`fact_contest_statistics`)")
    st.dataframe(
        stats_df[
            [
                "contest",
                "contest_year",
                "total_problems",
                "beginner_count",
                "intermediate_count",
                "advanced_count",
                "expert_count",
                "avg_rating",
                "avg_official_rating",
                "official_rating_count",
                "imputed_rating_count",
                "imputed_pct",
                "refreshed_at",
            ]
        ].rename(
            columns={
                "contest": "Contest",
                "contest_year": "Year",
                "total_problems": "Total",
                "beginner_count": "Beginner (<1400)",
                "intermediate_count": "Intermediate (1400-1799)",
                "advanced_count": "Advanced (1800-2199)",
                "expert_count": "Expert (2200+)",
                "avg_rating": "Avg Rating",
                "avg_official_rating": "Avg Official Rating",
                "official_rating_count": "Official Count",
                "imputed_rating_count": "Imputed Count",
                "imputed_pct": "Imputed %",
                "refreshed_at": "Refreshed At",
            }
        ),
        width="stretch",
        hide_index=True,
    )

    c1, c2 = st.columns(2)

    with c1:
        st.subheader("Difficulty Tiers per Contest")
        tier_melted = stats_df.melt(
            id_vars=["contest", "contest_year"],
            value_vars=[
                "beginner_count",
                "intermediate_count",
                "advanced_count",
                "expert_count",
            ],
            var_name="tier_col",
            value_name="count",
        )
        col_to_tier = {
            "beginner_count": "Beginner (<1400)",
            "intermediate_count": "Intermediate (1400-1799)",
            "advanced_count": "Advanced (1800-2199)",
            "expert_count": "Expert (2200+)",
        }
        tier_melted["Difficulty Tier"] = tier_melted["tier_col"].map(col_to_tier)

        tier_chart = (
            alt.Chart(tier_melted)
            .mark_bar()
            .encode(
                x=alt.X("contest:N", title="Contest", sort=stats_df["contest"].tolist()),
                y=alt.Y("count:Q", title="Problem Count"),
                color=alt.Color(
                    "Difficulty Tier:N",
                    scale=alt.Scale(
                        domain=db.DIFFICULTY_TIERS,
                        range=[TIER_COLORS[t] for t in db.DIFFICULTY_TIERS],
                    ),
                ),
                tooltip=["contest", "Difficulty Tier", "count"],
            )
            .properties(height=360)
        )
        st.altair_chart(tier_chart, width="stretch")

    with c2:
        st.subheader("Rating Source (`actual_official` vs `imputed`)")
        src_melted = stats_df.melt(
            id_vars=["contest", "contest_year"],
            value_vars=["official_rating_count", "imputed_rating_count"],
            var_name="source_col",
            value_name="count",
        )
        src_melted["Rating Source"] = src_melted["source_col"].map(
            {
                "official_rating_count": "actual_official",
                "imputed_rating_count": "imputed",
            }
        )

        src_chart = (
            alt.Chart(src_melted)
            .mark_bar()
            .encode(
                x=alt.X("contest:N", title="Contest", sort=stats_df["contest"].tolist()),
                y=alt.Y("count:Q", title="Problem Count"),
                color=alt.Color(
                    "Rating Source:N",
                    scale=alt.Scale(
                        domain=["actual_official", "imputed"],
                        range=["#0ea5e9", "#94a3b8"],
                    ),
                ),
                tooltip=["contest", "Rating Source", "count"],
            )
            .properties(height=360)
        )
        st.altair_chart(src_chart, width="stretch")

    st.subheader("Average Rating by Contest")
    avg_chart = (
        alt.Chart(stats_df)
        .mark_bar(color="#6366f1")
        .encode(
            x=alt.X("contest:N", title="Contest", sort=stats_df["contest"].tolist()),
            y=alt.Y("avg_rating:Q", title="Average Rating"),
            tooltip=["contest", "avg_rating", "avg_official_rating", "total_problems"],
        )
        .properties(height=280)
    )
    st.altair_chart(avg_chart, width="stretch")

    st.subheader("Top Topics Across Problems")
    if topics_df.empty:
        st.info("No topic frequency data available.")
    else:
        max_topics = len(topics_df)
        top_n = st.slider(
            "Number of topics to display",
            min_value=min(5, max_topics),
            max_value=max_topics,
            value=min(15, max_topics),
        )
        top_topics = topics_df.head(top_n)
        topic_chart = (
            alt.Chart(top_topics)
            .mark_bar(color="#10b981")
            .encode(
                x=alt.X("problem_count:Q", title="Problems Tagged"),
                y=alt.Y("topic_name:N", sort="-x", title="Topic"),
                tooltip=["topic_name", "problem_count"],
            )
            .properties(height=max(260, top_n * 24))
        )
        st.altair_chart(topic_chart, width="stretch")


def render_auth_page() -> None:
    """Render Login and Registration tabs backed by PostgreSQL app_users."""
    st.header("🔐 Account Access")

    user = st.session_state.get("user")
    if user:
        st.success(
            f"Signed in as **{user['username']}** (`{user['role']}`) · "
            f"Member since `{_format_member_since(user.get('created_at'))}`."
        )
        cols = st.columns(4 if user["role"] == "admin" else 3)
        with cols[0]:
            st.button(
                "👤 Go to Profile",
                key="auth_go_profile",
                width="stretch",
                type="primary",
                on_click=set_page_callback,
                args=("Profile",),
            )
        with cols[1]:
            st.button(
                "📚 Browse Catalog",
                key="auth_go_catalog",
                width="stretch",
                on_click=set_page_callback,
                args=("Catalog / Explore",),
            )
        if user["role"] == "admin":
            with cols[2]:
                st.button(
                    "🛠️ Go to Admin Dashboard",
                    key="auth_go_admin",
                    width="stretch",
                    on_click=set_page_callback,
                    args=("Admin Dashboard",),
                )
            logout_col = cols[3]
        else:
            logout_col = cols[2]
        with logout_col:
            if st.button("🚪 Logout", key="auth_logout_btn", width="stretch"):
                _logout_user()
        return

    login_tab, register_tab = st.tabs(["Login", "Register"])

    with login_tab:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login", type="primary")
        if submitted:
            res = db.login_user(username, password)
            if res["ok"]:
                logged_in_user = res["user"]
                st.session_state["user"] = logged_in_user
                st.session_state["flash_success"] = (
                    f"Welcome back, **{logged_in_user['username']}** (`{logged_in_user['role']}`)!"
                )
                target = "Admin Dashboard" if logged_in_user["role"] == "admin" else "Profile"
                navigate_to(target)
            else:
                st.error(res["error"])

    with register_tab:
        with st.form("register_form"):
            new_username = st.text_input("Choose a Username", help="Minimum 3 characters.")
            new_password = st.text_input(
                "Choose a Password", type="password", help="Minimum 4 characters."
            )
            confirm_password = st.text_input("Confirm Password", type="password")
            role = st.selectbox("Account Role", ["user", "admin"])
            reg_submitted = st.form_submit_button("Create Account", type="primary")
        if reg_submitted:
            if new_password != confirm_password:
                st.error("Passwords do not match.")
            else:
                res = db.register_user(new_username, new_password, role=role)
                if res["ok"]:
                    created_user = res["user"]
                    st.session_state["user"] = created_user
                    st.session_state["flash_success"] = (
                        f"Account **{created_user['username']}** created and signed in "
                        f"as `{created_user['role']}`!"
                    )
                    target = "Admin Dashboard" if created_user["role"] == "admin" else "Profile"
                    navigate_to(target)
                else:
                    st.error(res["error"])


def _render_progress_tab(
    tab_df: pd.DataFrame,
    user_id: int,
    status: str,
    empty_msg: str,
) -> None:
    """Render one progress tab (solved or bookmarked) with table and row actions."""
    if tab_df.empty:
        st.info(empty_msg)
        st.button(
            "📚 Explore Catalog",
            key=f"profile_empty_catalog_{status}",
            on_click=set_page_callback,
            args=("Catalog / Explore",),
        )
        return

    display_cols = [
        "problem_id",
        "contest",
        "problem_letter",
        "title",
        "final_rating",
        "difficulty_tier",
        "rating_source",
        "primary_topic",
        "updated_at",
    ]
    rename_map = {
        "problem_id": "ID",
        "contest": "Contest",
        "problem_letter": "Letter",
        "title": "Title",
        "final_rating": "Rating",
        "difficulty_tier": "Difficulty Tier",
        "rating_source": "Rating Source",
        "primary_topic": "Primary Topic",
        "updated_at": "Updated At",
    }

    st.dataframe(
        tab_df[display_cols].rename(columns=rename_map),
        width="stretch",
        hide_index=True,
    )

    options = [int(pid) for pid in tab_df["problem_id"].tolist()]
    label_map = {
        int(row["problem_id"]): (
            f"[{row['contest']} - {row['problem_letter'] or '?'}] "
            f"{row['title']} (#{int(row['problem_id'])})"
        )
        for _, row in tab_df.iterrows()
    }
    sel_col, open_col, remove_col = st.columns([3, 1, 1])
    with sel_col:
        chosen_pid = st.selectbox(
            "Select problem for quick action",
            options=options,
            key=f"profile_select_{status}",
            format_func=lambda pid: label_map.get(int(pid), str(pid)),
        )
    with open_col:
        st.write("")
        st.write("")
        st.button(
            "🔎 Inspect in Catalog",
            key=f"profile_inspect_{status}",
            width="stretch",
            on_click=set_page_callback,
            args=("Catalog / Explore", int(chosen_pid)),
        )
    with remove_col:
        st.write("")
        st.write("")
        action_label = "Unmark Solved" if status == "solved" else "Remove Bookmark"
        if st.button(action_label, key=f"profile_remove_{status}", width="stretch"):
            db.toggle_user_progress(user_id, int(chosen_pid), status)
            st.session_state["flash_success"] = (
                f"Removed `{status}` status from problem #{int(chosen_pid)}."
            )
            cached_user_progress.clear()
            st.rerun()


def render_profile_page() -> None:
    """Render user profile with account details, metrics, filters, and progress tabs."""
    st.header("👤 User Profile & Progress")

    user = st.session_state.get("user")
    if not user:
        st.warning("Please log in to view your solved and bookmarked problems.")
        st.button(
            "🔐 Go to Login / Register",
            key="profile_login_cta",
            type="primary",
            on_click=set_page_callback,
            args=("Login / Register",),
        )
        return

    user_id = int(user["user_id"])
    progress_df = cached_user_progress(user_id)

    all_solved = (
        progress_df[progress_df["status"] == "solved"]
        if not progress_df.empty
        else pd.DataFrame()
    )
    all_bookmarked = (
        progress_df[progress_df["status"] == "bookmarked"]
        if not progress_df.empty
        else pd.DataFrame()
    )

    with st.container(border=True):
        u1, u2, u3, u4, u5 = st.columns(5)
        u1.metric("Username", user["username"])
        u2.metric("Role", user["role"].capitalize())
        u3.metric("Member Since", _format_member_since(user.get("created_at")))
        u4.metric("Solved Problems", len(all_solved))
        u5.metric("Bookmarked Problems", len(all_bookmarked))

    if not all_solved.empty and all_solved["final_rating"].notna().any():
        avg_solved = float(all_solved["final_rating"].mean())
        st.caption(f"Average rating of solved problems: **{avg_solved:.1f}**")

    if not progress_df.empty:
        with st.container(border=True):
            pf1, pf2, pf3 = st.columns(3)
            user_contests = sorted(
                progress_df["contest"].dropna().unique().tolist(),
                key=str,
            )
            with pf1:
                p_contest = st.selectbox(
                    "Filter by Contest", ["All"] + user_contests, key="prof_contest"
                )
            with pf2:
                p_tier = st.selectbox(
                    "Filter by Difficulty Tier",
                    ["All"] + db.DIFFICULTY_TIERS,
                    key="prof_tier",
                )
            with pf3:
                p_search = st.text_input(
                    "Search Saved Problems",
                    placeholder="Title or topic...",
                    key="prof_search",
                )

        filtered = progress_df.copy()
        if p_contest != "All":
            filtered = filtered[filtered["contest"] == p_contest]
        if p_tier != "All":
            filtered = filtered[filtered["difficulty_tier"] == p_tier]
        if p_search.strip():
            needle = p_search.strip().lower()
            filtered = filtered[
                filtered["title"].fillna("").str.lower().str.contains(needle)
                | filtered["topics_list"].fillna("").str.lower().str.contains(needle)
                | filtered["primary_topic"].fillna("").str.lower().str.contains(needle)
            ]

        solved_df = filtered[filtered["status"] == "solved"]
        bookmarked_df = filtered[filtered["status"] == "bookmarked"]
    else:
        solved_df = all_solved
        bookmarked_df = all_bookmarked

    tab_solved, tab_bookmarked = st.tabs(
        [
            f"✅ Solved Problems ({len(solved_df)})",
            f"🔖 Bookmarked Problems ({len(bookmarked_df)})",
        ]
    )

    with tab_solved:
        _render_progress_tab(
            solved_df,
            user_id=user_id,
            status="solved",
            empty_msg="No solved problems match the current filter (or none marked yet).",
        )

    with tab_bookmarked:
        _render_progress_tab(
            bookmarked_df,
            user_id=user_id,
            status="bookmarked",
            empty_msg="No bookmarked problems match the current filter (or none bookmarked yet).",
        )


def _find_etl_module() -> str | None:
    """Return available ETL script module name ('Pipelines' or 'pipeline') if present."""
    for candidate in ("Pipelines.py", "pipeline.py"):
        if os.path.exists(Path(__file__).resolve().parent / candidate):
            return candidate[:-3]
    return None


def render_admin_page() -> None:
    """Render Admin Dashboard guarded strictly for role == 'admin'."""
    st.header("🛠️ Admin Dashboard")

    user = st.session_state.get("user")
    if not user:
        st.warning("Authentication required. Please log in with an admin account.")
        st.button(
            "🔐 Go to Login / Register",
            key="admin_login_cta",
            type="primary",
            on_click=set_page_callback,
            args=("Login / Register",),
        )
        return

    if user.get("role") != "admin":
        st.error("Access denied: this dashboard is restricted to `admin` accounts.")
        st.button(
            "← Back to Main",
            key="admin_denied_back",
            on_click=set_page_callback,
            args=("Main",),
        )
        return

    st.subheader("Add New Problem to Data Warehouse")

    contests = cached_contests()
    contest_year_map = {c["contest"]: int(c["contest_year"]) for c in contests}
    existing_topics = [t["topic_name"] for t in cached_topics()]

    contest_mode = st.radio(
        "Contest Selection",
        ["Existing Contest", "Create New Contest"],
        horizontal=True,
        key="admin_contest_mode",
    )

    with st.form("add_problem_form", clear_on_submit=False):
        c1, c2 = st.columns(2)
        with c1:
            if contest_mode == "Existing Contest" and contests:
                selected_contest = st.selectbox("Contest", list(contest_year_map.keys()))
                contest_year = contest_year_map[selected_contest]
                st.caption(f"Contest Year: **{contest_year}**")
            else:
                selected_contest = st.text_input("New Contest Name", placeholder="e.g. ECPC 2027 Final")
                contest_year = st.number_input("Contest Year", min_value=2000, max_value=2100, value=2026, step=1)

            title = st.text_input("Problem Title *", placeholder="e.g. Dynamic Tree Queries")
            problem_letter = st.text_input("Problem Letter", placeholder="e.g. A")
            problem_id_input = st.number_input(
                "Problem ID (0 = auto-assign next ID)",
                min_value=0,
                value=0,
                step=1,
            )

        with c2:
            final_rating = st.number_input("Final Rating", min_value=0.0, max_value=4000.0, value=1600.0, step=50.0)
            tier_choice = st.selectbox(
                "Difficulty Tier",
                ["Auto from Rating"] + db.DIFFICULTY_TIERS,
            )
            rating_source = st.selectbox("Rating Source", db.RATING_SOURCES)
            balloon_color = st.text_input("Balloon Color (optional)", placeholder="e.g. Blue")

        c3, c4, c5 = st.columns(3)
        with c3:
            time_limit_sec = st.number_input("Time Limit (sec)", min_value=0.0, value=2.0, step=0.5)
        with c4:
            memory_limit_mb = st.number_input("Memory Limit (MB)", min_value=0.0, value=256.0, step=64.0)
        with c5:
            source_url = st.text_input("Source URL (optional)", placeholder="https://...")

        selected_topics = st.multiselect("Existing Topics", existing_topics)
        extra_topics = st.text_input(
            "Additional Comma-Separated Topics (optional)",
            placeholder="e.g. segment tree, euler tour",
        )
        primary_topic = st.text_input("Primary Topic Override (optional)")

        sections_statement = st.text_area("Problem Statement (optional)", height=120)
        s_in, s_out = st.columns(2)
        with s_in:
            sections_input = st.text_area("Input Specification (optional)", height=90)
        with s_out:
            sections_output = st.text_area("Output Specification (optional)", height=90)
        sections_notes = st.text_area("Notes (optional)", height=70)

        submitted = st.form_submit_button("Insert Problem & Refresh Contest Stats", type="primary")

    if submitted:
        try:
            resolved_tier = (
                db.infer_difficulty_tier(final_rating)
                if tier_choice == "Auto from Rating"
                else tier_choice
            )
            payload = {
                "problem_id": int(problem_id_input) if problem_id_input > 0 else None,
                "contest": selected_contest,
                "contest_year": int(contest_year),
                "problem_letter": problem_letter,
                "title": title,
                "balloon_color": balloon_color,
                "source_url": source_url,
                "final_rating": float(final_rating),
                "difficulty_tier": resolved_tier,
                "rating_source": rating_source,
                "topics": selected_topics,
                "extra_topics": extra_topics,
                "primary_topic": primary_topic,
                "time_limit_sec": float(time_limit_sec) if time_limit_sec > 0 else None,
                "memory_limit_mb": float(memory_limit_mb) if memory_limit_mb > 0 else None,
                "sections_statement": sections_statement,
                "sections_input": sections_input,
                "sections_output": sections_output,
                "sections_notes": sections_notes,
            }
            created = db.add_problem_and_refresh(payload)
            st.session_state["flash_success"] = (
                f"Inserted problem **#{created['problem_id']} — {created['title']}** into "
                f"**{created['contest']}** and refreshed `fact_contest_statistics`!"
            )
            cached_overview_counts.clear()
            cached_contest_statistics.clear()
            cached_topic_counts.clear()
            cached_contests.clear()
            cached_topics.clear()
            cached_search_problems.clear()
            st.rerun()
        except Exception as exc:
            st.error(f"Failed to add problem: {exc}")

    st.divider()
    st.subheader("ETL Pipeline & Audit Log (`etl_run_log`)")

    etl_module_name = _find_etl_module()
    btn_col1, btn_col2, _ = st.columns([1.5, 1, 2.5])
    with btn_col1:
        if etl_module_name:
            if st.button("🔄 Run Full ETL Pipeline", key="admin_run_etl_btn", type="secondary", width="stretch"):
                prev_cwd = os.getcwd()
                try:
                    os.chdir(Path(__file__).resolve().parent)
                    with st.spinner(f"Running `{etl_module_name}.run_pipeline()`..."):
                        etl_mod = importlib.import_module(etl_module_name)
                        importlib.reload(etl_mod)
                        etl_mod.run_pipeline()
                    st.session_state["flash_success"] = "Full ETL pipeline completed successfully!"
                    cached_overview_counts.clear()
                    cached_contest_statistics.clear()
                    cached_topic_counts.clear()
                    cached_contests.clear()
                    cached_topics.clear()
                    cached_search_problems.clear()
                    st.rerun()
                except Exception as exc:
                    st.error(f"ETL pipeline failed: {exc}")
                finally:
                    os.chdir(prev_cwd)
        else:
            st.info("No `Pipelines.py` or `pipeline.py` found in workspace.")
    with btn_col2:
        if st.button("↻ Refresh Audit Log", key="admin_refresh_logs_btn", width="stretch"):
            st.rerun()

    logs_df = db.get_etl_logs()
    if logs_df.empty:
        st.info("No ETL runs recorded in `etl_run_log` yet.")
    else:
        st.dataframe(logs_df, width="stretch", hide_index=True)


def main() -> None:
    """Application entrypoint."""
    inject_custom_css()
    try:
        init_session_state()
    except Exception as exc:
        db_config = db.get_db_config()
        database_name = db_config.get("dbname", "configured PostgreSQL database")
        st.error(
            f"Unable to initialize PostgreSQL database `{database_name}`. "
            "Check the database credentials and ensure the Neon connection is reachable."
        )
        st.exception(exc)
        return

    page = render_sidebar()
    _show_flash_messages()

    if page == "Main":
        render_main_page()
    elif page == "Catalog / Explore":
        render_catalog_page()
    elif page == "Analytics":
        render_analytics_page()
    elif page == "Profile":
        render_profile_page()
    elif page == "Login / Register":
        render_auth_page()
    elif page == "Admin Dashboard":
        render_admin_page()


if __name__ == "__main__":
    main()
