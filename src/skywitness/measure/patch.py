"""Find the largest connected change in a wide window. Pure functions."""

import numpy as np

CELL_PX = 10  # 200 m at 20 m resolution
MIN_CHANGED_SHARE = 0.25


def _changed_per_cell(changed: np.ndarray) -> np.ndarray:
    height, width = changed.shape
    rows, columns = -(-height // CELL_PX), -(-width // CELL_PX)
    padded = np.zeros((rows * CELL_PX, columns * CELL_PX), dtype=bool)
    padded[:height, :width] = changed
    return padded.reshape(rows, CELL_PX, columns, CELL_PX).sum(axis=(1, 3))


def _to_pixels(cells: np.ndarray, shape: tuple[int, ...]) -> np.ndarray:
    return cells.repeat(CELL_PX, axis=0).repeat(CELL_PX, axis=1)[: shape[0], : shape[1]]


def in_any_patch(changed: np.ndarray) -> np.ndarray:
    """The changed pixels that belong to a patch of any size, without the scattered ones."""
    cells = _changed_per_cell(changed) >= MIN_CHANGED_SHARE * CELL_PX**2
    return changed & _to_pixels(cells, changed.shape)


def largest_patch(changed: np.ndarray, part: np.ndarray | None = None) -> np.ndarray | None:
    """The area of the largest patch, one cell wider on each side, or None if there is none.

    A wide window also holds harvested fields and cloud edges. They are small or scattered, so
    they stay below the wanted share of a cell or do not touch the main patch.

    With `part`, only a patch that shares a cell with those pixels counts.
    """
    counts = _changed_per_cell(changed)
    wanted = None if part is None else _changed_per_cell(part) > 0
    open_cells = {
        (int(y), int(x)) for y, x in np.argwhere(counts >= MIN_CHANGED_SHARE * CELL_PX**2)
    }
    best: list[tuple[int, int]] = []
    best_count = 0
    while open_cells:
        patch = [open_cells.pop()]
        for y, x in patch:  # grows while we walk through it
            near = {(y + dy, x + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1)} & open_cells
            open_cells -= near
            patch.extend(near)
        count = sum(int(counts[cell]) for cell in patch)
        if count > best_count and (wanted is None or any(wanted[cell] for cell in patch)):
            best, best_count = patch, count
    if not best:
        return None
    cells = np.zeros(counts.shape, dtype=bool)
    for y, x in best:
        cells[max(0, y - 1) : y + 2, max(0, x - 1) : x + 2] = True
    return _to_pixels(cells, changed.shape)
