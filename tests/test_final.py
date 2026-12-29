"""The run on the frozen test set. Nothing here reads a test claim."""

import json

import pytest

from evals import final
from evals.run import EXPECTED


@pytest.fixture
def no_pause(monkeypatch) -> None:
    monkeypatch.setattr(final, "PAUSE_S", 0)


@pytest.fixture
def ready(monkeypatch) -> None:
    monkeypatch.setattr(final, "code_version", lambda: "0.1.0+abc1234")


def failing(times: int):
    """A job that loses the connection a few times first."""
    calls = []

    def job():
        calls.append(1)
        if len(calls) <= times:
            raise ConnectionError("secret place")
        return {"best": len(calls)}

    return job, calls


def test_a_lost_connection_is_tried_again(tmp_path, no_pause, capsys) -> None:
    good, good_calls = failing(0)
    bad, bad_calls = failing(1)
    done = final.collect({"a": good, "b": bad}, tmp_path / "m.json", 2, "measurements")
    assert done == {"a": {"best": 1}, "b": {"best": 2}}
    assert (len(good_calls), len(bad_calls)) == (1, 2)
    assert "secret" not in capsys.readouterr().out


def test_a_stopped_run_continues_without_repeating(tmp_path, no_pause) -> None:
    good, good_calls = failing(0)
    bad, _ = failing(final.ROUNDS)
    jobs = {"a": good, "b": bad}
    with pytest.raises(SystemExit, match="1 still missing"):
        final.collect(jobs, tmp_path / "m.json", 1, "measurements")
    assert set(final.collect(jobs, tmp_path / "m.json", 1, "measurements")) == {"a", "b"}
    assert len(good_calls) == 1


def test_giving_up_keeps_what_worked(tmp_path) -> None:
    path = tmp_path / "m.json"
    path.write_text(json.dumps({"a": {"best": 1}}))
    final.give_up(["a", "b"], path)
    assert json.loads(path.read_text()) == {"a": {"best": 1}, "b": {"error": final.TECHNICAL}}


def test_the_run_needs_approval(tmp_path, ready) -> None:
    with pytest.raises(SystemExit, match="owner"):
        final.may_start(False, tmp_path)


def test_the_run_happens_once(tmp_path, ready) -> None:
    (tmp_path / "results.json").write_text("[]")
    with pytest.raises(SystemExit, match="has been run"):
        final.may_start(True, tmp_path)


def test_a_changed_test_set_stops_the_run(tmp_path, ready, monkeypatch) -> None:
    monkeypatch.setattr(final.freeze, "changed", lambda _: ["claims_all_test.json"])
    with pytest.raises(SystemExit, match="Changed since the freeze"):
        final.may_start(True, tmp_path)


def test_uncommitted_code_stops_the_run(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(final, "code_version", lambda: "0.1.0+abc1234-dirty")
    with pytest.raises(SystemExit, match="Commit everything"):
        final.may_start(True, tmp_path)


def test_a_run_continues_only_with_the_same_version(tmp_path, ready, monkeypatch) -> None:
    final.may_start(True, tmp_path)
    final.may_start(True, tmp_path)
    monkeypatch.setattr(final, "code_version", lambda: "0.1.0+def5678")
    with pytest.raises(SystemExit, match="abc1234"):
        final.may_start(True, tmp_path)


def test_the_report_scores_like_the_other_evals(capsys) -> None:
    rows = final.recorded_dev()
    expected = json.loads(EXPECTED.read_text())
    for kind in final.KINDS:
        part = final.scored([r for r in rows if r["type"] == kind])
        scores = {name: round(metric(part), 4) for name, metric in final.METRICS.items()}
        assert scores == expected[kind]["pipeline"]
    final.print_report(rows)
    assert "Wrong confident verdicts: 2" in capsys.readouterr().out
