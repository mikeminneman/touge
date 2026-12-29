"""Read the two different vegetation row layouts in a stage preview."""

import numpy as np


def envelopes(preview, layer):
    """Return local east, north, absolute survey height, radius and plant height (m)."""
    # stage_preview.tree_points writes height first. cover_preview.cover_points
    # writes radius first and appends kind and seed. The two are not interchangeable.
    width, radius, height = {"trees": (5, 4, 3), "cover": (7, 3, 4)}[layer]
    rows = np.asarray(preview[layer], dtype=float)
    if rows.shape == (0,):
        return np.empty((0, 5))
    if rows.ndim != 2 or rows.shape[1] != width:
        raise ValueError(f"Invalid {layer} preview layout")
    result = rows[:, [0, 1, 2, radius, height]]
    result[:, 2] += preview["origin"][2]
    if not np.isfinite(result).all() or (result[:, 3:] <= 0).any():
        raise ValueError(f"Invalid {layer} envelope")
    return result
