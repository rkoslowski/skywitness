"""The demo website shows saved checks. They must be complete, and show what was measured."""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from skywitness.imagery.window import Window
from skywitness.measure import water, wildfire
from skywitness.pipeline import PIXEL_HA, Images
from web.export import EXAMPLES, MASK_RGB, measured_pixels

WEB = Path(__file__).parent.parent / "web"
SAVED = [json.loads(file.read_text()) for file in sorted((WEB / "src" / "checks").glob("*.json"))]


def window(bands: dict[str, np.ndarray]) -> Window:
    shape = next(iter(bands.values())).shape
    return Window(bands, np.ones(shape, dtype=bool), np.zeros(shape, dtype=bool))


def images(before: Window, after: Window) -> Images:
    return Images((0, 0, 1, 1), (), [], before, [], after)


def test_every_example_is_saved() -> None:
    assert {check["slug"] for check in SAVED} == set(EXAMPLES)


@pytest.mark.parametrize("check", SAVED, ids=lambda check: check["slug"])
def test_a_saved_check_is_complete(check: dict[str, Any]) -> None:
    card = check["card"]
    assert check["text"] == EXAMPLES[check["slug"]].text
    assert check["marked"] in check["text"]
    assert card["verdict"]["outcome"] == check["result"]["outcome"]
    assert not card["code_version"].endswith("-dirty")
    assert any("Copernicus Sentinel" in line for line in card["credits"])
    for scene in (card["before"], card["after"]):
        assert scene["day"] and scene["links"] and 0 < scene["visible_share"] <= 1
    folder = WEB / "public" / "checks" / check["slug"]
    for name in ("before.webp", "after.webp", "measured.png", "small.webp"):
        assert (folder / name).stat().st_size > 1000


def test_the_drawn_area_of_a_fire_is_the_measured_one() -> None:
    nir, swir = np.full((40, 40), 0.35), np.full((40, 40), 0.10)
    before = window({wildfire.NIR: nir, wildfire.SWIR: swir})
    burnt_nir, burnt_swir = nir.copy(), swir.copy()
    burnt_nir[10:30, 10:25], burnt_swir[10:30, 10:25] = 0.08, 0.25
    after = window({wildfire.NIR: burnt_nir, wildfire.SWIR: burnt_swir})
    drawn = measured_pixels({"type": "wildfire"}, images(before, after))
    fire, _ = wildfire.measure_largest_fire(before, after, PIXEL_HA)
    assert drawn.sum() == 20 * 15
    assert drawn.sum() * PIXEL_HA == pytest.approx(fire.area_ha)


def test_a_fire_that_was_followed_further_out_is_drawn_not_the_largest_one() -> None:
    nir, swir = np.full((40, 80), 0.35), np.full((40, 80), 0.10)
    before = window({wildfire.NIR: nir, wildfire.SWIR: swir})
    burnt_nir, burnt_swir = nir.copy(), swir.copy()
    for columns in (slice(0, 10), slice(40, 80)):
        burnt_nir[:, columns], burnt_swir[:, columns] = 0.08, 0.25
    after = window({wildfire.NIR: burnt_nir, wildfire.SWIR: burnt_swir})
    part = np.zeros((40, 80), dtype=bool)
    part[:, :10] = True
    drawn = measured_pixels({"type": "wildfire"}, images(before, after), part)
    assert drawn[:, :10].all() and not drawn[:, 10:].any()


def test_the_drawn_area_of_a_lake_is_the_water_that_is_gone() -> None:
    def lake(columns: int) -> Window:
        green, swir = np.full((20, 20), 0.10), np.full((20, 20), 0.30)
        swir[:, :columns] = 0.01
        return window({water.GREEN: green, water.SWIR: swir})

    drawn = measured_pixels({"type": "water_loss"}, images(lake(12), lake(5)))
    assert drawn[:, 5:12].all() and drawn.sum() == 20 * 7


def test_the_page_uses_the_colour_of_the_drawn_area() -> None:
    hex_colour = "#" + "".join(f"{value:02x}" for value in MASK_RGB)
    assert f"--measured: {hex_colour};" in (WEB / "src" / "styles.css").read_text()
