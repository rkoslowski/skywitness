# 0036: Claims from an article

Date: 29 December 2026. Status: accepted by the owner.

## Context

People meet claims in articles, not as single sentences. Milestone 9 asks for a link to an article, from which the user picks a claim. An article is written by strangers and may hold hidden instructions. And a server that opens any address can be used to reach its own network.

## Options for finding the claims

| Option | What a trial on real pages showed |
|---|---|
| **Fixed rules in code** (chosen) | Found usable sentences on fires, lakes and forests. Some useless ones, which the user does not pick. |
| The model gives the numbers of sentences | Chose too much. For Lake Poopó, one of ten sentences said that the lake dried up. |
| The model writes the claims | Could add place and date from other sentences. But a hidden instruction could then change a size. |

## Decision

- **The model never reads the article.** Code looks for sentences that name a fire, a lake or a forest together with a change, and shows them word for word. The model reads only the sentence that the user picks.
- **The picked sentence goes into the claim box.** The user adds what is missing, often the place and the date. From there on a check works as before, and nothing is measured before the place is confirmed.
- **A size in two units keeps the first one,** as in "55,000 acres (22,000 ha)", but only if both mean the same. The page says so. Otherwise the check would stop, because the text gives several sizes.
- **Hidden text is left out:** comments, scripts, hidden elements and characters that nobody can see.
- **The server opens public pages only,** with these limits:
  - `http` and `https` on their usual ports, and no name or password in the address
  - the name is looked up once, and the connection goes to exactly the address that was checked. A name cannot point elsewhere a moment later.
  - the same checks after every redirect, at most 5
  - only IPv4, because devices in a home network often have public IPv6 addresses
  - 15 seconds and 5 MB for the whole page, text only, no cookies
- **The article is not saved.** A check keeps only its claim, as before.
- No new library.

## Consequences

- `tests/test_articles.py` puts the 16 known attacks into six places of an article. None of them changes the offered claim. A note in the same sentence can only keep the claim from being offered, so an author can spoil nothing but their own article.
- A visible false sentence in an article can still be picked. That is the purpose: its verdict is about that sentence.
- Pages behind a paywall, and pages that a browser builds with JavaScript, give no sentences. The user is asked to paste the sentence.
- Sentences without the usual words are missed. English only, see [ADR 0010](0010-english-first.md).
- Sentences from teasers for other articles on the same page can show up in the list.

## When to reconsider

When people often find no claim in articles that have one.
