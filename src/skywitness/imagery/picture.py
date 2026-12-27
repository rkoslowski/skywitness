"""Save a window as a picture that people can look at."""

import re
import warnings
from pathlib import Path

import numpy as np
from rasterio.errors import NotGeoreferencedWarning
from rasterio.io import MemoryFile

from skywitness.imagery.window import Window
from skywitness.version import cache_folder

BRIGHTEST = 0.4  # reflectance shown as full brightness
MAX_SIDE_PX = 1600
OUTLINE = (255, 255, 0)

# A picture for people needs no map coordinates. Set once here, because changing warnings for a
# single call is not safe when the API works on several checks at once.
warnings.filterwarnings("ignore", category=NotGeoreferencedWarning, module=r"rasterio\.io")


def to_jpeg(window: Window, bands: tuple[str, ...], area: np.ndarray | None = None) -> bytes:
    """Three bands as red, green and blue, with a yellow line around `area`."""
    layers = np.stack([np.nan_to_num(window.bands[band]) for band in bands])
    pixels = (np.clip(layers / BRIGHTEST, 0, 1) * 255).astype("uint8")
    step = -(-max(pixels.shape[1:]) // MAX_SIDE_PX)
    pixels = pixels[:, ::step, ::step]
    if area is not None:
        small = area[::step, ::step]
        edge = np.zeros_like(small)
        edge[1:] |= small[1:] != small[:-1]
        edge[:, 1:] |= small[:, 1:] != small[:, :-1]
        pixels[:, edge] = np.array(OUTLINE, dtype="uint8")[:, None]
    _, height, width = pixels.shape
    with MemoryFile() as memory:
        with memory.open(
            driver="JPEG", width=width, height=height, count=3, dtype="uint8", QUALITY=85
        ) as image:
            image.write(pixels)
        return memory.read()


def picture_path(run: str, name: str) -> Path:
    if not re.fullmatch(r"[0-9a-f-]{36}", run) or name not in ("before", "after"):
        raise ValueError("not a picture of a run")
    return cache_folder() / "pictures" / run / f"{name}.jpg"


def save_picture(
    window: Window, bands: tuple[str, ...], run: str, name: str, area: np.ndarray | None = None
) -> str:
    path = picture_path(run, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(to_jpeg(window, bands, area))
    return str(path)
