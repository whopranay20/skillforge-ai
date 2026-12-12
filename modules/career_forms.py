"""Reusable Streamlit forms and record controls for the career workspace."""

import os
from dataclasses import dataclass
from datetime import date

import streamlit as st

from modules.career_store import Workspace, WorkspaceError

PROFILE = "pages/5_Profile.py"
PLANNING = "pages/6_Career_Planning.py"
OPPORTUNITIES = "pages/7_Opportunities.py"
APPLICATIONS = "pages/8_Applications.py"
PORTFOLIO = "pages/9_Portfolio_Journal.py"
DATA = "pages/10_Your_Data.py"
LEARNING = "pages/4_Learning_Hub.py"
UPLOAD = "pages/1_Resume_Upload.py"
MATCHER = "pages/11_Job_Matcher.py"
STAGES = ("Interested", "Preparing", "Applied", "Interviewing", "Offer", "Declined", "Closed")


@dataclass(frozen=True)
class Field:
    label: str
    mode: str = "text"
    choices: tuple = ()
    required: bool = False


TITLE = Field("Title", required=True)


def _workspace() -> Workspace:
    session_only = (
        os.environ.get("SKILLFORGE_SESSION_ONLY") == "1"
        or st.get_option("server.address") not in {"127.0.0.1", "::1", "localhost"}
    )
    if not session_only:
        return Workspace()
    if "session_career_workspace" not in st.session_state:
        st.session_state["session_career_workspace"] = Workspace(session_only=True)
    return st.session_state["session_career_workspace"]


def workspace_page(title, intro, render):
    st.set_page_config(page_title=f"{title} | SkillForge AI", layout="wide")
    st.title(title)
    st.write(intro)
    store = _workspace()
    if message := st.session_state.pop("career_notice", ""):
        st.success(message)
    try:
        render(store)
    except WorkspaceError as error:
        st.error(str(error))


def record_label(record):
    company = record.get("company")
    return f"{record['title']} · {company}" if company else record["title"]


def choose_record(records, label, *, key, empty="Choose a record"):
    by_id = {record["id"]: record for record in records}
    selected = st.selectbox(
        label, [None, *by_id], format_func=lambda item: record_label(by_id[item]) if item else empty, key=key
    )
    return by_id.get(selected)


def render_fields(fields, values):
    result = {}
    for name, field in fields.items():
        value = values.get(name, "")
        if field.mode == "long":
            result[name] = st.text_area(field.label, value=value, max_chars=12000 if name == "description" else 6000)
        elif field.mode == "number":
            result[name] = st.number_input(field.label, min_value=1, max_value=999, value=int(value or 1))
        elif field.mode == "date":
            result[name] = st.date_input(
                field.label, value=date.fromisoformat(value) if value else None, format="YYYY-MM-DD"
            )
            result[name] = result[name].isoformat() if result[name] else ""
        elif field.choices:
            options = field.choices
            result[name] = st.selectbox(field.label, options, index=options.index(value) if value in options else 0)
        else:
            result[name] = st.text_input(field.label, value=value, max_chars=240)
    for name, value in result.items():
        if isinstance(value, str):
            result[name] = value.strip()
    return result


def validate_fields(fields, values):
    missing = [field.label for name, field in fields.items() if field.required and not values[name]]
    if missing:
        raise WorkspaceError("Fill in " + ", ".join(missing) + ".")


def editor(store, kind, singular, fields, records, *, key, defaults=None, extra=None, empty=None):
    selection_key = f"{key}_record"
    if pending := st.session_state.pop(f"{key}_saved", None):
        if any(row["id"] == pending for row in records):
            st.session_state[selection_key] = pending
    record = choose_record(records, f"{singular} to edit", key=selection_key, empty=empty or f"New {singular.lower()}")
    record_id = record["id"] if record else None
    with st.form(f"{key}_form_{record_id or 'new'}"):
        values = render_fields(fields, record or defaults or {})
        submitted = st.form_submit_button(f"Save {singular.lower()}", type="primary")
    if submitted:
        try:
            validate_fields(fields, values)
            metadata = extra(values, record) if callable(extra) else extra
            saved = store.save(kind, {**(metadata or {}), **values}, record_id)
        except WorkspaceError as error:
            st.error(str(error))
        else:
            st.session_state[f"{key}_saved"] = saved
            st.session_state["career_notice"] = f"{singular} saved."
            st.rerun()
    if record:
        delete_record(store, kind, record_id, singular, key=key)
    return record


def delete_record(store, kind, record_id, singular, *, key):
    with st.expander(f"Delete {singular.lower()}"):
        if kind == "goal":
            st.write("This clears the goal and its milestones from the career workspace.")
        confirm = st.checkbox(f"Confirm deletion of this {singular.lower()}", key=f"{key}_confirm_{record_id}")
        if st.button(f"Delete {singular.lower()}", disabled=not confirm, key=f"{key}_delete_{record_id}"):
            store.delete(kind, record_id)
            st.session_state["career_notice"] = f"{singular} deleted."
            st.rerun()


def show_lines(items, empty):
    if not items:
        st.caption(empty)
    for item in items:
        st.text(item)
