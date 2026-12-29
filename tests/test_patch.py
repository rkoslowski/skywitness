import numpy as np
import pytest

from skywitness.imagery.window import Window
from skywitness.measure.patch import largest_patch
from skywitness.measure.wildfire import (
    DNBR,
    NIR,
    RDNBR,
    SWIR,
    index_fall,
    measure_all_fires,
    measure_burnt_area,
    measure_largest_fire,
)


def windows(fall: np.ndarray, start: float = 0.6, clear: np.ndarray | None = None):
    """Before and after windows in which the burn index falls by `fall`."""

    def window(index: np.ndarray, clear: np.ndarray) -> Window:
        bands = {NIR: 0.2 * (1 + index), SWIR: 0.2 * (1 - index)}
        return Window(bands, clear, np.zeros(index.shape, bool))

    everywhere = np.ones(fall.shape, bool)
    before = window(np.full(fall.shape, start), everywhere)
    return before, window(start - fall, everywhere if clear is None else clear)


def fire_and_fields() -> np.ndarray:
    """A fire of 1,200 pixels, two fields of 400 far away, and scattered single pixels."""
    fall = np.zeros((200, 200))
    fall[20:50, 20:60] = 0.7
    fall[120:140, 20:40] = fall[120:140, 100:120] = 0.7
    fall[::9, 150::9] = 0.7
    return fall


def test_only_the_largest_patch_is_kept() -> None:
    patch = largest_patch(fire_and_fields() > 0.27)
    assert patch is not None
    assert patch[20:50, 20:60].all() and patch[15, 15]  # with a margin
    assert not patch[100:].any() and not patch[:, 150:].any()


def test_cells_that_touch_at_a_corner_belong_together() -> None:
    changed = np.zeros((60, 60), bool)
    changed[0:10, 0:10] = changed[10:20, 10:20] = changed[40:50, 40:50] = True
    patch = largest_patch(changed)
    assert patch is not None and patch[:20, :20].all() and not patch[40:, 40:].any()


def test_a_smaller_patch_is_kept_if_it_is_the_one_asked_for() -> None:
    field = np.zeros((200, 200), bool)
    field[125:130, 25:30] = True
    patch = largest_patch(fire_and_fields() > 0.27, field)
    assert patch is not None and patch[120:140, 20:40].all() and not patch[:60].any()
    assert largest_patch(fire_and_fields() > 0.27, np.zeros((200, 200), bool)) is None


def test_scattered_pixels_are_no_patch() -> None:
    changed = np.zeros((95, 43), bool)  # not a multiple of the cell size
    changed[::7, ::7] = True
    assert largest_patch(changed) is None
    assert largest_patch(~changed).shape == (95, 43)  # type: ignore[union-attr]


def test_fields_do_not_count_as_fire() -> None:
    before, after = windows(fire_and_fields())
    assert measure_burnt_area(before, after, 1).area_ha > 2000
    fire, patch = measure_largest_fire(before, after, 1)
    assert (fire.area_ha, fire.low_ha, fire.high_ha) == (1200, 1200, 1200)
    assert patch is not None


def test_no_fire_leaves_the_scattered_pixels_as_doubt() -> None:
    fall = np.zeros((100, 100))
    fall[::10, ::10] = 0.7
    result, patch = measure_largest_fire(*windows(fall), 1)
    assert (result.area_ha, result.low_ha, result.high_ha, patch) == (0, 0, 100, None)


def test_a_cloud_over_the_fire_counts_more_than_one_elsewhere() -> None:
    clear = np.ones((200, 200), bool)
    clear[20:50, 20:35] = False  # 1% of the window, but 18% of the fire and its margin
    result, _ = measure_largest_fire(*windows(fire_and_fields(), clear=clear), 1)
    assert round(result.visible_share, 2) == 0.82


def test_the_relative_method_sees_fire_on_sparse_ground() -> None:
    before, after = windows(np.full((2, 2), 0.2), start=0.04)
    assert measure_burnt_area(before, after, 1, DNBR).area_ha == 0
    assert measure_burnt_area(before, after, 1, RDNBR).area_ha == 4
    np.testing.assert_allclose(index_fall(before, after, RDNBR), 1.0)


@pytest.mark.parametrize("side", [np.s_[:30, 80:120], np.s_[-30:], np.s_[:, :30], np.s_[:, -30:]])
def test_a_fire_that_reaches_the_edge_is_cut_off(side: tuple[slice, ...]) -> None:
    fall = np.zeros((195, 203))  # not a multiple of the cell size
    fall[side] = 0.7
    fire, _ = measure_largest_fire(*windows(fall), 1)
    assert fire.cut_off


