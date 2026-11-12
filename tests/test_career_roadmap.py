"""Tests for modules/career_roadmap.py (Stage 3) and the catalog additions it needs.

Run from the project root with either:

    python -m pytest tests -v
    python -m unittest discover -s tests -v

All resume text below is fictional.
"""

import logging
import unittest

from modules.career_roadmap import (
    CAREER_PATHS,
    CORE,
    GENERIC_READINESS,
    IMPORTANT,
    LEVEL_ORDER,
    MAX_START_HERE,
    PHASE_TITLES,
    PRIORITY_HIGH,
    PRIORITY_LOW,
    PRIORITY_MEDIUM,
    SKILL_PLANS,
    STATUS_HAVE,
    STATUS_MISSING,
    STATUS_USER_CONFIRMED,
    STATUS_VERIFY,
    SUPPORTING,
    CareerPath,
    CareerSkill,
    EmptyResumeError,
    Roadmap,
    RoadmapError,
    RuleBasedRoadmapGenerator,
    UnknownCareerError,
    build_roadmap,
    get_career_path,
    item_progress,
    list_careers,
    roadmap_to_markdown,
    summarize_progress,
)
from modules.skill_analysis import (
    CONFIRMED,
    MISSING,
    SKILL_CATALOG,
    UNCERTAIN,
    AnalysisResult,
    analyze_skills,
)

EXPECTED_CAREERS = (
    "Data Analyst",
    "Data Scientist",
    "Machine Learning Engineer",
    "Python Developer",
    "Full Stack Developer",
    "Cybersecurity Analyst",
)
NO_SKILLS_TEXT = "Enthusiastic student who enjoys teamwork, reading and long walks."
SECRET_MARKER = "ZXQ_PRIVATE_MARKER_77"


def resume_with_all_skills(career):
    """A fictional resume that names every skill of ``career`` once, in plain wording."""
    path = get_career_path(career)
    lines = [f"Used {SKILL_CATALOG[cs.skill].aliases[0]} in a class project" for cs in path.skills]
    return "Projects\n" + "\n".join(lines)


def status_map(roadmap):
    return {item.skill: item.status for item in roadmap.items}


def flattened_order(roadmap):
    return [item.skill for phase in roadmap.phases[:3] for item in phase.items]


def synthetic_path(skills):
    return CareerPath("Test Path", "A synthetic path for tests.", tuple(skills), (), ())


def generate(path, text, confirmed=frozenset()):
    analysis = analyze_skills(text, [cs.skill for cs in path.skills], path.name)
    return RuleBasedRoadmapGenerator().generate(analysis, path, frozenset(confirmed))


