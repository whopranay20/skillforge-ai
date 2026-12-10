"""Offline learning links, work samples, and limited licensing signposts."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from modules.career_roadmap import SKILL_PLANS
from modules.occupation_catalog import SAMPLE_DIR

NO_COURSE = "No verified course yet."


@dataclass(frozen=True)
class Resource:
    skill: str
    title: str
    provider: str
    url: str
    language: str
    level: str
    kind: str
    access: str
    checked_on: str
    access_source: str

    @property
    def verified(self) -> bool:
        try:
            date.fromisoformat(self.checked_on)
            links = tuple(urlsplit(url) for url in (self.url, self.access_source))
            https_links = all(link.scheme == "https" and link.hostname and not link.username for link in links)
        except (TypeError, ValueError):
            return False
        return bool(https_links and self.title and self.provider and self.language and self.level and self.access)


def load_resources(path: Path) -> tuple[Resource, ...]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    resources = (Resource(**{"url": "", "checked_on": "", "access_source": "", **row}) for row in rows)
    return tuple(resource for resource in resources if resource.verified)


RESOURCES = load_resources(SAMPLE_DIR / "verified_learning.json")
LANGUAGES = ("English", "Spanish")
COUNTRIES = ("United Kingdom", "United States", "India", "Canada", "Australia", "Spain")


def resources_for(skill: str, language: str) -> tuple[Resource, ...]:
    return tuple(item for item in RESOURCES if item.skill == skill and item.language.casefold() == language.casefold())


@dataclass(frozen=True)
class Practice:
    title: str
    deliverable: str


PRACTICE = {
    "Power BI": Practice(
        "Build a Power BI dashboard",
        "An interactive dashboard with three KPIs for sales. Track total sales, order count, "
        "and average order value. Add a regional drill-down and a short note explaining "
        "the data and measures.",
    ),
    "Tableau": Practice(
        "Build a Tableau dashboard",
        "A workbook with a regional sales chart, a date filter, and a short explanation of one finding.",
    ),
    "Product selection guidance": Practice(
        "Compare products in a customer role-play",
        "Use three fictional product cards. Ask about the customer's budget and use case, recommend "
        "one product, and hand in a one-page comparison with the trade-off you explained.",
    ),
    "Identify customer needs": Practice(
        "Run a customer discovery role-play",
        "Write five open-ended questions. Role-play with a partner and share an anonymized summary "
        "of the customer's goal, limits, and follow-up question.",
    ),
    "Operate cash register": Practice(
        "Reconcile a simulated till",
        "Use a spreadsheet and fictional receipts to record three sales and a refund. "
        "Share the transaction log, closing balance, and an explanation of any discrepancy.",
    ),
    "Adobe Illustrator": Practice(
        "Create a three-icon vector set",
        "Build three editable Illustrator icons for a fictional event. Share the source and SVG exports "
        "with a short note on consistent stroke, alignment, and scale.",
    ),
    "Graphic design": Practice(
        "Design a community event poster",
        "Make a print and a square social version. Share the exports and annotate three "
        "decisions about layout, hierarchy, or contrast.",
    ),
    "Follow a brief": Practice(
        "Turn a brief into a design checklist",
        "Write a short fictional client brief, sketch two concepts, and submit one design with "
        "an annotated checklist linking design decisions to the brief.",
    ),
    "Design prototypes": Practice(
        "Compare two prototype layouts",
        "Sketch two layouts for a fictional event page, have a peer find the date and booking action, "
        "and share annotated before-and-after frames.",
    ),
    "Query languages": Practice(
        "Write and explain a set of data queries",
        "Submit four queries on fictional orders covering filtering, grouping, joins, and nulls, "
        "with expected results and a validation note.",
    ),
    "Data cleansing": Practice(
        "Clean a small public dataset",
        "Share the original and cleaned files, a reproducible set of transformations, "
        "and simple checks for duplicates, invalid dates, and missing values.",
    ),
    "Data visualisation software": Practice(
        "Make a chart that answers a question",
        "Share a chart built from public data, its editable source, and a paragraph explaining "
        "one conclusion and one limit of the data.",
    ),
    "Report analysis results": Practice(
        "Write a short analysis memo",
        "Use fictional sales data to make a one-page memo with a chart, a finding, and a data caveat.",
    ),
}


def practice_for(skill: str) -> Practice | None:
    if skill in PRACTICE:
        return PRACTICE[skill]
    if skill in SKILL_PLANS:
        return Practice(f"Make a portfolio project using {skill}", SKILL_PLANS[skill].practical_task)
    return None


LICENSE_CUE = re.compile(
    r"\b(?:licen[cs]ure|professional registration|licen[cs]e to practi[cs]e|"
    r"(?:active|current|valid|professional|state|occupational) (?:licen[cs]e|registration)|"
    r"registered (?:nurse|midwife|pharmacist|architect)|medical doctor|"
    r"licensed (?:nurse|midwife|pharmacist|electrician|attorney|architect|therapist)|"
    r"bar admission|nmc registration|board registration)\b", re.I
)
NURSING = re.compile(r"\b(?:registered nurse|registered midwife|nmc registration|staff nurse)\b", re.I)
UK = {"united kingdom", "uk", "great britain", "england", "scotland", "wales", "northern ireland"}


@dataclass(frozen=True)
class LicensingCheck:
    regulator: str | None = None
    url: str | None = None
    checked_on: str | None = None


def licensing_check(posting: str, country: str | None) -> LicensingCheck | None:
    nursing = NURSING.search(posting)
    if not nursing and not LICENSE_CUE.search(posting):
        return None
    if nursing and (country or "").strip().casefold() in UK:
        return LicensingCheck(
            "Nursing and Midwifery Council", "https://www.nmc.org.uk/registration/", "2026-12-11",
        )
    return LicensingCheck()
