"""Write the second frozen test set, with events that are in none of the other sets. ADR 0025.

uv run python -m evals.second_test FOLDER    by hand and only once, about 10 minutes

FOLDER holds the raw answers of `evals.events`. Never open the files that this writes, and never
print anything from them but their size. The names were chosen before looking at any data, and the
rules are those of the first set. What is new:

- Fires: the first set used only maps of a single place. Those are used up, so these come from
  emergencies with several maps. At most three per emergency, and they count as one event when the
  intervals are calculated.
- Lakes and forest: new names. A place that overlaps one of the earlier sets is left out.
"""

import argparse
import json
import random
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

from shapely import Polygon, box, from_wkt

from evals import forests, reservoirs, uncheckable
from evals.claims import make_claims, make_forest_claims, make_water_claims
from evals.events import MAX_DAYS_TO_MAP, MAX_EXTENT_DEG, MIN_BURNT_HA, add_fire_years, final_map
from evals.freeze import DATA, SECOND, fire_place, write_checksums

Json = dict[str, Any]

PER_EMERGENCY = 3
EVENTS = SECOND.claims.with_name("events.json")

LAKES = (
    ("Pantà de Rialb", "Spain"),
    ("Pantà de Susqueda", "Spain"),
    ("Pantà de la Baells", "Spain"),
    ("Embalse de los Bermejales", "Spain"),
    ("Embalse de Bornos", "Spain"),
    ("Embalse de Guadalcacín", "Spain"),
    ("Embalse de Giribaile", "Spain"),
    ("Embalse del Tranco de Beas", "Spain"),
    ("Embalse de Cíjara", "Spain"),
    ("Embalse de Orellana", "Spain"),
    ("Embalse de Contreras", "Spain"),
    ("Barragem de Santa Clara", "Portugal"),
    ("Barragem do Monte da Rocha", "Portugal"),
    ("Barragem da Bravura", "Portugal"),
    ("Lago Rosamarina", "Italy"),
    ("Lago di Ogliastro", "Italy"),
    ("Lago di Occhito", "Italy"),
    ("Lago del Coghinas", "Italy"),
    ("Barrage El Kansera", "Morocco"),
    ("Barrage Al Wahda", "Morocco"),
    ("Barrage Hassan II", "Morocco"),
    ("Barrage El Mansour Eddahbi", "Morocco"),
    ("Barrage Abdelmoumen", "Morocco"),
    ("Barrage Beni Haroun", "Algeria"),
    ("Barrage Ghrib", "Algeria"),
    ("Barrage Sidi Saad", "Tunisia"),
    ("Barrage Sidi El Barrak", "Tunisia"),
    ("Tahtalı Barajı", "Turkey"),  # noqa: RUF001
    ("Ömerli Barajı", "Turkey"),  # noqa: RUF001
    ("Lake Darbandikhan", "Iraq"),
    ("Mosul Dam Lake", "Iraq"),
    ("Lake Habbaniyah", "Iraq"),
    ("Lar Dam", "Iran"),
    ("Embalse Río Hondo", "Argentina"),
    ("Embalse San Roque", "Argentina"),
    ("Embalse El Yeso", "Chile"),
    ("Embalse Cogotí", "Chile"),
    ("Embalse Recoleta", "Chile"),
    ("Presa Cerro Prieto", "Mexico"),
    ("Presa La Boca", "Mexico"),
    ("Presa Las Vírgenes", "Mexico"),
    ("Presa Villa Victoria", "Mexico"),
    ("Presa El Bosque", "Mexico"),
    ("Presa Solís", "Mexico"),
    ("Lago de Cuitzeo", "Mexico"),
    ("O. H. Ivie Lake", "United States"),
    ("Twin Buttes Reservoir", "United States"),
    ("E. V. Spence Reservoir", "United States"),
    ("Lake J. B. Thomas", "United States"),
    ("Lake Buchanan", "Texas, United States"),
    ("Caballo Lake", "United States"),
    ("Lake Meredith", "United States"),
    ("Linganamakki Reservoir", "India"),
    ("Bhadra Reservoir", "India"),
    ("Almatti Reservoir", "India"),
    ("Srisailam Reservoir", "India"),
    ("Idukki Reservoir", "India"),
    ("Ujjani Dam", "India"),
    ("Jayakwadi Dam", "India"),
    ("Masinga Reservoir", "Kenya"),
    ("Lake Manyame", "Zimbabwe"),
    ("Kouga Dam", "South Africa"),
    ("Impofu Dam", "South Africa"),
    ("Loskop Dam", "South Africa"),
    ("Bloemhof Dam", "South Africa"),
    ("Voëlvlei Dam", "South Africa"),
    ("Lake Eucumbene", "Australia"),
    ("Lake Burrendong", "Australia"),
    ("Lake Eildon", "Australia"),
)

