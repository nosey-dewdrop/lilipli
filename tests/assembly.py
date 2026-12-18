"""Numerical checks of the material plane, exported pieces and real Rust constraints."""

from pathlib import Path
import math, sys, subprocess, copy, struct

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import workshop as w
import production as export


def reject(f):
    try:
        f()
    except ValueError:
        return
    raise AssertionError("Expected validation failure")


import physics


def step(m):
    return list(map(tuple, physics.step(m, 12)))


def physical():
    d = w.empty()
    p = w.part([[90, 60], [310, 60], [310, 250], [90, 250]])
    p["pins"] = [[90, 60], [310, 60]]
    d["panels"] = [p]
    before = w.boundary(p)
    w.cut(d, p["id"], [[150, 155], [200, 155]], True)
    assert len(d["seams"]) == 1 and not {p["id"]} & {q["id"] for q in d["panels"]}
    assert abs(sum(w.boundary(q).area for q in d["panels"]) - before.area) < 0.001
    low = next(q for q in d["panels"] if not q["pins"])
    low["pose"][1] += 40
    sewn = w.mesh(d)
    d["seams"] = []
    opened = w.mesh(d)
    assert not opened["joins"] and sewn["joins"]
    assert all(v[4:6] == v[1:3] for v in sewn["nodes"])

    def gap(m, frame):
        return sum(math.dist(frame[i][:3], frame[j][:3]) for i, j in m["joins"]) / len(m["joins"])

    after = step(sewn)
    assert all(tuple(q[:3]) == pt[:3] for q, pt in zip(sewn["nodes"], after) if not q[6])
    start = gap(sewn, sewn["nodes"])
    closed = gap(sewn, after)
    assert abs(start - 40) < 1e-5 and closed < 1, (start, closed)
    # Match the free lips by the original material coordinates, not by vertex index.
    free = step(opened)
    lips = [
        {tuple(uv): free[p["offset"] + i][:3] for i, uv in enumerate(p["xy"]) if uv[1] == 155}
        for p in opened["parts"]
    ]
    keys = lips[0].keys() & lips[1].keys()
    distance = sum(math.dist(lips[0][q], lips[1][q]) for q in keys) / len(keys)
    assert distance >= 39 and len(keys) > 2
    print("12 steps · mm · initial, sewn, unstitched", start, closed, distance)
    base = copy.deepcopy(d)
    for field, value in [("stretch", 12), ("bend", 94), ("mass", 520)]:
        other = copy.deepcopy(base)
        for q in other["panels"]:
            q[field] = value
        m = w.mesh(other)
        m["nodes"][3][2] += 48
        ref = w.mesh(base)
        ref["nodes"][3][2] += 48
        delta = max(math.dist(a[:3], b[:3]) for a, b in zip(step(m), step(ref)))
        assert delta > 0.001
        print(field, delta)
    w.join(d, [q["id"] for q in d["panels"]])
    assert w.boundary(d["panels"][0]).equals(before)


def surface():
    r = dict(id="surface", points=[[0.1, 148], [0.9, 148], [0.9, 234], [0.1, 234]])
    a, b = [w.develop(r, 1, 8, 0, x) for x in [220, 430]]
    assert abs(w.boundary(a).area - w.boundary(b).area) < 1e-5
    assert abs(list(w.paths(a).values())[1].length - math.hypot(86, 11)) < 1e-6
    for p in [a, b]:
        for e, q in zip(p["edges"], r["points"]):
            x, y, z = w.world(p, e["a"])
            assert abs(y - q[1]) < 1e-7 and abs(math.atan2(x, z) - q[0]) < 1e-7
        assert p["report"]["weft"] < 8 and p["report"]["warp"] == 0
    print("surface", a["report"])
    d = w.empty()
    d["avatar"] = 1
    d["regions"] = [
        dict(id="tile" + str(i), points=[[x + 0.8 * i, y] for x, y in r["points"]]) for i in range(4)
    ]
    result = w.operate(
        d, dict(kind="flatten", ids=[q["id"] for q in d["regions"]], auto=True, offset=8, ease=0)
    )
    assert len(result["design"]["seams"]) == 3 and not d["panels"]
    placed = [w.boundary(p) for p in result["design"]["panels"]]
    assert all(not a.intersects(b) for i, a in enumerate(placed) for b in placed[:i])

    d = w.empty()
    d["avatar"] = 1
    d["regions"] = [dict(id="bad", points=[[0.1, 62], [0.9, 62], [0.9, 280], [0.1, 280]])]
    reject(lambda: w.flatten(d, ["bad"], 8, 0, True))


def curved_cut():
    d = w.empty()
    p = w.part([[40, 40], [360, 40], [360, 340], [40, 340]])
    for e, c in zip(p["edges"], [[190, 10], [390, 130], [200, 370], [10, 230]]):
        e["c"] = c
    d["panels"] = [p]
    q = w.part([[500, 40], [820, 40], [820, 340], [500, 340]])
    q["edges"][3]["c"] = [530, 130]
    d["panels"].append(q)
    d["seams"] = [w.seam([p["id"], p["edges"][1]["id"], 0, 1], [q["id"], q["edges"][3]["id"], 1, 0])]
    before = w.boundary(p)
    w.cut(d, p["id"], [[80, 135], [225, 186]], False)
    assert len(d["seams"]) == 2
    assert len(d["panels"]) == 3 and not w.mesh(d)["issues"]
    area = 0
    for piece in d["panels"][1:]:
        assert len(piece["edges"]) == 4 and sum("c" in e for e in piece["edges"]) == 3
        area += w.boundary(piece).area
    assert abs(area - before.area) < 0.001
    print("curved cut area error mm²", abs(area - before.area))


