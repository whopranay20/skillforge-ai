"""Career-focused home page and next steps based on saved work."""

from datetime import date

import streamlit as st

from modules.career_forms import (
    APPLICATIONS, LEARNING, MATCHER, OPPORTUNITIES, PLANNING, PORTFOLIO, PROFILE, workspace_page
)


def render(store):
    records = store.records()
    active = [row for row in records if row["kind"] == "goal" and row.get("status") == "Active"]
    saved = [row for row in records if row["kind"] == "opportunity"]
    tasks = [row for row in records if row["kind"] == "task"]
    current = active[0] if active else None
    milestones = [row for row in tasks if current and row["goal_id"] == current["id"]]
    open_tasks = [row for row in milestones if row.get("status") not in {"Complete", "Skipped"}]
    completed = sum(row.get("status") == "Complete" for row in milestones)
    due = [row for row in saved if row.get("follow_up") and row["follow_up"] <= date.today().isoformat()
           and row.get("stage") not in {"Closed", "Declined"}]

    with st.container(border=True):
        st.subheader("Welcome to your workspace")
        st.page_link(MATCHER, label="Try demo", query_params={"demo": "1"})
        if current:
            st.caption("Current career goal")
            st.text(current["title"])
        else:
            st.write("Start with something you’ve done, a role you’re considering, or a skill you’d like to learn.")
        left, middle, right = st.columns(3)
        left.metric("Active goals", len(active))
        middle.metric("Saved opportunities", len(saved))
        right.metric("Current milestones complete", f"{completed} / {len(milestones)}")
        if milestones:
            st.progress(completed / len(milestones))

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Suggested next step")
        if not any(row["kind"] in {"experience", "skill"} for row in records):
            st.write("Add one experience or skill so future comparisons can use evidence from your own work.")
            st.page_link(PROFILE, label="Add to Career Profile")
        elif not current:
            st.write("Explore a direction or make a goal from a posting you’re considering.")
            st.page_link(PLANNING, label="Explore roles and set a goal")
        elif not milestones or open_tasks:
            st.write("Choose a small practice milestone for your current goal.")
            if open_tasks:
                st.text(min(open_tasks, key=lambda row: row.get("position", 1))["title"])
            st.page_link(PLANNING, label="Open your learning milestones", query_params={"goal": current["id"]})
        elif due:
            st.write("A saved follow-up is due. Review the opportunity and decide what you’d like to do.")
            st.page_link(OPPORTUNITIES, label="Review follow-ups")
        else:
            st.write("Capture one example of what you’ve practiced so you can use it in an application.")
            st.page_link(PORTFOLIO, label="Add a work sample")
    with right:
        st.subheader("Recent work")
        if records:
            labels = {"task": "Milestone", "journal": "Journal", "material": "Draft", "interview": "Practice"}
            for row in records[:5]:
                label = labels.get(row["kind"], row["kind"].capitalize())
                st.text(f"{label} · {row['title']}")
        else:
            st.caption("Saved profiles, plans, drafts, and journal entries will appear here.")

    st.divider()
    st.subheader("Quick actions")
    with st.container(horizontal=True):
        st.page_link(PLANNING, label="Add a goal", query_params={"view": "goals"})
        st.page_link(PLANNING, label="Explore careers")
        st.page_link("pages/12_Occupation_Explorer.py", label="Browse occupation profiles")
        st.page_link(OPPORTUNITIES, label="Analyze a job description")
        st.page_link(LEARNING, label="Explore Learning Hub")
        st.page_link(APPLICATIONS, label="Draft application materials")
        st.page_link(MATCHER, label="Open Job Description Matcher")


def render_dashboard():
    workspace_page("SkillForge AI", "Explore career options, build evidence, and prepare for your next opportunity.", render)
