"""Streamlit page: Resume Upload (Stage 2).

Streamlit automatically lists every file in ``pages/`` in the sidebar, so your
existing app.py landing page does not need to change.  All logic lives in
modules/resume_upload_ui.py.
"""

import streamlit as st

from modules.resume_upload_ui import render_resume_upload_page

st.set_page_config(page_title="Resume Upload | SkillForge AI", page_icon="📄", layout="wide")

render_resume_upload_page()
