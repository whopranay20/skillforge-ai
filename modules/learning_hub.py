"""Mount the local Learning Hub and supply the shared curriculum catalog."""

import json
from pathlib import Path

import streamlit as st

from modules.career_roadmap import SKILL_PLANS
from modules.learning_resources import LANGUAGES, RESOURCES
from modules.occupation_catalog import SAMPLE_DIR
from modules.profession_ui import render_learning_steps

ASSETS = Path(__file__).with_name("learning_assets")
SQL_SYLLABUS = json.loads((SAMPLE_DIR / "sql_curriculum_v1.json").read_text(encoding="utf-8"))


def _sample(name, category, summary, principle, example, exercise, challenge, project, rubric, quiz):
    return {
        "name": name,
        "category": category,
        "summary": summary,
        "principle": principle,
        "example": example,
        "exercise": exercise,
        "challenge": challenge,
        "project": project,
        "rubric": rubric,
        "quiz": dict(zip(("prompt", "options", "correct", "feedback"), quiz)),
    }


SAMPLES = [
    _sample(
        "SQL", "Technology", "Ask useful questions of a table.",
        "A SELECT query chooses columns. WHERE filters individual rows before you see the result.",
        "SELECT product, quantity FROM orders WHERE quantity >= 3; lists the product and quantity for orders with at least three items.",
        "Sketch five rows in an orders table. Write a query that lists only orders with a quantity of at least three. Predict the rows before checking.",
        "Add a row with quantity 3 and a row with a missing quantity. Explain whether each should appear.",
        "Write three queries against one small orders table. For each, show which rows should pass and why.",
        "Name the columns, the filter, and a row that should pass. Check at least one boundary case.",
        ("Which clause filters rows?", ["SELECT", "WHERE", "FROM"], 1,
         "WHERE controls which rows pass. SELECT controls the columns returned."),
    ) | {"syllabus": SQL_SYLLABUS},
    _sample(
        "Python", "Technology", "Automate a small, repeatable task.",
        "A loop repeats an operation. A function gives a piece of logic a name so it can be called with different inputs.",
        "The expression sum([4, 6, 10]) returns 20. A function named total_cost can use sum internally and return a total for whichever list you pass in.",
        "Write total_cost(amounts) and try it with two different lists. Write down your prediction for each list first.",
        "Try an empty list and one with a negative number. Decide whether both make sense for your use case.",
        "Build an expense total function and show the results for three sets of inputs.",
        "Show one input, the expected total, and the actual result. Include an empty list if relevant.",
        ("What lets you call the same logic with a new input?", ["A comment", "A function", "A filename"], 1,
         "A function packages a reusable operation and can accept different arguments."),
    ),
    _sample(
        "Watercolor", "Creative arts", "Practice controlled washes and edges.",
        "A wash is a layer of diluted paint. Paint spreads more on wet paper and tends to keep a firmer edge on dry paper.",
        "Paint two small squares with the same brush and pigment. Dampen one square first and keep the other dry. Compare their edges once dry.",
        "Make four swatches. Keep the color and brush the same while varying only how damp the paper is.",
        "Place a second color next to each swatch. Record where colors mingle and where the boundary stays clear.",
        "Paint a postcard-sized sky and foreground using one soft edge and one firm edge. Label how you produced each.",
        "Describe one observed edge and connect it to the amount of water on the paper.",
        ("Which surface usually produces a firmer edge?", ["Dry paper", "Wet paper", "Both are always identical"], 0,
         "Dry paper generally gives the brushstroke a firmer edge. More surface water lets pigment spread."),
    ),
    _sample(
        "Public speaking", "Business", "Structure a talk around one takeaway.",
        "A short talk is easier to follow when the audience knows the main point early and hears an example that supports it.",
        "For a talk about a project delay, open with the decision you need, show one reason with a concrete example, and close by naming the next action.",
        "Record a 45-second explanation of a familiar task. Listen once and note when the main point first becomes clear.",
        "Record a second take for a different audience. Change the example and compare which version is easier to follow.",
        "Record a two-minute talk for an audience of your choice. Include one concrete example and one closing action.",
        "State the intended audience, identify the main point, and cite one useful change from your first take.",
        ("What should a supporting example do?", ["Introduce an unrelated topic", "Clarify the main point", "Replace the conclusion"], 1,
         "A concrete example helps the audience understand and remember the main point."),
    ),
    _sample(
        "Spanish", "Languages", "Build a short everyday conversation.",
        "Learn phrases as small exchanges so you can recognize both what to say and what someone might say back.",
        "Hola means hello. ¿Cómo estás? means how are you? A common response is Bien, gracias, meaning fine, thanks.",
        "Write and speak a three-line greeting with a question and answer. Then try the exchange without looking.",
        "Add ¿Y tú?, meaning and you?, and practice listening for the question rather than predicting its timing.",
        "Record a short greeting and introduction with a clear opening, question, answer, and goodbye.",
        "Include both sides of an exchange and say each line slowly enough to make it intelligible.",
        ("Which reply answers ¿Cómo estás?", ["Hasta luego", "Bien, gracias", "Buenos días"], 1,
         "Bien, gracias answers the question. Hasta luego is a goodbye and buenos días is a greeting."),
    ),
    _sample(
        "Meal planning", "Everyday skills", "Plan useful meals with an ingredient budget.",
        "Start with ingredients you already have and choose meals that share ingredients. This makes the shopping list easier to check.",
        "A plan for bean wraps and a bean-and-rice bowl can share beans and vegetables while using different bases.",
        "List six ingredients you already have. Sketch two meals that share at least two ingredients and mark what you would need to buy.",
        "Change the budget or prep time. Revise one meal and explain your trade-off.",
        "Make a three-day meal plan, a shopping list, and a short note on how you will use leftover ingredients.",
        "Show which ingredients carry over, identify what you will buy, and check the plan against your time or budget.",
        ("Which choice helps you reuse ingredients?", ["Choose meals with overlapping ingredients", "Ignore what is in the pantry", "Double every item on the list"], 0,
         "Meals with overlapping ingredients let you use the same purchase more than once."),
    ),
]

