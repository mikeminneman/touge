"""Aggregate signed preview observations into a local timed review atlas."""

import csv
import json
import math
from contextlib import ExitStack

import numpy as np

from integrations import growth_audit_source as src
from touge.acr import _require
from touge.project import sha

FRAME = "a4d5ebe7fbf8424ccc68"
MESH = "6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"
TICKET = "4d27ae9a5d77be16b482e88c717b2b88eb320d690d6305eba2df12ab4bbef95a"
SUPPLEMENT = "ab31f7d0393eb59d4012744a12cfbd486a40f816c36699f7f81b7d72573ee68a"
TIMING = "814a447124b2f4f79b1561540d71b55a9ef72e8292208e26df78c8ac42880bcc"
AXIS = "ada16b6788539fc867c73065e26a4f7fd09e6da2d8b678ff1bd5d202c94e9958"
SOURCES = {
    "before": "257d81ec8c7b00e8ac96b6630da54bcf1bc087e01d826699dd70a688873c3e52",
    "v7": "801e90ce57b7de9c1fd49922e476ba9b1e058ed6d2cf93411987dd6a030fc55c",
    "v9-paired": "731e51f41ee2cbdcafd61d267f484f36aa1e96d0315890dc1c4c9cf3ac6649f9",
}
OFFSETS = (0, 1, 4, 8, 16, 32)
BIN = 50
SIDES = ("left", "right")
FIELDS = (
    "timeBinIndex",
    "side",
    "bandIndex",
    "samples",
    "referenceSeen",
    "baseNoReach",
    "strictNoReach",
    "optNoReach",
    "baseNoMask",
    "strictNoMask",
    "optNoMask",
    "baseNoBlade",
    "strictNoBlade",
    "optNoBlade",
    "civilHold",
    "heldSight",
    "noSurvey",
    "heldHollow",
    "heldCut",
    "signalLow",
    "signalMid",
    "signalHigh",
)
COUNTS = ("reference_seen_no_low", "reference_seen_no_mask", "reference_seen_exposed")
COMMON = (
    "civil_hold",
    "held_sight",
    "no_survey",
    "held_hollow",
    "held_cut",
    "signal_low",
    "signal_mid",
    "signal_high",
)
LABELS = {
    "sides": SIDES,
    "base": "Detailed 4.201",
    "strict": "V7 strict",
    "opt": "V7 strict with V9 optional",
    "samples": "All survey addresses, including unresolved positions and intentional holds.",
    "referenceSeen": "Visible reference positions eligible for a small tuft under the original controls.",
    "NoReach": "Outside all low plant footprints, including stock vegetation.",
    "NoMask": "No opaque custom grass, mat or hedge above this sample. Stock foliage is excluded.",
    "NoBlade": "No custom plant projected over this sample in any fixed forward view. Stock foliage is excluded.",
    "civilHold": "Original clearance test rejects a tuft of radius 20 cm and height 18 cm.",
    "heldSight": "Original small tuft fails protected view checks.",
    "noSurvey": "No usable local ground survey.",
    "heldHollow": "Nagao hollow review area.",
    "heldCut": "Left bank cut under review.",
    "signalLow": "Reviewable sites with at least three low returns.",
    "signalMid": "Reviewable sites with at least three middle returns.",
    "signalHigh": "Reviewable sites with at least three upper returns.",
}


def measure(rows):
    """Validate every denominator and common count before any spatial sums."""

    def fixed(r):
        return tuple(int(r[k]) for k in ("samples", "reference_seen", *COMMON))

    shared = fixed(rows[0])
    _require(
        len(rows) == 3 and all(fixed(r) == shared for r in rows[1:]),
        "Mismatched coverage denominator or holds",
    )
    total, ref, *context = shared
    _require(
        total > 0 and all(0 <= n <= total for n in (ref, *context)),
        "Invalid sample count",
    )
    metrics = []
    for k in COUNTS:
        values = [int(r[k]) for r in rows]
        _require(
            0 <= values[2] <= values[1] <= values[0] <= ref,
            "Invalid nested candidate gaps",
        )
        metrics.extend(values)
    return [total, ref, *metrics, *context]


