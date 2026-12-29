"""Local by-reference event dressing for the Skyline private comparisons.

Only asset references and measured metadata are recorded. The static bounds
are in the template frame, rounded out to millimetres. Animated crowd limbs
can extend beyond those bounds. Inspect with

    python -m integrations.event_assets

against the isolated first sward view. No meshes, textures or stock cells are
exported. This does not place, install or launch a stage.
"""

import json
import math
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from integrations import grass_native as base
from integrations import sward_readback as reader
from touge.acr import _require


@dataclass(frozen=True)
class Reference:
    mesh: str
    bounds: tuple[float, float, float, float, float, float]
    slots: int


# Measured from UStaticMesh extended bounds in the registered private view.
# The game uses X east, Y south, Z up in cm. Stage IR uses X east, Y up,
# Z south in metres. Keep the native origin, even for off-centre pivots.
REFERENCES = {
    "canopy": Reference(
        "/Game/Props/RallyProps/CanopyTent/SM_CanopyTent3mt",
        (-1.599, 1.595, -0.001, 2.998, -1.591, 1.597),
        1,
    ),
    "desk": Reference(
        "/Game/Props/ServicePark/DeskA/SM_DeskA",
        (-0.614, 0.601, -0.001, 0.729, -0.301, 0.301),
        1,
    ),
    "laptop": Reference(
        "/Game/Props/ServicePark/Laptop/SM_LaptopA",
        (-0.178, 0.178, 0.001, 0.241, -0.122, 0.193),
        1,
    ),
    "seat": Reference(
        "/Game/Props/ServicePark/SeatA/SM_SeatA",
        (-0.224, 0.224, -0.001, 0.446, -0.24, 0.219),
        1,
    ),
    "clipboard": Reference(
        "/Game/Props/CrowdProps/ClipboardA/SM_ClipboardA",
        (-0.006, 0.002, 0, 0.325, -0.115, 0.115),
        1,
    ),
    "radio": Reference(
        "/Game/Props/CrowdProps/TwoWayRadio/SM_TwoWayRadio",
        (-0.019, 0.022, 0.001, 0.274, -0.035, 0.035),
        1,
    ),
    "chair": Reference(
        "/Game/Props/Dressing/PlasticChairA/SM_PlasticChairA",
        (-0.305, 0.305, 0.002, 1.075, -0.358, 0.358),
        1,
    ),
    "timer": Reference(
        "/Game/Props/RallyProps/RaceTimer/SM_RaceTimer",
        (-0.307, 0.308, -0.007, 1.253, -0.275, 0.273),
        2,
    ),
    "cone": Reference(
        "/Game/Props/RallyProps/TrafficConeA/SM_TrafficConeA2",
        (-0.17, 0.17, 0, 0.714, -0.17, 0.17),
        1,
    ),
    "start": Reference(
        "/Game/Props/RallyProps/Signs/SM_RaceStart",
        (-0.375, 0.375, -0.001, 0.732, -0.147, 0.147),
        1,
    ),
    "finish": Reference(
        "/Game/Props/RallyProps/Signs/SM_RaceFlyingFinish",
        (-0.375, 0.376, -0.001, 0.732, -0.147, 0.147),
        1,
    ),
    "pre_finish": Reference(
        "/Game/Props/RallyProps/Signs/SM_RacePreFlyingFinish",
        (-0.375, 0.375, -0.001, 0.732, -0.147, 0.147),
        1,
    ),
    "stop": Reference(
        "/Game/Props/RallyProps/Signs/SM_RaceStopControl",
        (-0.375, 0.375, -0.001, 0.732, -0.147, 0.147),
        1,
    ),
    "zone_end": Reference(
        "/Game/Props/RallyProps/Signs/SM_RaceControlZoneEnd",
        (-0.375, 0.375, -0.001, 0.732, -0.147, 0.147),
        1,
    ),
    "time_control": Reference(
        "/Game/Props/RallyProps/Signs/SM_RaceTimePreControl",
        (-0.375, 0.375, -0.001, 0.732, -0.147, 0.147),
        1,
    ),
    "barrier": Reference(
        "/Game/Props/RallyProps/PlasticBarrierA/SM_PlasticBarrierAFix",
        (-0.758, 0.758, -0.001, 0.807, -0.269, 0.269),
        1,
    ),
    "security_car": Reference(
        "/Game/Props/NonDrivableVehicles/SecurityCarA/SM_SecurityCarA",
        (-2.568, 2.562, -0.012, 1.778, -1.119, 1.119),
        3,
    ),
    "suv": Reference(
        "/Game/Props/NonDrivableVehicles/SuvA/SM_SuvA",
        (-2.556, 2.556, 0.006, 1.89, -1.188, 1.188),
        3,
    ),
    "van": Reference(
        "/Game/Props/NonDrivableVehicles/VanA/SM_VanCargo",
        (-3.121, 2.96, 0.004, 2.705, -1.324, 1.256),
        3,
    ),
    "rin": Reference(
        "/Game/Data/Crowd/CrowdMeshes/Rin_Summer/SM_Rin_Summer_Generated",
        (-0.527, 0.528, -0.001, 1.693, -0.153, 0.24),
        4,
    ),
    "ryo": Reference(
        "/Game/Data/Crowd/CrowdMeshes/Ryo_Autumn/SM_Ryo_Autumn_Generated",
        (-0.528, 0.528, 0.011, 1.744, -0.22, 0.241),
        4,
    ),
    "nathan": Reference(
        "/Game/Data/Crowd/CrowdMeshes/Nathan_Summer/SM_Nathan_Summer_Generated",
        (-0.528, 0.528, 0.008, 1.687, -0.183, 0.238),
        4,
    ),
    "simon": Reference(
        "/Game/Data/Crowd/CrowdMeshes/Simon_Autumn/SM_Simon_Autumn_Generated",
        (-0.528, 0.53, -0.014, 1.702, -0.192, 0.244),
        4,
    ),
}

