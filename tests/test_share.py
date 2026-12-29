"""Past checks, their own pages, the pictures of them, and reports of wrong results."""

import json
from collections.abc import Iterator
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from PIL import Image

from skywitness import api, card, cli, graph, pipeline, shared, website
from skywitness.graph import Checks, open_checks
from skywitness.imagery.webmap import save_mask
from tests.test_graph import CATALONIA, CLAIM, MEASURED, outside_world  # noqa: F401  a fixture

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
    assert waiting["title"] == f"Not checked yet: {CLAIM}"
    assert client.get(f"/checks/{checked(client)}").json()["title"] == f"Contradicted: {CLAIM}"


def test_a_check_has_a_page_that_other_sites_can_preview(client: TestClient) -> None:
    run = painted(checked(client))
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


def test_a_check_without_a_saved_map_promises_no_picture(client: TestClient) -> None:
    """Such as those from before milestone 6."""
    run = checked(client)
    assert client.get(f"/checks/{run}/preview.jpg").status_code == 404
    page = client.get(f"/check/{run}").text
    assert "og:title" in page and "og:image" not in page and "summary_large_image" not in page
    save_mask(np.ones((2, 3), bool), website.map_folder(run) / "mask.npz")
    assert "og:image" in client.get(f"/check/{run}").text  # the map is drawn when it is needed


def test_the_page_of_an_unknown_check_is_not_found(client: TestClient) -> None:
    page = client.get(f"/check/{NOBODY}")
    assert page.status_code == 404 and "data-live" in page.text
    assert client.get("/check/1").status_code == 422


def test_the_history_has_a_page(client: TestClient) -> None:
    page = client.get("/history")
    assert "<title>Skywitness: past checks" in page.text and '<base href="/"' in page.text


def test_the_page_and_the_program_name_the_verdicts_alike() -> None:
    source = (Path(__file__).parent.parent / "web" / "src" / "checks.ts").read_text()
    for outcome, name in card.OUTCOMES.items():
        assert f"{outcome}: {json.dumps(name)}" in source


# Pictures for other sites and for articles

DRAWN = {"corners": [[0.2, 41.1], [0.6, 41.1], [0.6, 40.7], [0.2, 40.7]], "size_px": [1000, 1000]}
DRAWN |= {"area": [0.36, 40.86, 0.44, 40.94], "middle": [0.4, 40.9]}
GREEN, BROWN, MAGENTA = (60, 120, 60), (120, 90, 60), (214, 0, 110)


def painted(run: str) -> str:
    """The map of a check: green before, brown after, with a measured square in the middle."""
    folder = website.map_folder(run)
    folder.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (1000, 1000), GREEN).save(folder / "before.webp", lossless=True)
    Image.new("RGB", (1000, 1000), BROWN).save(folder / "after.webp", lossless=True)
    measured = Image.new("RGBA", (1000, 1000))
    measured.paste((*MAGENTA, 255), (400, 400, 600, 600))
    measured.save(folder / "measured.png")
    (folder / "map.json").write_text(json.dumps(DRAWN))
    return run


