"""Rock-only material boundary trial in a disposable Skyline export."""

import hashlib
from pathlib import Path

from touge.acr import _require

SOURCE = "NativeGround.Borders.cs"
SOURCE_SHA256 = "6ba08107427ca7e81bf1254a6277349293284ad21339e2eb93249171c113ee33"
START = "uint Between(uint p, uint q, int k)"
CUT = "float f = (Limit(k) - deg[i]) / (deg[j] - deg[i]);"


def adapt(text):
    """Return temporary builder source. The original inputs remain read-only."""
    normalized = text.removeprefix("\ufeff").replace("\r\n", "\n")
    _require(
        hashlib.sha256(normalized.encode()).hexdigest() == SOURCE_SHA256
        and text.count(START) == text.count(CUT) == 1
        and text.index(START) < text.index(CUT),
        "Unknown or already modified cutbank builder",
    )
    helper = Path(__file__).with_name("CutbankEdge.cs").read_text(encoding="utf8")
    begin = """if (steps.Count != 2 || Limit(0) != 35 || Limit(1) != 55 ||
            steps[1].Name != "rock" || how.Smooth != 2 || how.MinPatchM2 != 6)
            throw new InvalidDataException("Unregistered cutbank settings");
        var rockEdge = TougeCutbank.Fractions(s.Pos, s.Idx, id, first, deg);
        """
    # The shared interpolation factor is applied to position, normal and UV
    # together, before the existing one-cut-per-edge cache is populated.
    fraction = """
            if (k == 1)
            {
                if (!rockEdge.TryGetValue((i,j), out var smooth) ||
                    !(smooth > 0 && smooth < 1) ||
                    Math.Abs(smooth - f) * Vector3.Distance(s.Pos[(int)p], s.Pos[(int)q]) > 25f)
                    throw new InvalidDataException("Unpaired or excessive rock edge motion");
                f = smooth;
            }"""
    revised = text.replace(START, begin + START).replace(CUT, CUT + fraction)
    return revised.rstrip() + "\n\n" + helper