def aggregate(cases, axis, length):
    """Use the registered timed coordinate at each guide interval midpoint."""
    _require(
        np.isfinite(axis[:, :3]).all()
        and np.all(np.diff(axis[:, 0]) > 0)
        and np.all(np.diff(axis[:, 2]) > 0),
        "Invalid timed axis",
    )
    guide_end = float(axis[:, 1].sum())
    groups = np.arange(0, len(axis), 10)
    ends = np.minimum(groups + 10, guide_end)
    times = np.interp((groups + ends) / 2, axis[:, 0], axis[:, 2])
    starts = np.interp(groups, axis[:, 0], axis[:, 2])
    bins = math.ceil(length / BIN)
    totals = np.zeros((bins, 2, 5, len(FIELDS) - 3), np.int64)
    count = 0
    for n, records in enumerate(zip(*cases, strict=True)):
        section, count_in_section = divmod(n, 10)
        side, band = divmod(count_in_section, 5)
        _require(section < len(groups), "Unexpected extra interval")
        low, high = OFFSETS[band : band + 2]
        expected = (
            groups[section],
            round(float(ends[section]), 3),
            round(float(starts[section]), 2),
            SIDES[side],
            low,
            high,
        )
        for r in records:
            actual = (
                int(r["from_guide_m"]),
                float(r["to_guide_m"]),
                float(r["start_timed_m_approx"]),
                r["side"],
                int(r["offset_min_m"]),
                int(r["offset_max_m"]),
            )
            _require(actual == expected, "Changed interval registration")
        values = measure(records)
        _require(
            values[0] == min(10, len(axis) - groups[section]) * 2 * (high - low),
            "Missing interval samples",
        )
        t = times[section]
        if 0 <= t < length:
            totals[int(t // BIN), side, band] += values
        count += 1
    _require(
        count == len(groups) * 10 and np.all(totals[:, :, :, 0] > 0),
        "Missing atlas intervals",
    )
    return [[*key, *totals[key].tolist()] for key in np.ndindex(totals.shape[:3])]


def atlas():
    timing = src.checked(src.WEB / "timing.json", TIMING)
    axis_file = src.SOURCE / "axis.npy"
    length = float(timing["length_m"])
    _require(
        timing["frame"] == FRAME
        and round(length, 3) == 13596.883
        and sha(axis_file) == AXIS,
        "Different route timing",
    )
    _require(
        sha(src.WORK / "growth/v7/ticket.json") == TICKET
        and sha(src.WORK / "growth/v9/optional.jsonl") == SUPPLEMENT,
        "Wrong growth input",
    )
    with ExitStack() as stack:
        cases = []
        summaries = []
        for key, pin in SOURCES.items():
            path = src.ROOT / key / "intervals.csv"
            doc = json.loads((src.ROOT / (key + ".json")).read_bytes())
            _require(
                doc["label"] == key
                and doc["control"] == MESH
                and doc["intervals"] == pin == sha(path)
                and doc["grid"]["axis.npy"] == AXIS,
                "Changed atlas baseline",
            )
            summaries.append(doc)
            cases.append(
                csv.DictReader(
                    stack.enter_context(path.open(encoding="utf8", newline=""))
                )
            )
        before, strict, optional = summaries
        files = optional["audit"]["review"]["plants"]["files"]
        _require(
            before["grid"] == strict["grid"] == optional["grid"]
            and strict["audit"]["ticket"]
            == TICKET
            == optional["audit"]["reference"]["ticket"]
            and len(files) == 1
            and files[0]["sha256"] == SUPPLEMENT,
            "Unmatched atlas snapshots",
        )
        rows = aggregate(cases, np.load(axis_file), length)
    return {
        "id": "skyline-growth-atlas-v1",
        "frame": FRAME,
        "mesh": MESH,
        "ticket": TICKET,
        "supplement": SUPPLEMENT,
        "bin": BIN,
        "length": round(length, 3),
        "offsets": OFFSETS,
        "fields": FIELDS,
        "units": {
            "bin": "timed metres",
            "length": "timed metres",
            "offsets": "metres from pavement edge",
            "counts": "sample positions",
        },
        "labels": LABELS,
        "sources": SOURCES,
        "notes": [
            "Whole guide intervals assigned by timed midpoint. The final included interval can straddle the finish.",
            "Use referenceSeen for gaps. A zero denominator is unknown. Holds and return signals can overlap and use all samples for context.",
            "Signal counts describe available survey evidence. No cause of a vegetation gap is inferred.",
            "Fixed preview cameras. No game test.",
        ],
        "rows": rows,
    }


def main():
    doc = atlas()
    path = src.ROOT / "atlas.json"
    path.write_bytes(
        json.dumps(
            doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf8")
        + b"\n"
    )
    print(path, sha(path), len(doc["rows"]), np.sum(doc["rows"], axis=0).tolist()[3:])


if __name__ == "__main__":
    main()
