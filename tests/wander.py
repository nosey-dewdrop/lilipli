"""Measure fit and contacts without a running server. Optional --igl comparison."""

from pathlib import Path
import sys, math, json, time, subprocess, copy
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import dressform as f
import workshop as w
import production
from design import unpack


def rejects(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Invalid input accepted")


def step(m, self_contact=False, ticks=8):
    body = m["body"]
    vertices, triangles = body["vertices"], body["faces"]
    faces = [np.add(face, p["offset"]) for p in m["parts"] for face in p["faces"]]
    payload = np.concatenate(
        [
            np.ravel(v)
            for v in (
                [len(m["nodes"]), len(m["links"]), 65, ticks],
                m["nodes"],
                m["links"],
                [len(vertices), len(triangles), len(faces), int(self_contact)],
                vertices,
                triangles,
                faces,
            )
        ]
    ).astype("<f8")
    res = subprocess.run(
        [root / "target/release/lilipli", "--step"],
        input=payload.tobytes(),
        capture_output=True,
        check=True,
    )
    state = np.frombuffer(res.stdout, dtype="<f8").reshape(-1, 8)
    assert state.shape == np.shape(m["nodes"]) and np.isfinite(state).all()
    return state


def penetration(m, rows):
    """Independent Z ray intervals, not the solver's nearest-triangle sign."""
    tri = np.asarray(m["body"]["vertices"])[m["body"]["faces"]]
    diff = tri[:, 1:, :2] - tri[:, :1, :2]
    ok = abs(np.linalg.det(diff)) > 1e-8
    inv = np.linalg.inv(diff[ok])
    tri = tri[ok]
    pts = rows[:, :3]
    faces = np.array([np.add(face, p["offset"]) for p in m["parts"] for face in p["faces"]])
    if len(faces):
        corners = pts[faces]
        pts = np.concatenate(
            [pts, corners.mean(axis=1), *((corners[:, i] + corners[:, i - 1]) / 2 for i in range(3))]
        )
    inside = []
    for x, y, z in pts:
        tail = np.einsum("ij,ijk->ik", [x, y] - tri[:, 0, :2], inv)
        use = (tail.min(axis=1) >= -1e-9) & (tail.sum(axis=1) <= 1 + 1e-9)
        depths = tri[use, 0, 2] + (tail[use] * (tri[use, 1:, 2] - tri[use, :1, 2])).sum(axis=1)
        if len(depths) > 1 and depths.min() < z < depths.max():
            inside.append(min(depths.max() - z, z - depths.min()))
    return len(pts), len(inside), round(float(max(inside, default=0)), 5)


def body_test(d):
    m = w.mesh(d)
    source = copy.deepcopy(d)
    assert not m["profile"] and m["body"]["version"] == d["form"]
    # Force the free cloth 16 mm toward the centre and test again after 8 ticks.
    for row in m["nodes"]:
        if row[6]:
            row[2] -= math.copysign(16, row[2])
            row[5] = row[2]
    before = penetration(m, np.asarray(m["nodes"]))
    t = time.perf_counter()
    state = step(m, True)
    elapsed = time.perf_counter() - t
    after = penetration(m, state)
    print(
        d["form"],
        "Z rays (samples, inside, worst mm)",
        before,
        after,
        "8 steps incl process ms",
        round(1000 * elapsed, 2),
    )
    if "--igl" in sys.argv:
        import igl

        profile = w.profile(1)
        payload = np.concatenate(
            [
                np.ravel(v)
                for v in (
                    [len(m["nodes"]), len(m["links"]), len(profile), 8],
                    m["nodes"],
                    m["links"],
                    profile,
                )
            ]
        ).astype("<f8")
        res = subprocess.run(
            [root / "target/release/lilipli", "--step"],
            input=payload.tobytes(),
            capture_output=True,
            check=True,
        )
        old = np.frombuffer(res.stdout, dtype="<f8").reshape(-1, 8)

        def clearance(rows):
            free = rows[rows[:, 6] > 0, :3]
            ds, _, _ = igl.point_mesh_squared_distance(
                free, np.array(m["body"]["vertices"]), np.array(m["body"]["faces"])
            )
            return round(float(np.median(np.sqrt(ds))), 3)

        assert 3.49 <= clearance(state) < 10 and clearance(state) < clearance(old)
        print("median free node clearance (legacy vs mesh) mm", clearance(old), clearance(state))
    assert d == source and before[1] > 0 and after[1] == 0
    assert np.array_equal(state[state[:, 6] == 0], np.array(m["nodes"])[state[:, 6] == 0])


def layers():
    nodes = []
    for z, free in [(0, 0), (0.4, 1)]:
        for x, y in [(0, 0), (20, 0), (0, 20)]:
            v = [x + free, y + free, z]
            nodes.append([*v, *v, free, 0.99])
    m = dict(
        nodes=nodes,
        links=[],
        parts=[dict(offset=0, faces=[[0, 1, 2], [3, 4, 5]])],
        body=dict(vertices=[], faces=[]),
    )
    off, on = [step(m, b, 1)[3, 2] for b in (False, True)]
    print("self vertex-face gap mm", off, on)
    assert abs(off - 0.4) < 1e-8 and on >= 1.9999


def folded_sheet():
    # Single U fold made from one connected mesh, two free edges overlap 0.4 mm apart.
    x = [0, 10, 20, 30, 30, 20, 10, 0]
    v = [[a, y, 0.4 * int(i >= 4)] for i, a in enumerate(x) for y in (0, 10, 20)]
    faces = []
    for i in range(len(x) - 1):
        for j in [0, 1]:
            k = i * 3 + j
            faces.extend([[k, k + 3, k + 4], [k, k + 4, k + 1]])
    edges = {tuple(sorted([f[k], f[k - 1]])) for f in faces for k in range(3)}
    m = dict(
        nodes=[[*p, *p, int(k >= 12), 0.99] for k, p in enumerate(v)],
        parts=[dict(offset=0, faces=faces)],
        body=dict(vertices=[], faces=[]),
        links=[[i, j, math.dist(v[i], v[j]), 0.8] for i, j in sorted(edges)],
    )
    gaps = []
    for s in (False, True):
        r = step(m, s, 1)
        gaps.append(r[-3:, 2])
    print("fold free edge z, contact off/on mm", *gaps)
    assert np.allclose(gaps[0], 0.4) and np.allclose(gaps[1], 2, atol=0.025)


def known():
    uv = np.array([[0, 0], [120, 0], [120, 80], [0, 80]], float)
    xyz = np.column_stack([uv[:, 0] * 0.6, uv[:, 1], uv[:, 0] * 0.8])
    faces = np.array([[0, 1, 2], [0, 2, 3]])
    flat, basis, areas = f.solve(uv, xyz, faces, np.ones(2))
    metrics, total = f.audit(flat, faces, basis, areas, 31)
    err = max(
        abs(np.linalg.norm(flat[i] - flat[i - 1]) - np.linalg.norm(uv[i] - uv[i - 1])) for i in range(4)
    )
    print("120 x 80 inclined plane mm", err, "area %", total)
    assert err < 1e-7 and np.max(abs(metrics)) < 1e-7
    rejects(lambda: f.audit(-flat[:, ::-1], faces, basis, areas, 0))
    rejects(lambda: f.patch(f.form(1), [[0, 5], [80, 90], [0, 90], [80, 5]]))
    # A 10% extension of the flat across-grain coordinate yields -9.09% material strain.
    a, _ = f.audit(flat * [1.1, 1], faces, basis, areas, 0)
    b, _ = f.audit(flat * [1.1, 1], faces, basis, areas, 90)
    assert np.allclose(a[:, 1], -100 / 11) and np.allclose(b[:, 0], a[:, 1])


def compare(outline, version):
    t = time.perf_counter()
    body = f.form(1, version)
    uv, xyz, F, weights, _ = f.patch(body, outline)
    t1 = time.perf_counter()
    flat, basis, areas = f.solve(uv, xyz, F, weights)
    t2 = time.perf_counter()

    def report(name, xy, dt):
        strain, total = f.audit(xy, F, basis, areas, 0)
        print(
            version,
            name,
            "n",
            len(F),
            "max |warp %, weft %, shear deg, area %|",
            abs(strain).max(axis=0).round(2),
            "net area %",
            round(total, 3),
            "solve ms",
            round(1000 * dt, 2),
        )

    print("prepare ms", round(1000 * (t1 - t), 2))
    report("ARAP", flat, t2 - t1)
    if "--igl" in sys.argv:
        import igl

        start = time.perf_counter()
        candidate, _, _ = f.solve(uv, xyz, F, weights, "lscm")
        report("libigl LSCM", candidate, time.perf_counter() - start)


def region_test():
    # User-space control points from a real multi-view trial, before the split.
    outline = [
        [6.554, 167.439],
        [31.645, 158.197],
        [55.894, 156.818],
        [79.300, 163.302],
        [101.864, 177.649],
        [136.241, 327.273],
        [6.299, 334.545],
    ]
    if "--bench" in sys.argv:
        # Run in separate processes to avoid sharing import cost and peak RSS.
        from statistics import median
        import resource

        i = sys.argv.index("--bench")
        shape, method = sys.argv[i + 1 : i + 3]
        f.form(1, shape)
        d = dict(w.empty(), avatar=1, form=shape, regions=[dict(id="zone", points=outline)])
        op = dict(
            kind="flatten", ids=["zone"], limit=30, shear=20, offset=8, ease=0, auto=True, method=method
        )
        times = []
        for _ in range(12):
            start = time.perf_counter()
            result = w.operate(d, op)
            times.append((time.perf_counter() - start) * 1000)
            assert result["mesh"]["nodes"] and len(result["design"]["panels"]) == 1
        divisor = 1024**2 if sys.platform == "darwin" else 1024
        print(
            shape,
            method,
            "first and median warm ms, peak MiB",
            round(times[0], 2),
            round(median(times[1:]), 2),
            round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor, 2),
        )
        return
    for shape in [f.VERSION, f.MEASURED]:
        compare(outline, shape)
    d = dict(w.empty(), avatar=1, form=f.VERSION, regions=[dict(id="zone", points=outline)])
    op = dict(kind="flatten", ids=["zone"], limit=11, shear=9, offset=8, ease=0, auto=True)
    fail = w.operate(d, op)
    r = fail["proposal"][0]["report"]
    assert r["failed"] and not fail["design"]["panels"] and d == fail["design"]
    rejects(lambda: production.patterns(dict(design=fail["design"])))
    retry = w.operate(d, dict(kind="split", angle=90, id="zone"))["design"]
    result = w.operate(retry, dict(op, previous=r, ids=[p["id"] for p in retry["regions"]]))
    p, q = result["design"]["panels"]
    assert len(result["mesh"]["joins"]) > 0
    c = next(t["report"]["comparison"] for t in (p, q) if "comparison" in t["report"])
    print("same point", r["at"], np.round(c["before"], 3), np.round(c["after"], 3))
    assert c["at"] == r["at"] and abs(c["after"][0]) < abs(c["before"][0]) * 0.4
    invalid = copy.deepcopy(p)
    invalid["patch"]["anchors"][0][0] += 1
    rejects(lambda: f.validate_patch(invalid))
    loose = w.operate(d, dict(op, ease=3))["proposal"][0]["report"]
    assert loose["local"] == r["local"]


if __name__ == "__main__":
    if "--bench" in sys.argv:
        region_test()
        sys.exit(0)
    known()
    layers()
    folded_sheet()
    region_test()
    for path in sys.argv[1:]:
        if not path.startswith("--"):
            d = unpack(json.loads(Path(path).read_bytes()))
            body_test(d)
            for p in d["panels"]:
                patch = p["patch"]
                compare(patch["outline"], patch["version"])
