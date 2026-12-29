import json
import os
from pathlib import Path

import pytest

from skywitness.claims import places


def found(name: str, box: tuple[float, float, float, float], osm_id: int = 1) -> dict[str, object]:
    south, north, west, east = box
    return {
        "display_name": name,
        "boundingbox": [str(v) for v in (south, north, west, east)],
        "category": "boundary",
        "addresstype": "village",
        "osm_type": "relation",
        "osm_id": osm_id,
    }


PAULS = found("Paüls, Spain", (40.85, 40.95, 0.35, 0.47))
SPAIN = found("Spain", (36.0, 43.8, -9.4, 3.4))


def test_reading_an_answer() -> None:
    place = places.read_places([PAULS])[0]
    assert place.bbox == (0.35, 40.85, 0.47, 40.95)  # west, south, east, north
    assert place.source == "relation/1"
    assert place.size_km == pytest.approx(11.1, abs=0.1)


def test_countries_are_too_large_to_search() -> None:
    assert [p.name for p in places.read_places([SPAIN, PAULS])] == ["Paüls, Spain"]


def test_a_cafe_is_not_a_place() -> None:
    cafe = found("Central, Funchal", (32.65, 32.65, -16.91, -16.91)) | {"category": "amenity"}
    assert places.read_places([cafe]) == []


def test_widening_adds_the_same_distance_on_all_sides() -> None:
    west, south, east, north = places.widen((10.0, 60.0, 10.0, 60.0), 11.132)
    assert (north - 60, 60 - south) == pytest.approx((0.1, 0.1))
    assert (east - 10, 10 - west) == pytest.approx((0.2, 0.2), abs=1e-4)  # degrees shrink north


def test_each_name_is_asked_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def ask(query: str, folder: Path) -> list[dict[str, object]]:
        asked.append(query)
        return [PAULS] if query.startswith("Pa") else []

    monkeypatch.setenv("SKYWITNESS_CACHE", str(tmp_path))
    monkeypatch.setattr(places, "_ask", ask)
    assert places.find_places("Paüls, Spain") == places.find_places("  paüls,  Spain ")
    for _ in range(2):
        with pytest.raises(places.PlaceUnclear, match="Nowhere"):
            places.find_places("Nowhere")
    assert asked == ["Paüls, Spain", "Nowhere"]


def test_a_broken_or_old_empty_answer_is_asked_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers: list[list[dict[str, object]]] = [[], [PAULS], [PAULS]]
    monkeypatch.setenv("SKYWITNESS_CACHE", str(tmp_path))
    monkeypatch.setattr(places, "_ask", lambda query, folder: answers.pop(0))
    assert places.look_up("Paüls") == []
    (stored,) = (tmp_path / "places").glob("*.json")
    os.utime(stored, (0, 0))  # asked long ago: the place may be on the map now
    assert places.look_up("Paüls") == [PAULS]
    os.utime(stored, (0, 0))
    assert places.look_up("Paüls") == [PAULS] and len(answers) == 1  # a found place is kept
    stored.write_text('[{"display_na')  # the program was stopped while it saved
    assert places.look_up("Paüls") == [PAULS] and not answers


def test_requests_keep_their_distance(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Answer:
        def __enter__(self) -> "Answer":
            return self

        def __exit__(self, *_: object) -> None: ...

        def read(self) -> bytes:
            return json.dumps([]).encode()

    waits: list[float] = []
    clients: list[str | None] = []

    def urlopen(request: places.urllib.request.Request, timeout: int) -> Answer:
        clients.append(request.get_header("User-agent"))
        return Answer()

    monkeypatch.setattr(places.time, "sleep", waits.append)
    monkeypatch.setattr(places.urllib.request, "urlopen", urlopen)
    places._ask("a", tmp_path)
    places._ask("b", tmp_path)
    assert len(waits) == 1 and 0.9 < waits[0] <= places.WAIT_S
    assert clients == [places.DEFAULT_CLIENT] * 2


def test_the_named_place_is_the_best_match_whatever_its_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cafe = PAULS | {"category": "amenity"}
    answers = {"Spain": [SPAIN], "Mixed": [cafe, SPAIN, PAULS], "Paüls": [PAULS, SPAIN], "No": []}
    monkeypatch.setenv("SKYWITNESS_CACHE", str(tmp_path))
    monkeypatch.setattr(places, "_ask", lambda query, folder: answers[query])
    named = {name: places.named_place(name) for name in answers}
    assert {name: place and place.name for name, place in named.items()} == {
        "Spain": "Spain",
        "Mixed": "Spain",
        "Paüls": "Paüls, Spain",
        "No": None,
    }
    with pytest.raises(places.PlaceUnclear, match="too large to check as a whole"):
        places.find_places("Spain")
