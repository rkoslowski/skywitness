"""HTTP API. The README shows how to start it.

It has no accounts and no limits, so do not open it to the internet as it is.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any
from uuid import UUID

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from skywitness.card import card
from skywitness.graph import Checks, open_checks
from skywitness.imagery.picture import picture_path

Record = dict[str, Any]


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    opened = open_checks()
    app.state.checks = await run_in_threadpool(opened.__enter__)
    try:
        yield
    finally:
        await run_in_threadpool(opened.__exit__, None, None, None)


app = FastAPI(title="Skywitness", lifespan=_lifespan)


@app.exception_handler(OSError)
@app.exception_handler(psycopg.OperationalError)
def _service_down(_: Request, error: Exception) -> JSONResponse:
    """The model, an image server or the database did not answer. Details are for the log only."""
    logging.getLogger("uvicorn.error").warning("a service failed: %s", error)
    message = "A service that this check needs did not answer. Try again, or resume the check."
    return JSONResponse({"detail": message}, status_code=503)


def _checks(request: Request) -> Checks:
    return request.app.state.checks


Saved = Annotated[Checks, Depends(_checks)]


class NewCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=10, max_length=1000)


class Confirmation(BaseModel):
    """Give `place` (a position in the list), `bbox` (marked by hand) or `search` (a new name).

    `start` is needed if the claim in the question has none.
    """

    model_config = ConfigDict(extra="forbid")
    place: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    search: str | None = Field(default=None, min_length=2, max_length=200)
    start: str | None = None
    end: str | None = None


def _shown(check: Record) -> Record:
    """Without the model calls and file paths, which are for the owner of the server."""
    shown = {k: check[k] for k in ("id", "status", "text", "question", "result") if k in check}
    if check["status"] == "done" and "measurement" in check:
        shown["card"] = card(check)
        shown["card"]["pictures"] = {
            name: f"/checks/{check['id']}/pictures/{name}" for name in ("before", "after")
        }
    return shown


@app.post("/checks", status_code=201)
def start(new: NewCheck, checks: Saved) -> Record:
    return _shown(checks.start(new.text))


@app.get("/checks/{run}")
def show(run: UUID, checks: Saved) -> Record:
    try:
        return _shown(checks.get(str(run)))
    except KeyError:
        raise HTTPException(404, "No such check.") from None


@app.post("/checks/{run}/confirm")
def confirm(run: UUID, answer: Confirmation, checks: Saved) -> Record:
    try:
        return _shown(checks.confirm(str(run), answer.model_dump(exclude_none=True)))
    except KeyError:
        raise HTTPException(404, "No such check.") from None
    except ValueError as error:
        raise HTTPException(409, str(error)) from None


@app.post("/checks/{run}/resume")
def resume(run: UUID, checks: Saved) -> Record:
    """Go on with a check of status `stopped`, from the last step that was saved."""
    try:
        return _shown(checks.resume(str(run)))
    except KeyError:
        raise HTTPException(404, "No such check.") from None


@app.get("/checks/{run}/pictures/{name}")
def picture(run: UUID, name: str) -> FileResponse:
    try:
        path = picture_path(str(run), name)
    except ValueError:
        raise HTTPException(404, "No such picture.") from None
    if not path.exists():
        raise HTTPException(404, "No such picture.")
    return FileResponse(path, media_type="image/jpeg")
