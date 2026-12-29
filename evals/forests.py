"""Build the list of forest places for the evals from Hansen Global Forest Change.

Run by hand: uv run python -m evals.forests
The split is made from the names and places alone. Loss data is only read for development places,
so nothing is known about the test ones.
"""

import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from evals.events import cell, in_dev
from skywitness.claims.places import KM_PER_DEGREE, PLACE_CATEGORIES, look_up
from skywitness.imagery.forest_map import FOREST_COVER, read_box
from skywitness.pipeline import searched_box

OUTPUT = Path(__file__).parent / "data" / "forests.json"
YEARS = range(2017, 2026)  # version 1.13 ends in 2025
PIXEL_DEG = 0.00025

# Chosen from general knowledge, before looking at any data: places in regions known for clearing,
# felling or dying forest.
CANDIDATES = (
    ("Novo Progresso", "Brazil"),
    ("São Félix do Xingu", "Brazil"),
    ("Apuí", "Brazil"),
    ("Lábrea", "Brazil"),
    ("Colniza", "Brazil"),
    ("Altamira", "Brazil"),
    ("Pacajá", "Brazil"),
    ("Porto Velho", "Brazil"),
    ("Itaituba", "Brazil"),
    ("Humaitá", "Brazil"),
    ("Juína", "Brazil"),
    ("Rurópolis", "Brazil"),
    ("Boca do Acre", "Brazil"),
    ("Buriticupu", "Brazil"),
    ("Mariscal Estigarribia", "Paraguay"),
    ("Filadelfia", "Paraguay"),
    ("Concepción", "Paraguay"),
    ("San José de Chiquitos", "Bolivia"),
    ("Ascensión de Guarayos", "Bolivia"),
    ("Riberalta", "Bolivia"),
    ("Las Lajitas", "Argentina"),
    ("Pampa del Infierno", "Argentina"),
    ("Pucallpa", "Peru"),
    ("Puerto Maldonado", "Peru"),
    ("Yurimaguas", "Peru"),
    ("San José del Guaviare", "Colombia"),
    ("Cartagena del Chairá", "Colombia"),
    ("Nueva Loja", "Ecuador"),
    ("Siuna", "Nicaragua"),
    ("Merauke", "Indonesia"),
    ("Ketapang", "Indonesia"),
    ("Sampit", "Indonesia"),
    ("Pangkalan Bun", "Indonesia"),
    ("Tanjung Redeb", "Indonesia"),
    ("Miri", "Malaysia"),
    ("Bintulu", "Malaysia"),
    ("Lahad Datu", "Malaysia"),
    ("Kimbe", "Papua New Guinea"),
    ("Kratie", "Cambodia"),
    ("Sen Monorom", "Cambodia"),
    ("Attapeu", "Laos"),
    ("Dawei", "Myanmar"),
    ("Maroantsetra", "Madagascar"),
    ("Kisangani", "Democratic Republic of the Congo"),
    ("Buta", "Democratic Republic of the Congo"),
    ("Mbandaka", "Democratic Republic of the Congo"),
    ("Kribi", "Cameroon"),
    ("Soubré", "Ivory Coast"),
    ("Zwedru", "Liberia"),
    ("Tarkwa", "Ghana"),
    ("Grünheide", "Germany"),
    ("Braunlage", "Germany"),
    ("Schierke", "Germany"),
    ("Tuchola", "Poland"),
    ("Vatra Dornei", "Romania"),
    ("Pombal", "Portugal"),
    ("Mimizan", "France"),
    ("Lycksele", "Sweden"),
    ("Hagfors", "Sweden"),
    ("Sollefteå", "Sweden"),
    ("Ljusdal", "Sweden"),
    ("Kuhmo", "Finland"),
    ("Pudasjärvi", "Finland"),
    ("Valga", "Estonia"),
    ("Madona", "Latvia"),
    ("Kuldīga", "Latvia"),
    ("Waycross", "United States"),
    ("Coos Bay", "United States"),
    ("Forks", "United States"),
    ("Crossett", "United States"),
    ("Prince George", "Canada"),
    ("Mackenzie", "Canada"),
    ("Quesnel", "Canada"),
    ("Smithers", "Canada"),
    ("Arauco", "Chile"),
    ("Gympie", "Australia"),
    ("Tokoroa", "New Zealand"),
    ("Sabie", "South Africa"),
)

Json = dict[str, Any]


def pixel_ha(lat: float) -> float:
    """Pixels are equal in degrees, so they get narrower away from the equator."""
    side_m = PIXEL_DEG * KM_PER_DEGREE * 1000
    return side_m * side_m * math.cos(math.radians(lat)) / 10_000


def loss_by_year(cover: np.ndarray, loss: np.ndarray, lat: float) -> dict[str, float]:
    """Hectares of forest lost in each year. The map stores 2017 as 17."""
    forest = cover >= FOREST_COVER
    return {
        str(year): round(float((forest & (loss == year - 2000)).sum() * pixel_ha(lat)), 1)
        for year in YEARS
    }


def locate(name: str, country: str) -> Json | None:
    """The centre of the best match. A user would mark it if the place is too large to search."""
    answer = [r for r in look_up(f"{name}, {country}") if r["category"] in PLACE_CATEGORIES]
    if not answer:
        return None
    best = answer[0]
    lon, lat = round(float(best["lon"]), 4), round(float(best["lat"]), 4)
    region = cell(lon, lat)
    return {
        "name": name,
        "country": country,
        "source": f"{best['osm_type']}/{best['osm_id']}",
        "bbox": [lon, lat, lon, lat],
        "cell": region,
        "split": "dev" if in_dev(region) else "test",
    }


def add_loss(place: Json) -> Json:
    box = searched_box({"kind": "place", "bbox": place["bbox"]}, "forest_loss")
    cover, loss = (read_box(layer, box) for layer in ("treecover2000", "lossyear"))
    return place | {"loss_ha": loss_by_year(cover, loss, place["bbox"][1])}


def main() -> None:
    located = [p for name, country in CANDIDATES if (p := locate(name, country))]
    with ThreadPoolExecutor(8) as pool:
        saved = list(pool.map(lambda p: add_loss(p) if p["split"] == "dev" else p, located))
    lines = ",\n".join(" " + json.dumps(place, ensure_ascii=False) for place in saved)
    OUTPUT.write_text(f"[\n{lines}\n]\n")
    print(len(CANDIDATES) - len(located), "of", len(CANDIDATES), "names not found")
    for name in ("dev", "test"):
        print(name, sum(place["split"] == name for place in saved))


if __name__ == "__main__":
    main()
