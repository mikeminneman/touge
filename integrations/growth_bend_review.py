"""Minami foreground study with a second driver-seat screen. Opt-in only."""

import csv
import io

import numpy as np

from integrations import growth_hills_views as sight
from integrations import growth_mix as mix
from integrations import growth_sightlines as checks
from integrations.growth_sites import require
from scripts import growth_view as view
from touge.project import sha

APPROACHES = (7999.63, 11708, 11742, 11250, 11310, 11730.69)
V8 = "88d237fdfe796b7fd4761e994fb46b4caff051bdb835e0b2287e8105a8507822"
CREST = "6126e0da453613f31ae351bb106b5853536c02dbdebd2dfded0b3fa423a83141"
DRIVE = "8aa3da98ff600eaee0faf656682c14753cd634b8684e523b966f14df196dd478"
BOUND = "53ce5d8575caf3ce39bce483421e2a9d496fd4bfb07abdccb1146a0c85374209"


def eye(path, metres, lateral, height):
    """Same tangent and signs as the browser, returning survey elevation."""
    guide = np.interp(metres, path[:, 4], path[:, 0])

    def at(delta):
        return np.stack(
            [np.interp(guide + delta, path[:, 0], column) for column in path[:, 1:4].T],
            axis=-1,
        )

    direction = at(5) - at(-2)
    right = direction[..., 1::-1] * [1, -1]
    point = at(0)
    point[..., :2] += (
        right * (np.asarray(lateral) / np.linalg.norm(right, axis=-1))[..., None]
    )
    point[..., 2] += height + view.control.ORIGIN[2]
    return point


def rays(path, positions=APPROACHES):
    stations = (np.asarray(positions)[:, None] + np.arange(-2, 2.01, 0.5)).ravel()
    m, side, h, step = np.array(
        np.meshgrid(stations, [-1.45, 0, 1.45], [0.4, 1.2], np.arange(10, 40.501, 0.5))
    ).reshape(4, -1)
    return np.stack([eye(path, m, -1.45, 1.4), eye(path, m + step, side, h)], axis=1)


def generate(dest=checks.HOME / "v9"):
    require(dest.resolve().is_relative_to(checks.HOME.resolve()), "Private study only")
    full = checks.HOME / "v7/optional.jsonl"
    base = checks.HOME / "v8/optional.jsonl"
    require(
        sha(base) == V8
        and sha(full) == checks.PARENT
        and sha(checks.HOME / "v7/ticket.json") == checks.TICKET,
        "Changed input",
    )
    rows = list(mix.records(full))
    existing = {r[0] for r in mix.records(base)}
    keep = np.array([r[0] in existing for r in rows])
    require(keep.sum() == len(existing) == 24179, "Unexpected parent count")
    extra = np.zeros_like(keep)
    for row in checks.checked(checks.AUDIT / "crown-screen/option.csv", CREST):
        i = int(row["v7_optional_row"]) - 1
        require(
            0 <= i < len(rows) and rows[i][0] == row["id"] and not keep[i],
            "Changed foreground",
        )
        extra[i] = True
    require(extra.sum() == 345, "Wrong terrain study")
    raw = view.checked(view.control.WEB / "art-pass/7171951259e27c59/drive.bin", DRIVE)
    path = np.frombuffer(raw, "<f8").reshape(17491, 6)
    b = np.frombuffer(
        view.checked(checks.AUDIT / "v7-supplement/bounds.bin", BOUND), "<f8"
    ).reshape(len(rows), 5)
    require(
        np.array_equal(b[:, :2], [[r[2], -r[4]] for r in rows]), "Wrong plant order"
    )
    wanted = keep | extra
    targets = rays(path)
    intercepts, _ = sight.cylinders(
        targets, b[:, :2], b[:, 2] - 0.045, b[:, 3] + 0.045, b[:, 4] + 0.045
    )
    visible = wanted & ~intercepts
    log = io.StringIO()
    output = csv.writer(log, lineterminator="\n")
    output.writerow(("v7_optional_row", "id", "source", "status"))
    for i in np.flatnonzero(wanted):
        output.writerow(
            (
                i + 1,
                rows[i][0],
                "minami_review" if extra[i] else "v8",
                "include" if visible[i] else "hold_seat",
            )
        )
    dest.mkdir(exist_ok=False, parents=True)
    output = dest / "optional.jsonl"
    count = mix.subset(full, output, visible)
    ledger = dest / "review.csv"
    ledger.write_bytes(log.getvalue().encode())
    report = {
        "strict": checks.TICKET,
        "base": V8,
        "crest": CREST,
        "bounds": BOUND,
        "drive": DRIVE,
        "study_only": True,
        "cameras": APPROACHES,
        "rays": len(targets),
        "removed": int((keep & intercepts).sum()),
        "returned": int((extra & visible).sum()),
        "count": count,
        "review": sha(output),
        "ledger": sha(ledger),
    }
    mix.put(dest / "review.json", report)
    return report


if __name__ == "__main__":
    print(generate())
