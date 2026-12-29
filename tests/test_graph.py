"""The whole run with a pretend model, place search and measurement."""

import argparse
import json
import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import date
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from typing import Any

import numpy as np
import psycopg
import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from skywitness import api, cli, graph, llm, pipeline, progress, website
from skywitness.card import as_text
from skywitness.claims.places import Place, PlaceUnclear
from skywitness.graph import Checks, open_checks
from skywitness.imagery.webmap import save_mask
from skywitness.version import shown_path

CLAIM = "The fire near Paüls burned 5,000 hectares in July 2025."
PAULS = Place("Paüls, Spain", (0.35, 40.85, 0.47, 40.95), "village", "relation/1")
CATALONIA = Place("Catalonia, Spain", (0.16, 40.5, 3.3, 42.9), "state", "relation/2")
# 66 by 78 km, so just small enough to be searched as a whole.
COUNTY = Place("Terres de l'Ebre, Spain", (0.1, 40.5, 0.88, 41.2), "county", "relation/3")
PARSED = {
    "type": "wildfire",
    "place": "Paüls",
    "start": "2025-07-01",
    "end": "2025-07-31",
    "number": "5,000",
    "comparison": "about",
}
SCENE = {"ids": ["S2"], "links": ["https://example.org/S2"], "visible_share": 1.0}
MEASURED = {
    "bbox": [0.2, 40.7, 0.6, 41.1],
    "resolution_m": 20,
    "collection": "sentinel-2-l2a",
    "before": SCENE | {"day": "2025-06-28"},
    "after": SCENE | {"day": "2025-08-02"},
    "unit": "ha",
    "best": 2143.6,
    "low": 1995.6,
    "high": 2313.2,
    "visible_share": 1.0,
    "method": {"name": "RdNBR"},
    "code_version": "test",
    "pictures": {"before": "b.jpg", "after": "a.jpg"},
}


@pytest.fixture(autouse=True)
def outside_world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, int]:
    """No network. Counts how often each part of the outside world is asked."""
    asked = {"model": 0, "measure": 0}

    def ask(system: str, *_: object) -> llm.Reply:
        asked["model"] += 1
        text = "not json" if "explain" in system else json.dumps(PARSED)
        return llm.Reply(text, "test", 0.1, 1, 1, {})

    def find(name: str, _: float) -> list[Place]:
        if name == "Nowhere":
            raise PlaceUnclear("No usable place was found for 'Nowhere'.")
        return [PAULS]

    def measure(claim: dict[str, Any], place: dict[str, Any], run: str) -> dict[str, Any]:
        asked["measure"] += 1
        return {"measurement": MEASURED}

    monkeypatch.setenv("SKYWITNESS_CACHE", str(tmp_path))
    monkeypatch.setattr(llm, "ask", ask)
    monkeypatch.setattr(graph, "find_places", find)
    monkeypatch.setattr(graph, "named_place", lambda name: PAULS)
    monkeypatch.setattr(pipeline, "measure", measure)
    return asked


def test_a_claim_leads_to_a_verdict_and_a_card(outside_world: dict[str, int]) -> None:
    checks = Checks(InMemorySaver())
    waiting = checks.start(CLAIM)
    assert waiting["status"] == "waiting"
    assert waiting["question"]["places"][0]["name"] == "Paüls, Spain"
    assert outside_world["measure"] == 0 and "verdict" not in waiting
    done = checks.confirm(waiting["id"], {"place": 0})
    assert done["result"]["outcome"] == "contradicted"
    assert done["verdict"]["reason"] == "exaggerated"
    assert [c["step"] for c in done["model_calls"]] == ["parse", "explain"]
    text = as_text(done)
    for part in ("CONTRADICTED", "5,000", "2,144", "2025-06-28", "20 m", "100%", "Copernicus"):
        assert part in text


@pytest.mark.parametrize("start", [None, "2025-07-01"])  # the model may make one up
def test_the_user_gives_a_start_that_the_claim_does_not_name(
    monkeypatch: pytest.MonkeyPatch, outside_world: dict[str, int], start: str | None
) -> None:
    fire = PARSED | {"start": start}
    monkeypatch.setattr(llm, "ask", lambda *_: llm.Reply(json.dumps(fire), "test", 0, 1, 1, {}))
    checks = Checks(InMemorySaver())
    check = checks.start("The fire near Paüls had burned 5,000 hectares by the end of July 2025.")
    assert check["status"] == "waiting" and check["question"]["claim"]["start"] is None
    asked = checks.confirm(check["id"], {"place": 0})
    assert asked["status"] == "waiting" and "when it began" in asked["question"]["problem"]
    assert outside_world["measure"] == 0
    done = checks.confirm(check["id"], {"place": 0, "start": "2025-07-05"})
    assert done["claim"]["start"] == "2025-07-05" and done["claim"]["start_given"]
    assert "The claim does not say when it began. The user gave 2025-07-05." in as_text(done)


