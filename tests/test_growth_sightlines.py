"""Sightline decisions apply to the opt-in study only."""

import pytest

from integrations.growth_sightlines import classify


def case():
    rows = [[str(i), "bamboo", -30, 420, 10] for i in range(5)]
    sky = [
        {
            "id": r[0],
            "template": "bamboo",
            "east": "-30",
            "north": "-10",
            "conservative_no_front": "0",
            "conservative_not_robust": "0",
        }
        for r in rows
    ]
    checks = [
        {
            "optional_row": str(i + 1),
            "id": r[0],
            "template": "bamboo",
            "range_m": "40.002",
            "rays_to40": "0",
        }
        for i, r in enumerate(rows)
    ]
    return rows, sky, checks


def test_layered_road_blockers_and_summit_union():
    rows, sky, checks = case()
    sky[0]["conservative_no_front"] = "1"
    sky[1]["conservative_not_robust"] = "7"
    checks[1]["range_m"] = "29"
    checks[2]["range_m"] = "40"
    checks[3]["rays_to40"] = "6"
    result = classify(rows, sky, checks, checks)
    assert result == [
        {"summit"},
        {"summit", "road_pixel"},
        {"road_pixel"},
        {"road_probe"},
        set(),
    ]
    assert classify(rows, sky, checks[::-1], checks * 2) == result


@pytest.mark.parametrize(
    "delta", ["id", "lane", "coordinate", "nan", "negative", "omitted", "duplicate"]
)
def test_unknown_angles_and_unregistered_roots_stop_review(delta):
    rows, sky, checks = case()
    if delta == "id":
        sky.reverse()
    if delta == "lane":
        checks[0]["optional_row"] = "0"
    if delta == "coordinate":
        sky[1]["north"] = "10"
    if delta == "nan":
        checks[0]["range_m"] = "NaN"
    if delta == "negative":
        checks[0]["range_m"] = "-1"
    if delta == "omitted":
        sky.pop()
    if delta == "duplicate":
        rows[1] = rows[2]
    with pytest.raises(ValueError):
        classify(rows, sky, checks, checks)
