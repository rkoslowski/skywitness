import io
import urllib.error

import pytest

from skywitness.imagery import planetary


@pytest.mark.parametrize(("failures", "works"), [(2, True), (3, False)])
def test_a_short_outage_of_the_token_service_is_waited_out(
    failures: int, works: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = []

    def urlopen(url: str, timeout: int) -> io.BytesIO:
        asked.append(url)
        if len(asked) <= failures:
            raise urllib.error.URLError("Bad Gateway")
        return io.BytesIO(b'{"token": "abc"}')

    monkeypatch.setattr(planetary.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(planetary, "WAIT_S", 0)
    planetary._token.cache_clear()
    if works:
        assert planetary.signer("some-images")("https://map/a.tif") == "https://map/a.tif?abc"
    else:
        with pytest.raises(ConnectionError, match="some-images"):
            planetary.signer("some-images")("https://map/a.tif")
    assert len(asked) == 3
    planetary._token.cache_clear()