def intervals():
    d = w.empty()
    p = w.part([[0, 0], [200, 0], [200, 240], [0, 240]])
    p["edges"][1]["marks"] = [0.2, 0.7]
    p["darts"] = [dict(edge=p["edges"][0]["id"], width=20, depth=65)]
    p["fold"] = p["edges"][3]["id"]
    d["panels"] = [p]
    for i in [0, 1]:
        a = 120 * i
        q = w.part([[300, a], [430, a], [430, a + 120], [300, a + 120]])
        d["panels"].append(q)
        d["seams"].append(
            w.seam(
                [p["id"], p["edges"][1]["id"], i / 2, (i + 1) / 2], [q["id"], q["edges"][3]["id"], 1, 0]
            )
        )
    w.mesh(d)
    invalid = copy.deepcopy(d)
    invalid["seams"] += [dict(d["seams"][0], id="duplicate")]
    reject(lambda: w.validate(invalid))
    reject(lambda: w.cut(copy.deepcopy(d), p["id"], [[20, 42], [80, 42]], False))
    w.cut(d, p["id"], [[75, 85], [130, 85]], False)
    assert len(d["seams"]) == 3 and sum(len(q.get("darts", [])) for q in d["panels"]) == 1
    assert sum(len(e.get("marks", [])) for q in d["panels"] for e in q["edges"]) == 2
    binding_check(d, w.mesh(d))
    assert not w.mesh(d)["issues"]
    doc = dict(design=d, version=1, schema=2, checksum="a" * 64)
    blob = export.package(doc)
    plan = export.measure(blob, doc)
    assert sum(bool(q["fold"]) for q in plan["pieces"]) == 2
    assert len(plan["seams"]) == 3
    invalid = copy.deepcopy(doc)
    side = invalid["design"]["seams"][1]["b"]
    side[2] = (side[2] + side[3]) / 2
    reject(lambda: export.package(invalid))
    invalid["design"]["seams"][1]["ease"] = True
    assert export.package(invalid)
    d["draft"] = [[2, 2]]
    reject(lambda: export.package(doc))
    print("split seam intervals, notch transfer, dart, fold, allowance and open contour passed")


def contracts():
    import assembly, design, json, tempfile

    packet = json.loads((root / "examples/wander-front.json").read_bytes())
    original = copy.deepcopy(packet)
    seam = packet["recipe"]["seams"][0]
    key = seam["id"]
    detach = dict(kind="unsew", id=key)
    resew = dict(seam, kind="sew")

    def replay(*ops):
        return assembly.replay(packet, dict(source=packet["source"], operations=list(ops)))

    state = replay(detach, resew)
    assert key not in state["events"][0]["bindings"] and state["events"][1]["bindings"][key] > 0
    assert next(t for t in state["packet"]["recipe"]["seams"] if t["id"] == key) == seam
    assert packet == original and state["document"]["source"] == packet["source"]
    reject(lambda: replay(detach, detach))
    reject(lambda: replay(dict(kind="resize", panel=seam["a"][0], edge=seam["a"][1], mm=-1)))
    reject(lambda: replay(detach, dict(resew, b=[seam["b"][0], "gone", 0, 1])))
    reject(lambda: replay(detach, dict(resew, ease="yes")))
    reject(lambda: assembly.replay(packet, dict(source="0" * 64, operations=[detach])))
    conflict = replay(detach, dict(resew, b=[*seam["b"][:2], 0, 0.25], ease=False))
    pending = conflict["mesh"]["decisions"]
    assert pending[0]["id"] == key and pending[0]["delta_mm"] > 1
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "invalid"
        reject(lambda: assembly.export(conflict, target))
        assert not target.exists()
    assert packet == original
    p = packet["recipe"]["panels"][0]
    e = p["edges"][2]
    base = dict(panel=p["id"], edge=e["id"])
    initial = replay()["mesh"]["measurements"][p["id"]]
    result = replay(dict(kind="resize", mm=162, **base))
    now = result["mesh"]["measurements"][p["id"]]
    assert abs(now["area_mm2"] - initial["area_mm2"]) > 1
    assert now["status"] == "partial" and now["outside_mm2"] > 0
    assert abs(assembly.inspect(result)["pieces"][0]["edges_mm"][e["id"]] - 162) < 0.01
    print(
        "independent revision, invalid input, explicit ease decision and uncovered area mm²",
        now["outside_mm2"],
    )


def binding_check(d, m):
    parts = {q["id"]: q for q in m["parts"]}
    links = {(a, b) for a, b, length, k in m["links"] if length == 0 and k == 1}
    for s in d["seams"]:
        pairs = m["bindings"][s["id"]]
        assert pairs and set(map(tuple, pairs)) <= links
        for side, indices in zip(("a", "b"), zip(*pairs)):
            pid, e, a, b = s[side]
            part = parts[pid]
            path = w.paths(next(q for q in d["panels"] if q["id"] == pid))[e]
            for i, node in enumerate(indices):
                t = a + (b - a) * i / (len(pairs) - 1)
                j = node - part["offset"]
                assert j in part["edges"][e]
                assert math.dist(part["xy"][j], path.interpolate(t, normalized=True).coords[0]) < 1e-5


if __name__ == "__main__":
    contracts()
    physical()
    surface()
    intervals()
    curved_cut()
