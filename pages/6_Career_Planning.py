import streamlit as st

from modules.career_evidence import REQUIRED, analyze_role, compare_skills
from modules.career_forms import Field, LEARNING, OPPORTUNITIES, PROFILE, TITLE, choose_record, editor, workspace_page
from modules.career_planning import CAREERS, discover_roles, milestone_suggestions, source_competencies
from modules.occupation_directory import CatalogError, OccupationDirectory, normalize
from modules.resume_session import get_resume_text

GOAL_FIELDS = {
    "title": Field("Goal title", required=True),
    "target": Field("Target role or skill", required=True),
    "why": Field("What would make this goal worthwhile?", "long"),
    "minutes": Field("Minutes available each week", "number"),
    "format": Field("Preferred learning format", choices=("Reading", "Examples", "Exercises", "Projects")),
    "status": Field("Goal status", choices=("Active", "Paused", "Complete")),
}
TASK_FIELDS = {
    "title": TITLE,
    "skill": Field("Skill or topic"),
    "priority": Field("Priority", choices=("Essential", "Optional", "Clarify")),
    "reason": Field("Why it matters", "long"),
    "practice": Field("Practice task or work sample", "long"),
    "minutes": Field("Estimated effort in minutes", "number"),
    "position": Field("Position in plan", "number"),
    "status": Field("Milestone status", choices=("Ready", "In progress", "Complete", "Skipped")),
    "notes": Field("Notes and learning evidence", "long"),
}


def _target(title):
    st.session_state["planning_view"] = "Goals and milestones"
    st.session_state["planning_target"] = title


def explore(records, resume):
    st.caption("These career descriptions and entry routes are illustrative. Compare them with postings and conversations in your area.")
    query = st.text_input("Search careers or skills", placeholder="Try operations, reporting, or communication").strip().casefold()
    options = [career for career in CAREERS.values()
               if query in f"{career.title} {career.summary} {' '.join(skill for skill, _, _ in career.skills)}".casefold()]
    if not options:
        st.info("No illustrated paths match your search. Try a broader term or set a custom goal.")
    titles = [role.title for role in options]
    selected = st.multiselect("Compare up to three roles", titles, default=titles[:2], max_selections=3)
    if selected:
        st.dataframe([
            {"Role": career.title, "Responsibilities": career.responsibilities,
             "Common skills": ", ".join(skill for skill, _, _ in career.skills),
             "Possible entry route": career.entry}
            for name in selected if (career := CAREERS[name])
        ], hide_index=True, width="stretch")
        target = st.selectbox("Role to plan for", selected)
        st.button("Set a goal for this role", on_click=_target, args=(target,), type="primary")
    st.subheader("Adjacent roles to explore")
    suggestions = discover_roles(records, resume)
    if suggestions:
        for _, name, skills, interest in suggestions[:4]:
            detail = ", ".join(skills) if skills else "Overlap with an interest you entered"
            st.text(f"{name} · {detail}")
    else:
        st.caption("Add a skill example or interests to see related directions.")
    with st.expander("Reflect before choosing"):
        st.write("Which recent tasks gave you energy? Which working conditions matter most? What could you try in a small project before committing?")
        st.page_link(PROFILE, label="Record your preferences and strengths")


def _official_reference(key, target):
    if not key:
        return None
    try:
        profile = OccupationDirectory().profile(key)
    except CatalogError:
        return None
    if profile and normalize(profile["title"][:160]) == normalize(target):
        return profile
    return None


def _goal_reference(values, record):
    for key in ((record or {}).get("occupation_key"), st.session_state.get("planning_occupation_ref")):
        if _official_reference(key, values["target"]):
            return {"occupation_key": key}
    return {}


