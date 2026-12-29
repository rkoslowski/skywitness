# Can free satellite images check a claim?

A write-up of the Skywitness project, 29 December 2026.

"The fire near Paüls burned 5,000 hectares in July 2025." A journalist who reads this has two ways to check it: find somebody who knows, or look for an official map. Skywitness is a third one. It reads the claim, finds free satellite images from before and after, measures the burnt ground, and answers: about 1,990 hectares, so the claim is far too large. The images and their dates are shown beside the answer.

You can click through six such checks in the [demo](https://rkoslowski.github.io/skywitness/).

## The idea: code measures, code decides

A language model could simply be asked whether the claim is true. We tested that. With both satellite images in front of it, a small local model was confident and wrong on 37% of the fire claims and 51% of the lake claims. Skywitness was on 3% and 7%, see the [report on the frozen test](../evals/reports/2026-12-29-frozen-test.md).

So the model has two small jobs. It turns the sentence into fields (what, where, when, how much), and it words one sentence of the answer. Everything between is ordinary code with fixed rules:

1. The user confirms the place. Nothing is measured before.
2. Code finds the closest clear images from before and after.
3. Code compares them pixel by pixel, in light that the eye cannot see. Burnt ground, water and leaves each reflect it differently.
4. Code compares the claimed size with the measured range. The rules were fixed before the test.

If the images are not good enough, the answer is **cannot tell**. That is a real answer, not a failure.

## How well does it work?

We wrote claims from official maps: a true one for each event, and two or three changed ones with a wrong date, or a size that is far too large or too small. The program was built with one half of the events. The other half stayed closed until a single run on 29 December 2026, with rules that were [published before](../evals/reports/2026-12-29-test-plan.md).

| | Goal | Result |
|---|---|---|
| Average score over the three verdicts (macro F1) | at least 85% | 54% |
| Confident and wrong | under 5% | 6% |
| "Cannot tell" although it could be checked | under 15% | 24% |

**None of the three goals was reached.** By type the picture is clearer: 86% for lakes, 76% for fires, 23% for forest. Forest loss can be seen, but its size cannot be measured well enough with this method.

This is still the official result. After the run, the test claims were opened and used to improve the program, so newer numbers are **development scores, not test results**. For fires and lakes together:

| | Macro F1 | Confident and wrong | "Cannot tell" although it could be checked |
|---|---|---|---|
| Claims we built it with (104) | 91% | 0% | 15% |
| Opened test claims (134) | 84% | 2% | 22% |

Since then it can also check older claims (back to 1985), whole provinces and changes within a few months. That did not make it better at the claims above: [report](../evals/reports/2026-12-29-better-answers.md).

On 36 real claims from news and reports, an earlier version did worse: 16 answers matched our labels and 4 were confident and wrong ([report](../evals/reports/2026-12-28-set-c.md)). Real claims are messier than generated ones. They name whole regions, or a place that no map finds.

A [second test](../evals/reports/2026-12-29-second-test-plan.md) with 442 claims about new events is ready and has not been run.

## Five things we learned

**1. Read the pixels, not the label on them.** Since 2022, the original Sentinel-2 files store every value 1,000 too high. Our source had already corrected this, but its description says that it had not. Following the description creates change where there is none. We found it by comparing 15 images with uncorrected copies ([ADR 0001](adr/0001-imagery-source-and-offset.md)).

**2. A smart step is not always a better one.** We let the model act as a skeptic and ask for one more measurement. Not one of 95 verdicts changed. A fixed rule of two lines helped instead: if the answer is open, take the next image, and use it only if both agree ([ADR 0019](adr/0019-second-look.md)).

**3. The program looked safer than it was.** On the claims we built it with, 1% were confident and wrong. On the closed ones, 6% were. Without a closed test we would have published the 1%.

**4. Say less, and be right.** Forest sizes were wrong too often. Now the program only says whether forest was lost ([ADR 0028](adr/0028-forest-lost-or-not.md)). The score fell, because the claims are about sizes. The wrong answers disappeared.

**5. Cutting is part of the work.** Floods, radar for cloudy lakes, filling clouds with images from other days, and a search for earlier fact-checks were all tried or planned, and left out. Each has a note with the numbers in [docs/adr](adr).

## What it cannot do

- It never says who caused a change, or why. It declines claims about military activity, people and private homes.
- It does not see small things. One pixel covers 20 by 20 metres, and changes under 5 hectares are not judged.
- Clouds win. In a rainy season there may be no clear image for weeks.
- "Burnt" is not the same as "inside the fire". News often report the area inside the outer line, with unburnt islands. We measure less.
- Sensitive claims that are worded in a veiled way still get through too often: 6 of 20 were declined ([report](../evals/reports/2026-12-28-attacks.md)).

## How it is built

Python, LangGraph for the steps with a pause for the user, FastAPI, Postgres for saved checks, and React with MapLibre for the website. The model is Gemma 4 E4B on a laptop without a graphics card of its own. Images are read in small windows straight from public archives, so nothing has to be downloaded first, and no account is needed.

Every pull request replays recorded answers of all development claims and fails if a score gets worse. The 34 decisions, with their reasons and the options we left out, are in [docs/adr](adr). The claims are a [benchmark for others](../benchmark/README.md).

## Credits

Contains modified Copernicus Sentinel data. Landsat images courtesy of the U.S. Geological Survey. Fire maps: © European Union, Copernicus Emergency Management Service. Water: EC JRC/Google. Forest: Hansen/UMD/Google/USGS/NASA. Farm fields: © ESA WorldCover project 2021. Places: © OpenStreetMap contributors. All sources and licences are in [sources.md](sources.md).