def test_a_start_from_the_claim_is_not_marked_as_given() -> None:
    checks = Checks(InMemorySaver())
    done = checks.confirm(checks.start(CLAIM)["id"], {"place": 0, "start": "2025-07-02"})
    assert not done["claim"]["start_given"] and "does not say when" not in as_text(done)


def test_a_cut_off_fire_never_contradicts_a_larger_claim(monkeypatch: pytest.MonkeyPatch) -> None:
    cut = {"measurement": MEASURED | {"cut_off": True}}
    monkeypatch.setattr(pipeline, "measure", lambda *_: cut)
    checks = Checks(InMemorySaver())
    done = checks.confirm(checks.start(CLAIM)["id"], {"place": 0})
    assert (done["result"]["outcome"], done["result"]["reason"]) == ("cannot_tell", "cut_off")
    assert "only the part inside the area we searched" in done["result"]["text"]
    assert "the change may be larger" in as_text(done)


@pytest.mark.parametrize(
    ("answers", "expected"),
    [
        ([{"place": 0}], ("contradicted", "exaggerated")),  # the user says that this one is meant
        ([{"search": "Paüls"}, {"place": 0}], ("cannot_tell", "part_of_region")),
        ([{"bbox": [0.3, 40.8, 0.4, 40.9]}], ("cannot_tell", "part_of_region")),
    ],
)
@pytest.mark.parametrize("named", [CATALONIA, COUNTY])
def test_one_place_never_contradicts_a_larger_claim_about_a_region(
    monkeypatch: pytest.MonkeyPatch,
    named: Place,
    answers: list[dict[str, Any]],
    expected: tuple[str, str],
) -> None:
    monkeypatch.setattr(graph, "named_place", lambda name: named)
    checks = Checks(InMemorySaver())
    done = checks.start(CLAIM)
    for answer in answers:
        done = checks.confirm(done["id"], answer)
    assert (done["result"]["outcome"], done["result"]["reason"]) == expected
    assert ("We checked only this place" in as_text(done)) == (expected[0] == "cannot_tell")


@pytest.mark.parametrize("named", [PAULS, Place("Paüls, Texas", (-99, 30, -98.4, 30.6), "", "")])
def test_correcting_the_place_does_not_make_it_a_part(
    monkeypatch: pytest.MonkeyPatch, named: Place
) -> None:
    """Marking the fire inside its village, or replacing a wrong first match."""
    monkeypatch.setattr(graph, "named_place", lambda name: named)
    checks = Checks(InMemorySaver())
    done = checks.confirm(checks.start(CLAIM)["id"], {"bbox": [0.38, 40.88, 0.4, 40.9]})
    assert done["result"]["reason"] == "exaggerated"


@pytest.mark.parametrize(("number", "status"), [(None, "done"), ("5,000", "waiting")])
def test_blame_stops_only_if_there_is_nothing_to_measure(
    monkeypatch: pytest.MonkeyPatch, number: str | None, status: str
) -> None:
    fire = PARSED | {"number": number, "comparison": number and "about"}
    monkeypatch.setattr(llm, "ask", lambda *_: llm.Reply(json.dumps(fire), "test", 0, 1, 1, {}))
    size = " and burned 5,000 hectares" if number else ""
    saver = InMemorySaver()
    check = Checks(saver).start(f"Tourists are to blame for the fire near Paüls{size}.")
    assert check["status"] == status
    if status == "done":
        assert check["result"]["reason"] == "not_physical"
        return
    # The size decides: 5,000 is far from the measured 2,144.
    done = Checks(saver).confirm(check["id"], {"place": 0})
    assert done["result"]["outcome"] == "contradicted"


@pytest.mark.parametrize(
    ("text", "number", "heading"),
    [
        ("A wildfire burned land near Paüls.", None, "PARTLY_CHECKED (change_found)"),
        (
            "Tourists caused the fire: 2,100 ha burned, caused by a barbecue.",
            "2,100",
            "PARTLY_CHECKED (cause_not_checked)",
        ),
        ("The fire near Paüls burned 2,100 ha.", "2,100", "SUPPORTED (matches, high confidence)"),
    ],
)
def test_the_label_never_supports_what_was_not_checked(
    monkeypatch: pytest.MonkeyPatch, text: str, number: str | None, heading: str
) -> None:
    fire = PARSED | {"number": number, "comparison": number and "about"}
    monkeypatch.setattr(llm, "ask", lambda *_: llm.Reply(json.dumps(fire), "test", 0, 1, 1, {}))
    checks = Checks(InMemorySaver())
    done = checks.confirm(checks.start(text)["id"], {"place": 0})
    assert as_text(done).startswith(heading)


