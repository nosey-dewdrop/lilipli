"""Re-read archived geometry, verify added cells against actual form faces and material."""

import copy, json, math, sys
from pathlib import Path
import numpy as np
from shapely import Polygon, union_all

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import assembly, design, dressform as f, workshop as w, physics, production


def reject(doc, op):
    old = copy.deepcopy(doc)
    try:
        w.operate(doc, op)
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid extension accepted")
    assert old == doc


def check(name):
    packet = json.loads((root / "examples" / "assembly" / (name + ".json")).read_bytes())
    original = copy.deepcopy(packet)
    d = design.unpack(packet)
    panel = d["panels"][0]
    key = panel["id"]
    op = {"kind": "extend", "panel": key}
    prior = w.mesh(d)
    old = prior["measurements"][key]
    assert old["status"] == "partial"
    st = assembly.replay(packet, dict(source=packet["source"], operations=[op]))
    fresh = st["mesh"]
    assert original == packet
    newpanel = st["packet"]["recipe"]["panels"][0]
    shape = w.boundary(panel)
    data = newpanel["patch"]
    for field in ("uv", "flat", "faces", "xyz", "strain"):
        prev = panel["patch"][field]
        assert prev == data[field][: len(prev)]
    assert prior["bindings"] == fresh["bindings"] and prior["links"] == fresh["links"]
    assert d["seams"] == st["packet"]["recipe"]["seams"]
    assert all(v == newpanel[k] for k, v in panel.items() if k != "patch")
    xy, xyz, faces = f.table(newpanel)
    triangles = [Polygon(xy[t]) for t in faces]
    assert shape.difference(union_all(triangles)).area < 1e-5
    after = fresh["measurements"][key]
    assert after["status"] == "mapped" and after["outside_mm2"] < 1e-5
    # Compute strain directly from two unrotated chart edges and the actual surface.
    # This independent fixture uses zero ease and grain. No call to audit or metric_frame.
    assert not panel["grain"] and not panel["report"]["ease"]
    start = len(panel["patch"]["faces"])
    form = f.form(data["size"], data["version"])
    points = np.array(form["vertices"])
    normals = np.array(form["normals"])
    triples = {frozenset(v) for v in form["faces"]}
    probes = []
    for face in faces[start:]:
        ids = [int(data["uv"][i][1] // f.STEP * f.N + data["uv"][i][0] // f.STEP % f.N) for i in face]
        assert frozenset(ids) in triples
        expected = points[ids] + data["offset"] * normals[ids]
        assert np.max(abs(expected - xyz[face])) < 1e-7
        mat = xy[face]
        real = points[ids]
        weft, warp = np.linalg.solve(mat[1:] - mat[0], real[1:] - real[0])
        a, b = map(np.linalg.norm, [warp, weft])
        probes.append([(a - 1) * 100, (b - 1) * 100, math.degrees(math.asin(warp @ weft / (a * b)))])
    ext = after["extension"]
    assert (
        np.max(abs(np.max(np.abs(probes), axis=0) - [ext[k] for k in ("warp", "weft", "shear")])) < 1e-7
    )
    assert abs(ext["area_mm2"] - old["outside_mm2"]) < 1e-5
    assert np.isfinite(physics.step(fresh, 8, "continuous")).all()
    # Numeric control: the temporary extrapolation used in the old solver versus the pinned chart.
    prev = np.array(prior["nodes"])[:, :3]
    moved = np.linalg.norm(prev - np.array(fresh["nodes"])[:, :3], axis=1)
    assert max(moved) > 1e-5
    reject(st["packet"]["recipe"], op)
    reject(d, dict(op, panel="gone"))
    incompatible = copy.deepcopy(d)
    incompatible["form"] = f.MEASURED if d["form"] == f.VERSION else f.VERSION
    reject(incompatible, op)
    wide = copy.deepcopy(d)
    wide["panels"][0]["edges"][0]["a"][1] -= 850
    reject(wide, op)
    plan = production.measure(production.package(st["document"]), st["document"])
    print(
        name,
        round(old["outside_mm2"], 5),
        after["outside_mm2"],
        ext["count"],
        "faces, changed nodes",
        int((moved > 1e-5).sum()),
        "max mm",
        round(max(moved), 6),
        "measured",
        len(plan["pieces"]),
    )


if __name__ == "__main__":
    for key in ["result", "back", "remix"]:
        check(key)
