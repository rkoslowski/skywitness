import socket
from datetime import date

import numpy as np
import pytest
from rasterio.errors import RasterioIOError

from skywitness import pipeline
from skywitness.imagery import forest_map
from skywitness.imagery.forest_map import tile_name, tiles
from skywitness.imagery.window import GIVE_UP, Window
from skywitness.measure.forest import (
    NIR,
    SWIR,
    LostForest,
    comparison_days,
    measure_lost_forest,
    period_share,
)

TODAY = date(2026, 12, 27)
SWEDEN = (15, 60)
YEAR = (date(2022, 1, 1), date(2022, 12, 31))


@pytest.mark.parametrize(
    ("lon", "lat", "first", "last"),
    [
        (15, 60, date(2021, 7, 15), date(2023, 7, 15)),  # summer, when all trees have leaves
        (175, -38, date(2022, 1, 15), date(2023, 1, 15)),
        (-55, -7, date(2021, 8, 1), date(2023, 8, 1)),  # the dry season, when the sky is clear
        (-5, 5, date(2022, 2, 1), date(2023, 2, 1)),
        (113, 3, date(2021, 8, 1), date(2023, 8, 1)),  # Borneo is wet in February
    ],
)
def test_images_are_from_the_same_season_before_and_after(lon, lat, first, last) -> None:
    days = comparison_days(*YEAR, (lon, lat), TODAY)
    assert (days[0], days[-1]) == (first, last)


def test_there_is_one_image_for_every_year() -> None:
    # Cleared land can be green again after two years, so the first and the last image miss it.
    days = comparison_days(date(2019, 1, 1), date(2021, 12, 31), SWEDEN, TODAY)
    assert [day.year for day in days] == [2018, 2019, 2020, 2021, 2022]


def test_images_for_a_short_claim_lie_outside_its_period() -> None:
    days = comparison_days(date(2022, 7, 1), date(2022, 7, 31), SWEDEN, TODAY)
    assert days == [date(2021, 7, 15), date(2022, 7, 15), date(2023, 7, 15)]


def test_recent_claims_use_today_and_the_same_day_in_an_earlier_year() -> None:
    days = comparison_days(date(2026, 9, 1), date(2026, 12, 1), SWEDEN, TODAY)
    assert days == [date(2025, 12, 27), TODAY]


def window(ndmi: np.ndarray, clear=None, water=None) -> Window:
    """A window with the wanted moisture index: NIR + SWIR is always 0.4."""
    index = np.array(ndmi)
    return Window(
        bands={NIR: 0.2 * (1 + index), SWIR: 0.2 * (1 - index)},
        clear=np.ones(index.shape, bool) if clear is None else np.array(clear),
        water=np.zeros(index.shape, bool) if water is None else np.array(water),
    )


RNG = np.random.default_rng(0)
SIZE = 60
FOREST = 0.4 + RNG.normal(0, 0.01, (SIZE, SIZE))
COVER = np.full((SIZE, SIZE), 80)
ALL = SIZE * SIZE


def seen(fall: float = 0.0, rows: slice = slice(0, 6), shift: float = 0.0, **masks) -> Window:
    """The forest a year later. `rows` were cleared, and `shift` is what all of it changed."""
    after = FOREST + RNG.normal(0, 0.01, FOREST.shape) - shift
    after[rows] -= fall
    return window(after, **masks)


def lost(*windows: Window, cover: np.ndarray = COVER) -> LostForest:
    return measure_lost_forest(list(windows), cover, 1)


CLEARED = 6 * SIZE


def test_cleared_forest_is_measured() -> None:
    result = lost(seen(), seen(0.3))
    assert result.area_ha == pytest.approx(CLEARED, rel=0.05)
    assert result.low_ha <= result.area_ha <= result.high_ha
    assert result.forest_ha == ALL


def test_a_change_of_the_whole_forest_is_the_weather() -> None:
    assert lost(seen(), seen(shift=0.15)).area_ha == 0
    assert lost(seen(), seen(0.3, shift=0.15)).area_ha == pytest.approx(CLEARED, rel=0.05)


def test_small_falls_do_not_count_even_if_the_forest_hardly_varies() -> None:
    assert lost(seen(), seen(0.07)).area_ha == 0


def test_the_range_is_wider_where_the_forest_varies_more() -> None:
    noisy = window(FOREST + RNG.normal(0, 0.05, FOREST.shape))
    after = noisy.bands[NIR] / 0.2 - 1 + RNG.normal(0, 0.02, FOREST.shape)
    after[:6] -= 0.12
    result = lost(noisy, window(after))
    assert result.low_ha < result.area_ha < result.high_ha


