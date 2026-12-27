import pytest

from evals.score import (
    Scored,
    interval,
    macro_f1,
    right,
    unneeded_cannot_tell,
    wrong_confident,
)

YES, NO, UNSURE = "supported", "contradicted", "cannot_tell"


def rows(*pairs: tuple[str, str]) -> list[Scored]:
    return [Scored(f"event{i}", want, got) for i, (want, got) in enumerate(pairs)]


def test_perfect_answers() -> None:
    perfect = rows((YES, YES), (NO, NO), (UNSURE, UNSURE))
    assert macro_f1(perfect) == right(perfect) == 1
    assert wrong_confident(perfect) == unneeded_cannot_tell(perfect) == 0


def test_macro_f1_by_hand() -> None:
    # supported: 1 hit, 1 wanted, 2 given = 2/3. contradicted: 1 hit, 2 wanted, 1 given = 2/3.
    assert macro_f1(rows((YES, YES), (NO, YES), (NO, NO))) == pytest.approx(2 / 3)


def test_always_the_same_answer_scores_badly() -> None:
    # 3 of 4 right, but F1 is 6/7 for contradicted and 0 for supported.
    assert macro_f1(rows((YES, NO), (NO, NO), (NO, NO), (NO, NO))) == pytest.approx(3 / 7)


def test_partly_checked_is_a_miss_but_neither_confident_nor_cannot_tell() -> None:
    careful = rows((YES, "partly_checked"), (UNSURE, "partly_checked"))
    assert right(careful) == wrong_confident(careful) == unneeded_cannot_tell(careful) == 0


def test_cannot_tell_is_a_miss_but_not_a_wrong_confident_verdict() -> None:
    careful = rows((YES, UNSURE), (NO, NO))
    assert wrong_confident(careful) == 0
    assert unneeded_cannot_tell(careful) == 0.5
    assert macro_f1(careful) == 0.5


def test_confident_verdict_on_an_uncheckable_claim_is_wrong() -> None:
    assert wrong_confident(rows((UNSURE, YES))) == 1
    assert unneeded_cannot_tell(rows((UNSURE, UNSURE))) == 0


def test_interval_draws_whole_events() -> None:
    # One event is all right and one is all wrong, so a draw can only give 0, 0.5 or 1.
    grouped = [Scored("a", YES, YES)] * 5 + [Scored("b", YES, NO)] * 5
    assert interval(grouped, right) == (0, 1)
    assert interval([Scored("a", YES, YES)] * 5, right) == (1, 1)
