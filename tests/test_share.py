"""Past checks, their own pages, the pictures of them, and reports of wrong results."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from skywitness import api, website
from skywitness.graph import Checks, open_checks
from tests.test_graph import CLAIM, outside_world  # noqa: F401  a fixture

WAR = "The missile attack burned 200 hectares near Paüls in July 2025."
NOBODY = "3f0c1f0e-0000-4000-8000-000000000000"
INDEX = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>Skywitness</title>
    <meta name="description" content="About Skywitness." />
    <script type="module" src="./assets/app.js"></script>
  </head>
  <body></body>
</html>"""


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[TestClient]:
    built = tmp_path / "built"
    built.mkdir()
    (built / "index.html").write_text(INDEX)
    monkeypatch.setenv("SKYWITNESS_WEB", str(built))
    checks = Checks(InMemorySaver())
    api.app.dependency_overrides[api._checks] = lambda: checks
    yield TestClient(api.app)
    api.app.dependency_overrides.clear()


def checked(client: TestClient, text: str = CLAIM) -> str:
    """A finished check. Returns its id."""
    run = client.post("/checks", json={"text": text}).json()["id"]
    client.post(f"/checks/{run}/confirm", json={"place": 0})
    return run


# The history


def test_past_checks_are_listed_newest_first(client: TestClient) -> None:
    assert client.get("/checks").json() == []
    waiting = client.post("/checks", json={"text": CLAIM}).json()["id"]
    done, declined = checked(client), checked(client, WAR)
    past = client.get("/checks").json()
    assert [check["id"] for check in past] == [declined, done, waiting]
    assert [check["status"] for check in past] == ["done", "done", "waiting"]
    assert [check.get("outcome") for check in past] == ["declined", "contradicted", None]
    assert all(check["begun"].startswith("20") and check["text"] for check in past)
    assert len(client.get("/checks?limit=1").json()) == 1
    assert client.get("/checks?limit=0").status_code == 422


def test_the_list_says_which_checks_have_a_picture(client: TestClient) -> None:
    run = checked(client)
    assert client.get("/checks").json()[0]["picture"] is False
    folder = website.map_folder(run)
    folder.mkdir(parents=True)
    (folder / "small.webp").write_bytes(b"picture")
    assert client.get("/checks").json()[0]["picture"] is True


@pytest.mark.db
def test_the_database_lists_past_checks_newest_first() -> None:
    with open_checks() as checks:
        first, second = (checks.start(CLAIM)["id"] for _ in range(2))
        checks.confirm(first, {"place": 0})  # working on it does not move it up
        assert [check["id"] for check in checks.past(2)] == [second, first]
        assert [check["status"] for check in checks.past(2)] == ["waiting", "done"]


# A page of its own for each check


def test_a_check_says_when_it_ended(client: TestClient) -> None:
    run = client.post("/checks", json={"text": CLAIM}).json()["id"]
    assert "checked_on" not in client.get(f"/checks/{run}").json()
    done = client.post(f"/checks/{run}/confirm", json={"place": 0}).json()
    assert len(done["checked_on"]) == len("2026-12-29")


def test_the_title_starts_with_the_verdict(client: TestClient) -> None:
    waiting = client.post("/checks", json={"text": CLAIM}).json()
    assert waiting["title"] == CLAIM
    assert client.get(f"/checks/{checked(client)}").json()["title"] == f"Contradicted: {CLAIM}"


def test_a_check_has_a_page_that_other_sites_can_preview(client: TestClient) -> None:
    run = checked(client)
    page = client.get(f"/check/{run}")
    assert page.status_code == 200 and "data-live" in page.text
    assert f"<title>Contradicted: {CLAIM}</title>" in page.text
    assert '<base href="/"' in page.text  # or ./assets would be looked for in /check/assets
    assert page.text.index("<base") < page.text.index("./assets")
    assert f'property="og:title" content="Contradicted: {CLAIM}"' in page.text
    assert f'property="og:url" content="http://testserver/check/{run}"' in page.text
    assert f'content="http://testserver/checks/{run}/preview.jpg"' in page.text
    assert "Between the images of 28 June 2025 and 2 August 2025" in page.text
    assert "About Skywitness." not in page.text


def test_a_claim_cannot_put_code_into_the_page(client: TestClient) -> None:
    text = r'"><script>alert(1)</script> \1 The fire near Paüls burned 5,000 hectares.'
    page = client.get(f"/check/{checked(client, text)}").text
    assert "<script>alert" not in page and "&lt;script&gt;alert(1)" in page
    assert r"\1 The fire" in page


def test_only_a_measured_check_has_a_preview(client: TestClient) -> None:
    waiting = client.post("/checks", json={"text": CLAIM}).json()["id"]
    for run in (waiting, checked(client, WAR)):
        page = client.get(f"/check/{run}")
        assert page.status_code == 200 and "og:" not in page.text


def test_the_page_of_an_unknown_check_is_not_found(client: TestClient) -> None:
    page = client.get(f"/check/{NOBODY}")
    assert page.status_code == 404 and "data-live" in page.text
    assert client.get("/check/1").status_code == 422


def test_the_history_has_a_page(client: TestClient) -> None:
    page = client.get("/history")
    assert "<title>Skywitness: past checks" in page.text and '<base href="/"' in page.text


def test_the_page_and_the_program_name_the_verdicts_alike() -> None:
    source = (Path(__file__).parent.parent / "web" / "src" / "checks.ts").read_text()
    for outcome, name in website.OUTCOMES.items():
        assert f"{outcome}: {json.dumps(name)}" in source
