"""No GPU. Exercise procedural generation, unit restoration and independent gates."""

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


def node(source):
    return subprocess.check_output(
        ["node", "--input-type=module", "-e", source], cwd=ROOT
    )


@pytest.fixture(scope="module")
def tile():
    output = node("""
import {buildCutfaceTile} from './site/sky-cutface.mjs';
const {width,height,data}=buildCutfaceTile();
if(width!==512||height!==512||!(data instanceof Uint8Array))throw Error("format");
if(!Buffer.from(data).equals(Buffer.from(buildCutfaceTile().data)))throw Error("seed drift");
process.stdout.write(data);
""")
    return np.frombuffer(output, "u1").reshape(512, 512, 4).astype(float)


def test_relief_has_balanced_gradients_tissue_and_interstices(tile):
    assert np.allclose(tile[:, :, :2].mean((0, 1)), 127.5, atol=0.6)
    assert (tile.std((0, 1)) > 23).all()
    assert 0.20 < np.mean(tile[:, :, 2] > 100) < 0.60
    assert 0.16 < np.mean(tile[:, :, 3] > 100) < 0.60


@pytest.mark.parametrize("axis", [0, 1])
def test_external_join_no_larger_than_ordinary_internal_edges(tile, axis):
    def edge(data):
        diff = np.abs(np.roll(data, 1, axis=axis) - data).mean(axis=1 - axis)
        return np.all(diff[0] <= np.quantile(diff[1:], 0.99, axis=0))

    assert edge(tile)
    broken = tile.copy()
    broken.swapaxes(0, axis)[0] = 255
    assert not edge(broken)


def test_texture_binder_restores_state_success_and_exception():
    node("""
import {createCutfaceTexture} from './site/sky-cutface.mjs';
import assert from "node:assert/strict";
for(const fail of [false,true]){
  let active=107,handle=81,deleted=0,mips=0;
  const params=new Map();
  const gl={TEXTURE0:100,ACTIVE_TEXTURE:1,TEXTURE_BINDING_2D:2,TEXTURE_2D:3,
    TEXTURE_WRAP_S:11,TEXTURE_WRAP_T:12,TEXTURE_MIN_FILTER:13,TEXTURE_MAG_FILTER:14,
    REPEAT:15,LINEAR:16,LINEAR_MIPMAP_LINEAR:17,RGBA:18,RGBA8:19,UNSIGNED_BYTE:20,
    createTexture(){return 22;},getParameter(p){return p===1?active:handle;},
    activeTexture(n){active=n;},bindTexture(t,w){assert.equal(active,110);handle=w;},
    texStorage2D(...a){assert.deepEqual(a,[3,10,19,512,512]);},
    texSubImage2D(...a){assert.equal(a[8].length,1048576);if(fail)throw Error("blocked");},
    generateMipmap(t){mips++;},texParameteri(t,k,v){params.set(k,v);},deleteTexture(t){deleted=t;}};
  if(fail)assert.throws(()=>createCutfaceTexture(gl),/blocked/);
  else{
    assert.equal(createCutfaceTexture(gl),22);
    assert.deepEqual([...params],[[11,15],[12,15],[13,17],[14,16]]);
  }
  assert.equal(active,107);assert.equal(handle,81);
  assert.equal(deleted,fail?22:0);assert.equal(mips,fail?0:1);
}
""")


