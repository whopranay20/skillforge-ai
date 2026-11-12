"""Tests for modules/skill_analysis.py.

Run from the project root with either:

    python -m pytest tests -v
    python -m unittest discover -s tests -v

All resume text below is fictional.
"""

import logging
import unittest

from modules.skill_analysis import (
    CAREER_SKILLS,
    CONFIRMED,
    FLAG_HYPOTHETICAL,
    FLAG_NEGATED,
    FLAG_RELATED,
    MAX_EVIDENCE_PER_SKILL,
    MISSING,
    SKILL_CATALOG,
    UNCERTAIN,
    analyze_resume,
    analyze_skills,
    coverage_percent,
)


def status_of(text, skill):
    """Analyze one skill and return its SkillResult."""
    return analyze_skills(text, [skill]).results[0]


class WordBoundaryTests(unittest.TestCase):
    def test_java_does_not_match_javascript(self):
        text = "Built a portfolio site with JavaScript."
        self.assertEqual(status_of(text, "Java").status, MISSING)
        self.assertEqual(status_of(text, "JavaScript").status, CONFIRMED)

    def test_sql_matches_mysql_but_not_nosql(self):
        self.assertEqual(status_of("Used MySQL for a class project", "SQL").status, CONFIRMED)
        self.assertEqual(status_of("Worked with NoSQL stores", "SQL").status, MISSING)

    def test_git_not_matched_inside_other_words(self):
        for text in ("a legit approach", "digital skills", "GitHub profile"):
            with self.subTest(text=text):
                self.assertNotEqual(status_of(text, "Git").status, CONFIRMED)

    def test_github_alone_is_uncertain_related_not_confirmed(self):
        result = status_of("Projects hosted on GitHub", "Git")
        self.assertEqual(result.status, UNCERTAIN)
        self.assertEqual(result.evidence[0].flag, FLAG_RELATED)

    def test_fastapi_does_not_confirm_apis(self):
        self.assertNotEqual(status_of("Built a FastAPI service", "APIs").status, CONFIRMED)

    def test_apis_plural_and_rest_api_match(self):
        self.assertEqual(status_of("Designed APIs for a store", "APIs").status, CONFIRMED)
        self.assertEqual(status_of("Consumed a REST API", "APIs").status, CONFIRMED)

    def test_special_characters_in_terms(self):
        self.assertEqual(status_of("Studied TCP/IP in depth", "Networking").status, CONFIRMED)
        self.assertEqual(status_of("Wrote Node.js scripts", "JavaScript").status, UNCERTAIN)


class CaseAndVariantTests(unittest.TestCase):
    def test_case_variations(self):
        for text in ("PYTHON", "python", "Python", "pYtHoN"):
            with self.subTest(text=text):
                self.assertEqual(status_of(f"Skills: {text}", "Python").status, CONFIRMED)

    def test_python3_variants(self):
        self.assertEqual(status_of("Python3 scripting", "Python").status, CONFIRMED)
        self.assertEqual(status_of("Python 3.11 projects", "Python").status, CONFIRMED)

    def test_hyphen_and_line_break_variants(self):
        self.assertEqual(status_of("machine-learning course", "Machine Learning").status, CONFIRMED)
        self.assertEqual(status_of("Machine\nLearning basics", "Machine Learning").status, CONFIRMED)

    def test_short_abbreviations_are_case_sensitive(self):
        self.assertEqual(status_of("Applied ML to sales data", "Machine Learning").status, CONFIRMED)
        self.assertEqual(status_of("measured in ml of water", "Machine Learning").status, MISSING)
        self.assertEqual(status_of("Wrote JS for the front end", "JavaScript").status, CONFIRMED)
        self.assertEqual(status_of("the js folder", "JavaScript").status, MISSING)

    def test_plain_networking_is_ambiguous(self):
        self.assertEqual(status_of("Attended networking events", "Networking").status, UNCERTAIN)
        self.assertEqual(status_of("Computer Networks coursework", "Networking").status, CONFIRMED)


