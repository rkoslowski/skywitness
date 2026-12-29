# Data sources

All entries were checked on **26 December 2026**, unless marked otherwise. "Tested" means a real request was made. "Read" means it comes from the provider's page. Check again before relying on a limit or licence.

## Imagery

### Sentinel-2 on Earth Search: main source

- **Address:** https://earth-search.aws.element84.com/v1, collection `sentinel-2-l2a`
- **Licence:** free, full and open Copernicus data. Credit: "Contains modified Copernicus Sentinel data [year]". Wording taken from secondary copies, because the official notice could not be opened. **Confirm before release.**
- **Access:** no account. Tested.
- **Limits:** none published. Element 84 says the service is not guaranteed.
- **Watch out:**
  - Pixels are already corrected for the 2022 offset, whatever the metadata says. See [ADR 0001](adr/0001-imagery-source-and-offset.md).
  - The same pass can appear more than once, processed by different versions. Example: tile 29TNE on 7 August 2021, versions 03.01 and 05.00. Keep the newest.
  - The number at the end of an item name (`_0`, `_1`) does not mark duplicates. On 29 November 2024, two satellites passed over tile 31SEA 25 seconds apart. These are two passes. Compare `s2:datatake_id` without its version.
  - A version 2 of the API is in beta and changes the collections.

### Sentinel-2 Collection 1 on Earth Search: for cross-checks

- **Address:** same API, collection `sentinel-2-c1-l2a`
- **Licence and access:** as above
- **Watch out:** pixels are **not** corrected, so subtract 1,000. Most of 2022 is missing: 6 scenes against 76 in `sentinel-2-l2a` at a site in Portugal, 14 against 149 in Greece, and 6 against 75 in California.

### Sentinel-1 radar on Planetary Computer: only for the flood study

Not used in the product, see [ADR 0016](adr/0016-no-flood-claims.md).

- **Address:** https://planetarycomputer.microsoft.com/api/stac/v1, collection `sentinel-1-rtc`
- **Licence:** CC BY 4.0, from the collection metadata
- **Access:** no account needed. Tested again on 27 December 2026: an anonymous token was given, and small windows of two scenes near Valencia were read, from 1 November 2024 and from 27 December 2026. Without a token the read fails (error 409). The metadata still says an account is required (`msft:requires_account`), so this may stop. Test it again before building on it.
- **Limits:** tokens last about 45 minutes. The terms page could not be read. **Unverified.**
- **Alternative:** Earth Search `sentinel-1-grd` is requester-pays, so reading it costs money. Do not use it without asking.

### Copernicus Data Space: fallback