def test_land_that_turned_green_again_still_counts() -> None:
    assert lost(seen(), seen()).area_ha == 0
    assert lost(seen(), seen(0.3), seen()).area_ha == pytest.approx(CLEARED, rel=0.05)


def test_each_place_counts_once() -> None:
    # Cleared, planted, cleared again.
    result = lost(seen(), seen(0.3), seen(), seen(0.3))
    assert result.area_ha == pytest.approx(CLEARED, rel=0.05)


def test_single_pixels_are_noise() -> None:
    after = FOREST.copy()
    after[30, 30] = -0.5
    result = lost(window(FOREST), window(after))
    assert (result.area_ha, result.high_ha) == (0, 0)


def test_only_forest_can_be_lost() -> None:
    fields = COVER.copy()
    fields[:6] = 10
    assert lost(seen(), seen(0.3), cover=fields).area_ha == 0
    assert lost(seen(), seen(0.3), cover=COVER * 0).area_ha == 0
    lake = np.zeros((SIZE, SIZE), bool)
    lake[:6] = True
    assert lost(seen(water=lake), seen(0.3)).area_ha == 0


def test_hidden_pixels_raise_the_estimate_but_not_the_low_bound() -> None:
    clear = np.ones((SIZE, SIZE), bool)
    clear[:, SIZE // 2 :] = False
    result = lost(seen(), seen(0.3, clear=clear))
    assert result.visible_share == 0.5
    assert result.area_ha == pytest.approx(CLEARED, rel=0.05)
    assert result.low_ha == pytest.approx(CLEARED / 2, rel=0.05)
    with pytest.raises(ValueError, match="nothing is visible"):
        lost(seen(), seen(clear=clear & False))


def test_share_of_the_time_between_the_images_that_the_claim_covers() -> None:
    days = (date(2021, 7, 15), date(2023, 7, 15))
    assert period_share(*YEAR, *days) == pytest.approx(0.5, abs=0.01)
    assert period_share(date(2020, 1, 1), date(2024, 1, 1), *days) == 1
    # Images lie up to 45 days inside a long period, and then the rest of it is covered.
    assert period_share(*YEAR, date(2022, 2, 1), date(2023, 2, 1)) == pytest.approx(0.91, abs=0.01)


@pytest.mark.parametrize(
    ("lon", "lat", "name"),
    [(-55.4, -7.0, "00N_060W"), (13.6, 60.0, "60N_010E"), (152.7, -26.2, "20S_150E")],
)
def test_map_tiles_are_named_after_their_upper_left_corner(lon, lat, name) -> None:
    assert tile_name(lon, lat) == name


def test_a_box_across_tiles_is_read_in_parts() -> None:
    parts = dict(tiles((-60.1, -0.1, -59.9, 0.1)))
    assert set(parts) == {"10N_070W", "10N_060W", "00N_070W", "00N_060W"}
    assert parts["00N_060W"] == (-60, -0.1, -59.9, 0)


def test_the_images_in_between_load_only_what_is_measured(monkeypatch: pytest.MonkeyPatch) -> None:
    loaded: dict[date, tuple[str, ...]] = {}

    def closest(collection: str, bbox: object, grid: object, bands: tuple[str, ...], day: date):
        loaded[day] = bands
        return [], None

    monkeypatch.setattr(pipeline, "closest_clear_pass", closest)
    monkeypatch.setattr(pipeline, "read_grid", lambda *_: None)
    claim = {"type": "forest_loss", "start": "2020-01-01", "end": "2022-12-31"}
    place = {"kind": "town", "bbox": [10.0, 50.0, 10.1, 50.1], "source": "node/1"}
    pipeline.find_images(claim, place)
    first, *between, last = (loaded[day] for day in sorted(loaded))
    assert first == last == (SWIR, NIR, "red")  # these two are also shown as pictures
    assert between and set(between) == {(SWIR, NIR)}


def test_a_server_that_stops_answering_does_not_block_forever(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with socket.create_server(("127.0.0.1", 0)) as silent:  # it accepts, and never answers
        port = silent.getsockname()[1]
        monkeypatch.setattr(forest_map, "URL", f"/vsicurl/http://127.0.0.1:{port}/map")
        monkeypatch.setitem(GIVE_UP, "GDAL_HTTP_LOW_SPEED_TIME", "1")
        with pytest.raises(RasterioIOError):
            forest_map.read_box("lossyear", (0.1, 40.1, 0.2, 40.2))
