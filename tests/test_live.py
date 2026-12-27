"""Checks against the real services. Run with: uv run pytest -m live"""

import json
import sys

import pytest

from skywitness import cli

PAULS = ["--bbox", "0.359137", "40.816165", "0.622263", "40.951723"]
EMSR812_BURNT_HA = 2033.9


@pytest.mark.live
@pytest.mark.parametrize("collection", ["sentinel-2-l2a", "sentinel-2-c1-l2a"])
def test_pauls_fire(
    collection: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    dates = ["--before", "2025-06-28", "--after", "2025-07-15"]
    command = ["skywitness", "measure", *PAULS, *dates, "--collection", collection, "--json"]
    monkeypatch.setattr(sys, "argv", command)
    cli.main()
    record = json.loads(capsys.readouterr().out)
    assert record["burnt"]["area_ha"] == pytest.approx(EMSR812_BURNT_HA, rel=0.15)
    assert record["scenes"]["before"]["day"] == "2025-06-28"
    assert record["scenes"]["after"]["day"] == "2025-07-15"
