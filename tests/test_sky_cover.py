from io import BytesIO
from tempfile import TemporaryFile

import numpy as np
import pytest

from integrations import sky_cover as study


def test_coverage_is_bounded_at_each_threshold():
    # Exercise texture filtering near the cutoffs in addition to the byte samples.
    fade = np.linspace(0, 1, 64, dtype="<f4")[:, None]
    values = np.array(
        [
            0,
            0.099999,
            0.1,
            0.100001,
            0.154999,
            0.155,
            0.155001,
            0.166,
            0.19,
            0.265,
            0.7,
            1,
        ],
        "<f4",
    )[None, :]
    out = study.alpha(values, fade)
    assert np.array_equal(out[0], values[0])
    assert (out <= values).all()
    assert np.all((out >= 0.155) == (values >= 0.155))
    assert np.all((out >= 0.1) == (values >= 0.1))
    assert out[-1, -1] == pytest.approx(0.166)


def test_ground_contacts_exclude_pinned_rows_only_from_the_eligibility_count():
    stems = np.zeros((3, 16), dtype="<f4")
    stems[1, 0] = 2
    stems[2, 13] = -1
    feet = np.full((2, 18), -0.025, dtype="<f4")
    feet[1, 4] = -0.015
    feet[:, 0] = np.arange(0, 3, 2, dtype="<i4").view("<f4")
    result = study.contacts(stems, feet)
    assert result == {
        "roots": 2,
        "eligible": 1,
        "base_samples": 32,
        "nearest_mm": 15.0,
        "eligible_nearest_mm": 25.0,
    }
    with pytest.raises(ValueError, match="shifted"):
        study.contacts(stems, feet[::-1])
    for offset in (0, 0.01, float("nan")):
        feet[1, 6] = offset
        with pytest.raises(ValueError, match="contact"):
            study.contacts(stems, feet)


def test_coarse_levels_must_reuse_the_confirmed_positions():
    def fake(offset):
        data = BytesIO()
        for k in range(3):
            data.write(np.array([3, 1], "<i4").tobytes())
            data.write(
                np.array(
                    [
                        [offset if k == 2 else 0, 0, -0.1, 0, 0],
                        [0, 1, -0.1, 0, 1],
                        [1, 0, 1, 1, 0],
                    ],
                    "<f4",
                ).tobytes()
            )
            data.write(np.arange(3, dtype="<i4").tobytes())
        return data.getvalue()

    with TemporaryFile() as f:
        f.write(fake(0))
        f.seek(0)
        assert study.basal_vertices(f) == [2, 2, 2]
        f.seek(0)
        f.write(fake(0.0001))
        f.seek(0)
        with pytest.raises(ValueError, match="basal"):
            study.basal_vertices(f)


def test_static_camera_keeps_terrain_and_rolled_blades_as_separate_occluders():
    code = study.view.instrument()
    assert "fresh[i]>filtered[i]" in code
    assert "if(extra)hits[i]=-100-kind;" in code
    assert "if(kind>0||extra)continue;" in code
    assert "if(t.Slot is not (1 or 5 or 12 or 13 or 14))continue;" in code


def test_contrast_uses_one_stable_neighbour_and_retains_signed_overshoot():
    before = np.full((1, 10, 3), 20, dtype=np.uint8)
    before[0, 0] = 60
    after = before.copy()
    after[0, 1:] = 65
    reference = np.zeros((1, 10), bool)
    reference[0, :2] = True
    assert study.contrast(before, after, reference, ~reference) == {
        "n": 5,
        "signed": [-40.0, 5.0],
        "absolute": [40.0, 5.0],
    }
    assert study.contrast(before, before, reference, ~reference) == {"n": 0}
    assert study.contrast(before, after, ~reference, reference) == {"n": 0}


@pytest.mark.skipif(
    not (study.LAB / "10450.uv").exists(), reason="Private camera replay missing"
)
def test_geometry_receipts_and_nearest_sample_at_8968():
    study.registered()
    stems = np.memmap(study.LAB / "stems.bin", mode="r", dtype="<f4").reshape(-1, 16)
    feet = np.fromfile(study.LAB / "feet.bin", "<f4").reshape(-1, 18)
    totals = study.contacts(stems, feet)
    assert (totals["roots"], totals["eligible"], totals["base_samples"]) == (
        141068,
        134110,
        2257088,
    )
    assert totals["nearest_mm"] == pytest.approx(6.10)
    result, regions = study.cameras(8968, stems, feet)
    assert result["cover"] == 7535 and result["blades"] == 2838
    assert [s["row"] for s in result["samples"]] == [698263, 698266, 698684, 698274]
    assert max(s["visible_min_mm"] for s in result["samples"]) < 1.1
    assert all(m["old_sheath"].any() for m in regions.values())
