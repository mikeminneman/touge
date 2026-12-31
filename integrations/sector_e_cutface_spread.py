"""Check the small-leaf projection in the two vertical planes, without a GPU.

Here q and h are local plane coordinates in metres, h = 1.24 × local height.
The phase warp and its Jacobian precede texture scaling. The plane test uses
the isolated tissue channel, no exposure, relief normals or camera filtering.
"""

import json
import subprocess

import numpy as np
from scipy.ndimage import map_coordinates

from integrations import sector_e_cutface as cut

SCALE = np.array([0.364, 0.297])
SLOPE = np.array([0.17, -0.14])
AMP = np.array([[0.24, 0.20], [0.21, 0.18]])
PHASE = np.array([[[0.71, 0.89], [-0.79, 0.61]], [[0.63, -0.81], [0.94, 0.59]]])


def uv(plane, qh):
    qh = np.asarray(qh)
    linear = np.array([[1.0, 0.0], [SLOPE[plane], 1.0]])
    amp = AMP[plane]
    freq = PHASE[plane]
    p = qh @ freq.T
    point = qh @ linear.T + amp * np.sin(p)
    slope = linear + (amp * np.cos(p))[..., None] * freq
    return point * SCALE[plane], slope * SCALE[plane]


def lag(tex, plane, axis):
    """Correlation after one nominal period, holding individual leaves constant."""
    qh = np.mgrid[-12:12:0.05, -12:12:0.05].reshape(2, -1).T
    shift = np.array([0.0, 1.0]) if axis else np.array([1.0, -SLOPE[plane]])
    shift /= SCALE[plane]

    def value(x):
        point, _ = uv(plane, x)
        return map_coordinates(
            tex, point.T[::-1] * 512 - 0.5, mode="grid-wrap", order=1
        )

    a, b = value(qh), value(qh + shift)
    return float(np.corrcoef(a, b)[0, 1])


def report():
    data = subprocess.check_output(
        [
            "node",
            "--input-type=module",
            "-e",
            "import {buildCutfaceTile} from './site/sky-cutface.mjs';process.stdout.write(buildCutfaceTile().data);",
        ]
    )
    tex = np.frombuffer(data, np.uint8).reshape(512, 512, 4)[:, :, 2].astype(float)
    result = []
    for plane in range(2):
        # For any phases, including noisier slopes and high local altitudes.
        xx, xh = AMP[plane, 0] * abs(PHASE[plane, 0])
        yx, yh = AMP[plane, 1] * abs(PHASE[plane, 1])
        bound = (1 - xx) * (1 - yh) - xh * (abs(SLOPE[plane]) + yx)
        result.append(
            {
                "min_relative_determinant": float(bound),
                "neutral_size_vs_fine": float([0.274, 0.217][plane] / SCALE[plane]),
                "lag_xy": [lag(tex, plane, axis) for axis in range(2)],
            }
        )
    return result


if __name__ == "__main__":
    path = cut.FILES / "spacing.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    data = report()
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")
    print(data)