FORESTS = (
    ("Novo Aripuanã", "Brazil"),
    ("Manicoré", "Brazil"),
    ("Uruará", "Brazil"),
    ("Placas", "Brazil"),
    ("Aripuanã", "Brazil"),
    ("Nova Mamoré", "Brazil"),
    ("Feijó", "Brazil"),
    ("Sena Madureira", "Brazil"),
    ("Jacareacanga", "Brazil"),
    ("Portel", "Brazil"),
    ("San Ignacio de Velasco", "Bolivia"),
    ("Cobija", "Bolivia"),
    ("Tingo María", "Peru"),
    ("Contamana", "Peru"),
    ("La Macarena", "Colombia"),
    ("Puerto Guzmán", "Colombia"),
    ("Puyo", "Ecuador"),
    ("Catacamas", "Honduras"),
    ("Bonanza", "Nicaragua"),
    ("Palangka Raya", "Indonesia"),
    ("Sintang", "Indonesia"),
    ("Nunukan", "Indonesia"),
    ("Muara Teweh", "Indonesia"),
    ("Kapit", "Malaysia"),
    ("Gua Musang", "Malaysia"),
    ("Vanimo", "Papua New Guinea"),
    ("Banlung", "Cambodia"),
    ("Sam Neua", "Laos"),
    ("Myitkyina", "Myanmar"),
    ("Ambatondrazaka", "Madagascar"),
    ("Boende", "Democratic Republic of the Congo"),
    ("Lisala", "Democratic Republic of the Congo"),
    ("Yokadouma", "Cameroon"),
    ("Ouésso", "Republic of the Congo"),
    ("Guiglo", "Ivory Coast"),
    ("Greenville", "Liberia"),
    ("Winterberg", "Germany"),
    ("Bad Berleburg", "Germany"),
    ("Jihlava", "Czechia"),
    ("Vilhelmina", "Sweden"),
    ("Arvidsjaur", "Sweden"),
    ("Suomussalmi", "Finland"),
    ("Kemijärvi", "Finland"),
    ("Võru", "Estonia"),
    ("Alūksne", "Latvia"),
    ("Arganil", "Portugal"),
    ("Roseburg", "United States"),
    ("Tillamook", "United States"),
    ("Williams Lake", "Canada"),
    ("Fort St. James", "Canada"),
    ("Curanilahue", "Chile"),
    ("Telêmaco Borba", "Brazil"),
    ("Mount Gambier", "Australia"),
    ("Tumut", "Australia"),
    ("Gisborne", "New Zealand"),
)


def usable_maps(answer: Json) -> list[Json]:
    """The fires of one emergency whose final map stands alone, at most three of them."""
    event = answer["results"][0]
    if len(event["countries"]) != 1:
        return []
    extents = [from_wkt(aoi["extent"]) for aoi in event["aois"]]
    start = event["eventTime"][:10]
    fires = []
    for position, aoi in enumerate(event["aois"]):
        extent, found = extents[position], final_map(aoi["products"])
        # A map that touches another one may show only a part of a fire.
        others = extents[:position] + extents[position + 1 :]
        if not found or any(extent.intersects(other) for other in others):
            continue
        burnt_ha, map_day = found
        west, south, east, north = extent.bounds
        days = (date.fromisoformat(map_day) - date.fromisoformat(start)).days
        if (
            burnt_ha >= MIN_BURNT_HA
            and 0 <= days <= MAX_DAYS_TO_MAP
            and max(east - west, north - south) <= MAX_EXTENT_DEG
        ):
            fires.append(
                {
                    "code": f"{event['code']}-{position + 1}",
                    "group": event["code"],
                    "place": aoi["name"].strip(),
                    "country": event["countries"][0]["name"],
                    "start": start,
                    "map_day": map_day,
                    "burnt_ha": burnt_ha,
                    "bbox": [round(v, 5) for v in (west, south, east, north)],
                }
            )
    rng = random.Random(event["code"])
    return sorted(rng.sample(fires, min(PER_EMERGENCY, len(fires))), key=lambda f: f["code"])


def outline(bbox: Sequence[float]) -> Polygon:
    west, south, east, north = bbox
    return box(west, south, east, north)