VEHICLES = ("security_car", "suv", "van")
PEOPLE = ("rin", "ryo", "nathan", "simon")
POSES = {
    "standing": "DA_StandingAnimations",
    "talking": "DA_TalkingAnimations",
    "pockets": "DA_HandsPocket01_Animations",
    "seated": "DA_ChairAnimations",
}
# Proposed colours for event staff. Packed inputs are linear RGB multiplied
# by the local clothing material. They are not measured uniform colours.
OUTFITS = {
    "orange": (0xE85122, 0x171E26),
    "yellow": (0xECBE20, 0x182331),
    "teal": (0x185965, 0x211E20),
    "blue": (0x203950, 0x28272B),
}
KEYS = tuple(k for k in REFERENCES if k not in PEOPLE) + tuple(
    f"{person}_{pose}" for person in PEOPLE for pose in POSES
)


def _reference(key):
    _require(key in KEYS, f"Unknown event reference {key}")
    person, _, _ = key.partition("_")
    return REFERENCES[person if person in PEOPLE else key]


def bounds(key):
    """(xmin, xmax, ymin, ymax, zmin, zmax) in unscaled Stage IR metres."""
    return _reference(key).bounds


def face_axis(key):
    """Use +X for vehicle noses. Use +Z for signs, people and prop layout.

    The generator's rally_objects._turn confirms the sign and person facing.
    Equipment fronts and the alignment of a seated pose need visual inspection.
    """
    _reference(key)
    return "x" if key in VEHICLES else "z"


def heading(key, bearing_deg):
    """Right-handed Stage IR yaw in radians for clockwise degrees from north."""
    _require(math.isfinite(bearing_deg), "Nonfinite event bearing")
    return math.radians((90 if face_axis(key) == "x" else 180) - bearing_deg)


def template(key, *, outfit="orange", skin=1):
    """Complete reference fields for one placement. Caller adds id and transform.

    Match the builder's per-LOD material slots and raw uint32 custom_data in
    rally_objects._crowd and builder/docs/stage-ir.md. Frame zero is a fixed
    pose. These are spectator meshes, without control logic or triggers.
    """
    asset = _reference(key)
    row = {"template": "event_" + key, "mesh": asset.mesh}
    person, _, pose = key.partition("_")
    if person in PEOPLE:
        _require(
            outfit in OUTFITS and type(skin) is int and 0 <= skin < 4, "Invalid outfit"
        )
        directory = asset.mesh.rsplit("/", 1)[0]
        name = directory.rsplit("/", 1)[1]
        row["materials"] = [
            f"{directory}/{POSES[pose]}/LOD{i}/MI_{name}_Generated_AnimLOD{i}"
            for i in range(3)
        ] + [None]
        shirt, pants = OUTFITS[outfit]
        row["custom_data"] = [0, (shirt << 8) | skin, pants << 8]
    elif key in VEHICLES:
        # The installed vehicle glass and paint reject HISM. A plain static
        # component retains them without overriding the material or copying it.
        row["allow_static"] = True
    return row


def _bounds(origin, extent):
    return tuple(
        value
        for i in (0, 2, 1)
        for value in (
            math.floor((origin[i] - extent[i]) * 10) / 1000,
            math.ceil((origin[i] + extent[i]) * 10) / 1000,
        )
    )


