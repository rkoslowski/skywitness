"""Put the steps in order, stop for the user, and save the progress. The only LangGraph file."""

import operator
import os
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import asdict
from datetime import date
from threading import Lock
from typing import Annotated, Any, Protocol, TypedDict

import psycopg
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from skywitness import pipeline, progress
from skywitness.claims.checkability import LAKE_KINDS
from skywitness.claims.places import (
    MAX_PLACE_KM,
    MAX_REGION_KM,
    PlaceUnclear,
    find_places,
    named_place,
)
from skywitness.reports import Reports, ReportsHere, ReportsInDatabase

Record = dict[str, Any]
DEFAULT_DATABASE = "postgresql://skywitness@127.0.0.1:5433/skywitness"
DATABASE_WAIT_S = 10


class State(TypedDict):
    """Fills up from top to bottom. Use `get` for what may be missing."""

    run: str
    text: str
    claim: Record
    places: list[Record]
    region: bool  # the claim names something too large to check as a whole
    named: Record | None  # the best match for the name in the claim, whatever its size
    searched: bool  # the places come from a name that the user typed, not from the claim
    problem: str | None  # why the last answer of the user could not be used
    place: Record
    measurement: Record
    verdict: Record
    explanation: Record
    stop: Record
    model_calls: Annotated[list[Record], operator.add]


def _read(state: State) -> Record:
    return pipeline.read_claim(state["text"], date.today())


def _locate(state: State) -> Record:
    name = state["claim"]["place"]
    # First, because it saves the answer that named_place reads.
    found = _search(name, state["claim"])
    named = named_place(name)
    return found | {
        "region": named is not None and named.size_km > MAX_PLACE_KM,
        "named": named and asdict(named),
    }


def _search(name: str, claim: Record) -> Record:
    largest_km = MAX_REGION_KM if claim["type"] == "wildfire" else MAX_PLACE_KM
    try:
        places = find_places(name, largest_km)
    except PlaceUnclear as error:
        return {"places": [], "problem": str(error)}
    if claim["type"] == "water_loss":  # a dam often has the name of its lake
        places = sorted(places, key=lambda place: place.kind not in LAKE_KINDS)
    return {"places": [asdict(place) for place in places], "problem": None}


def _confirm(state: State) -> Command:
    """Wait for the user. Nothing may happen before the interrupt: this runs again afterwards."""
    answer = interrupt(
        {"claim": state["claim"], "places": state["places"], "problem": state.get("problem")}
    )
    if isinstance(answer, dict) and isinstance(answer.get("search"), str):
        found = _search(answer["search"], state["claim"])
        return Command(goto="confirm", update=found | {"searched": True})
    try:
        confirmed = pipeline.read_confirmation(
            answer, state["places"], state["claim"], date.today()
        )
    except ValueError as error:
        return Command(goto="confirm", update={"problem": str(error)})
    # Whoever picks a match for the name in the claim says that the claim means that place.
    elsewhere = state.get("searched", False) or confirmed["place"]["source"] == "user"
    named = state.get("named")
    part = named is not None and pipeline.checks_only_a_part(
        confirmed["place"], named, state["claim"]["type"]
    )
    confirmed["claim"]["region"] = elsewhere and (state.get("region", False) or part)
    return Command(goto="gate", update=confirmed | {"problem": None})


def _gate(state: State) -> Record:
    return pipeline.gate(state["claim"], state["place"])


def _measure(state: State) -> Record:
    return pipeline.measure(state["claim"], state["place"], state["run"])


def _decide(state: State) -> Record:
    return pipeline.judge(state["claim"], state["measurement"])


def _explain(state: State) -> Record:
    return pipeline.word(state["claim"], state["verdict"], state["measurement"])


def _unless_stopped(step: str) -> Callable[[State], str]:
    return lambda state: END if state.get("stop") else step


class Running(Protocol):
    """Which checks are being worked on right now."""

    def claim(self, run: str) -> AbstractContextManager[bool]:
        """False if someone else is working on it."""
        ...

    def has(self, run: str) -> bool: ...


class RunningHere:
    """For checks that only this program knows."""

    def __init__(self) -> None:
        self._runs: set[str] = set()
        self._lock = Lock()

    @contextmanager
    def claim(self, run: str) -> Iterator[bool]:
        with self._lock:
            free = run not in self._runs
            self._runs.add(run)
        try:
            yield free
        finally:
            if free:
                self._runs.discard(run)

    def has(self, run: str) -> bool:
        return run in self._runs


class RunningInDatabase:
    """For all programs that share a database. If one dies, Postgres frees its checks by itself."""

    GROUP = 5759  # keeps these locks apart from those of others

    def __init__(self, url: str, pool: ConnectionPool[psycopg.Connection[Any]]) -> None:
        self._url, self._pool = url, pool

    @contextmanager
    def claim(self, run: str) -> Iterator[bool]:
        # Not from the pool: a lock lasts as long as its connection, and a check takes minutes.
        with psycopg.connect(self._url, autocommit=True) as connection:
            query = "select pg_try_advisory_lock(%s, hashtext(%s))"
            found = connection.execute(query, (self.GROUP, run)).fetchone()
            yield bool(found and found[0])

    def has(self, run: str) -> bool:
        query = """select 1 from pg_locks where locktype = 'advisory' and classid = %s
            and objid = hashtext(%s)::oid
            and database = (select oid from pg_database where datname = current_database())"""
        with self._pool.connection() as connection:
            return connection.execute(query, (self.GROUP, run)).fetchone() is not None


