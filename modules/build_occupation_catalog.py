"""Build the public occupation SQLite index from verified, pinned source files."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import URLError
from urllib.request import urlopen

from modules.occupation_adapters import Record, import_records
from modules.occupation_directory import DATABASE_ID, DEFAULT_CATALOG, PUBLIC_DATA, SCHEMA_VERSION, normalize

MANIFEST_PATH = PUBLIC_DATA / "occupation_sources.json"
SCHEMA = """
CREATE TABLE source (
    code TEXT PRIMARY KEY, name TEXT NOT NULL, release TEXT NOT NULL, locale TEXT NOT NULL,
    region TEXT NOT NULL, source_url TEXT NOT NULL, license_url TEXT NOT NULL, credit TEXT NOT NULL,
    license TEXT NOT NULL, checked_on TEXT NOT NULL
);
CREATE TABLE occupation (
    key TEXT PRIMARY KEY, source TEXT NOT NULL REFERENCES source(code), code TEXT NOT NULL,
    title TEXT NOT NULL, normalized TEXT NOT NULL, description TEXT NOT NULL, group_name TEXT NOT NULL,
    official_url TEXT NOT NULL, details TEXT NOT NULL, UNIQUE (source, code)
);
CREATE INDEX occupation_group ON occupation(source, group_name, title);
CREATE TABLE alias (
    occupation_key TEXT NOT NULL REFERENCES occupation(key), normalized TEXT NOT NULL, label TEXT NOT NULL,
    PRIMARY KEY (occupation_key, normalized)
);
CREATE TABLE searchable_label (
    normalized TEXT NOT NULL, occupation_key TEXT NOT NULL REFERENCES occupation(key), label TEXT NOT NULL,
    PRIMARY KEY (normalized, occupation_key)
) WITHOUT ROWID;
CREATE TABLE crosswalk (
    occupation_key TEXT NOT NULL REFERENCES occupation(key), target_system TEXT NOT NULL,
    target_code TEXT NOT NULL, target_title TEXT NOT NULL, relationship TEXT NOT NULL, source_url TEXT NOT NULL,
    PRIMARY KEY (occupation_key, target_system, target_code, relationship)
);
CREATE VIRTUAL TABLE occupation_fts USING fts5(title, aliases, code, tokenize='unicode61 remove_diacritics 2');
"""


def load_manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def _verify(data: bytes, filename: str, asset: dict) -> None:
    if len(data) != asset["size"] or hashlib.sha256(data).hexdigest() != asset["sha256"]:
        raise ValueError(f"{filename} differs from the pinned release. Check the original download and do not import it as this version.")


def prepare_inputs(directory: Path, manifest: dict, *, download: bool = False) -> None:
    if download:
        directory.mkdir(parents=True, exist_ok=True)
    for filename, asset in manifest["inputs"].items():
        path = directory / filename
        if not path.exists():
            if not download:
                raise ValueError(f"Missing {filename}. Supply the pinned source folder or use --download.")
            for attempt in range(2):
                try:
                    with urlopen(asset["url"], timeout=25) as response:
                        data = response.read(asset["size"] + 1)
                    break
                except (TimeoutError, URLError):
                    if attempt:
                        raise
            _verify(data, filename, asset)
            try:
                with path.open("xb") as destination:
                    destination.write(data)
            except FileExistsError:
                if path.stat().st_size != asset["size"]:
                    raise ValueError(f"{filename} changed while downloading.")
        if path.stat().st_size != asset["size"]:
            raise ValueError(f"{filename} differs in size from the pinned release.")
        _verify(path.read_bytes(), filename, asset)


def _insert_records(connection, records: list[Record]) -> None:
    for record in sorted(records, key=lambda item: item.key):
        title_key = normalize(record.title)
        if not title_key or not record.code or not record.official_url.startswith("https://"):
            raise ValueError(f"Invalid public occupation record {record.key!r}.")
        aliases = {}
        for label in record.aliases:
            key = normalize(label)
            if key and key != title_key:
                aliases.setdefault(key, label)
        row = connection.execute("""
            INSERT INTO occupation(key,source,code,title,normalized,description,group_name,official_url,details)
            VALUES(?,?,?,?,?,?,?,?,?)
        """, (
            record.key, record.source, record.code, record.title, title_key, record.description,
            record.group, record.official_url, json.dumps(record.details, ensure_ascii=False, separators=(",", ":")),
        ))
        connection.executemany("INSERT INTO alias VALUES (?, ?, ?)", [
            (record.key, key, label) for key, label in aliases.items()
        ])
        connection.executemany("INSERT INTO searchable_label VALUES (?, ?, ?)", [
            (title_key, record.key, record.title),
            *((key, record.key, label) for key, label in aliases.items()),
        ])
        connection.execute("INSERT INTO occupation_fts(rowid,title,aliases,code) VALUES (?, ?, ?, ?)",
                           (row.lastrowid, title_key, " ".join(aliases), normalize(record.code)))
        connection.executemany("INSERT INTO crosswalk VALUES(?,?,?,?,?,?)", [
            (record.key, *entry) for entry in dict.fromkeys(record.crosswalks)
        ])


def write_catalog(output: Path, records: list[Record], manifest: dict) -> dict[str, int]:
    if not records:
        raise ValueError("The public occupation catalog would be empty.")
    if output.exists():
        try:
            with closing(sqlite3.connect(output.resolve().as_uri() + "?mode=ro", uri=True)) as existing:
                if existing.execute("PRAGMA application_id").fetchone()[0] != DATABASE_ID:
                    raise ValueError("The destination is not a SkillForge public catalog.")
        except sqlite3.Error as exc:
            raise ValueError("The existing destination is not a readable public catalog.") from exc
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(prefix=".occupation-build-", suffix=".sqlite3", dir=output.parent, delete=False) as file:
        staging = Path(file.name)
    try:
        with closing(sqlite3.connect(staging)) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(f"PRAGMA application_id = {DATABASE_ID}")
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            connection.executescript(SCHEMA)
            with connection:
                for key, source in sorted(manifest["sources"].items()):
                    connection.execute("INSERT INTO source VALUES(?,?,?,?,?,?,?,?,?,?)", (
                        key, source["name"], source["release"], source["locale"], source["region"],
                        source["source_url"], source["license_url"], source["credit"], source["license"],
                        manifest["checked_on"],
                    ))
                _insert_records(connection, records)
                connection.execute("INSERT INTO occupation_fts(occupation_fts) VALUES('optimize')")
            if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("SQLite checks failed while building the public catalog.")
            counts = dict(connection.execute("SELECT source, count(*) FROM occupation GROUP BY source"))
        os.replace(staging, output)
    finally:
        staging.unlink(missing_ok=True)
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--download", action="store_true", help="Fetch missing pinned files from official sources.")
    args = parser.parse_args()
    started = time.perf_counter()
    try:
        manifest = load_manifest()
        prepare_inputs(args.source_dir, manifest, download=args.download)
        counts = write_catalog(args.output, import_records(args.source_dir), manifest)
    except (OSError, ValueError, KeyError, StopIteration, sqlite3.Error) as exc:
        print(f"Catalog import failed. {exc}", file=sys.stderr)
        return 1
    print(f"Imported {sum(counts.values()):,} profiles in {time.perf_counter() - started:.2f} seconds.")
    for key, count in counts.items():
        print(f"  {key}: {count:,}")
    print(f"Index size: {args.output.stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
