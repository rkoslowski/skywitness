"""Put the steps in order, stop for the user, and save the progress. The only LangGraph file."""

import operator
import os
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from skywitness import pipeline
from skywitness.claims.places import MAX_PLACE_KM, PlaceUnclear, find_places, named_place

Record = dict[str, Any]
DEFAULT_DATABASE = "postgresql://skywitness@127.0.0.1:5433/skywitness"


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
    found = _search(name)  # first, because it saves the answer that named_place reads
    named = named_place(name)
    return found | {
        "region": named is not None and named.size_km > MAX_PLACE_KM,
        "named": named and asdict(named),
    }


def _search(name: str) -> Record:
    try:
        return {"places": [asdict(p) for p in find_places(name)], "problem": None}
    except PlaceUnclear as error:
        return {"places": [], "problem": str(error)}


def _confirm(state: State) -> Command:
    """Wait for the user. Nothing may happen before the interrupt: this runs again afterwards."""
    answer = interrupt(
        {"claim": state["claim"], "places": state["places"], "problem": state.get("problem")}
    )
    if isinstance(answer, dict) and isinstance(answer.get("search"), str):
        return Command(goto="confirm", update=_search(answer["search"]) | {"searched": True})
    try:
        confirmed = pipeline.read_confirmation(
            answer, state["places"], state["claim"], date.today()
        )
    except ValueError as error:
        return Command(goto="confirm", update={"problem": str(error)})
    # Whoever picks a match for the name in the claim says that the claim means that place.
    elsewhere = state.get("searched", False) or confirmed["place"]["source"] == "user"
    named = state.get("named")
    part = named is not None and pipeline.checks_only_a_part(confirmed["place"], named)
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


class Checks:
    """Start a check, answer its question, and look it up again. Each check has an id."""

    def __init__(self, saver: BaseCheckpointSaver) -> None:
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
        if self.get(run)["status"] != "waiting":
            raise ValueError("This check is not waiting for an answer.")
        self._graph.invoke(Command(resume=answer), _config(run))
        return self.get(run)

    def resume(self, run: str) -> Record:
        """Go on after a crash, from the last step that was saved."""
        if self.get(run)["status"] == "stopped":
            self._graph.invoke(None, _config(run))
        return self.get(run)

    def get(self, run: str) -> Record:
        snapshot = self._graph.get_state(_config(run))
        if not snapshot.values:
            raise KeyError(run)
        record = {"id": run, **snapshot.values}
        if snapshot.interrupts:
            return record | {"status": "waiting", "question": snapshot.interrupts[0].value}
        if snapshot.next:
            return record | {"status": "stopped"}
        return record | {"status": "done", "result": pipeline.outcome(record)}


def _config(run: str) -> Any:
    return {"configurable": {"thread_id": run}}


@contextmanager
def open_checks() -> Iterator[Checks]:
    """Checks that are saved in Postgres, so that they survive a restart."""
    url = os.environ.get("SKYWITNESS_DATABASE_URL") or DEFAULT_DATABASE
    with PostgresSaver.from_conn_string(url) as saver:
        saver.setup()
        yield Checks(saver)


def unsaved_checks() -> Checks:
    """Checks that are gone when the program ends. For the demo website, which needs no database."""
    return Checks(InMemorySaver())
