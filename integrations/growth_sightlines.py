"""Rebuild the opt-in thicket study while keeping the full rejected-ID ledger.

Keep every original tree and every strict V7 placement. Only additions in
the separate brush study can be held back. Visibility on a finite camera set
does not certify the player's seat, other lenses or a native game.
"""

import csv
import io
import math
from collections import Counter

from integrations import growth_mix as mix
from integrations.growth_sites import require
from integrations.growth_surface import HOME
from touge.project import sha

AUDIT = HOME.parent / "growth-audit"
DRIVER = AUDIT / "road-visibility/v7"
PARENT = "0b3fa7bd8ba365bee39d4a16c904a7421aebcd86401092c6abd7914d67e711a5"
TICKET = "4d27ae9a5d77be16b482e88c717b2b88eb320d690d6305eba2df12ab4bbef95a"
SKY = "b4da09853bcb830af2319fcaee351039f2f6d515dbcd5b781b45def59d1a41f5"
PIXELS = "8fe47194a6c8fa5911ef3703a570512bb24d09db459863d6264528171e210a88"
PROBES = "46d076e92265f52b5e68ce87361a6212ff523e464cb99c5741a891c240d1f9c4"
HORIZON_M = 40


def checked(path, pin):
    require(sha(path) == pin, f"Unregistered visibility input {path.name}")
    with path.open(encoding="utf8", newline="") as stream:
        yield from csv.DictReader(stream)


def classify(rows, sky, pixels, probes):
    """Reject the union of independent tests, including all blockers behind a leaf."""
    reasons = [set() for _ in rows]
    require(len({r[0] for r in rows}) == len(rows), "Duplicate proposed IDs")
    for i, (root, hit) in enumerate(zip(rows, sky, strict=True)):
        require((hit["id"], hit["template"]) == tuple(root[:2]), "Summit audit order")
        require(
            (float(hit["east"]), float(hit["north"])) == (root[2], -root[4]),
            "Changed registered position",
        )
        if int(hit["conservative_no_front"]) or int(hit["conservative_not_robust"]):
            reasons[i].add("summit")
    for source, samples in (("road_pixel", pixels), ("road_probe", probes)):
        for hit in samples:
            i = int(hit["optional_row"]) - 1
            require(
                0 <= i < len(rows)
                and (hit["id"], hit["template"]) == tuple(rows[i][:2]),
                "Road audit order",
            )
            if source == "road_pixel":
                distance = float(hit["range_m"])
                require(math.isfinite(distance) and distance > 0, "Bad target distance")
                if distance > HORIZON_M + 0.001:
                    continue
            elif not int(hit["rays_to40"]):
                continue
            reasons[i].add(source)
    return reasons


def generate(folder=HOME / "v8"):
    require(folder.resolve().is_relative_to(HOME.resolve()), "Use private workspace")
    source = HOME / "v7/optional.jsonl"
    require(
        sha(source) == PARENT and sha(HOME / "v7/ticket.json") == TICKET,
        "Stale thicket study",
    )
    rows = list(mix.records(source))
    reasons = classify(
        rows,
        checked(AUDIT / "v7-supplement/habitat-ids.csv", SKY),
        checked(DRIVER / "blockers.csv", PIXELS),
        checked(DRIVER / "screen40.csv", PROBES),
    )
    log = io.StringIO()
    writer = csv.writer(log, lineterminator="\n")
    writer.writerow(("optional_row", "id", "template", "holds"))
    for i, (row, why) in enumerate(zip(rows, reasons, strict=True)):
        if why:
            writer.writerow((i + 1, *row[:2], "|".join(sorted(why))))
    folder.mkdir(exist_ok=False, parents=True)
    ledger = folder / "held.csv"
    ledger.write_bytes(log.getvalue().encode())
    proposal = folder / "optional.jsonl"
    count = mix.subset(source, proposal, [not item for item in reasons])
    require(count > 0 and sha(source) == PARENT, "Source changed during review")
    report = {
        "strict": TICKET,
        "optional_parent": PARENT,
        "ground_or_vista": SKY,
        "road_pixels": PIXELS,
        "road_probes": PROBES,
        "clear_range_m": HORIZON_M,
        "holds": dict(sorted(Counter(key for item in reasons for key in item).items())),
        "held": len(rows) - count,
        "count": count,
        "templates": dict(
            sorted(Counter(row[1] for row in mix.records(proposal)).items())
        ),
        "ledger": sha(ledger),
        "review": sha(proposal),
    }
    mix.put(folder / "review.json", report)
    return report


if __name__ == "__main__":
    print(generate())