- **Address:** https://stac.dataspace.copernicus.eu/v1
- **Licence:** the same Copernicus Sentinel terms as above
- **Access:** searching is open. Tested. Image files use S3 addresses that need credentials from a free account.
- **Limits:** 12 TB per 30 days, 4 connections, 20 MB/s each. Read at second hand from the [quota page](https://documentation.dataspace.copernicus.eu/Quotas.html), so confirm before relying on them.

### Landsat on Planetary Computer: claims before 2017

- **Address:** https://planetarycomputer.microsoft.com/api/stac/v1, collection `landsat-c2-l2` (Collection 2, Level 2, 30 m)
- **Licence:** USGS sets [no restrictions on use](https://www.usgs.gov/faqs/are-there-any-restrictions-use-or-redistribution-landsat-data) and asks for credit. Ours: "Landsat images courtesy of the U.S. Geological Survey". Read on 29 December 2026.
- **Access:** no account. An anonymous token is fetched first. Tested on 29 December 2026 with images from 2022 to 2025.
- **Limits:** tokens last about 45 minutes. No request limit found. **Unverified.**
- **Watch out:**
  - Pixels must be scaled: value × 0.0000275 - 0.2. The offset matters for every index, see [ADR 0001](adr/0001-imagery-source-and-offset.md).
  - Landsat 7 lost a part on 31 May 2003. Later images have stripes without data, so they are not used.
  - Images of "tier 2" can be shifted, so they are not used.
- **Alternative:** Earth Search lists Landsat too, but its files lie in a bucket where reading costs money.

## Reference data for evals

### Copernicus EMS Rapid Mapping: fires and floods

- **Activation list:** https://mapping.emergency.copernicus.eu/activations/api/activations/
- **One activation, with products:** https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/?code=EMSR812
- **Terms:** [free to reproduce, distribute and adapt](https://mapping.emergency.copernicus.eu/terms-and-conditions/). Some data is restricted. Credit "© European Union, Copernicus Emergency Management Service".
- **Content:** 363 fire and 272 flood activations since 2017. Some are risk studies (codes starting `EMSN`), not events, so filter them out.
- **Restricted:** activations older than about May 2023 (before EMSR657) answer "403 Forbidden" and need an account. Leave them out.
- **Limits:** none published, but the address for single activations answers "429 Too Many Requests" after about 100 requests in a short time, and stays closed for a while. Keep the answers, and wait 2 seconds between requests.
- **Watch out:** the burnt area is "NA" in every 2026 map we checked, and the total of the activation looks unreliable: EMSR889 and EMSR890 are different fires, and both say 3,270 ha. Use only maps with their own number.
- **Watch out:** maps made during an event are partial. One area of EMSR831 had 10 updates. Use the final map, as of its image date. Many maps come from sharper commercial images than ours.

### EFFIS burnt areas

- **Address:** https://forest-fire.emergency.copernicus.eu/applications/data-and-services
- **Licence:** CC BY 4.0
- **Access:** the current burnt area file (`effis_layer.zip`, 263 MB) downloads without an account. The address was tested, the content was not. Older data needs a request form.
- **Watch out:** covers Europe and nearby regions. Before 2018 it was based on 250 m images and fires of about 30 ha or more. Sentinel-2 was added in 2018.

### MODIS burnt area on Planetary Computer: whole regions

- **Address:** same API, collection `modis-64A1-061`, one map a month at 500 m, made by NASA.
- **Used for:** the test of whole regions in [ADR 0032](adr/0032-add-up-fires.md). It comes from other satellites, so it is independent of ours.
- **Access:** tested on 29 December 2026. The usual token for a collection fails (error 403). The `sign` address for a single file works.
- **Licence:** Planetary Computer only says "proprietary", and we did not read NASA's own page. None of its data is stored, only our error numbers. **Check it before storing any.**
- **Watch out:** the last month found was before August 2025. Its pixels cover 25 ha, so it misses small fires and rounds the edges of large ones.

### Hansen Global Forest Change

- **Version:** [v1.13](https://storage.googleapis.com/earthenginepartners-hansen/GFC-2025-v1.13/download.html), covering 2000 to 2025
- **Licence:** CC BY 4.0. Credit "Source: Hansen/UMD/Google/USGS/NASA" and cite Hansen et al. 2013.
- **Watch out:** gives the year of loss, not the date. The authors advise against measuring area by counting pixels, so we report agreement with Hansen and not area error. Loss includes fire and harvest, not only clearing.

- **Used for two things:** the tree cover of 2000 decides what counts as forest in every forest check. The year of loss is only used as the reference in evals. Both come from the same map, so agreement with it looks slightly better than it is.

### PRODES, Brazil: second forest reference

- **Address:** https://terrabrasilis.dpi.inpe.br/geoserver/prodes-legal-amz/ows, layer `yearly_deforestation`
- **Licence:** CC BY-SA 4.0. Credit INPE, Brazil's space agency. Share-alike does not fit our CC BY 4.0 benchmark, so its data is never stored in the repository. Only our results are.
- **Access:** no account. Tested on 27 December 2026.
- **Watch out:** its year runs from August to July. It maps clearings in old forest only, not in forest that grew back or was planted, so totals cannot be compared.

### JRC Global Surface Water

- **Version:** [v1.5](https://global-surface-water.appspot.com/download), covering 1984 to 2024
- **Licence:** free, without restriction of use. Credit "Source: EC JRC/Google" and cite Pekel et al. 2016.
- **Monthly maps:** on 27 December 2026 the JRC file server redirected to "temporarily unavailable". The [mirror](https://s3.waw4-1.cloudferro.com/swift/v1/global-surface-water/) linked from the download page has 2022 to 2024 under `download2024/monthlyhistory/VER1-5`, in tiles of 10 degrees that can be read in small windows. Tested, no account. Values: 0 no data, 1 land, 2 water.
- **Watch out:** ends in 2024. The v1.5 monthly data covers only 2022 to 2024, so join it with v1.4 for earlier months. Images can be shifted by up to a 30 m pixel in some areas.

### Water Data for Texas: lake levels

- **Address:** https://waterdatafortexas.org/reservoirs/, a file per lake with the daily surface area
- **Used for:** one comparison of our water area with gauges on 29 December 2026, see [ADR 0027](adr/0027-water-without-mud.md). It is not stored in the repository, and no verdict uses it.
- **Licence:** not checked, because we publish only our own error numbers. **Check it before storing any of its data.**

## Places

### Nominatim (OpenStreetMap)

- **Policy:** https://operations.osmfoundation.org/policies/nominatim/. **Read it before running Skywitness.**
- **Limits:** at most 1 request a second for the whole application. No autocomplete, and bulk use is discouraged. Results must be cached. The app must identify itself.
- **Licence:** ODbL. Credit OpenStreetMap visibly. Do not copy its shapes into the CC BY benchmark, because ODbL has share-alike terms.
- **In evals:** use saved places, never live lookups.
- **How well it finds places:** for 11 of 16 development fires, the first result was near the fire (27 December 2026). For 2 it was another result, and for 3 there was none. So the user must be able to pick another result or mark the place by hand.
- **Saved places:** `evals/data/places_dev.json` holds the outer box of 13 places, "© OpenStreetMap contributors", ODbL. Keep this file out of the CC BY benchmark.

### GeoNames: alternative

- **Address:** https://www.geonames.org/export/
- **Licence:** CC BY. 10,000 requests a day, 1,000 an hour, or a full download.

## Land cover

### ESA WorldCover 2021: which ground is a farm field

- **Address:** https://planetarycomputer.microsoft.com/api/stac/v1, collection `esa-worldcover`. No account, anonymous token as for Landsat. Tested on 29 December 2026.
- **Licence:** CC BY 4.0. Credit "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium".
- **Used for:** class 40 (cropland). Harvested fields look like burnt ground, so patches that lie mostly on fields are no fires. See [ADR 0032](adr/0032-add-up-fires.md).
- **Watch out:** one map for all years. Land that was forest in 1995 and is a field now counts as a field. Olive groves and vineyards are often mapped as something else.

## Background map

### OpenFreeMap: the map of the demo website

- **Address:** https://openfreemap.org. Streets, water and names as vector tiles. Tested.
- **Access:** no key and no account. Visitors load it straight from there, so it sees their IP addresses.
- **Terms:** [free, also for commercial use, without any guarantee](https://openfreemap.org/tos/). Credit "OpenFreeMap © OpenMapTiles Data from OpenStreetMap".
- **If it goes away:** the satellite images and the evidence still show, on an empty background.

## Claims

### Google Fact Check Tools API

- **Address:** https://developers.google.com/fact-check/tools/api
- **Access:** needs an API key. A request without one was refused. Tested.
- **Limits:** quota not published on the pages read. **Unverified.**
- **Terms:** Google API terms. The linked articles belong to their publishers: store the claim, the verdict and the link, not the article.

## Models

| Model | Licence | Parameters | Use |
|---|---|---|---|
| [Qwen3-VL-4B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct) | Apache-2.0 | 4.4 billion | Candidate |
| [Qwen3-VL-8B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct) | Apache-2.0 | 8.8 billion | Candidate |
| [Gemma 4 E4B](https://huggingface.co/google/gemma-4-E4B-it) | Apache-2.0 | 8.0 billion | Candidate |
| [Ministral 3 8B](https://huggingface.co/mistralai/Ministral-3-8B-Instruct-2512) | Apache-2.0 | 8.9 billion | Candidate |
| [Prithvi-EO-2.0 BurnScars](https://huggingface.co/ibm-nasa-geospatial/Prithvi-EO-2.0-300M-BurnScars) | Apache-2.0 | about 300 million | Only if evals show a need |
| [TerraMind 1.0](https://huggingface.co/ibm-esa-geospatial/TerraMind-1.0-base) | Apache-2.0 | not stated | Only if evals show a need |
| [OlmoEarth](https://huggingface.co/allenai/OlmoEarth-v1-Base) | Restricted | 89 million | **Not used.** Its licence limits use and passes the limits on. |

The first, third and fourth were tested on reading claims on 27 December 2026, see the [report](../evals/reports/2026-12-27-parsing.md). **Gemma 4 E4B was chosen**, see [ADR 0011](adr/0011-gemma-as-local-model.md). The files came from `Qwen/Qwen3-VL-4B-Instruct-GGUF`, `ggml-org/gemma-4-E4B-it-GGUF` and `mistralai/Ministral-3-8B-Instruct-2512-GGUF`.

## Related research

| Work | What matters here |
|---|---|
| [EarthRecord](https://arxiv.org/abs/2611.12934) | 238 questions. Six leading models scored 92.0% on questions computed from the record and 61.1% on mapping questions. Has no claim-checking task. |
| [ThinkGeo](https://arxiv.org/abs/2505.23752) | 486 tasks for remote sensing agents. Licence CC BY-NC-SA 4.0. |
| [GeoMMBench](https://arxiv.org/abs/2604.08896) | 1,053 multiple-choice questions on general tasks. |
| [GEO-Bench-2](https://arxiv.org/abs/2511.15658) | Compares foundation models. Burn scar results drop most when the invisible bands are removed. |

| [Vaghefi et al., corporate claims](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7084378) | An LLM checks companies' environmental claims against satellite data. **The closest work found.** Known only from a search summary, because the page refused automated access. Read it before writing about novelty. |
| [Satellite Land Change Evidence](https://apify.com/dar-data/satellite-land-change-evidence) | A paid tool. Takes an area and a date, and reports whether the land changed, with hectares and a record of the scenes. Its page mentions neither free-text claims nor a comparison with a claimed area. |

**Do not say that nobody has checked claims against satellite images.** A few searches on 27 December 2026 found no public benchmark for claims with a place, a date and an area, and no free tool that checks them with fixed rules. Search properly before saying even that in public.