# --------------------------------------------------------------------------- #
# Static data
# --------------------------------------------------------------------------- #
class DataIntegrityTests(unittest.TestCase):
    def test_requested_careers_are_present_in_order(self):
        self.assertEqual(list_careers(), EXPECTED_CAREERS)

    def test_every_career_skill_has_a_catalog_entry_and_a_plan(self):
        for name, path in CAREER_PATHS.items():
            for cs in path.skills:
                with self.subTest(career=name, skill=cs.skill):
                    self.assertIn(cs.skill, SKILL_CATALOG)
                    self.assertIn(cs.skill, SKILL_PLANS)

    def test_every_plan_belongs_to_a_catalog_skill(self):
        for skill in SKILL_PLANS:
            with self.subTest(skill=skill):
                self.assertIn(skill, SKILL_CATALOG)

    def test_phases_and_importance_values_are_valid(self):
        for name, path in CAREER_PATHS.items():
            for cs in path.skills:
                with self.subTest(career=name, skill=cs.skill):
                    self.assertIn(cs.phase, (1, 2, 3))
                    self.assertIn(cs.importance, (CORE, IMPORTANT, SUPPORTING))
                    self.assertTrue(cs.reason.strip())

    def test_no_duplicate_skills_within_a_career(self):
        for name, path in CAREER_PATHS.items():
            names = [cs.skill for cs in path.skills]
            with self.subTest(career=name):
                self.assertEqual(len(names), len(set(names)))

    def test_prerequisites_exist_in_the_same_career_and_never_come_later(self):
        for name, path in CAREER_PATHS.items():
            phase_of = {cs.skill: cs.phase for cs in path.skills}
            for cs in path.skills:
                for prereq in cs.prerequisites:
                    with self.subTest(career=name, skill=cs.skill, prereq=prereq):
                        self.assertIn(prereq, phase_of)
                        self.assertLessEqual(phase_of[prereq], cs.phase)

    def test_prerequisites_have_no_cycles(self):
        for name, path in CAREER_PATHS.items():
            graph = {cs.skill: cs.prerequisites for cs in path.skills}

            def visit(skill, trail):
                self.assertNotIn(skill, trail, f"cycle in {name}: {trail + (skill,)}")
                for prereq in graph[skill]:
                    visit(prereq, trail + (skill,))

            for skill in graph:
                visit(skill, ())

    def test_projects_are_valid(self):
        seen_ids = set()
        for name, path in CAREER_PATHS.items():
            skills = {cs.skill for cs in path.skills}
            levels = [p.level for p in path.projects]
            with self.subTest(career=name):
                self.assertEqual(sorted(levels, key=LEVEL_ORDER.get), ["Beginner", "Intermediate", "Advanced"])
            for project in path.projects:
                with self.subTest(career=name, project=project.id):
                    self.assertNotIn(project.id, seen_ids)
                    seen_ids.add(project.id)
                    self.assertTrue(project.deliverables)
                    self.assertTrue(set(project.skills) <= skills)

    def test_every_career_has_interview_topics_and_summary(self):
        for name, path in CAREER_PATHS.items():
            with self.subTest(career=name):
                self.assertGreaterEqual(len(path.interview_topics), 3)
                self.assertTrue(path.summary.strip())

    def test_skill_plans_are_complete(self):
        for skill, plan in SKILL_PLANS.items():
            with self.subTest(skill=skill):
                self.assertTrue(plan.objective.strip())
                self.assertTrue(plan.practical_task.strip())
                self.assertEqual(len(plan.completion_criteria), 3)
                self.assertGreaterEqual(len(plan.activities), 2)
                self.assertTrue(all(c.strip() for c in plan.completion_criteria + plan.activities))

    def test_text_has_no_dollar_signs_which_streamlit_would_render_as_maths(self):
        texts = [t.detail for t in GENERIC_READINESS]
        for path in CAREER_PATHS.values():
            texts += [path.summary, *path.interview_topics]
            texts += [cs.reason for cs in path.skills]
            for p in path.projects:
                texts += [p.title, p.description, *p.deliverables]
        for plan in SKILL_PLANS.values():
            texts += [plan.objective, plan.practical_task, *plan.completion_criteria, *plan.activities]
        for text in texts:
            with self.subTest(text=text[:40]):
                self.assertNotIn("$", text)


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
class InputValidationTests(unittest.TestCase):
    def test_empty_resume_raises_a_helpful_error(self):
        for text in ("", "   ", "\n\t  \n"):
            with self.subTest(text=repr(text)):
                with self.assertRaises(EmptyResumeError) as ctx:
                    build_roadmap(text, "Data Analyst")
                self.assertIn("Resume Upload", str(ctx.exception))

    def test_non_text_resume_is_rejected(self):
        for bad in (None, 123, ["Python"]):
            with self.subTest(bad=bad):
                with self.assertRaises(RoadmapError):
                    build_roadmap(bad, "Data Analyst")

    def test_unknown_career_raises_and_lists_valid_choices(self):
        with self.assertRaises(UnknownCareerError) as ctx:
            build_roadmap("Python", "Underwater Basket Weaver")
        self.assertIn("Data Analyst", str(ctx.exception))

    def test_non_string_career_is_unknown(self):
        for bad in (None, 5, ["Data Analyst"]):
            with self.subTest(bad=bad):
                with self.assertRaises(UnknownCareerError):
                    build_roadmap("Python", bad)

    def test_error_hierarchy_supports_valueerror_handling(self):
        self.assertTrue(issubclass(EmptyResumeError, RoadmapError))
        self.assertTrue(issubclass(UnknownCareerError, RoadmapError))
        self.assertTrue(issubclass(RoadmapError, ValueError))

    def test_career_is_checked_before_resume(self):
        with self.assertRaises(UnknownCareerError):
            build_roadmap("", "Nope")

    def test_junk_in_confirmed_skills_is_ignored(self):
        roadmap = build_roadmap(NO_SKILLS_TEXT, "Data Analyst", confirmed_skills=[None, 5, "Git"])
        self.assertIsInstance(roadmap, Roadmap)