def check_metadata(rows):
    """Verify the cooked bounds, material support and active slot counts."""
    _require(
        len(rows) == len(KEYS) and {r["key"] for r in rows} == set(KEYS),
        "Incomplete event metadata",
    )
    for row in rows:
        key = row["key"]
        ref = _reference(key)
        _require(
            row["mesh"] == ref.mesh
            and row["slots"] == ref.slots
            and row["materials"] == template(key).get("materials")
            and row["instanced"] is (key not in VEHICLES)
            and row["lods"] > 0
            and row["triangles"] > 0
            and _bounds(row["origin_cm"], row["extent_cm"]) == ref.bounds,
            "Unexpected game reference metadata " + key,
        )


# Use the builder's existing read-only metadata APIs in a fresh .NET process.
# All paths are passed as JSON data. Do not call the mesh export or cell APIs.
_INSPECT = r"""
$ErrorActionPreference = "Stop"
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
[System.AppContext]::SetData("APP_CONTEXT_BASE_DIRECTORY", $request.bin)
if ([System.AppContext]::BaseDirectory -ne $request.bin) {throw "Missing local reader"}
$assembly = [Reflection.Assembly]::LoadFrom((Join-Path $request.bin "acr-ref.dll"))
$options = $assembly.GetType("AcrRef.Options").GetMethod("Parse").Invoke($null,
    @(,[string[]]@("--game", $request.view, "--usmap", $request.mapping)))
$open = $assembly.GetType("AcrRef.Program").GetMethod("Open", [Reflection.BindingFlags]"NonPublic,Static")
$provider = $open.Invoke($null, @($options))
try {
    $kind = $assembly.GetType("AcrRef.GameMeshInstances")
    $callback = [System.Func[CUE4Parse.FileProvider.DefaultFileProvider]]{return $provider}
    $reader = [Activator]::CreateInstance($kind, @($callback))
    $info = $kind.GetMethod("Info")
    $canInstance = $kind.GetMethod("Instanced", [Reflection.BindingFlags]"NonPublic,Instance")
    $identity = [double[]]@(1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1)
    $rows = foreach ($item in $request.items) {
        $m = $info.Invoke($reader, @($item.mesh))
        $slots = $null
        if ($item.materials) {
            if ($item.materials.Count -ne $m.Slots.Length) {throw "Slot count mismatch"}
            $slots = $item.materials -join "|"
        }
        $test = $canInstance.Invoke($reader, @($item.mesh, $slots))
        $errorText = $kind.GetMethod("Refusal").Invoke($reader, @($item.mesh, $slots, $identity))
        if ($errorText) {throw $errorText}
        [pscustomobject]@{
            key=$item.key
            mesh=$m.Path
            slots=$m.Slots.Length
            materials=$item.materials
            origin_cm=$m.Origin
            extent_cm=$m.Extent
            lods=$m.LodCount
            triangles=$m.Lod0Triangles
            instanced=$test.Item1
            reason=$test.Item2
        }
    }
    $rows | ConvertTo-Json -Depth 4 -Compress
} finally {
    $provider.Dispose()
}
"""


def inspect():
    """Check mesh and material references against the archived sward view."""
    mapping = Path(os.environ["LOCALAPPDATA"]) / "Touge/mappings/26756580.usmap"
    _require(
        base.digest(mapping)
        == "833ee2bc75cc12fad411c70f08e64629cee9bf3c940481287a89156750ded9b5",
        "Changed mapping",
    )
    view = reader.FIRST / "view"
    _require(
        (view / "acr/Content/Paks").resolve() == view / "acr/Content/Paks"
        and view.is_relative_to(base.WORK),
        "Expected private view",
    )
    base.pinned(view / "acr/Content/Paks", reader.FIRST_PINS)
    bins = [
        folder
        for folder in (base.WORK / "skyline").glob(
            "minami-b43-*/reader/tools/acr-ref/bin/Release/net10.0/win-x64"
        )
        if (folder / "acr-ref.dll").is_file()
        and base.digest(folder / "acr-ref.dll") == reader.TOOL_PINS["acr-ref.dll"]
    ]
    _require(len(bins) == 1, "Expected one local metadata reader")
    base.pinned(bins[0], reader.TOOL_PINS)
    data = {
        "view": str(view),
        "mapping": str(mapping),
        "bin": str(bins[0]),
        "items": [dict(key=k, **template(k)) for k in KEYS],
    }
    result = subprocess.run(
        ["pwsh", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", _INSPECT],
        input=json.dumps(data).encode(),
        stdout=subprocess.PIPE,
        check=True,
        timeout=120,
        env={
            **os.environ,
            "DOTNET_GCHeapHardLimit": "60000000",
            "DOTNET_GCServer": "0",
            "DOTNET_PROCESSOR_COUNT": "2",
        },
    )
    rows = json.loads(result.stdout)
    check_metadata(rows)
    return rows


if __name__ == "__main__":
    print(json.dumps(inspect(), indent=2))
