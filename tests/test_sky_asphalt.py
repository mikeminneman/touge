"""Synthetic CPU fixtures, independent of private survey archives and drivers."""

import json
import subprocess

import numpy as np
import pytest

from integrations import sky_asphalt as mat
from integrations import sky_asphalt_swatches as software


def grid(n=2048):
    return (
        np.random.default_rng(71)
        .uniform([-800.0, -9800.0], [4785.0, 124.0], (n, 2))
        .astype("f4")
    )


def test_hashed_floor_coordinates_include_negative_cells():
    got = mat.noise(
        [[0.0, 0.0], [1.0, 2.0], [-2.0, -1.0], [0.5, 0.5], [4812.495, -7303.345]]
    )
    assert np.allclose(
        got, [0.0, 0.9312744, 0.8602041, 0.2659942, 0.32966274], atol=2e-7
    )


def test_facet_neighbourhood_does_not_jump_at_an_integer_cell():
    v = np.linspace(-4.0, 4.0, 257, dtype="f4")
    lower = np.stack([v, np.full_like(v, -1.0)], axis=1)
    for p in (lower, lower[:, ::-1]):
        a = mat.grain(p - 1e-6, 0.05)
        b = mat.grain(p + 1e-6, 0.05)
        assert np.max(np.abs(a - b)) < 0.0002


def test_repeatable_through_world_cell_cuts_and_reordered_batches():
    p = grid(177)
    p[0] = [0.0, 128.0]
    p[-1] = [256.0, -512.0]
    for k in (mat.ROAD, mat.WHITE, mat.EDGE):
        full = mat.detail(p, k, 0.002, 4.0, u=0.22)
        chunk = np.concatenate(
            [mat.detail(x, k, 0.002, 4.0, u=0.22) for x in np.array_split(p[::-1], 7)]
        )
        assert np.array_equal(full, chunk[::-1])
        assert np.min(full) > 0 and np.max(full) < 1


def test_original_ochre_posts_kerbs_and_gutter_are_byte_untouched():
    p = grid(83)
    original = np.random.default_rng(12).random((len(p), 3), dtype="f4")
    for face in set(range(39)) - {mat.ROAD, mat.WHITE, mat.EDGE}:
        assert np.array_equal(mat.detail(p, face, 0.001, 1.0, rgb=original), original)
    changed = np.broadcast_to(np.array([0.921, 0.72, 0.17], dtype="f4"), original.shape)
    assert np.array_equal(mat.detail(p, mat.WHITE, 0.001, 2.0, rgb=changed), changed)


def test_edge_has_no_extra_tint_on_the_registered_inner_coordinate():
    p = grid()
    a = mat.detail(p, mat.ROAD, 0.002, 3.0)
    assert np.array_equal(a, mat.detail(p, mat.EDGE, 0.002, 3.0, u=0.0))
    b = mat.detail(p, mat.EDGE, 0.002, 3.0, u=0.238)
    assert -5.0 < np.mean((b - a) @ mat.LUMA) * 255.0 < -1.0
    assert ((b - a) @ mat.LUMA).std() > 0.003
    assert np.array_equal(
        mat.detail(p, mat.EDGE, 0.81, 40.0, u=0.238),
        mat.detail(p, mat.ROAD, 0.81, 40.0),
    )


def test_details_fade_progressively_before_the_distance_cutoff():
    p = grid(4096)
    std = []
    for w in (0.001, 0.018, 0.18, 1.0):
        shade = mat.detail(p, mat.ROAD, w, 4.0) @ mat.LUMA * 255.0
        std.append(np.std(shade))
        assert 65.0 < np.mean(shade) < 72.0
    assert 16.0 > std[0] > 9.0 > std[1] > std[2] > std[3] > 0
    assert np.all(mat.detail(p, mat.ROAD, 1.0, 185.0) == mat.GREY)
    assert np.all(mat.detail(p, mat.WHITE, 0.04, 190.0) == mat.PIGMENT)
    assert (
        np.max(
            abs(
                mat.detail(p, mat.ROAD, 0.039999, 5.0)
                - mat.detail(p, mat.ROAD, 0.040001, 5.0)
            )
        )
        < 0.0001
    )