# --------------------------------------------------------------------------- #
# Status, personalisation, coverage
# --------------------------------------------------------------------------- #
class PersonalisationTests(unittest.TestCase):
    TEXT = "Skills\nPython, SQL\nProjects\nBuilt a Pandas dashboard for a fictional shop\n"

    def test_existing_and_missing_skills_are_identified(self):
        statuses = status_map(build_roadmap(self.TEXT, "Data Analyst"))
        self.assertEqual(statuses["Python"], STATUS_HAVE)
        self.assertEqual(statuses["SQL"], STATUS_HAVE)
        self.assertEqual(statuses["Pandas"], STATUS_HAVE)
        self.assertEqual(statuses["Excel"], STATUS_MISSING)

    def test_have_items_carry_evidence_and_missing_items_do_not(self):
        roadmap = build_roadmap(self.TEXT, "Data Analyst")
        by_skill = {i.skill: i for i in roadmap.items}
        self.assertTrue(by_skill["Pandas"].evidence)
        self.assertEqual(by_skill["Excel"].evidence, ())

    def test_have_skills_are_left_out_of_the_learning_phases(self):
        roadmap = build_roadmap(self.TEXT, "Data Analyst")
        planned = set(flattened_order(roadmap))
        self.assertNotIn("Python", planned)
        self.assertIn("Excel", planned)

    def test_coverage_counts_only_present_skills(self):
        roadmap = build_roadmap(self.TEXT, "Data Analyst")
        # Python, SQL, Pandas present out of 9 required -> 33%
        self.assertEqual(len(roadmap.have_items), 3)
        self.assertEqual(roadmap.coverage, 33)

    def test_blank_of_skills_resume_has_everything_missing(self):
        roadmap = build_roadmap(NO_SKILLS_TEXT, "Cybersecurity Analyst")
        self.assertEqual(len(roadmap.missing_items), roadmap.total_skills)
        self.assertEqual(roadmap.coverage, 0)
        self.assertEqual(roadmap.have_items, ())

    def test_related_only_wording_needs_verification(self):
        roadmap = build_roadmap("Projects\nHosted my code on GitHub\n", "Python Developer")
        self.assertEqual(status_map(roadmap)["Git"], STATUS_VERIFY)
        self.assertEqual([i.skill for i in roadmap.verify_items], ["Git"])

    def test_negated_mention_needs_verification(self):
        roadmap = build_roadmap("I have no experience with Docker.", "Python Developer")
        self.assertEqual(status_map(roadmap)["Docker"], STATUS_VERIFY)

    def test_negated_related_wording_creates_no_false_hint(self):
        # "Docker" is only *related* to Model Deployment; a negated mention must not hint at it.
        roadmap = build_roadmap("I have no experience with Docker.", "Machine Learning Engineer")
        statuses = status_map(roadmap)
        self.assertEqual(statuses["Docker"], STATUS_VERIFY)
        self.assertEqual(statuses["Model Deployment"], STATUS_MISSING)

    def test_user_confirmation_moves_verify_to_user_confirmed(self):
        text = "Projects\nHosted my code on GitHub\n"
        before = build_roadmap(text, "Python Developer")
        after = build_roadmap(text, "Python Developer", confirmed_skills=["Git"])
        self.assertEqual(status_map(after)["Git"], STATUS_USER_CONFIRMED)
        self.assertGreater(after.coverage, before.coverage)
        self.assertNotIn("Git", flattened_order(after))
        self.assertIn("Git", [i.skill for i in after.have_items])

    def test_user_cannot_confirm_a_skill_the_resume_never_mentions(self):
        roadmap = build_roadmap(NO_SKILLS_TEXT, "Data Analyst", confirmed_skills=["Excel"])
        self.assertEqual(status_map(roadmap)["Excel"], STATUS_MISSING)

    def test_confirming_an_already_detected_skill_changes_nothing(self):
        plain = build_roadmap("Used Python daily", "Data Analyst")
        confirmed = build_roadmap("Used Python daily", "Data Analyst", confirmed_skills=["Python"])
        self.assertEqual(status_map(plain), status_map(confirmed))

    def test_nothing_missing_gives_an_empty_learning_plan_but_still_a_career_readiness_phase(self):
        for career in list_careers():
            with self.subTest(career=career):
                roadmap = build_roadmap(resume_with_all_skills(career), career)
                self.assertEqual(roadmap.missing_items, ())
                self.assertEqual(roadmap.verify_items, ())
                self.assertEqual(roadmap.needs_work_items, ())
                self.assertEqual(roadmap.coverage, 100)
                self.assertEqual(roadmap.start_here, ())
                self.assertTrue(all(not p.items for p in roadmap.phases[:3]))
                self.assertTrue(roadmap.phases[3].readiness_tasks)
                self.assertEqual(len(roadmap.projects), 3)

    def test_roadmap_always_has_four_named_phases(self):
        roadmap = build_roadmap(NO_SKILLS_TEXT, "Data Scientist")
        self.assertEqual([p.number for p in roadmap.phases], [1, 2, 3, 4])
        self.assertEqual([p.title for p in roadmap.phases], [PHASE_TITLES[n] for n in (1, 2, 3, 4)])

    def test_every_career_builds_for_a_plain_resume(self):
        for career in list_careers():
            with self.subTest(career=career):
                roadmap = build_roadmap(NO_SKILLS_TEXT, career)
                self.assertEqual(roadmap.career, career)
                self.assertEqual(roadmap.generator, RuleBasedRoadmapGenerator.name)


