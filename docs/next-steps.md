# Where to go on

Written on 29 December 2026, after milestone 8. Read the [README](../README.md) and [SPEC.md](../SPEC.md) first, then this page. **Update or delete it when milestone 9 starts to change things.**

## Next: milestone 9, more ways in

The goal: **instructions hidden in an article cannot change a verdict, and a test proves it.** The [specification](../SPEC.md#milestones-6-to-11-after-the-release-draft) says that milestones 9 and 10 wait until people use the tool, so ask the owner whether it is time. Suggested order, each its own small pull request:

| Step | What exists already | What is missing |
|---|---|---|
| 1. A list of claims from a spreadsheet | `POST /checks` takes one claim, `GET /checks` lists all | Reading a CSV file, and a page to confirm one place after the other. Checks must run one at a time, because of the memory. |
| 2. A link to an article, then choose a claim | The model reads one claim. 80 attacks written into claims are scored, see the [report](../evals/reports/2026-12-28-attacks.md) | Loading the page, finding its claims, and attacks hidden in articles as a test set. |
| 3. Claims in German | A German claim gets a clear message, [ADR 0010](adr/0010-english-first.md) | A prompt, German numbers such as "5.000", sensitive words in the scope gate, and an own test set. |
| 4. A browser extension | Nothing | Everything. Last, because it needs a public server. |

**Ask the owner first:**

- Loading an address that a user types lets the server reach into its own network. It needs a guard: public addresses only, also after a redirect, with a limit on size and time. A library that finds the text of an article is a new dependency.
- German widens the scope and needs new recorded answers.

## Things to know before changing code

- **The model never sees a number that counts,** and never writes one. If a change makes that untrue, stop.
- **Recorded answers:** `uv run python -m evals.run` replays them. If you change a prompt, a rule or a text that the model reads, start the model server (`evals/llm_server.sh`) and record again: `evals.pipeline --record`, `evals.gate --record`, `evals.attacks --record`. Then look at what changed before `evals.run --accept`.
- **Never open `evals/data/second_test/`.** It is the only closed test left.
- `web/src/checks/*.json` and `web/public/checks/` come from `web/export.py`. Change the program, then export again. It takes about 3 minutes for each example.
- A fire check now needs two servers: Earth Search for images and Planetary Computer for the map of farm fields. Tests replace the second one, see `tests/conftest.py`.
- **Sharing:** `card.card()` is the one source for the website, the card image, the preview and the command line. A new caveat belongs there or in `shared._seen`, so that no shared picture loses it.
- The tests with a database make their own one and delete it again. Before milestone 8 they wrote pretend checks into the real one, so an older database may show some in its history. Their code version is "test".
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

- [ ] Decide how long checks, their pictures and the reports are kept. Nothing deletes them today, although the specification plans a limit of 50 GB for images.
- [ ] Decide whether the website gets a public server. Before that it needs limits, and a decision on who sees the history: today it shows every check to everyone.
- [ ] Read the reports of wrong results from time to time: `skywitness reports`
- [ ] Publish the plan for the second test, then run it once: `uv run python -m evals.final test --approved`
- [ ] Publish the benchmark
- [ ] Someone without satellite knowledge checks a claim without help (milestone 6)
- [ ] Someone else hosts it by following the README, and a 90-second video (milestone 11)
