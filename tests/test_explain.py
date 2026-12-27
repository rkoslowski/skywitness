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
FACTS = explain.facts(CLAIM, VERDICT)
GOOD = "The claim says about 5,000 hectares burned, much more than what the images show."
FIXED = (
    "The claim is contradicted. Between the images of 2025-06-28 and 2025-08-02, we measured a "
    "burnt area of 2,144 hectares, with a possible range of 1,996 hectares to 3,313 hectares."
)


def test_the_model_sees_only_the_claim_and_the_result() -> None:
    assert FACTS == {
        "claimed": "a burnt area of about 5,000 hectares",
        "result": "The claimed size is much larger than what the images show.",
    }
    lake = {"type": "water_loss", "claimed": None, "comparison": None}
    assert explain.facts(lake, VERDICT)["claimed"] == "a loss of water surface"
    dry = explain.facts(lake | {"dried_up": True}, VERDICT)
    assert dry["claimed"] == "that the water dried up"


def test_amounts_are_rounded_to_what_can_be_known() -> None:
    shown = [explain.amount(v, "ha") for v in (0.0, 4.84, 1996.4)]
    assert shown == ["0 hectares", "4.8 hectares", "1,996 hectares"]
    assert explain.amount(61.8, "percent") == "62%"


def test_a_sentence_from_the_facts_passes() -> None:
    assert explain.problems(GOOD, FACTS) == []
    assert explain.problems(GOOD.replace("5,000", "5000"), FACTS) == []


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        (GOOD.replace("5,000", "5,500"), "number 5500"),
        (GOOD + " We measured 2,144 hectares.", "number 2144"),  # true, but not its job
        (GOOD + " This was on 2025-08-02.", "number 2025-08-02"),
        (GOOD + " Not 5,000 hectares.", "number 5000 more than once"),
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
        known = explain.facts(CLAIM, VERDICT | {"reason": reason})
        assert explain.problems(explain.template(known), known) == []


def reply(text: str) -> llm.Reply:
    return llm.Reply(text, "test", 0.1, 1, 1, {})


def test_an_invented_number_is_replaced_by_the_template(monkeypatch: pytest.MonkeyPatch) -> None:
    invented = json.dumps({"text": GOOD.replace("5,000", "9,999")})
    monkeypatch.setattr(llm, "ask", lambda *_: reply(invented))
    result, _ = explain.explain(CLAIM, VERDICT, MEASUREMENT)
    assert result["source"] == "template" and result["rejected"] == ["number 9999"]
    assert result["text"] == f"{FIXED} {explain.template(FACTS)}"


@pytest.mark.parametrize("answer", ['{"text": "cut o', '{"text": " "}', "[]"])
def test_a_broken_answer_leads_to_the_template(
    answer: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm, "ask", lambda *_: reply(answer))
    assert explain.explain(CLAIM, VERDICT, MEASUREMENT)[0]["source"] == "template"


def test_the_measurement_is_always_in_fixed_words(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "ask", lambda *_: reply(json.dumps({"text": GOOD})))
    assert explain.explain(CLAIM, VERDICT, MEASUREMENT)[0] == {
        "text": f"{FIXED} {GOOD}",
        "source": "model",
        "rejected": [],
    }

    def offline(*_: object) -> llm.Reply:
        raise ConnectionRefusedError("no server")

    monkeypatch.setattr(llm, "ask", offline)
    assert explain.explain(CLAIM, VERDICT, MEASUREMENT)[0]["text"].startswith(FIXED)
