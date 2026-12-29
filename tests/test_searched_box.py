"""How far around the confirmed place we look."""

import pytest

from skywitness.claims.places import KM_PER_DEGREE
from skywitness.pipeline import checks_only_a_part, searched_box

BOX = [0.0, 0.1, 0.02, 0.12]
POINT = [0.0, 0.1, 0.0, 0.1]


@pytest.mark.parametrize(
    ("change", "kind", "bbox", "margin_km"),
    [
        ("water_loss", "reservoir", BOX, 0.5),
        ("water_loss", "marked", BOX, 0.5),  # the user drew the lake
        ("water_loss", "marked", POINT, 10),  # a point does not say how large the lake is
        ("water_loss", "village", BOX, 10),
        ("wildfire", "reservoir", BOX, 10),  # a fire at a lake is not in the lake
        ("wildfire", "marked", BOX, 10),
        ("forest_loss", "natural", BOX, 10),
    ],
)
def test_only_a_lake_claim_stays_at_the_lake(
    change: str, kind: str, bbox: list[float], margin_km: float
) -> None:
    source = "user" if kind == "marked" else "way/1"
    south = searched_box({"kind": kind, "bbox": bbox, "source": source}, change)[1]
    assert (bbox[1] - south) * KM_PER_DEGREE == pytest.approx(margin_km, abs=0.01)


def test_a_lake_marked_inside_the_named_village_is_not_a_part_of_it() -> None:
    lake = {"kind": "marked", "bbox": BOX, "source": "user"}
    village = {"kind": "village", "bbox": [-0.05, 0.05, 0.05, 0.15], "source": "way/2"}
    assert not checks_only_a_part(lake, village, "water_loss")
