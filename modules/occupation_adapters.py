"""Source adapters for the pinned public occupation releases."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

from modules.occupation_catalog import ESCO
from modules.reference_workbook import worksheets

# 2018 U.S. SOC major groups, used by the O*NET-SOC 2019 taxonomy.
SOC_GROUPS = {
    "11": "Management", "13": "Business and Financial Operations", "15": "Computer and Mathematical",
    "17": "Architecture and Engineering", "19": "Life, Physical, and Social Science",
    "21": "Community and Social Service", "23": "Legal", "25": "Educational Instruction and Library",
    "27": "Arts, Design, Entertainment, Sports, and Media", "29": "Healthcare Practitioners and Technical",
    "31": "Healthcare Support", "33": "Protective Service", "35": "Food Preparation and Serving Related",
    "37": "Building and Grounds Cleaning and Maintenance", "39": "Personal Care and Service",
    "41": "Sales and Related", "43": "Office and Administrative Support", "45": "Farming, Fishing, and Forestry",
    "47": "Construction and Extraction", "49": "Installation, Maintenance, and Repair",
    "51": "Production", "53": "Transportation and Material Moving", "55": "Military Specific",
}


@dataclass
class Record:
    source: str
    code: str
    title: str
    description: str
    group: str
    official_url: str
    aliases: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)
    crosswalks: list[tuple[str, str, str, str, str]] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.source}:{self.code}"


def csv_rows(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames:
            raise ValueError(f"{path.name} contains no header.")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{path.name} contains a malformed row at line {reader.line_num}.")
            yield {key: value.strip() for key, value in row.items()}


def _unique(records: list[Record]) -> dict[str, Record]:
    output = {record.code: record for record in records}
    if len(output) != len(records):
        raise ValueError("Duplicate occupation code within a source release.")
    return output


def import_onet(directory: Path) -> list[Record]:
    records = _unique([
        Record(
            "onet", code, row["Title"], row["Description"], SOC_GROUPS.get(code[:2], ""),
            f"https://www.onetonline.org/link/summary/{code}",
            details={"classification_path": [SOC_GROUPS[code[:2]]] if code[:2] in SOC_GROUPS else []},
        )
        for row in csv_rows(directory / "onet_occupations.csv")
        if (code := row["O*NET-SOC Code"])
    ])
    for row in csv_rows(directory / "onet_titles.csv"):
        record = records[row["O*NET-SOC Code"]]
        record.aliases.extend(label for label in (row["Job Title"], row["Short Title"]) if label)
    for filename, kind in (("onet_essential.csv", "Essential"), ("onet_transferable.csv", "Transferable")):
        for row in csv_rows(directory / filename):
            if row["Scale ID"] != "IM" or row["Recommend Suppress"] == "Y" or not row["Data Value"]:
                continue
            importance = float(row["Data Value"])
            if not 1 <= importance <= 5:
                raise ValueError(f"Unexpected importance value in {filename}.")
            records[row["O*NET-SOC Code"]].details.setdefault("competencies", []).append({
                "source_id": row["Element ID"], "label": row["Element Name"],
                "relationship": kind, "importance": importance, "observation_date": row["Date"],
            })
    for record in records.values():
        if "competencies" in record.details:
            record.details["competencies"].sort(key=lambda item: (-item["importance"], item["label"]))
    for row in csv_rows(directory / "onet_related.csv"):
        if row["Relatedness Tier"].startswith("Primary") and int(row["Index"]) <= 5:
            related_code = row["Related O*NET-SOC Code"]
            if related_code in records:
                record = records[row["O*NET-SOC Code"]]
                record.details.setdefault("related", []).append(f"onet:{related_code}")
    return list(records.values())


def import_noc(directory: Path) -> list[Record]:
    table = list(csv_rows(directory / "noc_structure.csv"))
    codes = {row["Code - NOC 2021 V1.0"]: row["Class title"] for row in table}
    if len(codes) != len(table):
        raise ValueError("Duplicate code in the NOC structure.")
    records = _unique([
        Record(
            "noc", code, row["Class title"], row["Class definition"], codes[code[0]],
            "https://noc.esdc.gc.ca/Structure/NocProfile?code=" + code + "&version=2021.0",
            details={"classification_path": [codes[code[:length]] for length in range(1, 5)]},
        )
        for row in table
        if row["Hierarchical structure"] == "Unit Group" and (code := row["Code - NOC 2021 V1.0"])
    ])
    descriptions = {"Main duties": "activities", "Employment requirements": "qualifications"}
    examples = {"All examples", "Illustrative example(s)", "Inclusion(s)"}
    for row in csv_rows(directory / "noc_elements.csv"):
        code = row["Code - NOC 2021 V1.0"]
        if code not in records:
            continue
        kind = row["Element Type Label English"]
        value = row["Element Description English"]
        if not value:
            continue
        if kind in descriptions:
            records[code].details.setdefault(descriptions[kind], []).append(value)
        elif kind in examples:
            records[code].aliases.append(value)
    return list(records.values())


def _sheet(directory, name, sheet):
    return next(rows for _, rows in worksheets(directory / name, names=frozenset({sheet})))


def _split_items(value: str) -> list[str]:
    return [part.strip() for part in re.split(r"[;\n]", value) if part.strip()]


def import_osca(directory: Path) -> list[Record]:
    groups = {}
    occupation_codes = set()
    for row in _sheet(directory, "osca_structure.xlsx", "Table 5"):
        for index in range(5):
            if len(row) > index + 1 and row[index].isdigit():
                code = row[index]
                if len(code) == 6:
                    occupation_codes.add(code)
                else:
                    groups[code] = row[index + 1]
                break
    profiles = []
    for row in _sheet(directory, "osca_descriptions.xlsx", "Table 1"):
        if not row or not re.fullmatch(r"[0-9]{6}", row[0]):
            continue
        code, name, aliases, description, licence, _, attributes, level, tasks, specialisations, included = (row + [""] * 11)[:11]
        profiles.append(Record(
            "osca", code, name, description, groups[code[0]],
            "https://www.abs.gov.au/statistics/classifications/osca-occupation-standard-classification-australia/2024-version-1-0/data-downloads",
            aliases=_split_items(aliases) + _split_items(specialisations) + _split_items(included),
            details={
                "classification_path": [groups[code[:length]] for length in range(1, 5)],
                "licensing": licence,
                "activities": _split_items(tasks),
                "skill_attributes": _split_items(attributes),
                "source_skill_level": level,
                "specialisations": _split_items(specialisations),
            },
        ))
    indexed = _unique(profiles)
    if set(indexed) != occupation_codes:
        raise ValueError("OSCA descriptions and structure disagree about occupation codes.")
    code = ""
    for row in _sheet(directory, "osca_crosswalk.xlsx", "Table 8"):
        if len(row) < 5:
            continue
        if row[0]:
            code = row[0]
        if code not in indexed or not re.fullmatch(r"[0-9]{4}", row[2]):
            continue
        if row[3] not in {"", "p"}:
            raise ValueError("Unexpected OSCA crosswalk relationship marker.")
        indexed[code].crosswalks.append((
            "ISCO-08", row[2], row[4],
            "Partial (ABS marker p)" if row[3] == "p" else "Published correspondence",
            "https://www.abs.gov.au/statistics/classifications/osca-occupation-standard-classification-australia/2024-version-1-0/data-downloads",
        ))
    return profiles


def import_esco_fixture() -> list[Record]:
    return [
        Record(
            "esco", occupation.uri, occupation.label, "", "", ESCO.source_record(occupation.uri),
            aliases=[occupation.name],
            details={"competencies": [
                {"label": skill.label, "source_id": skill.uri,
                 "local_name": skill.name, "relationship": skill.relationship.title()}
                for skill in occupation.skills
            ]},
        )
        for occupation in ESCO.occupations
    ]


def import_records(directory: Path) -> list[Record]:
    return [*import_onet(directory), *import_noc(directory), *import_osca(directory), *import_esco_fixture()]
