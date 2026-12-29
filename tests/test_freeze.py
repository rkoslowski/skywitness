import pytest

from evals import freeze


@pytest.mark.parametrize("test", [freeze.FIRST, freeze.SECOND], ids=["first", "second"])
def test_the_test_sets_are_unchanged(test: freeze.FrozenSet) -> None:
    assert freeze.changed(test) == []


def test_a_change_is_noticed(monkeypatch) -> None:
    name = freeze.FIRST.claims.name
    real = freeze.checksums(freeze.FIRST)
    monkeypatch.setattr(freeze, "checksums", lambda _: real | {name: "other"})
    assert freeze.changed(freeze.FIRST) == [name]
