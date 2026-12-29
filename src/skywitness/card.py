"""The evidence card: everything needed to judge and repeat a verdict. SPEC section 7."""

import re
from datetime import date
from pathlib import Path
from typing import Any

from skywitness.imagery.search import LANDSAT
from skywitness.verdict.explain import CHANGES, LIMITS, amount, is_cut_off
from skywitness.version import shown_path

Record = dict[str, Any]

OUTCOMES = {  # as in web/src/checks.ts
    "supported": "Supported",
    "partly_checked": "Partly checked",
    "contradicted": "Contradicted",
    "cannot_tell": "Cannot tell",
    "declined": "Declined",
}

WHAT_IS_MEASURED = {
    "wildfire": "Burnt ground inside the largest burnt patch, without unburnt islands. News "
    "reports may give the area inside the outer line, which is larger.",
    "water_loss": "Open water surface in two images from the same season. The range is likely, not "
    "certain: it held the reference value for 9 of the 11 lakes we compared.",
    "forest_loss": "All forest lost in the area we searched, from one image per year. The first "
    "and the last can lie up to a year outside the claimed period, so part of the loss may be "
    "older or newer. Such sizes are rough.",
}


_FARM_FIELDS = "without unburnt islands and without patches that lie mostly on farm fields."
ALL_PATCHES = f"Burnt ground in all patches we found around the place, {_FARM_FIELDS}"
WHOLE_REGION = f"Burnt ground in all patches inside the border of the region, {_FARM_FIELDS}"

# For a lake claim about a change within less than a year.
WITHIN_THE_PERIOD = (
    "Open water surface in two images from inside the claimed period. Many lakes rise and fall "
    "every year, and we did not compare with a normal year."
)


def title(check: Record) -> str:
    """The verdict comes first, so that a link never spreads a wrong claim as if it were true."""
    if check["status"] != "done":
        return f"Not checked yet: {check['text']}"
    return f"{OUTCOMES[check['result']['outcome']]}: {check['text']}"


def with_long_days(text: str) -> str:
    """ "2025-06-28" becomes "28 June 2025"."""

    def long(found: re.Match[str]) -> str:
        day = date.fromisoformat(found[0])
        return f"{day.day} {day:%B %Y}"

    return re.sub(r"\d{4}-\d{2}-\d{2}", long, text)


def what_is_measured(claim: Record, measurement: Record) -> str:
    if measurement.get("whole_region"):
        return WHOLE_REGION
    if "largest_ha" in measurement:
        return ALL_PATCHES
    return WITHIN_THE_PERIOD if claim.get("within") else WHAT_IS_MEASURED[claim["type"]]


def credits(measurement: Record, place: Record) -> list[str]:
    scenes = [measurement["before"], measurement["after"], *measurement.get("between", [])]
    if look := measurement.get("first_look"):
        scenes.append(look["after"])
    years = sorted({scene["day"][:4] for scene in scenes})
    lines = [
        f"Landsat images of {', '.join(years)} courtesy of the U.S. Geological Survey"
        if measurement.get("collection") == LANDSAT
        else f"Contains modified Copernicus Sentinel data {', '.join(years)}"
    ]
    if "forest_ha" in measurement:
        lines.append("Source: Hansen/UMD/Google/USGS/NASA (forest map), CC BY 4.0")
    if "others_ha" in measurement or "whole_region" in measurement:
        lines.append("Farm fields: © ESA WorldCover project 2021, CC BY 4.0")
    if place["source"] != "user":
        lines.append("Place data © OpenStreetMap contributors, ODbL")
    return lines


def card(check: Record) -> Record:
    """Only for a finished check with a measurement."""
    claim, place, measured = check["claim"], check["place"], check["measurement"]
    unit = measured["unit"]
    return {
        "verdict": check["verdict"],
        "explanation": check["explanation"]["text"],
        "claimed": claim["claimed"] and f"{amount(claim['claimed'], claim['claimed_unit'])}",
        "measured": amount(measured["best"], unit),
        "range": [amount(measured["low"], unit), amount(measured["high"], unit)],
        "cut_off": is_cut_off(measured),
        "what_is_measured": what_is_measured(claim, measured),
        "limit": LIMITS[claim["type"]],
        "visible_share": measured["visible_share"],
        "resolution_m": measured["resolution_m"],
        "before": measured["before"],
        "after": measured["after"],
        "between": measured.get("between", []),
        "first_look": measured.get("first_look"),
        "place": {"name": place["name"], "source": place["source"], "searched": measured["bbox"]},
        "whole_region": measured.get("whole_region", False),
        "region": claim["place"] if claim.get("region") else None,
        "method": measured["method"],
        "code_version": measured["code_version"],
        "credits": credits(measured, place),
    }


def as_text(check: Record) -> str:
    """For the command line."""
    if "measurement" not in check:
        result = check["result"]
        return f"{result['outcome'].upper()} ({result['reason']})\n{result['text']}"
    shown = card(check)
    verdict, region = shown["verdict"], shown["region"]
    sure = f", {verdict['confidence']} confidence" if verdict["confidence"] else ""
    lines = [
        f"{verdict['outcome'].upper()} ({verdict['reason']}{sure})",
        shown["explanation"],
        "",
        f"Claimed   {shown['claimed'] or 'no size'}",
        f"Measured  {shown['measured']} {CHANGES[check['claim']['type']]}, "
        f"likely between {shown['range'][0]} and {shown['range'][1]}",
        f"          {shown['what_is_measured']}",
    ]
    if shown["cut_off"]:
        lines.append(
            "          It goes on outside the area we searched, so the change may be larger."
        )
    if days := [scene["day"] for scene in shown["between"]]:
        lines.append(f"          also compared with the images of {', '.join(days)}")
    if look := shown["first_look"]:
        lines.append(f"          the image of {look['after']['day']} was not enough to decide")
        lines += [f"          {link}" for link in look["after"]["links"]]
    for name in ("before", "after"):
        scene = shown[name]
        days = ", ".join(scene.get("days", [scene["day"]]))
        lines.append(
            f"{name.capitalize():<10}{days}, {shown['resolution_m']} m, "
            f"{scene['visible_share']:.0%} visible"
        )
        lines += [f"          {link}" for link in scene["links"]]
        picture = check["measurement"]["pictures"][name]
        lines.append(
            f"          picture: {shown_path(picture)}"
            if Path(picture).exists()
            else "          picture: deleted, but the links above still work"
        )
    about = (
        [f"          The claim is about {region}. We checked only this place."] if region else []
    )
    lines += [
        f"Visible   {shown['visible_share']:.0%} in both images",
        f"Place     {shown['place']['name']} ({shown['place']['source']})",
        *about,
        f"Method    {shown['method']['name']}, version {shown['code_version']}",
        f"Limit     {shown['limit']}",
        *shown["credits"],
        f"Check     {check['id']}",
    ]
    return "\n".join(lines)
