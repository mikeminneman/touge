"""Opt-in display partition for the Hakone toll wing after island paving."""

import hashlib
import math
from pathlib import Path

from integrations import toll_paving, toll_paving_native
from integrations.toll_wing_recipe import MODEL_SHA256, SHA256, generate
from touge.acr import _require

__all__ = [
    "LAYER",
    "MANIFEST",
    "SHA256",
    "adapt",
    "generate",
    "verify",
    "verify_source",
]

LAYER = "touge_toll_wing"
MANIFEST = LAYER + ".json"
COUNTS = {
    "input_ground": 848566,
    "input_apron": 70339,
    "output_ground": 848016,
    "output_apron": 71189,
    "parents": 756,
    "split": 147,
    "ground_children": 206,
    "apron_children": 850,
    "original_vertices": 503,
    "new_vertices": 150,
    "perimeter_edges": 248,
}
# Pin the surface loop after the unmodified 4.VQ.023 adapter. Independent
# changes elsewhere in the disposable builder (e.g. station strips) are OK.
PARENT = "fd2b6fe5fec4fa7d1321620049b725fcd06bc6fe308f93ad15562bb80eec2f11"
START = "var tollFile = Path.Combine"
STOP = 'if (opt.NativeGround is null || opt.Ground != "collision" ||'
SELECT = """                    tollMoved++;
                    }"""
CHECK = """            ["moved"] = tollMoved
        };"""
CORNERS = "tollCorners.SequenceEqual(apron.Idx.Select(q => apron.Pos[(int)q]))"
END = 'r["touge_toll_paving"]!["checked_after_wrap"] = true;'

OPEN = (
    f'var wing = new TougeWing(Path.Combine(ir.Dir, "render", "{MANIFEST}"));\n        '
)
OBSERVE = """
                    if (wing.Wants(t / 3))
                    {
                        if (pave || target != terrain || originalTarget != terrain || map != originalMap)
                            throw new InvalidDataException("Wing outside residual ground");
                        wing.Observe(t / 3, terrain, Add(a0), Add(b0), Add(c0));
                    }"""
# The previous receipt still describes exactly the 70,339 original apron
# triangles. They must remain an ordered prefix through cutting and UV wrap.
APPLY = f"""
        var wingReport = wing.Apply(terrain, apron);
        wingReport["sha256"] = "{SHA256}";
        wingReport["prior_paving_sha256"] = "{toll_paving.REVIEW_SHA256}";
        wingReport["model_manifest_sha256"] = "{MODEL_SHA256}";
        r["{LAYER}"] = wingReport;"""
PREFIX = (
    "tollCorners.Length == 3 * 70339 && "
    "tollCorners.SequenceEqual(apron.Idx.Take(tollCorners.Length).Select(q => apron.Pos[(int)q]))"
)
WRAP = """
        wing.AfterWrap(apron);
        wingReport["checked_after_wrap"] = true;"""


def _replace(text, edits):
    for old, new in edits:
        _require(text.count(old) == 1, "Missing or repeated wing hook")
        text = text.replace(old, new)
    return text


def _parent(text):
    _require(
        text.count(START) == text.count(STOP) == text.count(END) == 1
        and text.index(START) < text.index(STOP) < text.index(END)
        and text.count(CORNERS) == 1
        and text.index(STOP) < text.index(CORNERS) < text.index(END)
        and hashlib.sha256(
            text[text.index(START) : text.index(STOP)].encode()
        ).hexdigest()
        == PARENT
        and LAYER not in text
        and "TougeWing" not in text,
        "Expected the unmodified B43 toll paving pass",
    )


def _helper():
    return Path(__file__).with_name("TollWing.cs").read_text(encoding="utf8").strip()


def _edits():
    return [
        (START, OPEN + START),
        (SELECT, SELECT + OBSERVE),
        (CHECK, CHECK + APPLY),
        ("!" + CORNERS, "!(" + PREFIX + ")"),
        (END, END + WRAP),
    ]


def adapt(text):
    """Return a new disposable Visuals.cs, preserving every upstream count gate."""
    text = text.replace("\r\n", "\n")
    _parent(text)
    return _replace(text, _edits()).rstrip() + "\n\n" + _helper() + "\n"


def verify_source(text):
    """Confirm the wing pass survives subsequent independent strip adapters."""
    text = text.replace("\r\n", "\n")
    text = _replace(text, [(_helper(), "")] + [(new, old) for old, new in _edits()])
    _parent(text)


def verify(visual):
    """Require the original paving receipt and the actual terminal partition."""
    toll_paving_native.verify(visual)
    row = visual.get(LAYER)
    _require(isinstance(row, dict), "Missing wing receipt")
    drift = row.get("max_plane_mm")
    _require(
        row.get("sha256") == SHA256
        and row.get("prior_paving_sha256") == toll_paving.REVIEW_SHA256
        and row.get("model_manifest_sha256") == MODEL_SHA256
        and row.get("collision_changed") is False
        and row.get("checked_after_wrap") is True
        and all(
            type(row.get(k)) is int and row[k] == value for k, value in COUNTS.items()
        )
        and type(drift) in (int, float)
        and math.isfinite(drift)
        and 0 <= drift < 0.05,
        "Changed or incomplete Hakone wing receipt",
    )
