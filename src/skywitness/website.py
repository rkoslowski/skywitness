"""What the website shows of a check: the card, the map and the timeline. Both are made once."""

import json
import os
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from threading import Lock
from typing import Any

from skywitness import pipeline, progress
from skywitness.card import card
from skywitness.claims.numbers import size_text
from skywitness.imagery.timeline import clear_days
from skywitness.imagery.webmap import FILES, QUICK_M, load_mask, make_map, map_folder

Record = dict[str, Any]
AROUND_DAYS = 30  # the timeline starts this long before the first image, and ends after the last

# One map at a time: each one downloads images. Two people who open the same check get one map.
_drawing = Lock()


def folder() -> Path:
    """The built website. The README shows how to build it."""
    here = Path(__file__).parents[2] / "web" / "dist"
    return Path(os.environ.get("SKYWITNESS_WEB") or here)


def page() -> str:
    """The start page, marked so that it offers to check new claims."""
    file = folder() / "index.html"
    if not file.exists():
        return (
            "The website is not built. Run in the folder web: npm ci && npm run build. "
            "The API works without it, see /docs."
        )
    return file.read_text().replace('<html lang="en"', '<html lang="en" data-live', 1)


def shown(check: Record) -> Record:
    """Without the model calls and file paths, which are for the owner of the server."""
    names = ("id", "status", "text", "question", "result", "claim")
    view = {name: check[name] for name in names if name in check}
    view["marked"] = size_text(check["text"])
    if check["status"] == "running" and (step := progress.step(check["id"])):
        view |= {"step": step, "area": check["place"]["bbox"]}
    if check["status"] == "done" and (measured := check.get("measurement")):
        view["card"] = card(check)
        view["size"] = {name: measured[name] for name in ("unit", "best", "low", "high")}
    return view


def map_file(run: str, name: str) -> Path | None:
    path = map_folder(run) / name
    return path if name in FILES and path.exists() else None


def _once(file: Path, make: Callable[[], Any]) -> Any:
    """Read the saved answer, or make and save it. A half-written file never gets its final name."""
    with _drawing:
        if not file.exists():
            answer = make()
            file.parent.mkdir(parents=True, exist_ok=True)
            part = file.with_suffix(".part")
            part.write_text(json.dumps(answer))
            part.replace(file)
        return json.loads(file.read_text())


def _measurement(check: Record) -> Record:
    if check["status"] != "done" or "measurement" not in check:
        raise KeyError("nothing was measured")
    return check["measurement"]


def drawn_map(check: Record, finest_m: float = QUICK_M) -> Record:
    """Where the pictures lie. Raises KeyError if the check has no measurement."""
    measurement, place = _measurement(check), map_folder(check["id"])
    view = pipeline.PICTURE_BANDS[check["claim"]["type"]]
    if measurement.get("whole_region"):  # several passes over a large area, so more takes minutes
        finest_m = max(finest_m, measurement["resolution_m"])
    return _once(
        place / "map.json",
        lambda: make_map(measurement, view, load_mask(place / "mask.npz"), place, finest_m),
    )


def timeline(check: Record) -> list[Record]:
    """All satellite passes from before the first image to after the last one."""
    measurement = _measurement(check)
    around = timedelta(days=AROUND_DAYS)
    scenes = [measurement[name] for name in ("before", "after")]
    if look := measurement.get("first_look"):
        scenes.append(look["after"])
    days = [date.fromisoformat(scene["day"]) for scene in scenes]
    west, south, east, north = measurement["bbox"]
    return _once(
        map_folder(check["id"]) / "timeline.json",
        lambda: clear_days(
            measurement["collection"],
            (west, south, east, north),
            min(days) - around,
            min(max(days) + around, date.today()),
        ),
    )
