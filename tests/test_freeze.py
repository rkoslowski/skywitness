from evals import freeze


def test_the_test_set_is_unchanged() -> None:
    assert freeze.changed() == []


def test_a_change_is_noticed(monkeypatch) -> None:
    real = freeze.checksums()
    monkeypatch.setattr(freeze, "checksums", lambda: real | {freeze.CLAIMS.name: "other"})
    assert freeze.changed() == [freeze.CLAIMS.name]
