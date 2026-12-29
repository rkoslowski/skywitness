"""HTTP API. The README shows how to start it.

It has no accounts and no limits, so do not open it to the internet as it is.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from skywitness import articles, shared, website
from skywitness.fetch import PageProblem
from skywitness.graph import Checks, open_checks
from skywitness.imagery.picture import picture_path

Record = dict[str, Any]


async def _clean_every_day() -> None:
    while True:
        try:
            await run_in_threadpool(website.delete_old_pictures)
        except OSError as error:
            logging.getLogger("uvicorn.error").warning("old pictures were not deleted: %s", error)
        await asyncio.sleep(86400)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    opened = open_checks()
    app.state.checks = await run_in_threadpool(opened.__enter__)
    cleaning = asyncio.create_task(_clean_every_day())
    try:
        yield
    finally:
        cleaning.cancel()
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


class Link(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1, max_length=2000)


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=2000)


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
    shown = website.shown(check)
    if "card" in shown:
        shown["card"]["pictures"] = {
            name: f"/checks/{check['id']}/pictures/{name}" for name in ("before", "after")
        }
    return shown


@app.post("/checks", status_code=201)
def start(new: NewCheck, checks: Saved) -> Record:
    return _shown(checks.start(new.text))


@app.post("/articles")
def claims_in_article(link: Link) -> Record:
    """Sentences of an article that could be checked. Nothing is saved or measured."""
    try:
        return articles.find(link.url)
    except PageProblem as problem:
        raise HTTPException(422, str(problem)) from None


@app.get("/checks")
def past(checks: Saved, limit: Annotated[int, Query(ge=1, le=1000)] = 50) -> list[Record]:
    """Past checks, newest first."""
    return [website.listed(check) for check in checks.past(limit)]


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


@app.post("/checks/{run}/reports", status_code=201)
def report(run: UUID, wrong: Report, checks: Saved) -> Record:
    """Say that a result is wrong. A person reads it: `skywitness reports` lists them."""
    try:
        checks.report(str(run), wrong.text)
    except KeyError:
        raise HTTPException(404, "No such check.") from None
    except ValueError as error:
        raise HTTPException(409, str(error)) from None
    return {}


@app.get("/checks/{run}/pictures/{name}")
def picture(run: UUID, name: str) -> FileResponse:
    try:
        path = picture_path(str(run), name)
    except ValueError:
        raise HTTPException(404, "No such picture.") from None
    if not path.exists():
        raise HTTPException(404, "No such picture.")
    return FileResponse(path, media_type="image/jpeg")


def _made(run: UUID, checks: Checks, make: Callable[[Record], Any]) -> Any:
    try:
        return make(checks.get(str(run)))
    except (KeyError, FileNotFoundError):
        raise HTTPException(404, "There is no map for this check.") from None


def _picture(run: UUID, checks: Checks, draw: Callable[[Record, Record, Path], bytes]) -> Response:
    content = _made(run, checks, lambda check: website.picture(check, draw))
    return Response(content, media_type="image/jpeg")


@app.get("/checks/{run}/map")
def show_map(run: UUID, checks: Saved) -> Record:
    """Where the pictures of the map lie. The first call makes them, which takes a while."""
    return _made(run, checks, website.drawn_map)


@app.get("/checks/{run}/map/{name}")
def map_picture(run: UUID, name: str) -> FileResponse:
    if (path := website.map_file(str(run), name)) is None:
        raise HTTPException(404, "No such picture.")
    return FileResponse(path)


@app.get("/checks/{run}/preview.jpg")
def preview(run: UUID, checks: Saved) -> Response:
    """The picture that other sites show beside a link to the check."""
    return _picture(run, checks, shared.preview)


@app.get("/checks/{run}/card.jpg")
def card_picture(run: UUID, checks: Saved) -> Response:
    """The whole evidence card as one picture, with its sources and credits."""
    return _picture(run, checks, shared.card_picture)


@app.get("/checks/{run}/timeline")
def show_timeline(run: UUID, checks: Saved) -> list[Record]:
    """Every satellite pass around the two images, and how much of the place it shows."""
    return _made(run, checks, website.timeline)


@app.get("/", include_in_schema=False)
def site() -> HTMLResponse:
    return HTMLResponse(website.page())


@app.get("/history", include_in_schema=False)
def history() -> HTMLResponse:
    return HTMLResponse(website.page("Skywitness: past checks"))


@app.get("/check/{run}", include_in_schema=False)
def check_page(run: UUID, request: Request, checks: Saved) -> HTMLResponse:
    """The permanent address of a check."""
    try:
        return HTMLResponse(website.check_page(checks.get(str(run)), str(request.base_url)))
    except KeyError:
        return HTMLResponse(website.page("Skywitness: no such check"), 404)


@app.get("/{path:path}", include_in_schema=False)
def site_file(path: str) -> FileResponse:
    root = website.folder().resolve()
    file = (root / path).resolve()
    if not file.is_relative_to(root) or not file.is_file():
        raise HTTPException(404, "No such page.")
    return FileResponse(file)