# --------------------------------------------------------------------------- #
# Prioritisation
# --------------------------------------------------------------------------- #
class PriorityTests(unittest.TestCase):
    def setUp(self):
        self.path = synthetic_path([
            CareerSkill("Python", 1, CORE, "r-python"),
            CareerSkill("Statistics", 1, IMPORTANT, "r-stats"),
            CareerSkill("Pandas", 2, IMPORTANT, "r-pandas", ("Python",)),
            CareerSkill("Git", 2, SUPPORTING, "r-git"),
            CareerSkill("SQL", 2, SUPPORTING, "r-sql"),
        ])

    def by_skill(self, roadmap):
        return {i.skill: i for i in roadmap.items}

    def test_score_is_importance_plus_unlock_bonus(self):
        items = self.by_skill(generate(self.path, NO_SKILLS_TEXT))
        self.assertEqual(items["Python"].priority_score, 4)  # core 3 + unlocks Pandas
        self.assertEqual(items["Statistics"].priority_score, 2)
        self.assertEqual(items["Pandas"].priority_score, 2)
        self.assertEqual(items["Git"].priority_score, 1)

    def test_score_maps_to_priority_levels(self):
        items = self.by_skill(generate(self.path, NO_SKILLS_TEXT))
        self.assertEqual(items["Python"].priority, PRIORITY_HIGH)
        self.assertEqual(items["Pandas"].priority, PRIORITY_MEDIUM)
        self.assertEqual(items["Git"].priority, PRIORITY_LOW)

    def test_supporting_skill_that_unlocks_another_becomes_medium(self):
        path = synthetic_path([
            CareerSkill("Git", 1, SUPPORTING, "r-git"),
            CareerSkill("SQL", 2, SUPPORTING, "r-sql", ("Git",)),
        ])
        items = self.by_skill(generate(path, NO_SKILLS_TEXT))
        self.assertEqual(items["Git"].priority, PRIORITY_MEDIUM)
        self.assertEqual(items["SQL"].priority, PRIORITY_LOW)
        self.assertEqual(items["Git"].unlocks, ("SQL",))

    def test_unlock_bonus_disappears_once_the_dependent_skill_is_present(self):
        items = self.by_skill(generate(self.path, "Used Pandas for a class project"))
        self.assertEqual(items["Python"].unlocks, ())
        self.assertEqual(items["Python"].priority_score, 3)

    def test_blocked_by_lists_only_unfinished_prerequisites(self):
        missing_python = self.by_skill(generate(self.path, NO_SKILLS_TEXT))
        self.assertEqual(missing_python["Pandas"].blocked_by, ("Python",))
        has_python = self.by_skill(generate(self.path, "Used Python every day"))
        self.assertEqual(has_python["Pandas"].blocked_by, ())

    def test_every_missing_skill_has_the_full_set_of_guidance(self):
        for career in list_careers():
            roadmap = build_roadmap(NO_SKILLS_TEXT, career)
            for item in roadmap.missing_items:
                with self.subTest(career=career, skill=item.skill):
                    self.assertIn(item.priority, (PRIORITY_HIGH, PRIORITY_MEDIUM, PRIORITY_LOW))
                    self.assertTrue(item.reason.strip())
                    self.assertTrue(item.objective.strip())
                    self.assertTrue(item.practical_task.strip())
                    self.assertEqual(len(item.completion_criteria), len(item.task_ids))
                    self.assertGreaterEqual(len(item.completion_criteria), 1)

    def test_reason_mentions_what_it_unlocks(self):
        items = self.by_skill(generate(self.path, NO_SKILLS_TEXT))
        self.assertIn("Pandas", items["Python"].reason)

    def test_verify_items_explain_why_they_need_confirming(self):
        path = synthetic_path([CareerSkill("Git", 1, SUPPORTING, "r-git")])
        item = generate(path, "Hosted code on GitHub").items[0]
        self.assertEqual(item.status, STATUS_VERIFY)
        self.assertIn("confirm", item.reason.lower())