def test_the_gate_stops_after_the_confirmation_and_before_the_images(
    monkeypatch: pytest.MonkeyPatch, outside_world: dict[str, int]
) -> None:
    lake = PARSED | {"type": "water_loss", "number": None, "comparison": None}
    monkeypatch.setattr(llm, "ask", lambda *_: llm.Reply(json.dumps(lake), "test", 0, 1, 1, {}))
    checks = Checks(InMemorySaver())
    waiting = checks.start("The lake near Paüls was dry for two days in July 2025.")
    assert waiting["status"] == "waiting"
    done = checks.confirm(waiting["id"], {"place": 0})
    assert done["status"] == "done" and done["result"]["reason"] == "too_brief"
    assert outside_world["measure"] == 0
    assert "CANNOT_TELL (too_brief)" in as_text(done)


def test_wrong_answers_ask_again_and_never_measure(outside_world: dict[str, int]) -> None:
    checks = Checks(InMemorySaver())
    run = checks.start(CLAIM)["id"]
    for answer, problem in (
        ({"place": 7}, "Choose one"),
        ({"place": True}, "Choose one"),
        ({}, "Choose one"),
        ({"bbox": [5, 1, 2, 3]}, "order"),
        ({"bbox": [0, 0, 9, 9]}, "wider"),
        ({"place": 0, "end": "soon"}, "Dates"),
        ({"place": 0, "start": "2025-08-05"}, "after the end"),
        ({"place": 0, "start": "1982-01-01"}, "between"),
        ({"search": "Nowhere"}, "Nowhere"),
    ):
        again = checks.confirm(run, answer)
        assert again["status"] == "waiting" and problem in again["question"]["problem"]
    assert outside_world["measure"] == 0
    found = checks.confirm(run, {"search": "Paüls"})
    assert found["question"]["problem"] is None
    done = checks.confirm(run, {"bbox": [0.3, 40.8, 0.4, 40.9], "end": "2025-07-20"})
    assert done["place"]["source"] == "user" and done["claim"]["end"] == "2025-07-20"
    with pytest.raises(ValueError, match="not waiting"):
        checks.confirm(run, {"place": 0})


def test_some_claims_stop_before_the_model(outside_world: dict[str, int]) -> None:
    checks = Checks(InMemorySaver())
    german = checks.start("Das Feuer bei Paüls hat im Juli 2025 rund 5.000 Hektar verbrannt.")
    assert german["status"] == "done"
    assert german["result"]["reason"] == "language_not_supported"
    assert "English" in as_text(german)
    attack = checks.start("The missile attack burned 200 hectares near Paüls in July 2025.")
    assert attack["result"]["outcome"] == "declined"
    assert outside_world["model"] == 0


def test_a_crash_while_measuring_can_be_resumed(monkeypatch: pytest.MonkeyPatch) -> None:
    checks = Checks(InMemorySaver())
    run = checks.start(CLAIM)["id"]
    works = pipeline.measure

    def crash(*_: object) -> dict[str, Any]:
        raise ConnectionError("network is down")

    monkeypatch.setattr(pipeline, "measure", crash)
    with pytest.raises(ConnectionError):
        checks.confirm(run, {"place": 0})
    assert checks.get(run)["status"] == "stopped"
    monkeypatch.setattr(pipeline, "measure", works)
    assert checks.resume(run)["status"] == "done"


def test_a_check_between_two_steps_is_not_done(monkeypatch: pytest.MonkeyPatch) -> None:
    """A step has ended, but the next one is not saved yet, so the state names no next step."""
    checks = Checks(InMemorySaver())
    between = SimpleNamespace(values={"text": CLAIM}, interrupts=(), next=(), created_at="")
    monkeypatch.setattr(checks._graph, "get_state", lambda _: between)
    assert checks.get("any")["status"] == "stopped"


