"""Single-person career records in a local SQLite database."""

from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from threading import RLock
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
KINDS = ("experience", "skill", "preferences", "goal", "task", "opportunity",
         "material", "interview", "project", "journal", "occupation", "custom_occupation")


class WorkspaceError(ValueError):
    pass


class Workspace:
    def __init__(self, path: Path | None = None, *, session_only: bool = False):
        data_dir = Path(os.environ.get("SKILLFORGE_DATA_DIR", ROOT / "private_data"))
        self.path = None if session_only else (path if path is not None else data_dir / "career.sqlite3")
        self._session_db = None
        self._session_lock = RLock()

    @contextmanager
    def _open(self, *, write: bool):
        if self.path is None:
            with self._session_lock:
                if self._session_db is None:
                    self._session_db = sqlite3.connect(":memory:", check_same_thread=False)
                yield self._session_db
            return
        if write:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=5)) as connection:
            yield connection

    @contextmanager
    def _connection(self, *, write: bool = False):
        try:
            with self._open(write=write) as connection, connection:
                if write:
                    connection.execute("PRAGMA secure_delete = ON")
                    connection.execute(
                        "CREATE TABLE IF NOT EXISTS records ("
                        "kind TEXT NOT NULL, id TEXT NOT NULL, updated TEXT NOT NULL, body TEXT NOT NULL, "
                        "PRIMARY KEY (kind, id))"
                    )
                yield connection
        except (OSError, sqlite3.Error) as error:
            raise WorkspaceError("The local workspace could not be opened or saved. Check the data folder.") from error

    def records(self, kind: str | None = None) -> list[dict]:
        if self.path is not None and not self.path.exists():
            return []
        with self._connection() as connection:
            table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='records'"
            ).fetchone()
            if not table:
                return []
            if kind is None:
                rows = connection.execute("SELECT kind, id, updated, body FROM records ORDER BY updated DESC, rowid DESC")
            else:
                rows = connection.execute(
                    "SELECT kind, id, updated, body FROM records WHERE kind=? ORDER BY updated DESC, rowid DESC",
                    (kind,),
                )
            try:
                return [dict(json.loads(body), id=key, kind=category, updated=updated)
                        for category, key, updated, body in rows]
            except (TypeError, ValueError) as error:
                raise WorkspaceError("The local workspace contains a record that could not be read.") from error

    def save(self, kind: str, values: dict, record_id: str | None = None) -> str:
        return self.save_many([(kind, values, record_id)])[0]

    def save_many(self, changes: list[tuple[str, dict, str | None]]) -> list[str]:
        prepared = []
        for kind, values, record_id in changes:
            if kind not in KINDS or any(key in values for key in ("id", "kind", "updated")):
                raise WorkspaceError("Unsupported record type or field.")
            if not isinstance(values.get("title"), str) or not values["title"].strip():
                raise WorkspaceError("Enter a title.")
            if any(not isinstance(value, (str, int)) for value in values.values()):
                raise WorkspaceError("Unsupported record value.")
            key = record_id or uuid4().hex
            prepared.append((kind, key, datetime.now().astimezone().isoformat(),
                             json.dumps(values, ensure_ascii=False)))
        if prepared:
            with self._connection(write=True) as connection:
                connection.executemany(
                    "INSERT INTO records(kind,id,updated,body) VALUES (?,?,?,?) "
                    "ON CONFLICT(kind,id) DO UPDATE SET updated=excluded.updated,body=excluded.body",
                    prepared,
                )
        return [row[1] for row in prepared]

    def delete(self, kind: str, record_id: str) -> None:
        if self.path is not None and not self.path.exists():
            return
        with self._connection(write=True) as connection:
            connection.execute("DELETE FROM records WHERE kind=? AND id=?", (kind, record_id))
            if kind == "goal":
                connection.execute(
                    "DELETE FROM records WHERE kind='task' AND json_extract(body, '$.goal_id')=?",
                    (record_id,),
                )

    def reset(self) -> None:
        if self.path is None or self.path.exists():
            with self._connection(write=True) as connection:
                connection.execute("DELETE FROM records")


def csv_report(records: list[dict]) -> str:
    if not records:
        return ""
    fields = list(dict.fromkeys(key for record in records for key in record))
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    for record in records:
        writer.writerow({key: _spreadsheet_value(value) for key, value in record.items()})
    return buffer.getvalue()


def _spreadsheet_value(value):
    if isinstance(value, str) and (
        value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value