# --------------------------------------------------------------------------- #
# Ordering and "start here"
# --------------------------------------------------------------------------- #
class OrderingTests(unittest.TestCase):
    def test_order_is_phase_then_score_then_author_order(self):
        path = synthetic_path([
            CareerSkill("Python", 1, CORE, "r"),
            CareerSkill("Statistics", 1, IMPORTANT, "r"),
            CareerSkill("Pandas", 2, IMPORTANT, "r", ("Python",)),
            CareerSkill("Git", 2, SUPPORTING, "r"),
            CareerSkill("SQL", 2, SUPPORTING, "r"),
        ])
        roadmap = generate(path, NO_SKILLS_TEXT)
        self.assertEqual(flattened_order(roadmap), ["Python", "Statistics", "Pandas", "Git", "SQL"])

    def test_a_prerequisite_comes_first_even_when_it_scores_lower(self):
        path = synthetic_path([
            CareerSkill("SQL", 1, SUPPORTING, "r"),
            CareerSkill("Pandas", 1, CORE, "r", ("SQL",)),
        ])
        roadmap = generate(path, NO_SKILLS_TEXT)
        self.assertEqual(flattened_order(roadmap), ["SQL", "Pandas"])

    def test_prerequisites_precede_dependents_in_every_real_career(self):
        for career in list_careers():
            roadmap = build_roadmap(NO_SKILLS_TEXT, career)
            order = flattened_order(roadmap)
            for item in roadmap.items:
                for prereq in item.prerequisites:
                    with self.subTest(career=career, skill=item.skill, prereq=prereq):
                        self.assertLess(order.index(prereq), order.index(item.skill))

    def test_each_item_appears_once_in_its_own_phase(self):
        for career in list_careers():
            roadmap = build_roadmap(NO_SKILLS_TEXT, career)
            order = flattened_order(roadmap)
            with self.subTest(career=career):
                self.assertEqual(len(order), len(set(order)))
                self.assertEqual(len(order), len(roadmap.needs_work_items))
            for phase in roadmap.phases[:3]:
                self.assertTrue(all(i.phase == phase.number for i in phase.items))

    def test_start_here_is_short_unblocked_and_in_learning_order(self):
        for career in list_careers():
            roadmap = build_roadmap(NO_SKILLS_TEXT, career)
            with self.subTest(career=career):
                self.assertLessEqual(len(roadmap.start_here), MAX_START_HERE)
                self.assertTrue(roadmap.start_here)
                self.assertTrue(all(not i.blocked_by for i in roadmap.start_here))
                order = flattened_order(roadmap)
                positions = [order.index(i.skill) for i in roadmap.start_here]
                self.assertEqual(positions, sorted(positions))

    def test_start_here_skips_skills_that_are_already_present(self):
        roadmap = build_roadmap("Skills\nExcel, SQL, Statistics\n", "Data Analyst")
        self.assertNotIn("Excel", [i.skill for i in roadmap.start_here])


# --------------------------------------------------------------------------- #
# Projects
# --------------------------------------------------------------------------- #
class ProjectRecommendationTests(unittest.TestCase):
    def test_projects_are_listed_beginner_to_advanced(self):
        for career in list_careers():
            roadmap = build_roadmap(NO_SKILLS_TEXT, career)
            levels = [LEVEL_ORDER[p.project.level] for p in roadmap.projects]
            with self.subTest(career=career):
                self.assertEqual(levels, sorted(levels))

    def test_gap_and_owned_skills_partition_the_project_skills(self):
        roadmap = build_roadmap("Skills\nExcel\n", "Data Analyst")
        first = roadmap.projects[0]
        self.assertEqual(first.project.id, "da-sales-workbook")
        self.assertEqual(first.owned_skills, ("Excel",))
        self.assertEqual(set(first.gap_skills), {"Data Cleaning", "Data Visualization"})
        self.assertEqual(set(first.gap_skills) | set(first.owned_skills), set(first.project.skills))

    def test_suggested_first_project_is_the_earliest_one_that_closes_a_gap(self):
        roadmap = build_roadmap("Skills\nExcel, Data Cleaning, Data Visualization\n", "Data Analyst")
        self.assertEqual(roadmap.suggested_first_project.project.id, "da-sql-questions")

    def test_no_gaps_means_no_suggested_first_project_but_projects_remain(self):
        roadmap = build_roadmap(resume_with_all_skills("Data Analyst"), "Data Analyst")
        self.assertIsNone(roadmap.suggested_first_project)
        self.assertEqual(len(roadmap.projects), 3)
        self.assertTrue(all(p.gap_skills == () for p in roadmap.projects))

    def test_project_task_ids_are_unique(self):
        roadmap = build_roadmap(NO_SKILLS_TEXT, "Full Stack Developer")
        ids = [p.task_id for p in roadmap.projects]
        self.assertEqual(len(ids), len(set(ids)))


