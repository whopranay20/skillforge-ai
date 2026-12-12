"""Read-only occupation profiles and bounded search for the public catalog."""

from __future__ import annotations

import difflib
import json
import re
import sqlite3
import unicodedata
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

PUBLIC_DATA = Path(__file__).resolve().parents[1] / "public_data"
DEFAULT_CATALOG = PUBLIC_DATA / "occupation_catalog.sqlite3"
DATABASE_ID = 0x53464F43
SCHEMA_VERSION = 1


class CatalogError(ValueError):
    pass


def normalize(text: str) -> str:
    value = unicodedata.normalize("NFKD", text.casefold())
    return " ".join(re.findall(r"[^\W_]+", "".join(char for char in value if not unicodedata.combining(char))))


@dataclass(frozen=True)
class OccupationHit:
    key: str
    title: str
    code: str
    source: str
    region: str
    group: str
    matched_alias: str | None = None


@dataclass(frozen=True)
class SearchPage:
    results: tuple[OccupationHit, ...]
    total: int
    page: int
    pages: int
    approximate: bool = False


class OccupationDirectory:
    def __init__(self, path: Path = DEFAULT_CATALOG):
        self.path = path

    def _open(self):
        try:
            connection = sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)
        except sqlite3.Error as exc:
            raise CatalogError("The public occupation index is unavailable. Check the setup instructions.") from exc
        connection.row_factory = sqlite3.Row
        try:
            application_id = connection.execute("PRAGMA application_id").fetchone()[0]
            version = connection.execute("PRAGMA user_version").fetchone()[0]
        except sqlite3.Error as exc:
            connection.close()
            raise CatalogError("The public occupation index cannot be read. Rebuild it using the documented import command.") from exc
        if application_id != DATABASE_ID or version != SCHEMA_VERSION:
            connection.close()
            raise CatalogError("The public occupation index has an unsupported format. Rebuild it using the documented import command.")
        return closing(connection)

    def stats(self) -> dict:
        with self._open() as db:
            sources = [dict(row) for row in db.execute("""
                SELECT source.*, count(occupation.key) AS profiles, count(DISTINCT NULLIF(occupation.group_name, '')) AS groups
                FROM source LEFT JOIN occupation ON occupation.source=source.code GROUP BY source.code ORDER BY source.code
            """)]
            return {
                "sources": sources,
                "profiles": sum(row["profiles"] for row in sources),
                "groups": sum(row["groups"] for row in sources),
                "aliases": db.execute("SELECT count(*) FROM alias").fetchone()[0],
                "distinct_aliases": db.execute("SELECT count(DISTINCT normalized) FROM alias").fetchone()[0],
                "crosswalks": db.execute("SELECT count(*) FROM crosswalk").fetchone()[0],
            }

    def groups(self, source: str | None) -> tuple[str, ...]:
        with self._open() as db:
            return tuple(row[0] for row in db.execute("""
                SELECT DISTINCT group_name FROM occupation WHERE (? IS NULL OR source=?) ORDER BY group_name
            """, (source, source)))

    def profile(self, key: str) -> dict | None:
        with self._open() as db:
            row = db.execute("""
                SELECT o.*, s.name AS source_name, s.region, s.release, s.locale,
                    s.source_url, s.license, s.license_url, s.credit, s.checked_on
                FROM occupation o JOIN source s ON s.code=o.source WHERE o.key=?
            """, (key,)).fetchone()
            if row is None:
                return None
            result = dict(row)
            result.update(json.loads(result.pop("details")))
            result["aliases"] = tuple(item[0] for item in db.execute(
                "SELECT label FROM alias WHERE occupation_key=? ORDER BY label COLLATE NOCASE", (key,),
            ))
            result["crosswalks"] = [dict(item) for item in db.execute("""
                SELECT target_system, target_code, target_title, relationship, source_url
                FROM crosswalk WHERE occupation_key=? ORDER BY target_system, target_code
            """, (key,))]
            related = result.get("related", [])
            result["related"] = [
                dict(found) for related_key in related
                if (found := db.execute("SELECT key, title FROM occupation WHERE key=?", (related_key,)).fetchone())
            ]
            return result

    def search(
        self, query: str = "", *, source: str | None = None, group: str | None = None,
        page: int = 1, page_size: int = 12,
    ) -> SearchPage:
        if not 1 <= page_size <= 50 or page < 1:
            raise ValueError("Use a positive page and a page size from 1 to 50.")
        term = normalize(query[:120])
        pattern = " ".join(f'"{token}"*' for token in term.split()[:12])
        filters = "WHERE (:source IS NULL OR o.source=:source) AND (:group IS NULL OR o.group_name=:group)"
        params = {"query": term, "pattern": pattern, "source": source, "group": group, "limit": page_size}
        from_sql = " FROM occupation o JOIN source s ON s.code=o.source"
        alias_sql = " LEFT JOIN alias a ON a.occupation_key=o.key AND a.normalized=:query"
        with self._open() as db:
            if pattern:
                from_sql += " JOIN occupation_fts f ON f.rowid=o.rowid"
                filters += " AND occupation_fts MATCH :pattern"
            count = db.execute(f"SELECT count(*) {from_sql} {filters}", params).fetchone()[0]
            if pattern and not count and len(term) >= 4:
                return self._near_titles(db, term, source, group, page, page_size)
            pages = max(1, (count + page_size - 1) // page_size)
            page = min(page, pages)
            params["offset"] = (page - 1) * page_size
            relevance = (
                "CASE WHEN o.normalized=:query THEN 0 WHEN a.label IS NOT NULL THEN 1 ELSE 2 END,"
                "bm25(occupation_fts, 8.0, 2.0, 3.0)," if pattern else ""
            )
            rows = db.execute(f"""
                SELECT o.key, o.title, o.code, o.source, s.region, o.group_name, a.label
                {from_sql} {alias_sql} {filters}
                ORDER BY {relevance} o.title COLLATE NOCASE, o.key LIMIT :limit OFFSET :offset
            """, params)
            return SearchPage(tuple(OccupationHit(*row) for row in rows), count, page, pages)

    @staticmethod
    def _near_titles(db, query, source, group, page, page_size):
        prefixes = tuple(dict.fromkeys(word[:2] for word in query.split() if len(word) >= 4))[:4]
        candidates = {}
        for prefix in prefixes:
            upper = prefix + "\U0010ffff"
            rows = db.execute("""
                SELECT o.key, o.title, o.code, o.source, s.region, o.group_name, n.label, n.normalized, o.normalized
                FROM searchable_label n JOIN occupation o ON o.key=n.occupation_key JOIN source s ON s.code=o.source
                WHERE n.normalized>=? AND n.normalized<?
                    AND length(n.normalized) BETWEEN ? AND ?
                    AND (? IS NULL OR o.source=?) AND (? IS NULL OR o.group_name=?)
                ORDER BY n.normalized, n.occupation_key LIMIT 1500
            """, (prefix, upper, max(1, len(query) - 4), len(query) + 4, source, source, group, group))
            for *hit, normalized, canonical in rows:
                similarity = difflib.SequenceMatcher(None, query, normalized).ratio()
                rank = (similarity, normalized == canonical)
                if similarity >= 0.81 and (hit[0] not in candidates or rank > candidates[hit[0]][0]):
                    candidates[hit[0]] = (rank, OccupationHit(*hit))
        results = sorted(candidates.values(), key=lambda item: (
            -item[0][0], -item[0][1], item[1].title.casefold(), item[1].key,
        ))[:60]
        pages = max(1, (len(results) + page_size - 1) // page_size)
        page = min(page, pages)
        offset = (page - 1) * page_size
        return SearchPage(tuple(item[1] for item in results[offset:offset + page_size]),
                          len(results), page, pages, bool(results))