ADDITIONAL_SKILLS = (
    ("Photography", "Creative arts", "Explore composition and light."),
    ("Negotiation", "Business", "Practice preparing for a discussion."),
    ("French", "Languages", "Work on a small everyday conversation."),
    ("Budgeting", "Everyday skills", "Organize a simple spending plan."),
)
TECHNOLOGY_PLANS = ("Git", "Excel", "Data Visualization", "Statistics", "HTML & CSS", "Testing")

PLAIN_EXPLANATIONS = {
    "SQL": "Think of a table as a grid. SELECT chooses what you see across the top, and WHERE decides which rows stay.",
    "Python": "A function is a named recipe. Give it some input and call it whenever you want it to repeat that recipe.",
    "Watercolor": "Try the same brushstroke on wet and dry paper. Water lets the paint travel farther.",
    "Public speaking": "Tell listeners your main idea early. Then give one example that shows what you mean.",
    "Spanish": "Practice one greeting and one reply together. Say each line aloud before you add another.",
    "Meal planning": "Start with what you have. Choose two meals that can use some of the same ingredients.",
}

CATALOG = [
    *({**item, "plain": PLAIN_EXPLANATIONS[item["name"]]} for item in SAMPLES),
    *({"name": name, "category": category, "summary": summary} for name, category, summary in ADDITIONAL_SKILLS),
    *(
        {
            "name": name,
            "category": "Technology",
            "summary": SKILL_PLANS[name].objective,
            "project": SKILL_PLANS[name].practical_task,
        }
        for name in TECHNOLOGY_PLANS
    ),
]


def render_learning_hub():
    modes = ("Learn inside SkillForge", "Verified external resources")
    mode = st.segmented_control("Learning mode", modes, default=modes[0])
    if mode == modes[1]:
        st.caption("Explore original provider lessons with their access conditions and last-checked dates.")
        skill = st.selectbox("Skill", sorted({item.skill for item in RESOURCES}))
        language = st.selectbox("Resource language", LANGUAGES)
        render_learning_steps((skill,), language)
        return
    js = "\n".join((ASSETS / name).read_text(encoding="utf-8") for name in ("model.mjs", "views.mjs", "lessons.mjs", "hub.mjs"))
    component = st.components.v2.component(
        "skillforge_learning",
        html='<section class="sf-learning" aria-label="Learning Hub"><p role="status">Loading the learning workspace…</p></section>',
        css=(ASSETS / "hub.css").read_text(encoding="utf-8"),
        js=js,
    )
    component(
        data={
            "catalog": CATALOG,
            "suggestedSkill": st.query_params.get("skill", "")[:70],
            "initialView": st.query_params.get("view", ""),
        },
        key="learning-hub",
    )