def goals(store, records, resume):
    target = st.session_state.get("planning_target", "")
    defaults = {"title": f"Explore {target}" if target else "", "target": target, "minutes": 60, "format": "Examples"}
    goal = editor(store, "goal", "Goal", GOAL_FIELDS, [row for row in records if row["kind"] == "goal"],
                  key="planning_goals", defaults=defaults, extra=_goal_reference)
    if not goal:
        st.info("Save a goal to create, reorder, and track milestones.")
        return
    st.divider()
    st.subheader("Evidence and gaps")
    official = _official_reference(goal.get("occupation_key"), goal["target"])
    if official:
        st.caption(f"Occupation reference · {official['source_name']} · {official['release']} · {official['region']}")
        st.page_link("pages/12_Occupation_Explorer.py", label="View the source profile", query_params={"profile": official["key"]})
    opportunities = [row for row in records if row["kind"] == "opportunity"]
    opportunity = choose_record(opportunities, "Use a saved posting for suggestions", key=f"plan_posting_{goal['id']}",
                                empty="Use the goal’s role or skill")
    if opportunity and opportunity.get("description"):
        requirements = analyze_role(opportunity["description"], records, resume).requirements
    elif official:
        requested = source_competencies(official)
        requirements = compare_skills(requested, records, resume) if requested else ()
        st.caption("Source competencies guide the plan. Use a saved posting for employer-specific requirements.")
    else:
        career = next((item for item in CAREERS.values() if item.title.casefold() == goal["target"].casefold()), None)
        requested = list(career.skills) if career else [(goal["target"], REQUIRED, "Skill chosen for this goal")]
        requirements = compare_skills(requested, records, resume)
    if requirements:
        st.dataframe([{"Skill": item.skill, "Priority": item.priority, "Status": item.status,
                       "Why it matters": item.wording, "Evidence": item.evidence} for item in requirements],
                     hide_index=True, width="stretch")
    elif official and not opportunity:
        st.info("This source profile has no scored skill list. Review its published duties, link a posting, or add a milestone from your own evidence.")
    else:
        st.info("No catalog skills were identified in this posting. You can add milestones based on the wording.")
    tasks = sorted([row for row in records if row["kind"] == "task" and row.get("goal_id") == goal["id"]],
                   key=lambda row: row.get("position", 1))
    additions = milestone_suggestions(goal, requirements, tasks)
    if st.button("Add suggested milestones", disabled=not additions, key=f"plan_generate_{goal['id']}"):
        store.save_many(additions)
        st.session_state["career_notice"] = f"Added {len(additions)} practice milestones."
        st.rerun()
    st.subheader("Learning milestones")
    if tasks:
        done = sum(item.get("status") == "Complete" for item in tasks)
        st.progress(done / len(tasks), text=f"{done} of {len(tasks)} milestones complete")
        st.dataframe([{"Order": item["position"], "Milestone": item["title"], "Priority": item["priority"],
                       "Status": item["status"], "Estimated minutes": item.get("minutes")} for item in tasks],
                     hide_index=True, width="stretch")
    else:
        st.caption("Add suggested milestones above or create your own below.")
    task = editor(store, "task", "Milestone", TASK_FIELDS, tasks, extra={"goal_id": goal["id"]},
                  key=f"plan_tasks_{goal['id']}", defaults={"minutes": 30, "position": len(tasks) + 1})
    if task and task.get("skill"):
        st.page_link(LEARNING, label="Practice this skill in Learning Hub", query_params={"skill": task["skill"][:70]})


def render(store):
    records = store.records()
    goal_id = st.query_params.get("goal")
    source_key = st.query_params.get("occupation")
    if goal_id or st.query_params.get("view") == "goals" or st.query_params.get("target"):
        st.session_state["planning_view"] = "Goals and milestones"
        if goal_id:
            st.session_state["planning_goals_saved"] = goal_id
        if target := st.query_params.get("target"):
            st.session_state["planning_target"] = target[:160]
            st.session_state.pop("planning_goals_record", None)
            st.session_state.pop("planning_occupation_ref", None)
            if _official_reference(source_key, target[:160]):
                st.session_state["planning_occupation_ref"] = source_key
        st.query_params.clear()
    st.session_state.setdefault("planning_view", "Explore careers")
    view = st.segmented_control("Planning view", ("Explore careers", "Goals and milestones"),
                                selection_mode="single", key="planning_view")
    if view == "Goals and milestones":
        goals(store, records, get_resume_text())
        st.page_link(OPPORTUNITIES, label="Analyze or save a job description")
    else:
        explore(records, get_resume_text())


workspace_page("Career Planning", "Compare possible directions and turn one into a practical learning plan.", render)