class DuplicateTests(unittest.TestCase):
    def test_repeated_mentions_give_one_result_and_capped_evidence(self):
        text = "\n".join(f"Line {i}: used Python for task {i}" for i in range(10))
        result = status_of(text, "Python")
        self.assertEqual(result.status, CONFIRMED)
        self.assertEqual(len(result.evidence), MAX_EVIDENCE_PER_SKILL)

    def test_duplicate_skills_in_request_are_collapsed(self):
        analysis = analyze_skills("Python", ["Python", "Python", "SQL"])
        self.assertEqual([r.skill for r in analysis.results], ["Python", "SQL"])

    def test_same_line_mentioned_twice_is_one_evidence_item(self):
        result = status_of("Python, python, PYTHON", "Python")
        self.assertEqual(len(result.evidence), 1)


class NegationAndHypotheticalTests(unittest.TestCase):
    def test_negated_mention_is_uncertain(self):
        result = status_of("I have no experience with Java.", "Java")
        self.assertEqual(result.status, UNCERTAIN)
        self.assertEqual(result.evidence[0].flag, FLAG_NEGATED)
        self.assertIn("negative", result.reason.lower())

    def test_negation_covers_a_list(self):
        result = status_of("No experience with Docker or Java", "Java")
        self.assertEqual(result.status, UNCERTAIN)

    def test_not_only_is_not_treated_as_negation(self):
        text = "Not only Python but also SQL"
        self.assertEqual(status_of(text, "Python").status, CONFIRMED)
        self.assertEqual(status_of(text, "SQL").status, CONFIRMED)

    def test_negation_does_not_leak_across_commas_or_sentences(self):
        self.assertEqual(status_of("Python, no issues, SQL", "SQL").status, CONFIRMED)
        self.assertEqual(status_of("No time off. Used Python daily.", "Python").status, CONFIRMED)

    def test_negation_does_not_leak_across_lines(self):
        self.assertEqual(status_of("No gaps in work\nPython projects", "Python").status, CONFIRMED)

    def test_hypothetical_and_learning_mentions_are_uncertain(self):
        for text in (
            "I want to learn Python",
            "Currently learning Python",
            "Planning to learn Python next year",
            "Interested in Python",
        ):
            with self.subTest(text=text):
                result = status_of(text, "Python")
                self.assertEqual(result.status, UNCERTAIN)
                self.assertEqual(result.evidence[0].flag, FLAG_HYPOTHETICAL)

    def test_machine_learning_phrase_does_not_trigger_learning_cue(self):
        text = "Applied machine learning and Python in a capstone"
        self.assertEqual(status_of(text, "Python").status, CONFIRMED)

    def test_one_clean_mention_outweighs_a_flagged_one(self):
        text = "Built a Python tool.\nI want to learn Python deeper."
        result = status_of(text, "Python")
        self.assertEqual(result.status, CONFIRMED)
        self.assertIsNone(result.evidence[0].flag)


class RelatedTermTests(unittest.TestCase):
    def test_related_only_is_uncertain_with_reason(self):
        result = status_of("Trained a model with scikit-learn", "Machine Learning")
        self.assertEqual(result.status, UNCERTAIN)
        self.assertIn("scikit-learn", result.reason)

    def test_alias_beats_related(self):
        text = "Machine Learning project using scikit-learn"
        self.assertEqual(status_of(text, "Machine Learning").status, CONFIRMED)