class Checks:
    """Start a check, answer its question, and look it up again. Each check has an id."""

    def __init__(
        self,
        saver: BaseCheckpointSaver,
        running: Running | None = None,
        reports: Reports | None = None,
    ) -> None:
        self._reports = reports or ReportsHere()
        self._saver, self._running = saver, running or RunningHere()
        graph = StateGraph(State)
        graph.add_node("read", _read)
        graph.add_node("locate", _locate)
        graph.add_node("confirm", _confirm, destinations=("confirm", "gate"))
        graph.add_node("gate", _gate)
        graph.add_node("measure", _measure)
        graph.add_node("decide", _decide)
        graph.add_node("explain", _explain)
        graph.add_edge(START, "read")
        graph.add_conditional_edges("read", _unless_stopped("locate"), ["locate", END])
        graph.add_edge("locate", "confirm")
        graph.add_conditional_edges("gate", _unless_stopped("measure"), ["measure", END])
        graph.add_conditional_edges("measure", _unless_stopped("decide"), ["decide", END])
        graph.add_edge("decide", "explain")
        graph.add_edge("explain", END)
        self._graph = graph.compile(checkpointer=saver)

    def start(self, text: str) -> Record:
        run = str(uuid.uuid4())
        first: Any = {"run": run, "text": text}
        self._graph.invoke(first, _config(run))
        return self.get(run)

    def confirm(self, run: str, answer: Record) -> Record:
        """Raises KeyError for an unknown check and ValueError if it is not waiting."""
        with self._running.claim(run) as mine:
            if not mine:
                raise ValueError("This check is already running.")
            if self._saved(run)["status"] != "waiting":
                raise ValueError("This check is not waiting for an answer.")
            with progress.of(run):
                self._graph.invoke(Command(resume=answer), _config(run))
        return self.get(run)

    def resume(self, run: str) -> Record:
        """Go on after a crash, from the last step that was saved."""
        with self._running.claim(run) as mine:
            if mine and self._saved(run)["status"] == "stopped":
                with progress.of(run):
                    self._graph.invoke(None, _config(run))
        return self.get(run)

    def get(self, run: str) -> Record:
        """The status is waiting, running, stopped or done. Raises KeyError if it is unknown."""
        running = self._running.has(run)  # first, so that a check that ends now is not "stopped"
        record = self._saved(run)
        if running and record["status"] != "done":
            record.pop("question", None)
            record["status"] = "running"
        return record

    def past(self, limit: int) -> list[Record]:
        """The newest checks, newest first. `begun` is when each one was started."""
        # Every check has exactly one step of this kind, the first one. So no second list is needed.
        first = self._saver.list(None, filter={"source": "input"}, limit=limit)
        begun = {
            step.config.get("configurable", {})["thread_id"]: step.checkpoint["ts"]
            for step in first
        }
        newest = sorted(begun, key=lambda run: begun[run], reverse=True)
        return [self.get(run) | {"begun": begun[run]} for run in newest]

    def report(self, run: str, text: str) -> None:
        """Keep what someone thinks is wrong. It never changes the check itself."""
        if self._saved(run)["status"] != "done":
            raise ValueError("This check has no result yet.")
        self._reports.add(run, text)

    def reports(self) -> list[Record]:
        """Newest first."""
        return self._reports.newest()

    def _saved(self, run: str) -> Record:
        snapshot = self._graph.get_state(_config(run))
        if not snapshot.values:
            raise KeyError(run)
        record = {"id": run, "changed": snapshot.created_at, **snapshot.values}
        if snapshot.interrupts:
            return record | {"status": "waiting", "question": snapshot.interrupts[0].value}
        # Not `snapshot.next`: between two steps it is empty as well.
        if record.get("stop") or record.get("explanation"):
            return record | {"status": "done", "result": pipeline.outcome(record)}
        return record | {"status": "stopped"}


def _config(run: str) -> Any:
    return {"configurable": {"thread_id": run}}


@contextmanager
def open_checks() -> Iterator[Checks]:
    """Checks that are saved in Postgres, so that they survive a restart of either program."""
    url = os.environ.get("SKYWITNESS_DATABASE_URL") or DEFAULT_DATABASE
    with ConnectionPool(
        url,
        connection_class=psycopg.Connection[Any],
        min_size=1,
        open=False,
        timeout=DATABASE_WAIT_S,
        check=ConnectionPool.check_connection,  # replaces what a restart of the database broke
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    ) as pool:
        pool.wait(DATABASE_WAIT_S)
        saver = PostgresSaver(pool)
        saver.setup()
        yield Checks(saver, RunningInDatabase(url, pool), ReportsInDatabase(pool))


def unsaved_checks() -> Checks:
    """Checks that are gone when the program ends. For the demo website, which needs no database."""
    return Checks(InMemorySaver())
