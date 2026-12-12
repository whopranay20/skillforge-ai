"""Search and compare sourced regional occupations."""

from modules.career_forms import workspace_page
from modules.occupation_explorer_ui import render_explorer

workspace_page(
    "Occupation Explorer",
    "Search official occupation profiles by title, source region, or classification group.",
    render_explorer,
)