class EvidenceTests(unittest.TestCase):
    TEXT = (
        "Jane Sample\n"
        "Skills\n"
        "Python, SQL\n"
        "Projects\n"
        "Built a Pandas dashboard for a fictional shop\n"
    )

    def test_snippet_is_the_resume_line(self):
        result = status_of(self.TEXT, "Pandas")
        self.assertEqual(result.evidence[0].snippet, "Built a Pandas dashboard for a fictional shop")
        self.assertEqual(result.evidence[0].matched_text, "Pandas")

    def test_section_is_reported(self):
        self.assertEqual(status_of(self.TEXT, "Pandas").evidence[0].section, "Projects")
        self.assertEqual(status_of(self.TEXT, "SQL").evidence[0].section, "Skills")

    def test_no_section_when_no_heading_above(self):
        self.assertIsNone(status_of("Python is great", "Python").evidence[0].section)

    def test_long_lines_are_trimmed_around_the_match(self):
        line = ("filler " * 60) + "Python" + (" filler" * 60)
        snippet = status_of(line, "Python").evidence[0].snippet
        self.assertLessEqual(len(snippet), 182)
        self.assertIn("Python", snippet)


class CoverageTests(unittest.TestCase):
    def test_basic_values(self):
        self.assertEqual(coverage_percent(0, 7), 0)
        self.assertEqual(coverage_percent(7, 7), 100)
        self.assertEqual(coverage_percent(3, 7), 43)

    def test_rounds_half_up(self):
        self.assertEqual(coverage_percent(5, 8), 63)
        self.assertEqual(coverage_percent(3, 8), 38)

    def test_zero_total_is_zero(self):
        self.assertEqual(coverage_percent(0, 0), 0)


class EdgeCaseTests(unittest.TestCase):
    def test_empty_and_whitespace_resume(self):
        for text in ("", "   \n\t "):
            with self.subTest(text=repr(text)):
                analysis = analyze_resume(text, "AI / Data Science")
                self.assertEqual(len(analysis.missing), len(CAREER_SKILLS["AI / Data Science"]))
                self.assertEqual(analysis.confirmed, ())

    def test_none_text_is_treated_as_empty(self):
        self.assertEqual(len(analyze_skills(None, ["Python"]).missing), 1)

    def test_unknown_career_raises(self):
        with self.assertRaises(ValueError):
            analyze_resume("Python", "Underwater Basket Weaving")

    def test_unknown_skill_is_matched_by_its_own_name(self):
        self.assertEqual(status_of("Used Docker daily", "Docker").status, CONFIRMED)
        self.assertEqual(status_of("Used Podman daily", "Docker").status, MISSING)

    def test_large_input_completes(self):
        text = ("No experience with things. Worked on Python and SQL.\n" * 4000)
        analysis = analyze_resume(text, "Software Development")
        self.assertEqual(len(analysis.results), len(CAREER_SKILLS["Software Development"]))

    def test_full_resume_every_career(self):
        text = (
            "Skills\nPython, SQL, Pandas, NumPy, Linux, Git, Java, JavaScript\n"
            "Projects\nBuilt REST APIs; studied Data Structures and Algorithms\n"
        )
        analysis = analyze_resume(text, "Software Development")
        self.assertEqual(
            {r.skill for r in analysis.confirmed},
            {"Python", "Java", "JavaScript", "SQL", "Git", "Data Structures", "Algorithms", "APIs"},
        )
        self.assertEqual(analysis.uncertain, ())
        self.assertEqual(analysis.missing, ())


class CatalogIntegrityTests(unittest.TestCase):
    def test_every_career_skill_is_in_the_catalog(self):
        for career, skills in CAREER_SKILLS.items():
            for skill in skills:
                with self.subTest(career=career, skill=skill):
                    self.assertIn(skill, SKILL_CATALOG)

    def test_every_alias_actually_matches_itself(self):
        for skill, definition in SKILL_CATALOG.items():
            for alias in definition.aliases:
                with self.subTest(skill=skill, alias=alias):
                    self.assertEqual(status_of(f"Experience: {alias}.", skill).status, CONFIRMED)


class PrivacyTests(unittest.TestCase):
    def test_analysis_does_not_log_resume_content(self):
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

        analyze_resume("Python ZXQ_PRIVATE_MARKER_55", "AI / Data Science")
        self.assertNotIn("ZXQ_PRIVATE_MARKER_55", " ".join(records))


if __name__ == "__main__":
    unittest.main()