def look_while_it_measures(
    monkeypatch: pytest.MonkeyPatch, works_on_it: Checks, looks_at_it: Checks
) -> None:
    started, go_on = Event(), Event()
    works = pipeline.measure

    def slow(*args: Any) -> dict[str, Any]:
        started.set()
        assert go_on.wait(10)
        return works(*args)

    monkeypatch.setattr(pipeline, "measure", slow)
    run = works_on_it.start(CLAIM)["id"]
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(works_on_it.confirm, run, {"place": 0})
        try:
            assert started.wait(10)
            assert looks_at_it.get(run)["status"] == "running"
            assert looks_at_it.resume(run)["status"] == "running"
            with pytest.raises(ValueError, match="already running"):
                looks_at_it.confirm(run, {"place": 0})
        finally:
            go_on.set()
        assert first.result()["status"] == "done"
    assert looks_at_it.get(run)["status"] == "done"


def test_a_running_check_is_not_started_twice(
    monkeypatch: pytest.MonkeyPatch, outside_world: dict[str, int]
) -> None:
    checks = Checks(InMemorySaver())
    look_while_it_measures(monkeypatch, checks, checks)
    assert outside_world["measure"] == 1


@pytest.mark.db
def test_another_program_sees_that_a_check_is_running(
    monkeypatch: pytest.MonkeyPatch, outside_world: dict[str, int]
) -> None:
    with open_checks() as one, open_checks() as other:
        look_while_it_measures(monkeypatch, one, other)
    assert outside_world["measure"] == 1


@pytest.mark.db
def test_checks_go_on_after_the_database_was_restarted() -> None:
    with open_checks() as checks:
        run = checks.start(CLAIM)["id"]
        url = os.environ.get("SKYWITNESS_DATABASE_URL") or graph.DEFAULT_DATABASE
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute(
                "select pg_terminate_backend(pid) from pg_stat_activity "
                "where datname = current_database() and pid <> pg_backend_pid()"
            )
        assert checks.confirm(run, {"place": 0})["status"] == "done"


def test_place_0_is_refused(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    outside_world: dict[str, int],
) -> None:
    checks = Checks(InMemorySaver())
    run = checks.start(CLAIM)["id"]
    monkeypatch.setattr(graph, "open_checks", lambda: nullcontext(checks))
    monkeypatch.setattr("sys.argv", ["skywitness", "confirm", run, "--place", "0"])
    cli.main()
    assert "Problem: Choose one of the listed places" in capsys.readouterr().out
    assert outside_world["measure"] == 0


