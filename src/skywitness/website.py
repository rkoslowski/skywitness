"""What the website shows of a check: its page, the card, the map and the timeline.

The map and the timeline are made once.
"""

import json
import os
import re
import time
from collections.abc import Callable
from datetime import date, timedelta
from html import escape
from pathlib import Path
from threading import Lock
from typing import Any

from skywitness import pipeline, progress, shared
from skywitness.card import card, title, with_long_days
from skywitness.claims.numbers import size_text
from skywitness.imagery.timeline import clear_days
from skywitness.imagery.webmap import FILES, QUICK_M, load_mask, make_map, map_folder
from skywitness.version import cache_folder

Record = dict[str, Any]
AROUND_DAYS = 30  # the timeline starts this long before the first image, and ends after the last

KEEP_PICTURES_DAYS = 90  # decided by the owner on 29 December 2026. Checks are kept for good.

# One map at a time: each one downloads images. Two people who open the same check get one map.
_drawing = Lock()


def folder() -> Path:
    """The built website. The README shows how to build it."""
    here = Path(__file__).parents[2] / "web" / "dist"
    return Path(os.environ.get("SKYWITNESS_WEB") or here)


def page(name: str | None = None, preview: str = "") -> str:
    """The website, marked so that it offers to check new claims. `preview` is HTML."""
    file = folder() / "index.html"
    if not file.exists():
        return (
            "The website is not built. Run in the folder web: npm ci && npm run build. "
            "The API works without it, see /docs."
        )
    html = file.read_text().replace('<html lang="en"', '<html lang="en" data-live', 1)
    # All addresses in the page are relative, and the page of a check lies one folder deeper.
    html = html.replace("<head>", '<head>\n    <base href="/" />', 1)
    if name:
        html = re.sub("<title>.*?</title>", lambda _: f"<title>{escape(name)}</title>", html)
    if preview:
        html = re.sub(r'<meta\s+name="description".*?/>', lambda _: preview, html, flags=re.DOTALL)
    return html


def check_page(check: Record, server: str) -> str:
    """The page of one check. Other sites read its title, text and picture to show a preview."""
    if check["status"] != "done" or "measurement" not in check:
        return page(title(check))
    text = with_long_days(check["result"]["text"])
    tags = {
        "og:type": "article",
        "og:site_name": "Skywitness",
        "og:title": title(check),
        "og:description": text,
        "og:url": f"{server}check/{check['id']}",
    }
    images = {
        "og:image": f"{server}checks/{check['id']}/preview.jpg",
        "og:image:width": shared.PREVIEW_PX[0],
        "og:image:height": shared.PREVIEW_PX[1],
        "og:image:alt": f"Satellite images from before and after. {title(check)}",
    }
    drawable = any((map_folder(check["id"]) / name).exists() for name in ("map.json", "mask.npz"))
    if drawable:
        tags |= images
    lines = [f'<meta property="{name}" content="{escape(str(v))}" />' for name, v in tags.items()]
    lines.append(f'<meta name="description" content="{escape(text)}" />')
    if drawable:
        lines.append('<meta name="twitter:card" content="summary_large_image" />')
    return page(title(check), "\n    ".join(lines))


def shown(check: Record) -> Record:
    """Without the model calls and file paths, which are for the owner of the server."""
    names = ("id", "status", "text", "question", "result", "claim")
    view = {name: check[name] for name in names if name in check}
    view |= {"marked": size_text(check["text"]), "title": title(check)}
    if check["status"] == "done":
        view["checked_on"] = check["changed"][:10]
    if check["status"] == "running" and (step := progress.step(check["id"])):
        view |= {"step": step, "area": check["place"]["bbox"]}
    if check["status"] == "done" and (measured := check.get("measurement")):
        view["card"] = card(check)
        view["size"] = {name: measured[name] for name in ("unit", "best", "low", "high")}
    return view


def listed(check: Record) -> Record:
    """One line of the history."""
    view = {name: check[name] for name in ("id", "status", "text", "begun")}
    if check["status"] == "done":
        view["outcome"] = check["result"]["outcome"]
    return view | {"picture": map_file(check["id"], "small.webp") is not None}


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


def delete_old_pictures() -> None:
    """The outline of what was measured stays, so that an old map can be drawn again."""
    oldest = time.time() - KEEP_PICTURES_DAYS * 86400
    pictures = (("maps", ("map.json", *FILES)), ("pictures", ("before.jpg", "after.jpg")))
    for kind, names in pictures:
        for folder in (cache_folder() / kind).glob("*"):
            if not re.fullmatch(r"[0-9a-f-]{36}", folder.name):
                continue
            with _drawing:
                files = [folder / name for name in names if (folder / name).exists()]
                if not files or max(file.stat().st_mtime for file in files) > oldest:
                    continue
                for file in files:  # map.json first: without it, the rest is drawn again
                    file.unlink(missing_ok=True)
                if not any(folder.iterdir()):
                    folder.rmdir()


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


def picture(check: Record, draw: Callable[[Record, Record, Path], bytes]) -> bytes:
    """`draw` is shared.preview or shared.card_picture. Not saved, because it takes no time."""
    return draw(check, drawn_map(check), map_folder(check["id"]))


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
