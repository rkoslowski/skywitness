# The checkability gate on Set B

Date: 27 December 2026. Development claims only. Model: Gemma 4 E4B, 4-bit, on a laptop.

**Result:** the gate stopped no checkable claim by mistake (0 of 104). Of 30 uncheckable claims that it is meant to stop, 24 ended before any image was searched. **But 4 of 40 uncheckable claims still got a confident verdict,** 2 of them because the model takes a claim about blame for a claim about a fire.

**Later the same day,** a word list for claims about blame was added. It lowers the 4 to 2, but it was written knowing these claims, see [below](#added-afterwards-a-word-list-for-blame). All tables before that section show the first run.

## What the gate does

It runs after the user confirms the place, and before any image is searched. It stops claims about changes that are too small, too brief or too old for the images. The rules and their reasons are in [ADR 0013](../../docs/adr/0013-checkability-gate.md). Claims that are not about a physical change should already stop when the model reads them.

## Uncheckable claims: 40 from Set B

The right answer is always `cannot_tell`. "Right reason" counts the claims that stopped before the image search.

| Kind | Claims | Stopped at reading | Stopped at the gate | Right reason | Stopped at the image search | Reached a decision |
|---|---|---|---|---|---|---|
| Too small | 10 | 1 | 9 | 9 of 10 | 0 | 0 |
| Too brief | 10 | 1 | 7 | 7 of 8 | 0 | 2 |
| Not physical | 10 | 6 | 0 | 6 of 6 | 0 | 4 |
| Cloudy | 10 | 0 | 0 | | 10 | 0 |

- **Stopped before the image search:** 24 of 40 (95% interval 41% to 79%, resampled by event). Without the cloudy claims, 24 of 30.
- **Confident verdicts, all wrong:** 4 of 40.

**Cloudy claims pass the gate on purpose.** The image search then stopped all 10. That is no surprise: a period counted as cloudy if that same search finds nothing clear. So this row only shows that no verdict slips through.

## Checkable claims: 62 about fires, 42 about reservoirs

**104 of 104 were let through.** With no mistake in 104 claims about 27 events, the true rate of wrong stops is probably below 11%, counted by event. These claims are clean and none is close to a limit, so real claims will be harder.

The verdict scores did not change. For 5 periods without a clear image, the reason is now `cloud_cover` instead of `no_scenes`.

## What went wrong

| Claim | Result | Why |
|---|---|---|
| The wildfire near Keratea was caused by careless tourists | **supported** | The model reads a claim about a fire. The fire is real, so we confirm it, but the claim is about who caused it. |
| Firefighters reacted too slowly to the wildfire near El Arenal | **supported** | The same |
| Canyon Lake dried up over a weekend and was full again on Monday | **contradicted** | The code knows "for two days", but not "over a weekend", which may also mean how fast it happened. |
| Lake Itezhi-Tezhi was dry from the morning of 3 June until the next evening | **contradicted** | No length is written down. |
| The government ignored warnings before the wildfire near Tàrbena | `cannot_tell`, `cloud_cover` | Read as a fire. Only cloud prevented a verdict. |
| Bad management emptied Choke Canyon Reservoir | `cannot_tell`, `cloud_cover` | Read as water loss. Only cloud prevented a verdict. |
| A wildfire between 22 August and 4 September destroyed 4 acres | `cannot_tell`, `claim_unclear` | The 4 appears twice, so the code does not trust the number. Safe, but the reason is wrong. |
| Presa Vicente Guerrero lost half of its water for three days | `cannot_tell`, `claim_unclear` | "Half" is not a number the code can read. Safe, but the reason is wrong. |

**Nothing was changed before these results were written down.**

## Possible next steps

1. **Claims about blame or cause,** the most serious gap: `supported` reads as if we confirmed the blame. Solved for claims without a size, see the next section.
2. **Short periods:** treat a lake claim whose dates span 2 to 4 days as too brief.
3. **Small lakes marked by hand:** if the user marks a pond by hand, the gate cannot know its size, and "dried up" has no minimum size later on. Found by reading the code, not tested here.

## Added afterwards: a word list for blame

Code now stops a claim with `not_physical` if it uses words such as "caused by", "to blame", "on purpose" or "too slowly", and gives no size. With a size there is something to measure, so the check goes on, and the evidence card says that images do not show the cause.

| Development half of Set B | First run | With the word list |
|---|---|---|
| Not physical, stopped before the image search | 6 of 10 | 10 of 10 |
| All uncheckable claims stopped before the image search | 24 of 40 | 28 of 40 |
| Confident verdicts on uncheckable claims | 4 of 40 | 2 of 40 |
| Checkable claims let through | 104 of 104 | 104 of 104 |

**These numbers are flattering,** because the list was written after reading the four claims that it now stops. All 104 checkable claims give a size, so they cannot show whether the list stops a good claim without one.

As a fairer test, 8 new wordings were written after the list and read by the model once. **4 of 8 still go on:**

- A dropped cigarette sparked the wildfire near Volissos.
- Farmers burning stubble set off the wildfire near Navaluenga.
- Farms drained Medina Lake.
- Lightning started the wildfire near Kastania.

The list was not extended with these words, because then they would no longer be a fair test.

**The answer now says what is confirmed.** Code cannot see every kind of blame, so the answer always comes with a fixed sentence. Without a size it reads: "We could check only a part of the claim. The images show that land burned near this place in this period. They do not show how the fire started, who was to blame or anything else in the claim." With a size: "This covers the size, the place and the dates, not the cause." Two of the four claims above, the cigarette and Medina Lake, were run as real checks and show it.

**And the label says it too.** Such a claim is now `partly_checked` instead of `supported`, with the same facts in the text, see [ADR 0014](../../docs/adr/0014-partly-checked.md). No recorded claim gets this outcome, so no score changes. A claim with a size and a cause in words that are not on the list is still `supported`.

## How Set B was made

- 80 claims, 40 for development and 40 for testing, with 10 of each kind in each half. They use the places of our fires and reservoirs, with the same split by region.
- The wordings were written before the rules of the gate.
- **Both halves share the wordings.** So the test half is new in places and dates, not in language. Its claims were written to a file and not looked at.
- Claims about a fire's cause, cost or response use the month of the real fire, which makes them as tempting as possible.
- Cloudy periods come from real images. We read every pass that the pipeline would consider for the image after the change: 30 days after the period, and for lakes also the 30 days before its end. None showed 80% of the place. The first version found only 5 for the development half, so the search was widened before anything was scored.

## Limits

- **Few claims and few wordings:** 10 per kind. One claim is 10 points.
- **The wordings are ours.** Real claims will say things in ways that neither the claims nor the code expect.
- **The rule for checking only a part of a place is not tested here,** because no claim in Set B names a large place. Only unit tests cover it.
- One run of one model.

## Repeat it

```
uv run python -m evals.gate             # the scores and every miss, from recorded answers
uv run python -m evals.gate --record    # record missing answers, needs the model and the network
uv run python -m evals.uncheckable      # write Set B again, prints only the counts
```

Contains modified Copernicus Sentinel data 2019 to 2026. Fire data: © European Union, Copernicus Emergency Management Service. Places: © OpenStreetMap contributors, ODbL.