def test_paint_contrast_and_existing_water_film():
    p = grid()
    w = 0.018
    dry = mat.detail(p, mat.ROAD, w, 5.0)
    line = mat.detail(p, mat.WHITE, w, 5.0)
    assert ((line - dry) @ mat.LUMA).min() > 0.30
    for mode in (1, 3):
        straight = mat.film(dry, p, mat.ROAD, w, 5.0, mode=mode, facing=1.0)
        grazing = mat.film(dry, p, mat.ROAD, w, 5.0, mode=mode, facing=0.04)
        painted = mat.film(line, p, mat.WHITE, w, 5.0, mode=mode, facing=0.04)
        assert straight.mean() < dry.mean() < grazing.mean()
        assert np.min((painted - grazing) @ mat.LUMA) > 0.13
    for mode in (0, 2):
        assert np.array_equal(
            dry, mat.film(dry, p, mat.ROAD, w, 5.0, mode=mode, facing=0.04)
        )


def test_section_binding_rejects_white_posts_and_swapped_ochre():
    labels = [""] * 39
    materials = [""] * 39
    for i, (label, material, _) in mat.SLOTS.items():
        labels[i] = label
        materials[i] = material
    source = {"sections": labels, "materials": materials}
    mat.binding(source)
    labels[3], labels[6] = labels[6], labels[3]
    with pytest.raises(ValueError, match="3 changed"):
        mat.binding(source)
    labels[3], labels[6] = labels[6], labels[3]
    materials[9] = materials[6]
    with pytest.raises(ValueError, match="9 changed"):
        mat.binding(source)


def test_software_probe_rejects_hardware_and_truncated_cases():
    assert len(software.expected()) == 39
    with pytest.raises(ValueError, match="Missing"):
        software.compare({"renderer": "Hardware device", "tests": []})
    with pytest.raises(ValueError, match="Missing"):
        software.compare({"renderer": "SwiftShader", "tests": []})


def test_shader_composition_preserves_reference_and_single_film():
    program = """
        import {asphaltShader} from './site/sky-asphalt.mjs';
        import {groundFragment,control} from './site/growth-shaders.mjs';
        console.log(JSON.stringify([asphaltShader,groundFragment,control.groundFragment]));
    """
    part, trial, base = json.loads(
        subprocess.run(
            ["node", "--input-type=module", "-e", program],
            capture_output=True,
            check=True,
        ).stdout
    )
    assert part in trial and "asphaltDetail(" not in base
    assert not any(
        k in part
        for k in ("uniform ", "texture(", "discard", "gl_Frag", "rainSurface(")
    )
    compact = "".join(trial.split())
    call = "rgb=asphaltDetail(rgb,xyz,norm,slot,dist,pixelStep);"
    assert compact.count(call) == 1
    entry = "if(asphaltStudy&&gl_FragCoord.x>=divider){vec3original=rgb;"
    assert entry + call + "if(aggregateStudy&&(slot==2||slot==11)){" in compact
    assert "aggregateStudy" not in base
    assert (
        compact.index(call)
        < compact.index("rgb*=brightness")
        < compact.index(
            "weatherPath(apronWeather(lit,xyz,norm,xyz-eye,shade,pixelStep),xyz-eye)"
        )
    )
    # The survey-only apron treatment receives the same single baseline
    # surface evaluation. The road and the apron must never get two films.
    assert compact.count("apronWeather(") == 2  # declaration and one call
    assert compact.count("rainSurface(") == 2
    assert "vec3original=rainSurface(rgb,pos,normal,ray,beam,pixelStep);" in compact
    assert "apronWeather(" not in base
    assert "boolpaint=slot==6;" in compact
    assert "boolasphalt=slot==2||slot==11;" in compact