@pytest.fixture
def words(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Everything that is written on a picture."""
    written: list[str] = []
    for name in ("write", "line"):  # a paragraph as a whole, and each of its lines
        draw = getattr(shared.Sheet, name)

        def note(sheet: Any, text: str, *args: Any, draw: Any = draw, **options: Any) -> None:
            written.append(text)
            draw(sheet, text, *args, **options)

        monkeypatch.setattr(shared.Sheet, name, note)
    return written


def opened(client: TestClient, run: str, name: str) -> Image.Image:
    answer = client.get(f"/checks/{run}/{name}.jpg")
    assert answer.status_code == 200 and answer.headers["content-type"] == "image/jpeg"
    assert len(answer.content) < 2_000_000
    return Image.open(BytesIO(answer.content))


def near(colour: Any, wanted: tuple[int, int, int]) -> bool:
    return all(abs(a - b) < 12 for a, b in zip(colour, wanted, strict=True))


def test_the_preview_says_what_was_claimed_and_found(client: TestClient, words: list[str]) -> None:
    preview = opened(client, painted(checked(client)), "preview")
    assert preview.size == shared.PREVIEW_PX
    written = " | ".join(words)
    for part in (CLAIM, "Contradicted", "28 June 2025", "2 August 2025", "2,144 hectares", "20 m"):
        assert part in written
    for part in ("5,000 hectares", "100%", "Copernicus Sentinel data 2025", "OpenStreetMap"):
        assert part in written


def test_only_the_picture_from_after_shows_the_measured_area(client: TestClient) -> None:
    preview = opened(client, painted(checked(client)), "preview")
    wide, middle = preview.width, shared.PANELS_PX // 2
    assert near(preview.getpixel((wide // 4, middle)), GREEN)
    assert near(preview.getpixel((wide * 3 // 4, middle)), MAGENTA)
    assert near(preview.getpixel((wide - 20, middle)), BROWN)  # some ground around the area


def test_a_picture_keeps_the_caveats(
    client: TestClient, words: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(graph, "named_place", lambda name: CATALONIA)
    cut = {"measurement": MEASURED | {"cut_off": True}}
    monkeypatch.setattr(pipeline, "measure", lambda *_: cut)
    run = client.post("/checks", json={"text": CLAIM}).json()["id"]
    client.post(f"/checks/{run}/confirm", json={"bbox": [0.3, 40.8, 0.4, 40.9]})
    for name in ("preview", "card"):
        words.clear()
        opened(client, painted(run), name)
        written = " | ".join(words)
        assert "Cannot tell" in written and "it may be larger" in written
        assert "The claim is about Paüls. We checked only this place." in written


def test_the_card_picture_has_everything_to_audit_the_verdict(
    client: TestClient, words: list[str]
) -> None:
    run = painted(checked(client))
    picture = opened(client, run, "card")
    shown, written = client.get(f"/checks/{run}").json(), " | ".join(words)
    card = shown["card"]
    for part in (CLAIM, "Contradicted", "high confidence", "1,996 hectares", "2,313 hectares"):
        assert part in written
    for part in (card["limit"], card["what_is_measured"], *card["credits"], "S2", run, "RdNBR"):
        assert part in written
    for part in ("Paüls, Spain", "version test", website.with_long_days(shown["checked_on"])):
        assert part in written
    assert website.with_long_days(card["explanation"]) in written
    assert picture.height > picture.width
    bottom = picture.crop((0, picture.height - 200, picture.width, picture.height))
    assert len(set(bottom.convert("L").tobytes())) > 50  # it ends soon after the last line


def test_there_is_no_picture_without_a_measurement(client: TestClient) -> None:
    waiting = client.post("/checks", json={"text": CLAIM}).json()["id"]
    for run in (waiting, checked(client, WAR), NOBODY):
        for name in ("preview", "card"):
            assert client.get(f"/checks/{run}/{name}.jpg").status_code == 404


@pytest.mark.parametrize("font", [shared.WORDS, shared.EVIDENCE, shared.BOLD])
def test_names_from_many_countries_can_be_written(font: shared.Font) -> None:
    for name in (
        "Kuźnica",
        "Şanlıurfa",  # noqa: RUF001
        "Çoruh",
        "Łódź",
        "Reșița",
        "Đakovo",
        "Doğu",
        "Čačak",
        "Paüls",
    ):
        for letter in name:
            assert shared.can_write(font, letter), letter
    assert not shared.can_write(font, "湖")


def test_a_word_that_cannot_be_written_is_not_dropped_silently() -> None:
    name = "Barrage Al Massira سد المسيرة, Dar Chaffaï"
    assert shared.legible(name, shared.EVIDENCE) == "Barrage Al Massira […], Dar Chaffaï"
    assert shared.legible("Pau\u0308ls 湖", shared.WORDS) == "Paüls […]"


def test_long_text_is_wrapped_and_visibly_cut() -> None:
    sheet = shared.Sheet(400, 400)
    lines = sheet.wrap("one two three four five six seven eight " * 9, shared.WORDS, 30, 300, 2)
    assert len(lines) == 2 and lines[-1].endswith("…")
    assert all(shared.length(line, shared.WORDS, 30) <= 300 for line in lines)
    assert sheet.wrap("short", shared.WORDS, 30, 300, 2) == ["short"]
    endless = sheet.wrap("x" * 200, shared.WORDS, 30, 300)  # such as a scene id
    assert "".join(endless) == "x" * 200
    assert all(shared.length(line, shared.WORDS, 30) <= 300 for line in endless)


# "This result is wrong"

WRONG = "The fire went on until 9 August, but the image is from 2 August."


def test_a_wrong_result_can_be_reported(client: TestClient) -> None:
    run = checked(client)
    before = client.get(f"/checks/{run}").json()
    sent = client.post(f"/checks/{run}/reports", json={"text": f"  {WRONG} "})
    assert sent.status_code == 201
    assert client.get(f"/checks/{run}").json() == before  # nobody but a person acts on it
    checks = api.app.dependency_overrides[api._checks]()
    (report,) = checks.reports()
    assert (report["run"], report["text"]) == (run, WRONG)
    assert report["sent"].startswith("20")


def test_reports_are_not_public(client: TestClient) -> None:
    run = checked(client)
    client.post(f"/checks/{run}/reports", json={"text": WRONG})
    assert client.get(f"/checks/{run}/reports").status_code == 404
    assert WRONG not in client.get(f"/checks/{run}").text + client.get("/checks").text


def test_only_a_finished_check_can_be_reported(client: TestClient) -> None:
    waiting = client.post("/checks", json={"text": CLAIM}).json()["id"]
    assert client.post(f"/checks/{waiting}/reports", json={"text": WRONG}).status_code == 409
    assert client.post(f"/checks/{NOBODY}/reports", json={"text": WRONG}).status_code == 404
    declined = checked(client, WAR)  # a claim can be declined wrongly
    assert client.post(f"/checks/{declined}/reports", json={"text": WRONG}).status_code == 201
    for text in ("", "    ", "x" * 2001):
        assert client.post(f"/checks/{declined}/reports", json={"text": text}).status_code == 422


def test_reports_are_read_on_the_command_line(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    checks = api.app.dependency_overrides[api._checks]()
    monkeypatch.setattr(graph, "open_checks", lambda: nullcontext(checks))
    monkeypatch.setattr("sys.argv", ["skywitness", "reports"])
    cli.main()
    assert "No reports" in capsys.readouterr().out
    run = checked(client, f"{CLAIM}\x1b[2J")
    # Anybody can write a report or a claim, so they must not control the terminal of the reader.
    client.post(f"/checks/{run}/reports", json={"text": f"{WRONG}\x1b[2J\nSecond line"})
    cli.main()
    printed = capsys.readouterr().out
    for part in (WRONG, "Second line", run, f"Contradicted: {CLAIM}"):
        assert part in printed
    assert "\x1b" not in printed


@pytest.mark.db
def test_reports_are_kept_in_the_database() -> None:
    with open_checks() as checks:
        run = checks.confirm(checks.start(CLAIM)["id"], {"place": 0})["id"]
        checks.report(run, "first")
        checks.report(run, "second")
    with open_checks() as checks:  # opening it again keeps what is there
        assert [report["text"] for report in checks.reports()] == ["second", "first"]
        assert checks.reports()[0]["run"] == run
