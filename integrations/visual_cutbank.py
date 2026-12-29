"""Opt-in in-memory trial for the hard rock material in the Skyline control."""

import hashlib
import json
import re
import tomllib

from touge.acr import _require

PARENT = "c4b3962faeda645ad0e94144e6b7f978252a77429acab8cc582ee828d771c951"


def _replace(text, mixed):
    """Use the single existing stony component of the mixed soil look."""
    cfg = tomllib.loads(text)
    ground = cfg["native_ground"]
    choices = [
        path
        for path in ground["class_dirt"]
        if path.endswith("/T_Stones_On_Soil_B") and path in mixed["looks"]
    ]
    _require(
        len(choices) == 1
        and len(mixed["looks"][choices[0]].get("maps", [])) == 2
        and len(ground["class_rock"]) == 1
        and ground["class_rock"] != choices
        and "material_rock" not in ground
        and ground["tile_rock_m"] == 4
        and ground["slope_rock_deg"] == 55
        and ground["slope_dirt_deg"] == 35
        and not cfg.get("stage"),
        "Unexpected rock or soil binding",
    )
    revised, count = re.subn(
        r"(?m)^class_rock[ \t]*=[^\r\n]*",
        lambda _: "class_rock = " + json.dumps(choices),
        text,
    )
    ground["class_rock"] = choices
    _require(count == 1 and tomllib.loads(revised) == cfg, "Unexpected terrain change")
    return revised


def stone_trial(raw, native_ground):
    """Return candidate settings only. No stage, asset, or builder writes."""
    _require(hashlib.sha256(raw).hexdigest() == PARENT, "Unreviewed terrain parent")
    rows = [r for r in native_ground["sections"] if r.get("class") == "rock"]
    text = raw.decode("utf-8")
    _require(
        len(rows) == 1
        and rows[0]["triangles"] == 31891
        and rows[0]["tile_m"] == 4
        and rows[0]["relief"] is True
        and rows[0]["look"] == tomllib.loads(text)["native_ground"]["class_rock"][0],
        "Unexpected control rock section",
    )
    return _replace(text, native_ground["mixed"]).encode("utf-8")


def stage_override(raw_bytes, control_native_ground):
    """Add only this key to a fresh spec's enabled NativeGround object."""
    effective = stone_trial(raw_bytes, control_native_ground)
    return {
        "class_rock": tomllib.loads(effective.decode())["native_ground"]["class_rock"]
    }


def verify_generated(raw_bytes, control_native_ground):
    """Verify the wrapper's generated config, including the unmodified base."""
    prefix, marker, stage = raw_bytes.rpartition(b"\n[stage]\n")
    _require(
        bool(marker) and stage.endswith(b"\n\r\n"), "Missing generated ground stage"
    )
    parent = prefix + marker + b"\r\n"
    wanted = stage_override(parent, control_native_ground)
    cfg = tomllib.loads(raw_bytes.decode("utf-8"))
    _require(
        cfg["stage"] == wanted
        and stage
        == b"class_rock = " + json.dumps(wanted["class_rock"]).encode() + b"\n\r\n",
        "Unexpected native rock override",
    )
    return wanted