# --------------------------------------------------------------------------- #
# Phase 4: career readiness
# --------------------------------------------------------------------------- #
class CareerReadinessTests(unittest.TestCase):
    def tasks(self, text, career="Python Developer", confirmed=()):
        roadmap = build_roadmap(text, career, confirmed_skills=confirmed)
        return {t.key: t for t in roadmap.phases[3].readiness_tasks}, roadmap

    def test_covers_resume_portfolio_interview_and_applications(self):
        _, roadmap = self.tasks(NO_SKILLS_TEXT)
        groups = {t.group for t in roadmap.phases[3].readiness_tasks}
        self.assertEqual(
            groups,
            {"Resume improvements", "GitHub and portfolio", "Interview preparation", "Job applications"},
        )

    def test_career_specific_interview_topics_are_included(self):
        for career in list_careers():
            tasks, _ = self.tasks(NO_SKILLS_TEXT, career)
            titles = " ".join(t.title for t in tasks.values())
            for topic in get_career_path(career).interview_topics:
                with self.subTest(career=career, topic=topic[:30]):
                    self.assertIn(topic, titles)

    def test_task_ids_are_unique(self):
        _, roadmap = self.tasks("Skills\nPython, SQL\n")
        ids = [t.task_id for t in roadmap.phases[3].readiness_tasks]
        self.assertEqual(len(ids), len(set(ids)))

    def test_skills_only_in_a_skills_list_get_a_personalised_nudge(self):
        tasks, _ = self.tasks("Skills\nPython, SQL\n")
        task = tasks["skills-in-context"]
        self.assertEqual(task.title, "Show your listed skills in action")
        self.assertIn("Python", task.detail)
        self.assertIn("SQL", task.detail)

    def test_skills_shown_in_projects_do_not_trigger_the_nudge(self):
        tasks, _ = self.tasks("Projects\nBuilt a tool in Python\n")
        self.assertEqual(tasks["skills-in-context"].title, "Show skills in context, not just in a list")

    def test_missing_projects_heading_is_called_out(self):
        tasks, _ = self.tasks("Skills\nPython, SQL\n")
        self.assertIn("None of the skills detected", tasks["projects-section"].detail)

    def test_existing_projects_section_removes_that_warning(self):
        tasks, _ = self.tasks("Projects\nBuilt a tool in Python\n")
        self.assertNotIn("None of the skills detected", tasks["projects-section"].detail)

    def test_unconfirmed_uncertain_skills_get_a_verify_task_that_disappears_when_confirmed(self):
        text = "Projects\nHosted my code on GitHub\n"
        tasks, _ = self.tasks(text)
        self.assertIn("verify:Git", tasks)
        tasks_after, _ = self.tasks(text, confirmed=["Git"])
        self.assertNotIn("verify:Git", tasks_after)

    def test_resume_improvement_tasks_come_first(self):
        _, roadmap = self.tasks("Projects\nHosted my code on GitHub\n")
        self.assertEqual(roadmap.phases[3].readiness_tasks[0].group, "Resume improvements")


