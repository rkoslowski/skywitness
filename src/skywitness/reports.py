"""What people wrote about results that they think are wrong. Only a person reads and acts on it."""

from datetime import UTC, datetime
from typing import Any, Protocol

import psycopg
from psycopg_pool import ConnectionPool

Record = dict[str, Any]


class Reports(Protocol):
    def add(self, run: str, text: str) -> None: ...

    def newest(self) -> list[Record]:
        """Each with its `run`, `text` and the time it was `sent`."""
        ...


class ReportsHere:
    """Gone when the program ends."""

    def __init__(self) -> None:
        self._reports: list[Record] = []

    def add(self, run: str, text: str) -> None:
        self._reports.append({"run": run, "text": text, "sent": datetime.now(UTC).isoformat()})

    def newest(self) -> list[Record]:
        return self._reports[::-1]


class ReportsInDatabase:
    def __init__(self, pool: ConnectionPool[psycopg.Connection[Any]]) -> None:
        self._pool = pool
        with pool.connection() as connection:
            connection.execute(
                """create table if not exists reports (
                    id bigint generated always as identity primary key,
                    run uuid not null,
                    text text not null,
                    sent timestamptz not null default now()
                )"""
            )

    def add(self, run: str, text: str) -> None:
        with self._pool.connection() as connection:
            connection.execute("insert into reports (run, text) values (%s, %s)", (run, text))

    def newest(self) -> list[Record]:
        with self._pool.connection() as connection:
            rows = connection.execute("select run, text, sent from reports order by id desc")
            return [
                {"run": str(row["run"]), "text": row["text"], "sent": row["sent"].isoformat()}
                for row in rows
            ]
