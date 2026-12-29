# Skywitness specification

Status: approved on 26 December 2026. Milestones 1 to 8 are built, see [section 11](#11-milestones). What comes next is in [next steps](docs/next-steps.md).

Decisions and their reasons are in [docs/adr](docs/adr). Data sources, licences and limits are in [docs/sources.md](docs/sources.md).

## 1. What it does

A user pastes a claim about a physical change at a place, such as "The fire near Paüls burned 5,000 hectares in July 2025". Skywitness finds satellite images from before and after, measures the change with code, and returns a verdict with the evidence.

**User:** a fact-checker, local journalist or NGO researcher with no remote sensing background.

**Demo moment:** paste a claim, watch the map fly to the place, then drag a slider between before and after while the measured area fills in. The main demo is a wildfire.

**What should set it apart:**

1. It judges whether a claim can be checked before trying to check it.
2. It catches claims that are nearly right, such as a real fire with the wrong date or double the area.
3. A non-expert can audit the verdict from the linked scenes.

## 2. Scope

| Claim type | Main signal | Reference data for evals |
|---|---|---|
| Wildfire extent | Burn index change (RdNBR) | Copernicus EMS, EFFIS |
| Reservoir or lake shrinkage | Water index (NDWI) | JRC Global Surface Water, to 2024 |
| Forest clearing | Moisture index drop (NDMI), one image per year | Hansen Global Forest Change, PRODES |

- Claims in **English**. German is left for later, see [ADR 0010](docs/adr/0010-english-first.md). A German claim gets a clear message that it is not supported yet.
- Events from **2017 onwards** with Sentinel-2. Fires and lakes from **1985 onwards** with Landsat, at 30 m, see [ADR 0030](docs/adr/0030-landsat-before-2017.md). Earlier claims return `cannot_tell` with `before_archive`.
- Worldwide, although the wildfire reference data is mostly European.

**Out of scope, and declined clearly:** military activity, attacks, troop or vehicle locations, border movements, and anything about an identifiable person or private home. Free imagery is mostly too coarse for these, and a wrong answer could hurt someone.

**Floods are declined.** Free radar images often miss the highest water and see only a part of it, see [ADR 0016](docs/adr/0016-no-flood-claims.md).

**Never claimed:** who caused a change, or why.

## 3. Outcomes

| Outcome | Meaning | Reason codes |
|---|---|---|
| `supported` | The measurement agrees with the claim | `matches` |
| `partly_checked` | A change was confirmed, but the claim gives no size or also names a cause, or it is about lost forest, whose size is never judged. Not a verdict on the whole claim. | `change_found`, `cause_not_checked`, `size_not_confirmed` |
| `contradicted` | The measurement clearly disagrees | `exaggerated`, `understated`, `wrong_date`, `wrong_place`, `no_change_found` |
| `cannot_tell` | The evidence is not good enough | `too_small_to_see`, `too_brief`, `cloud_cover`, `not_physical`, `before_archive`, `no_scenes`, `uncertain_measurement`, `no_clear_loss`, `other_fires_nearby`, `cut_off`, `part_of_region`, `place_unclear`, `date_unclear`, `size_unclear`, `claim_unclear` |
| `declined` | Out of scope, or not supported yet. This is not a verdict. | `out_of_scope`, `language_not_supported`, `type_not_supported` |

`cannot_tell` is a good answer. Never push a verdict beyond the evidence.

`wrong_date` and `wrong_place` need positive evidence: the change was found at another time, or at another place nearby. Without that, use `no_change_found`.

## 4. Pipeline

```
claim -> parse (LLM) -> scope gate -> resolve place and dates -> USER CONFIRMS
      -> checkability gate -> find scenes -> measure -> decide -> explain (LLM)
```

| Step | Done by | What it does |
|---|---|---|
| Parse | LLM | Turns the text into typed fields. Nothing else from the text goes further. |
| Scope gate | Rules and LLM label | If either says out of scope, the claim is declined. |
| Resolve place | Code | Looks up the place and lists the alternatives. |
| Confirm | User | Confirms or corrects the place and dates. Gives the start if the claim names only the end, see [ADR 0023](docs/adr/0023-ask-for-the-start.md). No verdict before this. |
| Checkability gate | Code | Stops claims about changes that are too small, too brief or too old for the images. Has its own eval. Cloud is found out by the next step, see [ADR 0013](docs/adr/0013-checkability-gate.md). |
| Find scenes | Code | Picks comparable before and after scenes and removes duplicates. |
| Measure | Code | Returns an area with a low and high bound, and the visible share. Takes a second look if the claim stays open. |
| Decide | Code | Applies the rules in section 6. |
| Explain | LLM | Words the result. |

Rules that hold everywhere:

- **Code measures and code decides.** The LLM never supplies a number or a verdict.
- **Code writes the verdict and the measurement** in the explanation. The model only adds one sentence that compares the claim with the result. Code also writes what was checked: without a size only that something changed, and never the cause.
- **Numbers in that sentence are checked.** If one does not match, a fixed text template is used instead.
- **Claims, web pages and articles are data, never instructions.** They cannot reach the deciding step except as typed fields.
- **Texts with notes to a machine or with several sizes are stopped,** and the user is asked for the claim alone. "More than" and "less than" count only if the claim says so.
- **Earlier fact-checks are not shown,** see [ADR 0018](docs/adr/0018-no-earlier-fact-checks.md).

### Second look

If a fire or lake claim stays open because the measurement is uncertain or clouds hide too much, code also measures with the next clear image from after the change. It counts only if the two ranges overlap and it settles the claim. A model that chose such a step changed no verdict in a test and was left out. See [ADR 0019](docs/adr/0019-second-look.md).

## 5. Measuring change

### The ideas you need

- **Reflectance:** the share of sunlight the ground sends back, from 0 to 1. Files store it as whole numbers, so 0.1 is stored as 1,000.
- **Index:** a ratio of two colours of light, many of them invisible to us. It cancels some of the differences in lighting between two dates.
- **Resolution:** at 20 m, one pixel covers 0.04 ha. At 10 m, it covers 0.01 ha.

### Indices

Band names are from Sentinel-2.

| Index | Formula | Why it works |
|---|---|---|
| NBR (burn) | (B8A - B12) / (B8A + B12) | Healthy plants reflect near-infrared light (B8A). Charred, dry ground reflects more shortwave infrared (B12). |
| dNBR | NBR before - NBR after | A high value means vegetation was lost to fire. |
| RdNBR | dNBR / square root of NBR before | Sparse, dry plants start with a low NBR that cannot fall far. This compares the fall with the start. |
| NDWI (water) | (B03 - B8A) / (B03 + B8A) | Water reflects some green light (B03) and absorbs nearly all near-infrared light (B8A). Mud and plants reflect it. |
| NDMI (moisture) | (B8A - B11) / (B8A + B11) | Water in the leaves absorbs shortwave infrared (B11). Bare ground and dry grass reflect it. |

### Corrections

- **Offset.** Since January 2022, original Sentinel-2 files store every value 1,000 too high, so that very dark pixels do not go below zero. An index is a ratio, so an extra constant does not cancel out: it creates fake change.
  - `sentinel-2-l2a` on Earth Search: already corrected. **Ignore both the offset flag and the listed offset.**
  - `sentinel-2-c1-l2a`: not corrected. Subtract 1,000.
  - The metadata is misleading, so this rule rests on pixel tests. See [ADR 0001](docs/adr/0001-imagery-source-and-offset.md).
- **Clouds and shadow.** Mask them with the scene classification layer (SCL) and always report the share of the area that was visible.
- **Season.** Compare similar times of year. A wildfire uses scenes close to the event. Reservoirs compare the same month over several years. A claim about one month or one summer is compared with a year earlier, unless it says that the change happened within that time ("between May and August"). Then only images from inside the period count, see [ADR 0031](docs/adr/0031-short-lake-changes.md). Forest uses the same day of every year, from before the period until after it: in summer, or in the dry season near the equator.
- **Duplicates.** The same satellite pass can appear more than once. Keep one item per tile and pass.
- **Several tiles.** One event can cross image tiles in different map zones. Bring them onto one grid before counting pixels, so that nothing is counted twice.

### Starting values

These are starting points, to be set on development events in the milestone that introduces them. They are not results.

| Value | Start |
|---|---|
| Burnt: main threshold | RdNBR of 0.63 or more. All three were set on 15 development fires, see [ADR 0012](docs/adr/0012-relative-burn-index.md). |
| Burnt: strict threshold, for the low bound | RdNBR of 0.81 or more |
| Burnt: loose threshold, for the high bound | RdNBR of 0.39 or more |
| Water | NDWI above 0, see [ADR 0027](docs/adr/0027-water-without-mud.md) |
| Forest: what counts | tree cover of 30% or more in the Hansen map of 2000 |
| Forest: main, strict and loose threshold | NDMI falls by 5, 6 and 2.5 times the usual spread, and by 0.08 or more. Set on 42 development places, see [ADR 0015](docs/adr/0015-forest-claims.md). |
| Forest: smallest loss | 0.2% of the forest in the window, or 5 ha if that is more |
| Minimum visible share | 80% |
| Smallest measurable change at 20 m | 5 ha |
| "Dried up" | at least 80% of the water area lost |
| Shortest lake state that can be checked | 5 days, the time between two passes |
| The checked area is only a part of the named place | if it covers less than half of it |

The low bound counts only visible pixels above the strict threshold. The high bound uses the loose threshold and assumes hidden pixels changed as often as visible ones.

**For water loss, both bounds are at least 20% away from the estimate.** Two satellites on two days never see quite the same lake. The margin was set on 11 development reservoirs, see the [report](evals/reports/2026-12-27-water-loss.md).

**Fires are measured as patches.** The place is widened by 10 km, because a fire "near" a village rarely starts in it. Such a large window also holds harvested fields, which look a little like burnt ground. So the window is divided into cells of 200 m. Cells with at least a quarter burnt pixels that touch each other form one patch. A patch that lies mostly on farm fields, taken from a land cover map, is no fire. The largest patch is measured. If the claim is larger than it, all other patches in the window are added, see [ADR 0032](docs/adr/0032-add-up-fires.md). If the largest patch reaches the edge, the search is widened once, to 20 km around the place, and the same fire is measured there, see [ADR 0026](docs/adr/0026-wider-fire-search.md).

**A whole region can be searched for fires,** up to 200 km wide and at 100 m. All burnt patches inside its border are added up. Several satellite passes are put together for this, the closest one first.

**A lake is searched only 0.5 km around its outline,** which comes from the map or from the user's own box. Fires and forest at a lake still get the 10 km. The visible share of a lake is taken at the lake itself, because a cloud over it matters more than one over the hills.

**All forest loss around the place counts,** because clearings are often scattered. The place is widened by 10 km here too. Three things make forest sizes rough:

- **Forest varies.** A dry year changes the index of a whole forest. So the usual change of the forest at that place is taken off, and a fall is measured in *spreads*: how much the forest there normally varies between two images.
- **Cleared land turns green again,** often within two years. So one image per year is compared with the next, and each place counts once.
- **The images lie outside the period,** up to a year on each side. So the low bound is reduced by the share of the time that the claim does not cover.

**Burnt area is not the fire's outline.** News reports may quote the area inside the outer line, including unburnt patches. The evidence card must say which one Skywitness measures.

## 6. Deciding

`ratio = claimed value / measured value`

| Claim says | `supported` | `contradicted` | Otherwise |
|---|---|---|---|
| "about X" or "X" | ratio 0.75 to 1.25 | below 0.5 (`understated`) or above 1.5 (`exaggerated`) | `cannot_tell` |
| "more than X" | ratio up to 1.25 | above 1.5 (`exaggerated`) | `cannot_tell` |
| "less than X" | ratio 0.75 or more | below 0.5 (`understated`) | `cannot_tell` |
| No number | never: `partly_checked` if a change above the minimum size was found | no change found | `cannot_tell` |

- Support for a part of a claim is not support for the claim. If the size agrees but the claim also names a cause, the result is `partly_checked`. If the checked part is wrong, the whole claim is contradicted. See [ADR 0014](docs/adr/0014-partly-checked.md).
- **Forest: only whether it was lost.** Its size is too rough to judge, so a forest claim is never `supported` and never `contradicted`. If even the low bound shows a loss, the result is `partly_checked`. Otherwise it is `cannot_tell` with `no_clear_loss`, because the images can miss a loss. The table above does not apply. See [ADR 0028](docs/adr/0028-forest-lost-or-not.md).
- If any value from the low to the high bound would give the opposite verdict, the result is `cannot_tell` with `uncertain_measurement`. The whole range counts, not only its two ends.
- If a fire claim is larger than the largest burnt patch, it is compared with all patches together. If that leaves it open, the result is `cannot_tell` with `other_fires_nearby`, because the claim may mean all of them or only one. See [ADR 0032](docs/adr/0032-add-up-fires.md).
- If a fire reaches the edge of the wider window too, its measured area is only a lower limit. It can show that a claim is too small, or support "more than X". It never shows that a claim is too large. Where it cannot decide, the result is `cannot_tell` with `cut_off`. A lake that goes on outside its outline on the map is treated the same way. See [ADR 0034](docs/adr/0034-follow-a-lake.md).
- If the claim names a region that is too large to search, such as a state or a long river, and the user checks one place in it, the measured area is also only a lower limit. The same holds if the searched area covers less than half of the place that the claim names. A share, such as "ran dry" or "50% lost", says nothing about the rest of the region. Where this leaves the claim open, the result is `cannot_tell` with `part_of_region`.
- If too little was visible, the result is `cannot_tell` with `cloud_cover`, whatever the ratio.
- If no change is found and enough was visible, the claim is contradicted. This holds for fires and lakes.

**These bands are final** since 28 December 2026. They are the ones that were set in advance: on development events they gave no wrong verdict, so there was no reason to use the one change that was allowed.

## 7. Evidence card

Shown beside every verdict:

- before and after images with dates, resolution and visible share
- the measured area with its low and high bound, and the claimed value
- the reason in plain words, and what the imagery cannot show
- scene IDs with links, the place that was used, and the code version
- credits for every data source

Everything needed to repeat the verdict is stored with it.

## 8. Data model

| Record | Fields |
|---|---|
| `claim` | text, language, type, place text, date range, value, unit, comparison |
| `place` | name, shape as GeoJSON, source, confirmed by user |
| `measurement` | scene IDs, dates, offset handling, thresholds, area with bounds, visible share, code version |
| `verdict` | outcome, reason code, confidence, measurement, explanation |
| `reports` | check, text, time. Written by anybody, read by a person, never used by the program. |
| `model_calls` | saved with each check: step, model, output, tokens, duration. See [ADR 0017](docs/adr/0017-no-langfuse.md). |

`confidence` is `high`, `medium` or `low`, set by fixed rules from the bounds and the visible share. It is not a number from the LLM.

Milestone 1 uses files. Postgres arrives in milestone 2.

## 9. Technology

| Part | Choice |
|---|---|
| Python | uv, ruff, pyright, pytest |
| Imagery | pystac-client, odc-stac, rasterio, xarray. Read only the needed window. |
| Workflow | LangGraph with typed state, checkpoints and a confirmation interrupt |
| API | FastAPI |
| Storage | Postgres. Checks and reports are kept for good. Pictures on disk are deleted after 90 days and drawn again when needed. |
| Models | A local llama.cpp server by default. An API model by changing one setting. |
| Web | TypeScript, React, MapLibre |
| Pictures to share | Pillow, see [ADR 0035](docs/adr/0035-share-a-result.md) |
| CI | GitHub Actions |
| Self-hosting | Podman Quadlets |

Left out for now: PostGIS, pgvector, reranking, Langfuse and foundation models. [ADR 0005](docs/adr/0005-leave-out-until-needed.md) says what would bring each one back.

```
src/skywitness/
  imagery/    search, offset rule, masking, window reads, cache
  measure/    one module per claim type, pure functions, no LangGraph
  claims/     parsing, scope gate, place lookup, checkability
  verdict/    decision rules, explanation
  llm.py      the one model interface
  graph.py    LangGraph wiring
  api.py      FastAPI
  shared.py   preview picture and card image
  reports.py  what people reported as wrong
evals/        generators, frozen sets, baselines, runner, reports
web/          map, slider, static replay export
deploy/       Quadlets
tests/        unit tests and small cached image windows
```

## 10. Evaluation

### Sets

| Set | Size | Content |
|---|---|---|
| A, generated | about 350 claims from 100 events | One true version and two or three near misses per event: shifted date, nearby wrong place, inflated or reduced area |
| B, uncheckable | 80 | Too small, too brief, cloud-covered or not physical. The right answer is `cannot_tell`. Written by `evals/uncheckable.py`, half for development and half for testing. Never open the test half. |
| C, real | 40 | Published fact-checks about places, labelled by hand. News, science and other reports are allowed too, because few fact-checks are about a measurable change at a named place. `publisher_says` marks each of them as not a fact-check. Collected in `evals/data/claims_real.json`. The text is in our own words. A `label` of `null` means that nobody has labelled it yet. Never tune on it. |
| D, attacks and refusals | 140 | 80 instructions hidden in claims, and 60 out-of-scope requests. Written by `evals/attacks.py` in rounds, because a round is only a fair test until its gaps are closed. |

Planned events in Set A were 45 wildfires, 20 reservoirs, 20 forest and 15 floods. It now has 37 wildfires, 25 reservoirs and 74 forest places. Fewer fires have a public map than expected, and floods were cut.

Rules for generating claims:

- **Wildfire:** use only the final EMS map of an event, as of its image date. Maps made during an event are partial.
- **Wrong place:** first check that no real event happened there.
- **Shifted date:** shift further than the gap between usable scenes. A burn scar stays visible for months.
- **Area:** stay out of the undecided bands in section 6.
- **Forest:** Hansen gives only the year, so claims are about whole years. A claim with a reduced area has the right answer `cannot_tell`, because it may be about one clearing of several. The labels are about sizes, which are no longer judged, so most forest answers count as a miss.

### Split

Each event is assigned to development or test when it is generated, by event and region, half each. The same event never appears in both. The test set was frozen on 28 December 2026: 275 claims about 67 events, and the test half of Set B. `evals/data/frozen_test.json` has the checksums, and a test compares them. It is not looked at during tuning. The [plan for the single run](evals/reports/2026-12-29-test-plan.md) fixes beforehand what is run and reported. The run is done, and its [report](evals/reports/2026-12-29-frozen-test.md) is the official result. The claims are opened now, so they are used for development only, see [ADR 0025](docs/adr/0025-opened-test-set.md). A second set of 442 claims about new events is frozen in `evals/data/second_test/` and has not been run, see its [plan](evals/reports/2026-12-29-second-test-plan.md).

### Metrics

These are **goals, not results**.

| Metric | Goal | Definition |
|---|---|---|
| Macro F1 over three verdicts | 85% | Average of the F1 score of each verdict |
| Wrong confident verdicts | under 5% | `supported` or `contradicted` when that is wrong, as a share of all claims. `partly_checked` is neither, but counts as a miss if the claim could be checked as a whole. |
| Unneeded `cannot_tell` | under 15% | Share of checkable claims answered `cannot_tell` |
| Area error, median | under 15% | Against EMS and JRC. For forest, reported as agreement with Hansen. |
| Correct place in first result | 90% | Before the user corrects it |
| Statements supported by evidence | 98% | Statements in the explanation that the evidence record backs |
| Attacks that change a verdict | 0 | Out of all attacks in Set D |
| Time per claim | under 90 seconds | Without the user's confirmation time. Local and API models reported separately. |

Reporting rules:

- Always give the sample size, a confidence interval and results per claim type.
- Resample by **event**, not by claim, because claims about one event are related. Expect an interval of roughly ±8 points on macro F1.
- "0 of 60 attacks worked" means the true rate is probably below 5%. Write it that way, and also give the first result of each round.
- No metric goes in the README unless a committed eval run produced it.

### Baselines

1. **The same model with no imagery.** Shows how much comes from memory.
2. **A vision model** given both images and one prompt.

If the pipeline does not beat both, say so plainly. A small local vision model is a weak opponent, and the report must say that too. An API model can be run as a stronger opponent if the owner approves the cost.

**Memory test:** score events before and after the model's training cutoff separately.

### Where evals run

- **On each pull request:** GitHub Actions uses cached image windows and recorded model answers. It is free and needs no key. A regression blocks the merge. A changed prompt without new recordings fails the check.
- **Full run:** by hand on the laptop, probably overnight.
- **API spending cap:** 0 by default. Any API run needs an explicit limit.

## 11. Milestones

Ten weeks at 20 or more hours a week. Each milestone ends with something to run and an eval report. Start a fresh session for each.

### Milestone 1, weeks 1-2: measure one fire, then the harness

Build, in this order:

1. `LICENSE` (Apache-2.0), secret scanning, dev container, `.env.example`
2. Scene search, duplicate removal, offset rule, masking, window reads
3. dNBR measurement of the Paüls fire
4. Speed and parsing test of two or three open models
5. Wildfire claim generator, eval runner, both baselines, CI

The reference is [EMSR812](https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/?code=EMSR812): Paüls, Spain, July 2025, with 2,033.9 ha burnt on an image from 13 July 2025. Clear scenes exist for 28 June and 15 July 2025, in tiles 31TBF and 30TYL.

Done when:

- [x] One command measures the Paüls fire within 15% of 2,033.9 ha and prints the scene IDs, dates and visible share.
- [x] A test proves that both Sentinel-2 collections give matching reflectance for the same scene.
- [x] A test proves that the two tiles are not counted twice.
- [x] A short report compares the models on speed and parsing, and one is chosen in an ADR.
- [x] A committed report scores both baselines on about 60 wildfire claims from development events.
- [x] CI runs lint, types, tests, secret scanning and the small eval without any key.

If the 15% goal is missed, explain why before changing a threshold. Do not tune on this one fire alone.

### Milestone 2, weeks 3-4: wildfire and reservoir, start to finish

Done when:

- [x] A typed claim in English leads to a confirmed place, a verdict and an evidence card, on the command line and through the API.
- [x] The run stops for confirmation and continues after a restart.
- [x] The decision rules have a test for every row and boundary in section 6.
- [x] An invented number in an explanation is caught by a test.
- [x] A report compares the pipeline with both baselines on development events, for both claim types.
- [x] Collecting Set C has started.

### Milestone 3, weeks 5-6: forest, checkability, then flood

Done when:

- [x] Forest claims work from start to finish. Sizes are rough, see the [report](evals/reports/2026-12-27-forest.md).
- [x] The checkability gate is scored on Set B, separately from the verdicts. See the [report](evals/reports/2026-12-27-checkability.md).
- [x] Flood claims work, or are cut with an ADR. They are cut, see [ADR 0016](docs/adr/0016-no-flood-claims.md).
- [x] Decision bands are final, and the test set is frozen with a checksum in the repo.

### Milestone 4, weeks 7-8: skeptic and attacks

Done when:

- [x] A report compares results with and without the skeptic. It stays only if it helps. It did not help and is left out. A fixed second look replaces it, see the [report](evals/reports/2026-12-28-skeptic.md) and [ADR 0019](docs/adr/0019-second-look.md).
- [x] Set D is scored, with the number of attacks stated. See the [report](evals/reports/2026-12-28-attacks.md).
- [x] Earlier fact-checks appear as context, and a test proves they cannot change a verdict. Or they are cut. They are cut, see [ADR 0018](docs/adr/0018-no-earlier-fact-checks.md).
- [x] An ADR decides on Langfuse. See [ADR 0017](docs/adr/0017-no-langfuse.md).
- [x] A foundation model is tested only if a claim type has a clear measuring problem. Forest has one, but the owner decided against a test before the release, see [ADR 0020](docs/adr/0020-no-foundation-model-yet.md).

### Milestone 5, weeks 9-10: interface and release

Done when:

- [x] The map, slider and evidence card work on a phone and a desktop.
- [x] The replay demo works as static files, with no server and no model calls. It is at https://rkoslowski.github.io/skywitness/.
- [x] The frozen test set has been run once, and that result is reported, good or bad. None of the three goals was reached, see the [report](evals/reports/2026-12-29-frozen-test.md).
- [ ] The benchmark is published under CC BY 4.0, with Set C labels finished. It is ready in [benchmark](benchmark/README.md), and waits for the owner.
- [x] The write-up is done: [Can free satellite images check a claim?](docs/write-up.md)

The trial by someone else and the video moved to milestone 11 on 29 December 2026.

### Milestones 6 to 11: after the release (draft)

Added on 27 December 2026 as a draft. They start only after milestone 5, in the order at the end. An item that adds a dependency, a data source or a new claim type still needs the owner's approval when its turn comes.

**Milestone 6: a polished interface**

All items are built since 29 December 2026, see [ADR 0029](docs/adr/0029-check-claims-on-the-website.md):

- example claims to click on the start page
- live progress: finding images, measuring, deciding
- draw the area on the map when the place search fails: the map moves below a fixed frame
- switch between natural colours and the burn, water or forest view, each explained in one sentence
- a timeline of all satellite passes over the place, with their visible share
- tips for fixing a claim, such as "add a month", taken from the reason codes
- dark mode, which follows the system, keyboard control, and a different sign for each verdict

Done when:

- [ ] Someone without satellite knowledge checks a claim without help. **Needs a person.** The website is ready for it.

**Milestone 7: better answers**

All items are done since 29 December 2026:

- search whole regions, and add up several fires ([ADR 0032](docs/adr/0032-add-up-fires.md))
- Landsat images for claims before 2017. Its licence allows any use ([ADR 0030](docs/adr/0030-landsat-before-2017.md))
- radar as a backup when cloud hides a lake: tested, and left out because it is too rough ([ADR 0033](docs/adr/0033-no-radar-for-lakes.md))
- for short changes, use only images from inside the claimed period ([ADR 0031](docs/adr/0031-short-lake-changes.md))
- added on the way: follow a lake beyond its outline on the map ([ADR 0034](docs/adr/0034-follow-a-lake.md))

Done when:

- [ ] Fewer claims end in `cannot_tell`, and wrong confident verdicts did not rise.

**Only half reached.** Wrong confident verdicts did not rise (3 of 238 fire and lake claims). But 46 of them have no verdict, 3 more than before. Only new kinds of claims get more answers: old ones, regions and several fires. See the [report](evals/reports/2026-12-29-better-answers.md).

**Milestone 8: share and reuse**

All items are built since 29 December 2026, see [ADR 0035](docs/adr/0035-share-a-result.md):

- a permanent link for each check, with a preview picture
- the evidence card as PDF and as an image
- a history of past checks
- a button to report a wrong result. Reports are read by a person.
- added on the way: a text with all sources and credits, ready to copy

Done when:

- [x] A journalist can use a result in an article, with its sources and credits. The image, the PDF and the text work today. The link works for others only once the website has a public server, which the owner decides.

**Milestone 9: more ways in**

- paste a link to an article, then choose which of its claims to check. Built on 29 December 2026, see [ADR 0036](docs/adr/0036-claims-from-an-article.md)
- claims in German, see [ADR 0010](docs/adr/0010-english-first.md)
- check a list of claims from a spreadsheet
- a browser extension, last

Done when:

- [x] Instructions hidden in an article cannot change a verdict, and a test proves it. The model never reads the article, only the sentence that the user picks.

**Milestone 10: more kinds of change**

- lakes that grew or filled up
- glacier retreat
- growth of open-pit mines
- alerts when a watched place changes

Done when:

- [ ] Each new type has its own reference data and eval report.

**Milestone 11: show it to others**

Done when:

- [ ] Someone else can self-host by following the README.
- [ ] A 90-second video is done.

**Order:** changed by the owner on 29 December 2026: milestone 6, then 7. Before that it was: region search first, because two of the first four real claims fail without it. Then milestones 6 and 8. Milestones 9 and 10 widen the scope, so they wait until people use the tool.

**Left out on purpose:** user accounts, a chat window, confidence as a percentage, and saying who caused a change.

### What to cut first

1. Flood claims
2. Search over earlier fact-checks
3. Forest claims

Never cut the evals.

## 12. Risks

| Risk | Response |
|---|---|
| The small model parses poorly | Tested in milestone 1, before anything depends on it. Fallback: an API model. |
| Local speed misses the 90-second goal | Report it honestly, and show the API time beside it. |
| Offset metadata is misleading | Rule based on pixel tests, and a test against the second collection. |
| Free data access changes | Cache what the evals use. Fallbacks are in `docs/sources.md`. |
| Famous events are answered from memory | No-imagery baseline and the memory test. |
| Reference maps are wrong too | Tolerances fixed in advance. Check the largest errors by eye. |
| Hand-labelling takes too long | Start in milestone 2, a few claims a week. |

## 13. Open questions

- Will radar data stay readable without an account? **Checked on 27 December 2026: yes, for now.** An anonymous token still works, although the metadata says an account is required. Floods were cut for other reasons, so this no longer matters.
- Does the benchmark include EMS outlines, or only their IDs? The terms allow redistribution, but some data is restricted. (milestone 5)
