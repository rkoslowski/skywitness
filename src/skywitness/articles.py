"""Find claims in an article. Code does this alone: the model never reads an article. ADR 0036."""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from html.parser import HTMLParser
from typing import Any

from skywitness import fetch
from skywitness.claims.numbers import all_sizes
from skywitness.claims.scope import SEVERAL_SIZES, check_text
from skywitness.pipeline import HA_PER_UNIT

MOST = 10
SHORTEST, LONGEST = 20, 600
SAME_SIZE = 0.1  # the second unit is often rounded


@dataclass(frozen=True)
class Article:
    title: str
    published: str | None
    sentences: list[str]


# Never shown as text, or not part of the article.
_SKIPPED = frozenset("script style noscript template nav footer aside figure table svg".split())
_NO_END = frozenset("area base br col embed hr img input link meta source track wbr".split())
_INLINE = frozenset(
    "a abbr b bdi bdo cite code data del dfn em font i ins kbd mark q s samp small span strong "
    "sub sup time u var wbr".split()
)
_HIDDEN = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden|(?:font-size|opacity)\s*:\s*0(?![.\d]*[1-9])",
    re.IGNORECASE,
)
_DATE_NAMES = ("article:published_time", "datepublished", "date", "pubdate", "dc.date")
_DATE_IN_SCRIPT = re.compile(r'"datePublished"\s*:\s*"(\d{4}-\d\d-\d\d)')


class _Reader(HTMLParser):
    """Collects the visible text, one entry for each paragraph."""

    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.dates: list[str] = []
        self.paragraphs: list[list[str]] = [[]]
        self._in_title = False
        # The element that hides everything inside, and how many of its kind are open.
        self._hidden: tuple[str, int] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = dict(attrs)
        if tag == "meta":
            name = given.get("property") or given.get("name") or given.get("itemprop") or ""
            if name.lower() in _DATE_NAMES:
                self.dates.append((given.get("content") or "")[:10])
        if tag in _NO_END:
            if tag == "br":
                self.paragraphs[-1].append(" ")
            return
        if self._hidden:
            if tag == self._hidden[0]:
                self._hidden = (tag, self._hidden[1] + 1)
        elif (
            tag in _SKIPPED
            or "hidden" in given
            or given.get("aria-hidden") == "true"
            or _HIDDEN.search(given.get("style") or "")
        ):
            self._hidden = (tag, 1)
        self._in_title = tag == "title" and not self.title
        if tag not in _INLINE:
            self.paragraphs.append([])

    def handle_endtag(self, tag: str) -> None:
        self._in_title = False
        if self._hidden and tag == self._hidden[0]:
            left = self._hidden[1] - 1
            self._hidden = (tag, left) if left else None
        if tag not in _INLINE:
            self.paragraphs.append([])

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif not self._hidden:
            self.paragraphs[-1].append(data)
        elif self._hidden[0] == "script" and (found := _DATE_IN_SCRIPT.search(data)):
            self.dates.append(found[1])


_FOOTNOTE = re.compile(r"\s*\[\s*(?:\d{1,3}|[a-z]|citation needed)\s*\]")


def _visible(text: str) -> str:
    """Without footnote marks and characters that nobody sees, which could carry a message."""
    text = _FOOTNOTE.sub("", text)
    seen = (c for c in text if c.isspace() or not unicodedata.category(c).startswith("C"))
    return " ".join("".join(seen).split())


def _day(text: str) -> str | None:
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return None


# Not after "U.S." or "St.", where a capital letter goes on with the same sentence.
_END = re.compile(
    r"(?:(?<=[.!?])|(?<=[.!?][\"\u201d\u2019)]))(?<!\b[A-Z]\.)(?<!\b(?:St|Mt|Dr|Mr|Ms)\.)\s(?=[\"\u201c\u2018(]?[A-Z])"
)


def read(html: str) -> Article:
    reader = _Reader()
    reader.feed(html)
    reader.close()
    paragraphs = (_visible("".join(parts)) for parts in reader.paragraphs if parts)
    return Article(
        title=_visible(reader.title)[:200],
        published=next(filter(None, map(_day, reader.dates)), None),
        sentences=[text for paragraph in paragraphs for text in _END.split(paragraph)],
    )


def _words(text: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{'|'.join(text.split())})\b", re.IGNORECASE)


# What it is about, and what happened to it. Both must stand in the sentence.
_CHANGES = (
    (
        _words(r"(?:wild|bush)?fires? blazes? flames"),
        _words(
            r"burn(?:ed|t|ing) scorched destroyed consumed charred blackened spread gr[eo]wn? "
            r"ravaged devastated"
        ),
    ),
    (
        _words(r"lakes? reservoirs? water\slevels?"),
        _words(
            r"shr[aiu]nk(?:en|ing|s)? dried drying lost losing dropped fell fallen declin\w+ "
            r"reced\w+ dwindl\w+ vanish\w+ disappear\w+ lowest"
        ),
    ),
    (
        _words(r"forests? rainforests? trees woodlands?"),
        _words(r"cleared cut\sdown felled logged deforested lost destroyed"),
    ),
)
_IN_BRACKETS = re.compile(r"\s*\(([^()]*)\)")


def _areas_ha(text: str) -> list[float]:
    return [value * HA_PER_UNIT[unit] for value, unit in all_sizes(text) if unit in HA_PER_UNIT]


def _one_size(sentence: str) -> str:
    """Without "(22,000 ha)" after "55,000 acres", because it says the same again."""

    def shorter(match: re.Match[str]) -> str:
        before, inside = _areas_ha(sentence[: match.start()]), _areas_ha(match[1])
        if not before or len(all_sizes(match[1])) != len(inside) or not inside:
            return match[0]
        same = all(any(abs(b - a) <= SAME_SIZE * b for b in before) for a in inside)
        return "" if same else match[0]

    return _IN_BRACKETS.sub(shorter, sentence)


def offered(sentences: list[str]) -> list[dict[str, str]]:
    """Sentences that can be checked, as they stand in the article, and what to check of them."""
    found: dict[str, tuple[int, str]] = {}
    for sentence in sentences:
        if not SHORTEST <= len(sentence) <= LONGEST or sentence in found:
            continue
        if not any(what.search(sentence) and how.search(sentence) for what, how in _CHANGES):
            continue
        claim = _one_size(sentence)
        stop = check_text(claim, "en")
        if stop not in (None, SEVERAL_SIZES):
            continue
        # With one size first, then without any, then those where the user must choose one.
        rank = 2 if stop else 0 if all_sizes(claim) else 1
        found[sentence] = (rank, claim)
    best = sorted(found.items(), key=lambda item: item[1][0])[:MOST]
    return [{"sentence": sentence, "claim": claim} for sentence, (_, claim) in best]


def find(url: str) -> dict[str, Any]:
    """What an article claims. Raises fetch.PageProblem if it cannot be read."""
    article = read(fetch.load(url))
    return {
        "title": article.title,
        "published": article.published,
        "claims": offered(article.sentences),
    }
