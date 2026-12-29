"""Which step a check is at, for whoever watches it. Known only inside the program that runs it."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_run: ContextVar[str | None] = ContextVar("run", default=None)
_steps: dict[str, str] = {}


@contextmanager
def of(run: str) -> Iterator[None]:
    token = _run.set(run)
    try:
        yield
    finally:
        _run.reset(token)
        _steps.pop(run, None)


def tell(step: str) -> None:
    if run := _run.get():
        _steps[run] = step


def step(run: str) -> str | None:
    return _steps.get(run)
