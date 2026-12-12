"""Illustrative career cards and practice milestones for the local workspace."""

from dataclasses import dataclass

from modules.career_evidence import DEMONSTRATED, PREFERRED, REQUIRED, TRANSFERABLE, UNSPECIFIED, compare_skills
from modules.career_roadmap import CAREER_PATHS, CORE, SKILL_PLANS


@dataclass(frozen=True)
class Career:
    title: str
    summary: str
    responsibilities: str
    entry: str
    skills: tuple[tuple[str, str, str], ...]


def _existing_card(path):
    return Career(
        path.name,
        path.summary,
        path.summary,
        f"Try a work sample such as {path.projects[0].title}. Compare what you enjoyed with a real job description.",
        tuple((item.skill, REQUIRED if item.importance == CORE else PREFERRED, item.reason)
              for item in path.skills),
    )


CAREERS = {title: _existing_card(path) for title, path in CAREER_PATHS.items()}
for item in (
    Career("Operations Coordinator", "Keep recurring work organized across a team.",
           "Coordinate schedules, track handoffs, and improve routine processes.",
           "Document a repeatable workflow from study, work, or volunteering and ask someone to try it.",
           (("Scheduling", REQUIRED, "Coordinate people and deadlines."),
            ("Project coordination", REQUIRED, "Track handoffs and unresolved work."),
            ("Excel", PREFERRED, "Maintain a simple tracker."))),
    Career("Customer Success Associate", "Help people get value from a product or service.",
           "Support onboarding, explain useful next steps, and summarize recurring feedback.",
           "Write an onboarding guide for a familiar tool and test it with someone new.",
           (("Customer service", REQUIRED, "Understand what a person needs from the interaction."),
            ("Communication", REQUIRED, "Explain next steps in clear language."),
            ("Data Analysis", PREFERRED, "Notice patterns in feedback or adoption."))),
    Career("Community Program Assistant", "Support activities for a community or nonprofit.",
           "Coordinate participants, prepare materials, and keep activity records.",
           "Use experience from a student group, family responsibility, or volunteer project as a starting example.",
           (("Event planning", REQUIRED, "Prepare people, resources, and logistics."),
            ("Communication", REQUIRED, "Keep participants informed and welcome."),
            ("Budgeting", PREFERRED, "Compare costs within a simple budget."))),
):
    CAREERS[item.title] = item


def source_competencies(profile: dict) -> list[tuple[str, str, str]]:
    """Turn selected source competencies into inputs for a learning goal."""
    requested = []
    for item in profile.get("competencies", ())[:8]:
        label = item.get("local_name", item["label"])
        priority = UNSPECIFIED
        note = f"{profile['source_name']} lists {item['label']} as {item['relationship'].lower()}."
        if profile["source"] == "esco":
            priority = REQUIRED if item["relationship"] == "Essential" else PREFERRED
        elif importance := item.get("importance"):
            note += f" Source importance is {importance:.2f}/5."
        requested.append((label, priority, note))
    return requested


def discover_roles(records, resume=""):
    interests = " ".join(record.get("interests", "") for record in records if record["kind"] == "preferences").casefold()
    options = []
    for career in CAREERS.values():
        results = compare_skills(list(career.skills), records, resume)
        related = [item.skill for item in results if item.status in (DEMONSTRATED, TRANSFERABLE)]
        interested = any(len(word) > 3 and word in f"{career.title} {career.summary}".casefold()
                         for word in interests.split())
        if related or interested:
            options.append((len(related) + int(interested), career.title, related, interested))
    return sorted(options, key=lambda item: (-item[0], item[1]))


def milestone_suggestions(goal, requirements, existing):
    known = {record.get("skill", "").casefold() for record in existing}
    minutes = max(10, min(120, int(goal.get("minutes", 60)) // 2))
    position = max((record.get("position", 1) for record in existing), default=0)
    created = []
    for item in requirements:
        if not item.skill or item.skill.casefold() in known or item.status == DEMONSTRATED:
            continue
        knowledge = SKILL_PLANS.get(item.skill)
        example = knowledge.practical_task if knowledge else (
            f"Choose a trusted resource for {item.skill}. Try one small exercise and record what you observed."
        )
        adapt = {
            "Reading": "Summarize a reliable reference before trying it.",
            "Examples": "Follow a worked example and explain one decision.",
            "Exercises": "Repeat a small exercise and compare the results.",
            "Projects": "Make a small artifact you could describe in a portfolio.",
        }.get(goal.get("format"), "Keep a short note on what you learned.")
        priority = "Essential" if item.priority == REQUIRED else "Optional" if item.priority == PREFERRED else "Clarify"
        position += 1
        created.append(("task", {
            "title": f"Practice {item.skill}",
            "skill": item.skill,
            "priority": priority,
            "reason": f"{goal['title']} · {item.wording}",
            "practice": f"{example} {adapt}",
            "notes": "",
            "minutes": minutes,
            "position": position,
            "status": "Ready",
            "goal_id": goal["id"],
        }, None))
        known.add(item.skill.casefold())
    return created
