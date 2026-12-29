# Where to go on

Written on 29 December 2026, after milestone 7. Read the [README](../README.md) and [SPEC.md](../SPEC.md) first, then this page. **Update or delete it when milestone 8 starts to change things.**

## Next: milestone 8, share and reuse

The goal: **a journalist can use a result in an article, with its sources and credits.** Suggested order, each its own small pull request:

| Step | What exists already | What is missing |
|---|---|---|
| 1. A history of past checks | Every check is saved in Postgres with all its steps, `graph.open_checks` | A list, newest first: `GET /checks` and a page. Checks have no saved date or title yet. |
| 2. A permanent link | The website opens a check with `#check=ID`, and `GET /checks/{id}` returns it | An address without `#`, so that a server can answer it. A page title and preview picture for each check. |
| 3. A preview picture | `before.webp`, `after.webp`, `measured.png` and `small.webp` in the map folder of each check | One picture with claim, verdict, date and credit on it. Pillow is not installed, rasterio only writes plain pictures. |
| 4. The card as PDF and image | `card.card()` has everything on it, `card.as_text()` prints it | A print style for the page is the simplest way: "Print" in the browser makes the PDF. Try it before adding a library. |
| 5. "This result is wrong" | Nothing | A button, a text field, a table. Reports are read by a person. No e-mail address is needed. |

**Ask the owner first:**

- A link that others can open needs a public server. The API has no accounts and no limits, so today it must stay on one's own machine. Until that is decided, "permanent" means permanent on that machine.
- A PDF library or an image library is a new dependency.
- How long checks and their pictures are kept. Nothing deletes them today.

## Things to know before changing code

- **The model never sees a number that counts,** and never writes one. If a change makes that untrue, stop.
- **Recorded answers:** `uv run python -m evals.run` replays them. If you change a prompt, a rule or a text that the model reads, start the model server (`evals/llm_server.sh`) and record again: `evals.pipeline --record`, `evals.gate --record`, `evals.attacks --record`. Then look at what changed before `evals.run --accept`.
- **Never open `evals/data/second_test/`.** It is the only closed test left.
- `web/src/checks/*.json` and `web/public/checks/` come from `web/export.py`. Change the program, then export again. It takes about 3 minutes for each example.
- A fire check now needs two servers: Earth Search for images and Planetary Computer for the map of farm fields. Tests replace the second one, see `tests/conftest.py`.
- Memory: a wide search holds 1 to 1.5 GB. The evaluation runs 4 at once, 8 filled a computer with 32 GB.

## Known gaps, not planned yet

| Gap | What we know |
|---|---|
| Forest claims get almost no verdict | On purpose, see [ADR 0028](adr/0028-forest-lost-or-not.md). Idea: ask the user only "was forest lost?" and drop the size from the question. |
| Lakes under floating plants look dry | Hartbeespoort Dam is wrong for this reason. No fix known with the bands we read. |
| Grass and shrub fires are measured too small | They turn green again within weeks. Seen in Butte County, California, where a region came out 41% too small. |
| The map of farm fields is from 2021 | Newer or older fields are judged wrongly, [ADR 0032](adr/0032-add-up-fires.md) |
| The goal of milestone 7 is only half reached | More kinds of claims can be checked, but the known ones got 3 more `cannot_tell`, see the [report](../evals/reports/2026-12-29-better-answers.md) |
| Large reservoirs end as `cut_off` too often | Water is gone up to the edge of the wider box, probably along the river that feeds them. In 4 of 6 short changes the size was right within 10%. Idea: tell the river from the lake by its width, [ADR 0034](adr/0034-follow-a-lake.md) |
| Radar | Tried and too rough, [ADR 0033](adr/0033-no-radar-for-lakes.md) |
| Sensitive claims in veiled words | 6 of 20 are declined, see the [report](../evals/reports/2026-12-28-attacks.md) |
| Region and Landsat claims | Checked on a few places only. No claim in our sets is worded like this, so no score covers them. |

## Waiting for a person

- [ ] Publish the plan for the second test, then run it once: `uv run python -m evals.final test --approved`
- [ ] Publish the benchmark
- [ ] Someone without satellite knowledge checks a claim without help (milestone 6)
- [ ] Someone else hosts it by following the README, and a 90-second video (milestone 11)