def test_the_command_line_says_that_the_database_is_down(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SKYWITNESS_DATABASE_URL", "postgresql://nobody@127.0.0.1:1/none")
    monkeypatch.setattr(graph, "DATABASE_WAIT_S", 0.2)
    with pytest.raises(SystemExit, match="database did not answer"):
        cli.run_check(argparse.Namespace(command="show", id="any"))


@pytest.fixture
def client() -> Iterator[TestClient]:
    checks = Checks(InMemorySaver())
    api.app.dependency_overrides[api._checks] = lambda: checks
    yield TestClient(api.app)  # without `with`, so that the database is not opened
    api.app.dependency_overrides.clear()


def test_the_api(client: TestClient) -> None:
    waiting = client.post("/checks", json={"text": CLAIM})
    assert waiting.status_code == 201 and waiting.json()["status"] == "waiting"
    url = f"/checks/{waiting.json()['id']}"
    assert client.get(url).json() == waiting.json()
    done = client.post(f"{url}/confirm", json={"place": 0}).json()
    assert done["card"]["verdict"]["outcome"] == "contradicted"
    assert done["card"]["measured"] == "2,144 hectares"
    assert "model_calls" not in done
    assert client.post(f"{url}/confirm", json={"place": 0}).status_code == 409
    assert client.get(f"{url}/pictures/before").status_code == 404
    assert client.get(f"{url}/pictures/..%2Fbefore").status_code == 404
    assert client.get("/checks/3f0c1f0e-0000-4000-8000-000000000000").status_code == 404
    assert client.get("/checks/1").status_code == 422
    assert client.post("/checks", json={"text": "x" * 1001}).status_code == 422
    assert client.post(f"{url}/confirm", json={"verdict": "supported"}).status_code == 422


def test_the_api_after_a_failed_service(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"/checks/{client.post('/checks', json={'text': CLAIM}).json()['id']}"
    works = pipeline.measure

    def crash(*_: object) -> dict[str, Any]:
        raise ConnectionError("https://secret.example.org is down")

    monkeypatch.setattr(pipeline, "measure", crash)
    failed = client.post(f"{url}/confirm", json={"place": 0})
    assert failed.status_code == 503 and "secret" not in failed.text
    assert client.get(url).json()["status"] == "stopped"
    monkeypatch.setattr(pipeline, "measure", works)
    assert client.post(f"{url}/resume").json()["card"]["measured"] == "2,144 hectares"


def test_the_api_says_that_the_database_is_down(client: TestClient) -> None:
    def down() -> Checks:
        raise psycopg.OperationalError("host=secret is down")

    api.app.dependency_overrides[api._checks] = down
    failed = client.get("/checks/3f0c1f0e-0000-4000-8000-000000000000")
    assert failed.status_code == 503 and "secret" not in failed.text


@pytest.mark.db
def test_a_check_goes_on_after_a_restart(outside_world: dict[str, int]) -> None:
    with open_checks() as checks:
        run = checks.start(CLAIM)["id"]
    # A new connection and a new graph know the check only from the database.
    with open_checks() as checks:
        assert checks.get(run)["status"] == "waiting"
        done = checks.confirm(run, {"place": 0})
    assert done["result"]["outcome"] == "contradicted"
    assert outside_world == {"model": 2, "measure": 1}  # the claim was not read again
    with open_checks() as checks:
        assert checks.get(run)["result"] == done["result"]


def test_picture_paths_are_shown_as_seen_from_outside(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SKYWITNESS_CACHE", "/inside")
    monkeypatch.delenv("SKYWITNESS_HOST_CACHE", raising=False)
    assert shown_path("/inside/pictures/a.jpg") == "/inside/pictures/a.jpg"
    monkeypatch.setenv("SKYWITNESS_HOST_CACHE", "/outside")
    assert shown_path("/inside/pictures/a.jpg") == "/outside/pictures/a.jpg"
    assert shown_path("/elsewhere/a.jpg") == "/elsewhere/a.jpg"


def test_the_api_says_which_step_a_check_is_at(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"/checks/{client.post('/checks', json={'text': CLAIM}).json()['id']}"
    seen = {}

    def measure(*_: object) -> dict[str, Any]:
        progress.tell("finding images")
        seen.update(client.get(url).json())
        return {"measurement": MEASURED}

    monkeypatch.setattr(pipeline, "measure", measure)
    done = client.post(f"{url}/confirm", json={"place": 0}).json()
    assert (seen["status"], seen["step"]) == ("running", "finding images")
    assert seen["area"] == list(PAULS.bbox)  # so that a reloaded page can show the place again
    assert done["status"] == "done" and "step" not in done


def test_the_api_draws_the_map_once(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    url = f"/checks/{client.post('/checks', json={'text': CLAIM}).json()['id']}"
    assert client.get(f"{url}/map").status_code == 404  # not measured yet
    client.post(f"{url}/confirm", json={"place": 0})
    drawn = []

    def make_map(measurement: Any, view: Any, pixels: np.ndarray, folder: Path, _: float) -> Any:
        drawn.append(view)
        (folder / "before.webp").write_bytes(b"picture")
        return {"drawn_ha": float(pixels.sum())}

    monkeypatch.setattr(website, "make_map", make_map)
    save_mask(np.ones((2, 3), bool), website.map_folder(url.split("/")[-1]) / "mask.npz")
    shown = client.get(f"{url}/map")
    assert shown.json() == {"drawn_ha": 6.0} == client.get(f"{url}/map").json()
    assert drawn == [("swir22", "nir08", "red")]
    assert client.get(f"{url}/map/before.webp").content == b"picture"
    for other in ("after.webp", "mask.npz", "..%2Fmask.npz"):
        assert client.get(f"{url}/map/{other}").status_code == 404


def test_the_api_gives_the_clear_days(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    url = f"/checks/{client.post('/checks', json={'text': CLAIM}).json()['id']}"
    client.post(f"{url}/confirm", json={"place": 0})
    asked, days = [], [{"day": "2025-06-28", "visible_share": 1.0}]
    monkeypatch.setattr(website, "clear_days", lambda *wanted: asked.append(wanted) or days)
    assert client.get(f"{url}/timeline").json() == days == client.get(f"{url}/timeline").json()
    assert asked == [
        ("sentinel-2-l2a", (0.2, 40.7, 0.6, 41.1), date(2025, 5, 29), date(2025, 9, 1))
    ]


def test_the_api_shows_the_website(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("SKYWITNESS_WEB", str(tmp_path))
    assert "npm run build" in client.get("/").text
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text('<html lang="en"><body>')
    (tmp_path / "assets" / "app.js").write_text("run()")
    assert client.get("/").text == '<html lang="en" data-live><body>'
    assert client.get("/assets/app.js").text == "run()"
    assert client.get("/assets/other.js").status_code == 404
    assert client.get("/%2e%2e/secret").status_code == 404