# --------------------------------------------------------------------------- #
# Progress tracking
# --------------------------------------------------------------------------- #
class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.roadmap = build_roadmap("Skills\nPython, SQL\n", "Data Analyst")
        self.excel = next(i for i in self.roadmap.items if i.skill == "Excel")

    def phase_ids(self):
        return {p.number: set(p.task_ids) for p in self.roadmap.phases}

    def test_nothing_completed(self):
        progress = summarize_progress(self.roadmap, [])
        self.assertEqual(progress.done, 0)
        self.assertEqual(progress.percent, 0)
        self.assertGreater(progress.total, 0)

    def test_totals_equal_criteria_plus_readiness_tasks(self):
        expected = sum(len(i.task_ids) for i in self.roadmap.needs_work_items)
        expected += len(self.roadmap.phases[3].readiness_tasks)
        self.assertEqual(summarize_progress(self.roadmap, []).total, expected)

    def test_counts_completed_criteria_per_item_and_phase(self):
        done = set(self.excel.task_ids[:2])
        self.assertEqual(item_progress(self.excel, done), (2, 3))
        progress = summarize_progress(self.roadmap, done)
        self.assertEqual(progress.done, 2)
        self.assertEqual(progress.phases[0].done, 2)
        self.assertEqual(progress.phases[1].done, 0)

    def test_completing_everything_reaches_one_hundred_percent(self):
        ids = set().union(*self.phase_ids().values())
        progress = summarize_progress(self.roadmap, ids)
        self.assertEqual(progress.percent, 100)
        self.assertEqual(progress.done, progress.total)
        self.assertTrue(all(p.percent == 100 for p in progress.phases if p.total))

    def test_unknown_ids_are_ignored(self):
        progress = summarize_progress(self.roadmap, ["skill:Nonexistent:0", "ready:nope", "junk"])
        self.assertEqual(progress.done, 0)

    def test_progress_for_skills_that_are_now_present_cannot_inflate_the_total(self):
        stale = ["skill:Python:0", "skill:Python:1", "skill:Python:2"]  # Python is already "have"
        self.assertEqual(summarize_progress(self.roadmap, stale).done, 0)

    def test_a_phase_with_no_work_has_no_percentage(self):
        roadmap = build_roadmap(resume_with_all_skills("Data Analyst"), "Data Analyst")
        progress = summarize_progress(roadmap, [])
        self.assertIsNone(progress.phases[0].percent)
        self.assertEqual(progress.phases[0].total, 0)
        self.assertGreater(progress.phases[3].total, 0)

    def test_projects_are_counted_separately(self):
        first = self.roadmap.projects[0]
        progress = summarize_progress(self.roadmap, [first.task_id])
        self.assertEqual((progress.projects_done, progress.projects_total), (1, 3))
        self.assertEqual(progress.done, 0)

    def test_percentages_round_half_up(self):
        progress = summarize_progress(self.roadmap, self.excel.task_ids[:1])
        self.assertEqual(progress.percent, int(100 * 1 / progress.total + 0.5))

    def test_all_task_ids_are_unique(self):
        for career in list_careers():
            roadmap = build_roadmap(NO_SKILLS_TEXT, career)
            ids = [tid for phase in roadmap.phases for tid in phase.task_ids]
            with self.subTest(career=career):
                self.assertEqual(len(ids), len(set(ids)))


# --------------------------------------------------------------------------- #
# Export
# --------------------------------------------------------------------------- #
class ExportTests(unittest.TestCase):
    def test_markdown_contains_the_structure_and_disclaimer(self):
        roadmap = build_roadmap("Skills\nPython\n", "Data Analyst")
        text = roadmap_to_markdown(roadmap)
        self.assertTrue(text.startswith("# SkillForge AI Career Roadmap: Data Analyst"))
        for heading in ("## Summary", "## Start here", "## Phase 1: Foundation", "## Phase 4: Career Readiness", "## Project ideas"):
            self.assertIn(heading, text)
        self.assertIn("not a hiring probability", text)
        self.assertIn("no learning durations", text)
        self.assertTrue(text.endswith("\n"))

    def test_checkbox_state_reflects_progress(self):
        roadmap = build_roadmap("Skills\nPython\n", "Data Analyst")
        excel = next(i for i in roadmap.items if i.skill == "Excel")
        project = roadmap.projects[0]
        text = roadmap_to_markdown(roadmap, [excel.task_ids[0], project.task_id])
        self.assertEqual(text.count("[x]"), 2)
        self.assertIn(f"- [x] {excel.completion_criteria[0]}", text)
        self.assertIn(f"- [ ] {excel.completion_criteria[1]}", text)
        self.assertIn("- [x] Built", text)

    def test_export_never_contains_resume_text(self):
        resume = f"Skills\nPython\nProjects\nBuilt a Pandas tool {SECRET_MARKER} for a fictional shop\n"
        roadmap = build_roadmap(resume, "Data Analyst")
        self.assertTrue(any(SECRET_MARKER in e.snippet for i in roadmap.items for e in i.evidence))
        self.assertNotIn(SECRET_MARKER, roadmap_to_markdown(roadmap))

    def test_empty_phases_say_so(self):
        roadmap = build_roadmap(resume_with_all_skills("Data Analyst"), "Data Analyst")
        self.assertIn("Nothing needed in this phase", roadmap_to_markdown(roadmap))

    def test_every_career_exports(self):
        for career in list_careers():
            with self.subTest(career=career):
                text = roadmap_to_markdown(build_roadmap(NO_SKILLS_TEXT, career))
                self.assertIn(career, text)
                self.assertNotIn("$", text)


