"""Versioned, local subset of the European Commission's ESCO classification."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_data"


@dataclass(frozen=True)
class OccupationSkill:
    name: str
    label: str
    uri: str
    relationship: str
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class Occupation:
    name: str
    label: str
    uri: str
    skills: tuple[OccupationSkill, ...]


@dataclass(frozen=True)
class OccupationCatalog:
    release: str
    locale: str
    attribution: str
    source_url: str
    reuse_url: str
    occupations: tuple[Occupation, ...]

    def source_record(self, uri: str, concept: str = "occupation") -> str:
        params = urlencode({"uri": uri, "language": self.locale, "selectedVersion": self.release})
        return f"https://ec.europa.eu/esco/api/resource/{concept}?{params}"


def load_occupation_catalog(path: Path) -> OccupationCatalog:
    data = json.loads(path.read_text(encoding="utf-8"))
    occupations = []
    for row in data.pop("occupations"):
        skills = tuple(
            OccupationSkill(**{**item, "aliases": tuple(item["aliases"])})
            for item in row["skills"]
        )
        occupations.append(Occupation(**{**row, "skills": skills}))
    return OccupationCatalog(**data, occupations=tuple(occupations))


ESCO = load_occupation_catalog(SAMPLE_DIR / "esco_v1.2.0_en.json")
OCCUPATIONS = {occupation.name: occupation for occupation in ESCO.occupations}
ESCO_SKILLS = {skill.name: skill for occupation in ESCO.occupations for skill in occupation.skills}
DEMO_FILES = {
    "Data Analyst": ("resume.txt", "bi_internship.txt"),
    "Sales Associate": ("sales_associate_resume.txt", "sales_associate_job.txt"),
    "Graphic Designer": ("graphic_designer_resume.txt", "graphic_designer_job.txt"),
}


def demo_text(occupation: str) -> tuple[str, str]:
    resume, posting = DEMO_FILES[occupation]
    return (
        (SAMPLE_DIR / resume).read_text(encoding="utf-8"),
        (SAMPLE_DIR / posting).read_text(encoding="utf-8"),
    )
