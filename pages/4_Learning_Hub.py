import streamlit as st

from modules.learning_hub import render_learning_hub

st.set_page_config(
    page_title="Learning Hub | SkillForge AI",
    page_icon="\U0001f4da",
    layout="wide",
    initial_sidebar_state="collapsed",
)
render_learning_hub()
