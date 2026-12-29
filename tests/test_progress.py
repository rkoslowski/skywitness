from skywitness import pipeline, progress
from skywitness.claims.tips import TIPS


def test_a_step_is_known_only_while_it_runs() -> None:
    with progress.of("run-1"):
        assert progress.step("run-1") is None
        progress.tell("finding images")
        assert progress.step("run-1") == "finding images"
        assert progress.step("run-2") is None
    assert progress.step("run-1") is None
    progress.tell("nobody listens")  # as in the evals


def test_a_stop_that_the_user_can_fix_comes_with_a_tip() -> None:
    stop = {"outcome": "cannot_tell", "reason": "date_unclear", "message": "No date."}
    assert pipeline.outcome({"stop": stop})["tip"] == TIPS["date_unclear"]
    declined = stop | {"reason": "out_of_scope"}
    assert "tip" not in pipeline.outcome({"stop": declined})
