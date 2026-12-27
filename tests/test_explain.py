import json

import pytest

from skywitness import llm
from skywitness.verdict import explain

CLAIM = {"type": "wildfire", "claimed": 5000.0, "claimed_unit": "ha", "comparison": "about"}
VERDICT = {"outcome": "contradicted", "reason": "exaggerated", "confidence": "high"}
MEASUREMENT = {
    "unit": "ha",
    "best": 2143.6,
    "low": 1995.6,
    "high": 3313.2,
    "visible_share": 0.998,
    "before": {"day": "2025-06-28"},
    "after": {"day": "2025-08-02"},
}
FACTS = explain.facts(CLAIM, VERDICT, MEASUREMENT)
GOOD = (
    "The claim says about 5,000 hectares. The images from 2025-06-28 and 2025-08-02 show 2,144 "
    "hectares of burnt ground."
)


def test_facts_are_rounded_words() -> None:
    assert FACTS["claimed"] == "about 5,000 hectares"
    assert FACTS["measured"] == "burnt area: 2,144 hectares"
    assert FACTS["possible range"] == "1,996 hectares to 3,313 hectares"


def test_amounts_are_rounded_to_what_can_be_known() -> None:
    shown = [explain.amount(v, "ha") for v in (0.0, 4.84, 1996.4)]
    assert shown == ["0 hectares", "4.8 hectares", "1,996 hectares"]
    assert explain.amount(61.8, "percent") == "62%"


def test_an_explanation_from_the_facts_passes() -> None:
    assert explain.problems(GOOD, FACTS) == []
    assert explain.problems(GOOD.replace("2,144", "2144"), FACTS) == []


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        (GOOD.replace("2,144", "2,444"), "number 2444"),
        (GOOD.replace("2025-08-02", "2025-08-03"), "number 2025-08-03"),
        (GOOD.replace("2025-08-02", "2025-08-28"), "number 2025-08-28"),  # parts of both dates
        ("Burnt: 2,144 hectares before and 2,144 hectares after.", "number 2144 more than once"),
        (GOOD + " That is 57% less.", "number 57"),
        (GOOD + " It is more than twice the real size.", "word 'twice'"),
        (GOOD + " The fire was caused by arson.", "word 'arson'"),
        (GOOD + " This result is supported by the data.", "a verdict: supported"),
        (GOOD + " So the claim is wrong.", "a verdict: wrong"),
    ],
)
def test_an_invented_statement_is_caught(text: str, problem: str) -> None:
    assert problem in explain.problems(text, FACTS)


def test_the_template_always_passes_its_own_check() -> None:
    for reason in explain.REASONS:
        for outcome in ("supported", "contradicted", "cannot_tell"):
            known = explain.facts(CLAIM, {"outcome": outcome, "reason": reason}, MEASUREMENT)
            assert explain.problems(explain.template(known), known) == []


def reply(text: str) -> llm.Reply:
    return llm.Reply(text, "test", 0.1, 1, 1, {})


def test_an_invented_number_is_replaced_by_the_template(monkeypatch: pytest.MonkeyPatch) -> None:
    invented = json.dumps({"text": GOOD.replace("2,144", "9,999")})
    monkeypatch.setattr(llm, "ask", lambda *_: reply(invented))
    result, _ = explain.explain("contradicted", FACTS)
    assert result["source"] == "template" and result["rejected"] == ["number 9999"]
    assert result["text"].startswith("The claim is contradicted.")
    assert "9,999" not in result["text"] and "2,144" in result["text"]


def test_good_and_broken_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "ask", lambda *_: reply(json.dumps({"text": GOOD})))
    assert explain.explain("contradicted", FACTS)[0] == {
        "text": f"The claim is contradicted. {GOOD}",
        "source": "model",
        "rejected": [],
    }
    monkeypatch.setattr(llm, "ask", lambda *_: reply('{"text": "cut o'))
    assert explain.explain("contradicted", FACTS)[0]["source"] == "template"

    def offline(*_: object) -> llm.Reply:
        raise ConnectionRefusedError("no server")

    monkeypatch.setattr(llm, "ask", offline)
    assert explain.explain("cannot_tell", FACTS)[0]["text"] == (
        f"We cannot tell whether the claim is right. {explain.template(FACTS)}"
    )
