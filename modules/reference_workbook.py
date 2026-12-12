"""Read simple tables from public statistical agency XLSX downloads."""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from xml.etree import ElementTree
from zipfile import ZipFile

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PACKAGE_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
MAX_WORKBOOK_BYTES = 32 * 1024 * 1024


def _column_index(reference: str) -> int:
    index = 0
    for letter in re.match(r"[A-Z]+", reference).group():
        index = index * 26 + ord(letter) - ord("A") + 1
    return index - 1


def worksheets(path, *, names: frozenset[str] | None = None):
    with ZipFile(path) as book:
        if sum(file.file_size for file in book.infolist()) > MAX_WORKBOOK_BYTES:
            raise ValueError("Workbook exceeds the permitted uncompressed size.")
        workbook = ElementTree.fromstring(book.read("xl/workbook.xml"))
        relationships = ElementTree.fromstring(book.read("xl/_rels/workbook.xml.rels"))
        targets = {
            item.attrib["Id"]: item.attrib["Target"]
            for item in relationships.findall(f"{PACKAGE_REL}Relationship")
            if item.attrib.get("TargetMode") != "External"
        }
        shared = []
        if "xl/sharedStrings.xml" in book.namelist():
            shared_tree = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
            shared = ["".join(text.text or "" for text in item.iter(f"{MAIN}t")) for item in shared_tree]
        for sheet in workbook.iter(f"{MAIN}sheet"):
            name = sheet.attrib["name"]
            if names is not None and name not in names:
                continue
            target = targets[sheet.attrib[f"{REL}id"]]
            file = target.lstrip("/") if target.startswith("/") else str(PurePosixPath("xl") / target)
            rows = []
            with book.open(file) as stream:
                for _, element in ElementTree.iterparse(stream, events=("end",)):
                    if element.tag != f"{MAIN}row":
                        continue
                    values = []
                    for cell in element.findall(f"{MAIN}c"):
                        idx = _column_index(cell.attrib["r"])
                        if idx > 255:
                            raise ValueError("Workbook table contains more than 256 columns.")
                        values.extend([""] * (idx + 1 - len(values)))
                        raw = cell.findtext(f"{MAIN}v", default="")
                        kind = cell.attrib.get("t")
                        if kind == "s":
                            raw = shared[int(raw)]
                        elif kind == "inlineStr":
                            raw = "".join(text.text or "" for text in cell.iter(f"{MAIN}t"))
                        values[idx] = raw.strip()
                    rows.append(values)
                    element.clear()
            yield name, rows
