"""Links to images on Planetary Computer. They are free, but every link needs a token that anyone
can ask for."""

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from functools import lru_cache
from time import monotonic, sleep

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/"
TOKEN_USED_S = 30 * 60  # it lasts about 45 minutes
TRIES = 3  # it sometimes answers with an error for a moment
WAIT_S = 2


@lru_cache(maxsize=8)
def _token(collection: str, period: int) -> str:
    for left in reversed(range(TRIES)):
        try:
            with urllib.request.urlopen(TOKEN_URL + collection, timeout=30) as response:
                return json.load(response)["token"]
        except urllib.error.URLError as error:
            if not left:
                raise ConnectionError(f"No access to {collection}: {error}") from error
            sleep(WAIT_S)
    raise AssertionError("unreachable")


def signer(collection: str) -> Callable[[str], str]:
    return lambda url: f"{url}?{_token(collection, int(monotonic() // TOKEN_USED_S))}"
