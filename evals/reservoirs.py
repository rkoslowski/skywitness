"""Build the list of reservoirs for the evals from JRC Global Surface Water.

Run by hand: uv run python -m evals.reservoirs
The split is made from the names and places alone. Water data is only read for development
reservoirs, so nothing is known about the test ones.
"""

import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.windows import from_bounds

from evals.events import cell, in_dev
from skywitness.claims.places import PlaceUnclear, find_places, widen

OUTPUT = Path(__file__).parent / "data" / "reservoirs.json"
# Mirror linked from the JRC download page. Version 1.5 has monthly maps for 2022 to 2024.
JRC_URL = (
    "/vsicurl/https://s3.waw4-1.cloudferro.com/swift/v1/global-surface-water/"
    "download2024/monthlyhistory/VER1-5"
)
TILE_DEG = 10
NO_DATA, WATER = 0, 2
YEARS = (2022, 2023, 2024)

MARGIN_KM = 0.5
MIN_KNOWN_SHARE = 0.98  # share of the box that JRC could see in a month
MIN_LOSS_HA = 100
MIN_LOSS_SHARE = 0.25

# Chosen from general knowledge, before looking at any data: reservoirs in regions that had
# droughts between 2022 and 2024.
CANDIDATES = (
    ("Pantà de Sau", "Spain"),
    ("Embalse de La Viñuela", "Málaga, Spain"),
    ("Embalse de Iznájar", "Spain"),
    ("Embalse de Guadalteba", "Spain"),
    ("Pantà de Darnius Boadella", "Spain"),
    ("Embalse de La Serena", "Spain"),
    ("Embalse de Entrepeñas", "Spain"),
    ("Lago Pozzillo", "Italy"),
    ("Lago Omodeo", "Italy"),
    ("Mornos Lake", "Greece"),
    ("Lake Plastiras", "Greece"),
    ("Barrage Al Massira", "Morocco"),
    ("Barrage Bin el Ouidane", "Morocco"),
    ("Lac Sidi Salem", "Tunisia"),
    ("Lake Hamrin", "Iraq"),
    ("Lake Dukan", "Iraq"),
    ("Embalse Paso Severino", "Uruguay"),
    ("Amistad Reservoir", "United States"),
    ("Falcon Lake", "United States"),
    ("Elephant Butte Lake", "United States"),
    ("Canyon Lake", "Texas, United States"),
    ("Medina Lake", "Texas, United States"),
    ("Lago Toronto", "Mexico"),
    ("Presa Vicente Guerrero", "Mexico"),
    ("Presa Valle de Bravo", "Mexico"),
    ("Krishnarajasagara", "India"),
    ("Tungabhadra Reservoir", "India"),
    ("Nagarjuna Sagar", "India"),
    ("Lake Mutirikwi", "Zimbabwe"),
    ("Lake Itezhi-Tezhi", "Zambia"),
    ("Hartbeespoort Dam", "South Africa"),
    ("Clanwilliam Dam", "South Africa"),
    ("Embalse de Alarcón", "Spain"),
    ("Embalse de Buendía", "Spain"),
    ("Embalse del Negratín", "Spain"),
    ("Lake Marathon", "Greece"),
    ("Kouris Dam", "Cyprus"),
    ("Barrage Mohammed V", "Morocco"),
    ("Barrage Idriss I", "Morocco"),
    ("Choke Canyon Reservoir", "United States"),
    ("Lake Corpus Christi", "United States"),
    ("Lake Travis", "United States"),
    ("O. C. Fisher Lake", "United States"),
    ("Presa El Cuchillo", "Mexico"),
    ("Presa Marte R. Gómez", "Mexico"),
    ("Embalse La Paloma", "Chile"),
    ("Embalse Puclaro", "Chile"),
    ("Lake Chivero", "Zimbabwe"),
    ("Theewaterskloof Dam", "South Africa"),
    ("Lake Eppalock", "Australia"),
)

Json = dict[str, Any]


def tile_name(lon: float, lat: float) -> str:
    """The tile is named after its upper left corner."""
    west = math.floor(lon / TILE_DEG) * TILE_DEG
    north = math.ceil(lat / TILE_DEG) * TILE_DEG
    return f"{abs(west)}{'W' if west < 0 else 'E'}_{abs(north)}{'S' if north < 0 else 'N'}"