@pytest.fixture
def cut(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    from integrations import sector_e_cutface

    return sector_e_cutface


def test_cut_gates_all_six_reserves_and_keeps_soil(cut):
    boxes = np.array(
        json.loads(
            node("""
import {reserves} from './site/sky-bank.mjs';
console.log(JSON.stringify(reserves));
""")
        )
    )
    assert boxes.shape == (6, 4)
    p = np.vstack([(boxes[:, :2] + boxes[:, 2:]) * 0.5, boxes[:, 2:], np.zeros((5, 2))])
    n, d, r, a, density = [np.full(len(p), v) for v in (0.72, 10.0, 0.54, 0.20, 0.95)]
    n[-4] = 0.945
    d[-3] = 82.0
    a[-2] = 0.60
    density[-1] = 0.02
    power = cut.gain(n, d, r, a, density, p, boxes)
    assert np.flatnonzero(power).tolist() == [12]
    assert power[12] > 0.8


def test_missing_neighbour_does_not_wrap_on_world_boundary(cut, monkeypatch):
    tile = np.full((256, 256, 3), 255, dtype="uint8")
    monkeypatch.setattr(cut.e.guard, "packet", lambda desc: tile.tobytes())
    result = cut.sample(
        {(-1, 0): {}}, np.array([[-0.25, 0.25], [0, 0.25], [0.25, 0.25]])
    )
    assert np.allclose(result[:, 0], [1, 0.5, 0])


def test_dominant_projection_matches_projected_footprint(cut):
    normals = np.array([[0.24, 0.76, 0.6], [0.8, 0.2, 0.4]])
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    derivatives = [
        np.array([[0.04, 0.02], [0.01, -0.006]]),
        np.array([[0.001, 0.003], [0.003, 0.012]]),
    ]
    length, ratio = cut.projection(normals, derivatives)
    for j, n in enumerate(normals):
        du = np.array([0.8, 0.6])
        dv = np.array([-0.6, 0.8])
        axis, skew, multiple = (
            (du, 0.19, 0.274)
            if abs(n[:2] @ du) < abs(n[:2] @ dv)
            else (dv, -0.16, 0.217)
        )
        frame = []
        for p in derivatives:
            x = p[j] @ axis
            y = -1.24 * (n[:2] @ p[j]) / n[2]
            frame.append([x, y + skew * x])
        s = np.linalg.svd(np.asarray(frame) * 512 * multiple, compute_uv=False)
        assert length[j] == pytest.approx(s[0])
        assert ratio[j] == pytest.approx(s[0] / s[1])


def test_fine_shader_keeps_original_sources_and_projections():
    node("""
import {createHash} from "node:crypto";
import assert from "node:assert/strict";
import {cutfaceShader as a,cutfaceShaderFine as b} from "./site/sky-cutface.mjs";
assert.equal(createHash("sha256").update(a).digest("hex"),"4e14b84f8c9025acd692471069967ef71c20abde37ec9a75e47bf4059e360034");
const prefix=source=>source.slice(source.indexOf("vec3 cutFace"),source.indexOf("  vec3 lifted="));
assert.equal(prefix(a),prefix(b).replace("cutFaceFine(","cutFace("));
assert.equal(b.includes("uniform "),false);
assert.equal((b.match(/textureGrad[(]/g)||[]).length,2);
assert.ok(b.includes("bankClear(pos.xy)")&&b.includes("float shadow="));
""")


@pytest.mark.parametrize(
    ("maximum", "fine", "expected"),
    [(16, False, 0), (16, True, 4), (2, True, 2), (1, True, 0), (0, True, 0)],
)
def test_anisotropy_is_optional_per_handle(maximum, fine, expected):
    options = json.dumps([maximum, fine, expected])
    node(
        "const [max,fine,expected]="
        + options
        + ";"
        + """
import {createCutfaceTexture} from './site/sky-cutface.mjs';
import assert from 'node:assert/strict';
let requested=0,strength=0,active=102,handle=305;
const gl={ACTIVE_TEXTURE:1,TEXTURE_BINDING_2D:2,TEXTURE0:100,TEXTURE_2D:3,
  createTexture(){return 9;},activeTexture(i){active=i;},bindTexture(t,i){handle=i;},
  getParameter(p){return p===1?active:p===2?handle:max;},
  texStorage2D(){},texSubImage2D(){},texParameteri(){},generateMipmap(){},
  getExtension(name){
    assert.equal(name,"EXT_texture_filter_anisotropic");requested++;
    return max>0?{MAX_TEXTURE_MAX_ANISOTROPY_EXT:4,TEXTURE_MAX_ANISOTROPY_EXT:5}:null;
  },
  texParameterf(t,k,x){assert.deepEqual([active,handle,t,k],[110,9,3,5]);strength=x;}
};
assert.equal(createCutfaceTexture(gl,10,fine),9);
assert.equal(requested,fine?1:0);assert.equal(strength,expected);
assert.deepEqual([active,handle],[102,305]);
"""
    )
