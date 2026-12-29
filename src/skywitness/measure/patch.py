"""Find the largest connected change in a wide window. Pure functions."""

import numpy as np

CELL_PX = 10  # 200 m at 20 m resolution, 300 m with Landsat
REGION_CELL_PX = 3  # 300 m at the 100 m of a whole region
MIN_CHANGED_SHARE = 0.25


Cell = tuple[int, int]


def _changed_per_cell(changed: np.ndarray, cell_px: int) -> np.ndarray:
    height, width = changed.shape
    rows, columns = -(-height // cell_px), -(-width // cell_px)
    padded = np.zeros((rows * cell_px, columns * cell_px), dtype=bool)
    padded[:height, :width] = changed
    return padded.reshape(rows, cell_px, columns, cell_px).sum(axis=(1, 3))


def _to_pixels(cells: np.ndarray, shape: tuple[int, ...], cell_px: int) -> np.ndarray:
    return cells.repeat(cell_px, axis=0).repeat(cell_px, axis=1)[: shape[0], : shape[1]]


def _patches(counts: np.ndarray, cell_px: int) -> list[list[Cell]]:
    """Cells with enough change that touch each other."""
    enough = np.argwhere(counts >= MIN_CHANGED_SHARE * cell_px**2)
    open_cells = {(int(y), int(x)) for y, x in enough}
    patches = []
    while open_cells:
        patch = [open_cells.pop()]
        for y, x in patch:  # grows while we walk through it
            near = {(y + dy, x + dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1)} & open_cells
            open_cells -= near
            patch.extend(near)
        patches.append(patch)
    return patches


def patches_area(
    changed: np.ndarray, fields: np.ndarray | None = None, cell_px: int = CELL_PX, wider: int = 0
) -> np.ndarray:
    """The area of all patches, `wider` cells larger on each side.

    Of patches that lie mostly on farm fields, only the cells off the fields are kept, because a
    fire may touch harvested land. Of fields alone, nothing is left.
    """
    counts = _changed_per_cell(changed, cell_px)
    on_fields = _changed_per_cell(changed & fields, cell_px) if fields is not None else 0 * counts
    cells = np.zeros(counts.shape, dtype=bool)
    for patch in _patches(counts, cell_px):
        rows, columns = np.array(patch).T
        if on_fields[rows, columns].sum() >= counts[rows, columns].sum() / 2:
            patch = [cell for cell in patch if on_fields[cell] < counts[cell] / 2]
        for y, x in patch:
            cells[max(0, y - wider) : y + wider + 1, max(0, x - wider) : x + wider + 1] = True
    return _to_pixels(cells, changed.shape, cell_px)


def in_patches(changed: np.ndarray, fields: np.ndarray | None = None) -> np.ndarray:
    """The changed pixels that belong to a patch of any size, without the scattered ones."""
    return changed & patches_area(changed, fields)


def beside(changed: np.ndarray, kept: np.ndarray, cell_px: int = CELL_PX) -> np.ndarray:
    """The other changed pixels of the patches that `kept` belongs to."""
    counts, wanted = _changed_per_cell(changed, cell_px), _changed_per_cell(kept, cell_px) > 0
    cells = np.zeros(counts.shape, dtype=bool)
    for patch in _patches(counts, cell_px):
        if any(wanted[cell] for cell in patch):
            cells[tuple(np.array(patch).T)] = True
    return changed & ~kept & _to_pixels(cells, changed.shape, cell_px)


def largest_patch(changed: np.ndarray, part: np.ndarray | None = None) -> np.ndarray | None:
    """The area of the largest patch, one cell wider on each side, or None if there is none.

    A wide window also holds harvested fields and cloud edges. They are small or scattered, so
    they stay below the wanted share of a cell or do not touch the main patch.

    With `part`, only a patch that shares a cell with those pixels counts.
    """
    counts = _changed_per_cell(changed, CELL_PX)
    patches = _patches(counts, CELL_PX)
    if part is not None:
        wanted = _changed_per_cell(part, CELL_PX) > 0
        patches = [patch for patch in patches if any(wanted[cell] for cell in patch)]
    if not patches:
        return None
    best = max(patches, key=lambda patch: sum(int(counts[cell]) for cell in patch))
    cells = np.zeros(counts.shape, dtype=bool)
    for y, x in best:
        cells[max(0, y - 1) : y + 2, max(0, x - 1) : x + 2] = True
    return _to_pixels(cells, changed.shape, CELL_PX)