def pixel_ha(lat: float, size_deg: float) -> float:
    """Pixels are equal in degrees, so they get narrower away from the equator."""
    side_m = size_deg * 111_320
    return side_m * side_m * math.cos(math.radians(lat)) / 10_000


def read_month(bbox: list[float], month: str) -> tuple[float, float]:
    """Water in hectares, and the share of the box that was seen."""
    west, south, east, north = bbox
    path = f"{JRC_URL}/{month[:4]}/{month}/monthlyhistory_{tile_name(west, north)}_v1_5_{month}.tif"
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rasterio.open(path) as file:
        values = file.read(1, window=from_bounds(west, south, east, north, file.transform))
        size_deg = file.res[0]
    water_ha = float((values == WATER).sum() * pixel_ha((south + north) / 2, size_deg))
    return round(water_ha, 1), round(float(np.mean(values != NO_DATA)), 4)


def largest_loss(months: dict[str, tuple[float, float]]) -> Json | None:
    """The same calendar month in two years, both well seen, with the most water lost."""
    known = {m: ha for m, (ha, share) in months.items() if share >= MIN_KNOWN_SHARE}
    pairs = [
        (known[a] - known[b], a, b)
        for a in known
        for b in known
        if a < b and a[5:] == b[5:] and known[a] > 0
    ]
    if not pairs:
        return None
    loss_ha, before, after = max(pairs)
    if loss_ha < MIN_LOSS_HA or loss_ha / known[before] < MIN_LOSS_SHARE:
        return None
    return {
        "before": before.replace("_", "-"),
        "after": after.replace("_", "-"),
        "before_ha": known[before],
        "after_ha": known[after],
        "loss_ha": round(loss_ha, 1),
        "loss_percent": round(100 * loss_ha / known[before], 1),
    }


def stable_pair(months: dict[str, tuple[float, float]]) -> list[str] | None:
    """The same calendar month in two years without a loss, for claims with a wrong date."""
    known = {m: ha for m, (ha, share) in months.items() if share >= MIN_KNOWN_SHARE}
    pairs = [
        (abs(known[a] - known[b]) / known[a], a, b)
        for a in known
        for b in known
        if a < b and a[5:] == b[5:] and known[a] >= MIN_LOSS_HA and known[b] >= 0.95 * known[a]
    ]
    return [m.replace("_", "-") for m in min(pairs)[1:]] if pairs else None


def locate(name: str, country: str) -> Json | None:
    try:
        found = find_places(f"{name}, {country}")
    except PlaceUnclear:
        return None
    lakes = [p for p in found if p.kind in ("water", "reservoir", "natural", "lake")]
    if not lakes:
        return None
    bbox = widen(lakes[0].bbox, MARGIN_KM)
    west, south, east, north = bbox
    if tile_name(west, north) != tile_name(east, south):
        return None  # crosses two JRC tiles
    region = cell((west + east) / 2, (south + north) / 2)
    return {
        "name": name,
        "country": country.split(", ")[-1],
        "source": lakes[0].source,
        "bbox": list(bbox),
        "cell": region,
        "split": "dev" if in_dev(region) else "test",
    }


def main() -> None:
    located = [r for name, country in CANDIDATES if (r := locate(name, country))]
    months = [f"{year}_{month:02}" for year in YEARS for month in range(1, 13)]
    saved = []
    with ThreadPoolExecutor(24) as pool:
        for lake in located:
            if lake["split"] == "dev":
                box = lake["bbox"]
                areas = pool.map(lambda m, b=box: read_month(b, m), months)
                seen = dict(zip(months, areas, strict=True))
                loss = largest_loss(seen)
                print(lake["name"], loss or "no clear loss")
                if not loss:
                    continue
                lake |= loss | {"stable": stable_pair(seen)}
            saved.append(lake)
    lines = ",\n".join(" " + json.dumps(lake, ensure_ascii=False) for lake in saved)
    OUTPUT.write_text(f"[\n{lines}\n]\n")
    print(len(CANDIDATES) - len(located), "of", len(CANDIDATES), "names not found as a lake")
    for name in ("dev", "test"):
        print(name, sum(lake["split"] == name for lake in saved))


if __name__ == "__main__":
    main()
