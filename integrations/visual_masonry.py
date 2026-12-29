"""Optional weathering for Touge's repeating diamond blocks and concrete coping."""

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, zoom


def _rgb(values):
    return Image.fromarray(np.clip(np.rint(values), 0, 255).astype(np.uint8))


def finish(
    blocks: Image.Image, cap: Image.Image, lean: bool
) -> tuple[Image.Image, Image.Image]:
    """Grade decoded RGB masters in display space. Lean halves only the face map."""
    for image, size in ((blocks, 512), (cap, 128)):
        if image.mode != "RGB" or image.size != (size, size):
            raise ValueError(f"Expected a {size} square RGB roadside texture")

    face = np.asarray(blocks, dtype=np.float32)
    luma = face @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    # Suppress bright aggregate without smearing dark mortar or filling weep holes.
    diffuse = gaussian_filter(luma, 1.1, mode=("reflect", "wrap"))
    flecks = np.maximum(luma - diffuse - 3, 0)
    face = 0.74 * face + 0.26 * luma[..., None] - 0.65 * flecks[..., None]

    # V runs down from the crest. UVs restart at each strip, so keep rain marks
    # broad and low contrast. Periodic interpolation keeps U continuous on repeat.
    rng = np.random.default_rng(7325)
    runoff = zoom(rng.random((4, 32)), (128, 16), mode="grid-wrap", grid_mode=True)
    v = (np.arange(512)[:, None] + 0.5) / 512
    damp = np.clip((v - 0.67) * 3.4 + 0.38 * (runoff - 0.5), 0, 1)
    shade = 0.99 - 0.10 * np.clip(runoff, 0, 1) - 0.16 * damp
    master = _rgb(face * shade[..., None])
    if lean:
        master = master.resize((256, 256), Image.Resampling.BOX)

    # The same cap also covers panel ends. Avoid a directional edge highlight.
    concrete = np.asarray(cap, dtype=np.float32)
    coping = _rgb(0.72 * concrete + [56, 54, 62])
    return master, coping
