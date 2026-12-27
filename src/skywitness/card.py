"""The evidence card: everything needed to judge and repeat a verdict. SPEC section 7."""

from typing import Any

from skywitness.verdict.explain import CHANGES, LIMITS, amount
from skywitness.version import shown_path

Record = dict[str, Any]


def credits(measurement: Record, place: Record) -> list[str]:
    years = sorted({measurement[name]["day"][:4] for name in ("before", "after")})
    lines = [f"Contains modified Copernicus Sentinel data {', '.join(years)}"]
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
        "what_is_measured": (
            "Burnt ground inside the largest burnt patch, without unburnt islands. News reports "
            "may give the area inside the outer line, which is larger."
            if claim["type"] == "wildfire"
            else "Open water surface in two images from the same season. The range is likely, not "
            "certain: it held the reference value for 9 of the 11 lakes we compared."
        ),
        "limit": LIMITS[claim["type"]],
        "visible_share": measured["visible_share"],
        "resolution_m": measured["resolution_m"],
        "before": measured["before"],
        "after": measured["after"],
        "place": {"name": place["name"], "source": place["source"], "searched": measured["bbox"]},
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
    verdict = shown["verdict"]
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
    for name in ("before", "after"):
        scene = shown[name]
        lines.append(
            f"{name.capitalize():<10}{scene['day']}, {shown['resolution_m']} m, "
            f"{scene['visible_share']:.0%} visible"
        )
        lines += [f"          {link}" for link in scene["links"]]
        lines.append(f"          picture: {shown_path(check['measurement']['pictures'][name])}")
    lines += [
        f"Visible   {shown['visible_share']:.0%} in both images",
        f"Place     {shown['place']['name']} ({shown['place']['source']})",
        f"Method    {shown['method']['name']}, version {shown['code_version']}",
        f"Limit     {shown['limit']}",
        *shown["credits"],
        f"Check     {check['id']}",
    ]
    return "\n".join(lines)
