"""Run the example checks for real, and save them as files for the demo website.

uv run python web/export.py            all examples
uv run python web/export.py pauls      only this one

It needs the model server and the network, but no database. The website then only replays the files.
Use development events and published claims only, never a test event.
"""

import json
import shutil
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from skywitness import website
from skywitness.graph import unsaved_checks
from skywitness.imagery.webmap import FILES, map_folder

HERE = Path(__file__).parent


@dataclass(frozen=True)
class Example:
    text: str
    label: str
    marked: str  # the part of the text that is measured
    origin: str
    source: str | None = None  # a link to the published claim
    box: tuple[float, float, float, float] | None = None  # marked by hand if no place was found


WRITTEN = "We wrote this claim for the demo."
EXAMPLES = {
    "pauls": Example(
        "The fire near Paüls burned 5,000 hectares in July 2025.",
        "Fire, Spain",
        "5,000 hectares",
        WRITTEN,
    ),
    "al-massira": Example(
        "Between June 2022 and June 2024, Barrage Al Massira in Morocco shrank by roughly "
        "1,600 hectares.",
        "Lake, Morocco",
        "1,600 hectares",
        WRITTEN,
    ),
    "attabad": Example(
        "Attabad Lake in Hunza, Pakistan, has dried up, June 2026.",
        "Lake, Pakistan",
        "dried up",
        "Videos on X, Facebook and Instagram said this in June 2026.",
        "https://tribune.com.pk/story/2611643/fact-check-has-hunzas-attabad-lake-dried-into-a-"
        "desert-its-not-that-simple",
    ),
    "stimagka": Example(
        "A wildfire near Stimagka, Greece, burned about 540 hectares in July 2024.",
        "Fire, Greece",
        "540 hectares",
        WRITTEN,
        box=(22.6299, 37.8461, 22.7283, 37.9085),
    ),
    "arauco": Example(
        "Between 2020 and 2023, about 30,000 hectares of forest disappeared around Arauco, Chile.",
        "Forest, Chile",
        "30,000 hectares",
        WRITTEN,
    ),
    "paggaio": Example(
        "The wildfire near Paggaio, Greece, burned about 1,500 hectares between 22 August and "
        "4 September 2024.",
        "Fire under clouds",
        "1,500 hectares",
        WRITTEN,
    ),
}


def export(slug: str) -> None:
    example = EXAMPLES[slug]
    checks = unsaved_checks()
    check = checks.start(example.text)
    if check["status"] == "waiting":
        answer = {"bbox": example.box} if example.box else {"place": 0}
        check = checks.confirm(check["id"], answer)
    assert check["status"] == "done", check
    shown = website.shown(check)
    saved = {
        "slug": slug,
        "label": example.label,
        "text": example.text,
        "marked": example.marked,
        "origin": example.origin,
        "source": example.source,
        "checked_on": date.today().isoformat(),
        "result": check["result"],
        "claim": check.get("claim"),
        "card": shown.get("card"),
        "size": shown.get("size"),
        "pictures": None,
        "timeline": None,
    }
    if "measurement" in check:
        saved["pictures"] = website.drawn_map(check, finest_m=0)  # as sharp as the images are
        saved["timeline"] = website.timeline(check)
        folder = HERE / "public" / "checks" / slug
        folder.mkdir(parents=True, exist_ok=True)
        for name in FILES:
            shutil.copyfile(map_folder(check["id"]) / name, folder / name)
    (HERE / "src" / "checks" / f"{slug}.json").write_text(
        json.dumps(saved, indent=1, ensure_ascii=False) + "\n"
    )
    shown = saved["pictures"] and saved["pictures"]["drawn_ha"]
    print(slug, check["result"]["outcome"], check["result"]["reason"], f"drawn {shown} ha")
    # Nobody confirms the place here, so look at it: other places can have the same name.
    print("  at", check["place"]["name"] if "place" in check else "no place")


if __name__ == "__main__":
    for name in sys.argv[1:] or EXAMPLES:
        export(name)