def overlaps(bbox: Sequence[float], known: Iterable[Sequence[float]], margin_deg: float) -> bool:
    here = outline(bbox).buffer(margin_deg)
    return any(here.intersects(outline(other)) for other in known)


def earlier(file: str) -> list[Json]:
    return json.loads((DATA / file).read_text())


def new_fires(folder: Path) -> tuple[list[Json], dict[str, Json]]:
    used = {e["code"] for e in earlier("fires.json")}
    answers = [json.loads(p.read_text()) for p in sorted(folder.glob("EMSR*.json"))]
    answers = [a for a in answers if a.get("results") and a["results"][0]["code"] not in used]
    events = [fire for answer in answers for fire in usable_maps(answer)]
    add_fire_years(events, json.loads((folder / "list.json").read_text()))
    places = {e["code"]: fire_place(e) for e in events}  # one at a time, for Nominatim
    # Names such as "Area 3" are on no map, so nobody would write a claim with them.
    events = [e for e in events if places[e["code"]]["source"] != "user"]
    return events, places


def new_lakes() -> list[Json]:
    known = [lake["bbox"] for lake in earlier("reservoirs.json")]
    found = [lake for name in LAKES if (lake := reservoirs.locate(*name))]
    months = [f"{year}_{month:02}" for year in reservoirs.YEARS for month in range(1, 13)]
    lakes = []
    with ThreadPoolExecutor(24) as pool:
        for lake in found:
            if overlaps(lake["bbox"], known, 0):
                continue
            known.append(lake["bbox"])  # two names can mean the same lake
            areas = pool.map(lambda m, at=lake["bbox"]: reservoirs.read_month(at, m), months)
            seen = dict(zip(months, areas, strict=True))
            if loss := reservoirs.largest_loss(seen):
                lakes.append(lake | loss | {"stable": reservoirs.stable_pair(seen)})
    return lakes


def new_forests() -> list[Json]:
    known = [place["bbox"] for place in earlier("forests.json")]
    places = []
    for name in FORESTS:
        place = forests.locate(*name)
        # Both are searched 10 km around, so closer than about 25 km they would share forest.
        if place and not overlaps(place["bbox"], known, 0.25):
            known.append(place["bbox"])
            places.append(place)
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(forests.add_loss, places))


def write(folder: Path) -> None:
    if SECOND.checksums.exists():
        sys.exit("The second test set is frozen already.")
    SECOND.claims.parent.mkdir(parents=True, exist_ok=True)
    fires, fire_places = new_fires(folder)
    print(len(fires), "fires from", len({f["group"] for f in fires}), "emergencies", flush=True)
    lakes = new_lakes()
    print(len(lakes), "lakes of", len(LAKES), "names", flush=True)
    woods = new_forests()
    print(len(woods), "forest places of", len(FORESTS), "names", flush=True)
    group = {f["code"]: f["group"] for f in fires}
    made = {
        "wildfire": [c | {"group": group[c["event"]]} for f in fires for c in make_claims(f)],
        "water_loss": [c for lake in lakes for c in make_water_claims(lake)],
        "forest_loss": [c for place in woods for c in make_forest_claims(place)],
    }
    places = {
        "wildfire": fire_places,
        "water_loss": {
            e["name"]: {"bbox": e["bbox"], "kind": "reservoir", "source": "map"} for e in lakes
        },
        "forest_loss": {
            e["name"]: {"bbox": e["bbox"], "kind": "place", "source": e["source"]} for e in woods
        },
    }
    claims = [claim | {"type": kind} for kind, found in made.items() for claim in found]
    used = {kind: {c["event"]: places[kind][c["event"]] for c in made[kind]} for kind in made}
    events = {
        uncheckable.FIRE: [f | {"name": f["code"]} for f in fires],
        uncheckable.LAKE: [e | {"place": e["name"]} for e in lakes],
    }
    unsettled = uncheckable.fixed_claims(events, "second test")
    unsettled += uncheckable.cloudy_claims(events, "second test")
    for file, content in (
        (SECOND.claims, claims),
        (SECOND.places, used),
        (SECOND.uncheckable, unsettled),
        (EVENTS, {"fires": fires, "reservoirs": lakes}),
    ):
        file.write_text(json.dumps(content, indent=1, ensure_ascii=False) + "\n")
    write_checksums(SECOND)
    print(dict(Counter(c["type"] for c in claims)), len(unsettled), "uncheckable")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    write(parser.parse_args().folder)


if __name__ == "__main__":
    main()