def test_only_the_measured_fire_can_be_cut_off() -> None:
    fall = fire_and_fields()
    assert not measure_largest_fire(*windows(fall), 1)[0].cut_off
    fall[120:140, :20] = 0.7  # a smaller field reaches the edge
    assert not measure_largest_fire(*windows(fall), 1)[0].cut_off


def test_other_burnt_patches_are_counted_apart() -> None:
    before, after = windows(fire_and_fields())
    fire, _ = measure_largest_fire(before, after, 1)
    # The two fields. The scattered single pixels are no patch.
    assert (fire.area_ha, fire.others_ha) == (1200, 800)


def test_patches_on_farm_fields_are_no_fires() -> None:
    fall, fields = fire_and_fields(), np.zeros((200, 200), bool)
    fields[110:150] = True  # the two small patches
    fire, _ = measure_largest_fire(*windows(fall), 1, fields=fields)
    assert (fire.area_ha, fire.others_ha) == (1200, 0)
    fire, _ = measure_largest_fire(*windows(fall), 1, fields=~fields)  # and now the large one
    assert (fire.area_ha, fire.others_ha) == (400, 400)


def test_a_fire_may_burn_some_fields() -> None:
    fields = np.zeros((200, 200), bool)
    fields[20:30] = True  # a third of the fire
    assert measure_largest_fire(*windows(fire_and_fields()), 1, fields=fields)[0].area_ha == 1200


def test_all_fires_of_a_region_are_added_inside_its_border() -> None:
    fall = np.zeros((90, 90))
    fall[3:9, 3:9] = fall[30:36, 30:36] = fall[60:66, 60:66] = fall[30:36, 60:66] = 0.7
    inside, fields, clear = np.ones(fall.shape, bool), np.zeros(fall.shape, bool), fall < 1
    inside[:, 50:] = False
    fields[:12, :12] = True
    clear[80:] = False
    burnt, pixels = measure_all_fires(*windows(fall, clear=clear), 1, fields, inside)
    assert pixels.sum() == 36 and pixels[30:36, 30:36].all()
    assert burnt.visible_share == pytest.approx(8 / 9)
    assert (burnt.low_ha, burnt.area_ha) == (36, pytest.approx(36 * 9 / 8))


def test_a_single_fire_has_nothing_elsewhere() -> None:
    fall = np.zeros((100, 100))
    fall[20:50, 20:60] = 0.7
    assert measure_largest_fire(*windows(fall), 1)[0].others_ha == 0


def test_the_bounds_of_a_region_only_count_ground_in_and_around_its_fires() -> None:
    fall = np.zeros((90, 90))
    fall[30:36, 30:36] = 0.7  # a fire
    fall[36, 30:36] = 0.4  # its lightly burnt edge
    fall[60:80, 60:80] = 0.4  # dry meadows far away
    everywhere, nowhere = np.ones(fall.shape, bool), np.zeros(fall.shape, bool)
    burnt, _ = measure_all_fires(*windows(fall), 1, nowhere, everywhere)
    assert (burnt.low_ha, burnt.area_ha, burnt.high_ha) == (36, 36, 42)


def test_a_fire_that_touches_harvested_fields_is_not_lost_with_them() -> None:
    fall, fields = np.zeros((200, 200)), np.zeros((200, 200), bool)
    fall[20:50, 20:60] = 0.7  # the fire
    fall[50:120, 20:60] = 0.7  # right beside it, and larger
    fields[50:120, 20:60] = True
    fire, patch = measure_largest_fire(*windows(fall), 1, fields=fields)
    assert patch is not None
    # Only the fields right at its edge still count.
    assert fire.area_ha == pytest.approx(1200, rel=0.35)


def test_changed_fields_that_touch_the_fire_widen_its_range() -> None:
    """They burned or they were harvested, and the images cannot tell."""
    fall, fields = fire_and_fields(), np.zeros((200, 200), bool)
    fall[20:50, 60:120] = 0.7
    fields[:, 60:] = True
    fire, _ = measure_largest_fire(*windows(fall), 1, fields=fields)
    # The first 200 m next to the fire always count.
    assert (fire.area_ha, fire.low_ha, fire.high_ha) == (1500, 1500, 3000)
    assert fire.others_ha == fire.others_high_ha == 400  # the other far patch lies on fields
    fall[120:140, 40:70] = 0.7  # now fields touch that far patch as well
    fields[120:140, 40:] = True
    fire, _ = measure_largest_fire(*windows(fall), 1, fields=fields)
    assert (fire.high_ha, fire.others_ha, fire.others_high_ha) == (3000, 400, 1000)
    region, _ = measure_all_fires(
        *windows(fall), 1, fields=fields, inside=np.ones((200, 200), bool)
    )
    assert region.area_ha < 1700 and region.high_ha == pytest.approx(4000, rel=0.01)