# --------------------------------------------------------------------------- #
# Architecture: pluggable generator
# --------------------------------------------------------------------------- #
class GeneratorPluggabilityTests(unittest.TestCase):
    def test_a_custom_generator_can_replace_the_rule_based_one(self):
        class RecordingGenerator:
            name = "Recording test generator"

            def __init__(self):
                self.calls = []

            def generate(self, analysis, path, confirmed_skills):
                self.calls.append((analysis, path, confirmed_skills))
                return RuleBasedRoadmapGenerator().generate(analysis, path, confirmed_skills)

        generator = RecordingGenerator()
        roadmap = build_roadmap("Skills\nPython\n", "Data Analyst", ["Git"], generator=generator)
        self.assertEqual(len(generator.calls), 1)
        analysis, path, confirmed = generator.calls[0]
        self.assertIsInstance(analysis, AnalysisResult)
        self.assertEqual(path.name, "Data Analyst")
        self.assertEqual(confirmed, frozenset({"Git"}))
        self.assertIsInstance(roadmap, Roadmap)

    def test_generator_receives_the_analysis_not_the_full_resume_text(self):
        seen = []

        class Spy:
            name = "Spy"

            def generate(self, analysis, path, confirmed_skills):
                seen.append(analysis)
                return RuleBasedRoadmapGenerator().generate(analysis, path, confirmed_skills)

        resume = "Skills\nPython\n" + ("Filler sentence about nothing in particular. " * 20)
        build_roadmap(resume, "Data Analyst", generator=Spy())
        self.assertNotIn("Filler sentence", repr(seen[0]))


# --------------------------------------------------------------------------- #
# Catalog additions made for the roadmap, and the related-term fix
# --------------------------------------------------------------------------- #
class CatalogAdditionTests(unittest.TestCase):
    def status(self, text, skill):
        return analyze_skills(text, [skill]).results[0].status

    def test_new_skills_are_detected_from_natural_wording(self):
        cases = {
            "Excel": "Built pivot tables in Microsoft Excel",
            "Data Cleaning": "Did data pre-processing on survey results",
            "Deep Learning": "Studied deep learning with a small project",
            "Model Evaluation": "Used cross-validation to compare models",
            "Docker": "Wrote a Dockerfile for the project",
            "HTML & CSS": "Styled pages with HTML and CSS",
            "React": "Built a small app with React",
            "Backend Development": "Created a Flask web service",
            "Testing": "Wrote unit testing with pytest",
            "Object-Oriented Programming": "Applied OOP principles in Java",
            "Cryptography": "Studied encryption basics",
            "Web Security": "Fixed an XSS issue in a practice app",
            "Security Monitoring": "Built SIEM dashboards in a lab",
        }
        for skill, text in cases.items():
            with self.subTest(skill=skill):
                self.assertEqual(self.status(text, skill), CONFIRMED)

    def test_ordinary_words_are_not_mistaken_for_skills(self):
        self.assertEqual(self.status("Learned to react calmly to feedback", "React"), MISSING)
        self.assertEqual(self.status("the oop idea", "Object-Oriented Programming"), MISSING)
        self.assertEqual(self.status("an xss payload", "Web Security"), MISSING)

    def test_related_only_wording_for_new_skills_is_uncertain(self):
        self.assertEqual(self.status("Used Kubernetes at work", "Docker"), UNCERTAIN)
        self.assertEqual(self.status("Trained a model in PyTorch", "Deep Learning"), UNCERTAIN)
        self.assertEqual(self.status("Used Bootstrap for layout", "HTML & CSS"), UNCERTAIN)

    def test_negated_and_learning_related_wording_no_longer_counts_as_a_hint(self):
        self.assertEqual(self.status("No experience with Docker", "Model Deployment"), MISSING)
        self.assertEqual(self.status("I want to learn scikit-learn", "Machine Learning"), MISSING)

    def test_plain_related_wording_still_counts_as_a_hint(self):
        self.assertEqual(self.status("Trained a model with scikit-learn", "Machine Learning"), UNCERTAIN)

    def test_original_catalog_entries_are_unchanged(self):
        for skill in ("Python", "SQL", "Machine Learning", "Git", "APIs", "JavaScript", "Java"):
            self.assertIn(skill, SKILL_CATALOG)
        self.assertEqual(self.status("Built things with JavaScript", "Java"), MISSING)


# --------------------------------------------------------------------------- #
# Privacy
# --------------------------------------------------------------------------- #
class PrivacyTests(unittest.TestCase):
    def test_building_a_roadmap_does_not_log_resume_content(self):
        records = []

        class Collector(logging.Handler):
            def emit(self, record):
                records.append(record.getMessage())

        root = logging.getLogger()
        handler = Collector(level=logging.DEBUG)
        previous = root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        self.addCleanup(lambda: (root.removeHandler(handler), root.setLevel(previous)))

        roadmap = build_roadmap(f"Skills\nPython {SECRET_MARKER}\n", "Data Analyst")
        roadmap_to_markdown(roadmap)
        self.assertNotIn(SECRET_MARKER, " ".join(records))


if __name__ == "__main__":
    unittest.main()