"""Independent material checks. Optional argument is tests/atelier.py --learned output."""

from pathlib import Path
import copy, json, math, sys, tempfile, time
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import assembly, dressform, physics, production, workshop


def known():
    part = dict(xy=[[0, 0], [120, 0], [0, 80]], faces=[[0, 1, 2]], grain=0)
    # Inclined weft, vertical warp. 10% extension and 5% contraction.
    v = np.array([[0, 0, 0], [79.2, 0, 105.6], [0, 76, 0]])
    for grain, x, y in [(0, -5, 10), (90, 10, -5)]:
        m = dressform.strain(dict(part, grain=grain), v)
        assert np.allclose(
            [m["warp_pct"], m["weft_pct"], m["shear_deg"], m["area_pct"]],
            [x, y, 0, 4.5],
            rtol=0,
            atol=1e-8,
        )
    q = v.copy()
    q[2] = [0, 0, 0]
    assert dressform.strain(part, q)["collapsed"]
    q[2] = [24, 40 * math.sqrt(3), 32]
    assert abs(dressform.strain(part, q)["shear_deg"] - 30) < 1e-8
    try:
        dressform.strain(dict(part, faces=[[0, 1, -1]]), v)
    except ValueError:
        pass
    else:
        raise AssertionError("negative index")
    parts = [dict(part, id="angled", offset=0), dict(part, id="suspended", offset=3)]
    both = np.vstack((v, q))
    assert physics.measure(parts, both)["peak"] == "angled"
    both[3:] = 0
    assert physics.measure(parts, both)["peak"] == "suspended"
    for broken in (parts[::-1], [parts[0], dict(parts[1], id="angled")], parts[:1]):
        try:
            physics.measure(broken, both)
        except ValueError:
            pass
        else:
            raise AssertionError("mismatched frame")
    print("known tilted triangle, peak selection, order, collapse and shear passed")


def inspect(packet):
    state = assembly.replay(packet)
    mesh = state["mesh"]
    rows = physics.step(mesh, 8, "continuous")
    worst = []
    for p in mesh["parts"]:
        xyz = rows[p["offset"] : p["offset"] + len(p["xy"]), :3]
        info = dressform.strain(p, xyz)
        a = math.radians(p["grain"])
        axes = [[-math.sin(a), math.cos(a)], [math.cos(a), math.sin(a)]]
        # Independent check via 3D images of two one-mm steps on each flat triangle.
        samples = []
        for f in p["faces"]:
            uv = np.array(p["xy"])[f]
            coeff = np.linalg.inv(np.column_stack((uv, np.ones(3)))) @ xyz[f]
            du, dv = np.column_stack((axes, [0, 0])) @ coeff
            u, v = np.linalg.norm(du), np.linalg.norm(dv)
            samples.append(
                [
                    (u - 1) * 100,
                    (v - 1) * 100,
                    math.degrees(math.asin(du @ dv / (u * v))),
                    (np.linalg.norm(np.cross(du, dv)) - 1) * 100,
                ]
            )
        observed = np.array([info[k] for k in ("warp_pct", "weft_pct", "shear_deg", "area_pct")])
        assert np.max(abs(samples[info["face"]] - observed)) < 1e-6
        peak = np.max(np.abs(np.asarray(samples)[:, :2]))
        assert abs(peak - max(abs(observed[:2]))) < 1e-6
        worst.append(peak)
    print(packet["source"][:8], len(rows), "max axial %", np.round(worst, 4))
    return max(worst)


def compare(folder):
    packet = json.loads((folder / "cloth.json").read_bytes())
    state = assembly.replay(packet)
    mesh = state["mesh"]
    part = mesh["parts"][0]
    start = np.array(mesh["nodes"])
    pins = start[:, 6] == 0
    assert pins.any() and (~pins).any()
    d = packet["recipe"]
    immutable = copy.deepcopy(mesh)
    free = workshop.operate(d, dict(kind="pin", panel=part["id"], points=[]))["mesh"]
    dy = v = 0
    for _ in range(8):
        v = v * start[0, 7] + 9810 / 240**2
        dy += v
    for solver in ("native", "nedo", "nedo-compact"):
        xyz = physics.step(free, 8, solver=solver)[:, :3]
        err = np.linalg.norm(xyz - start[:, :3] - [0, dy, 0], axis=1)
        print("discrete free fall", solver, "expected mm", dy, "max mm", err.max())
        assert err.max() < (1e-6 if solver == "native" else 0.1)
    for op in [
        dict(kind="pin", point=[-9000, -9000]),
        dict(kind="properties", values={"id": "x"}),
        dict(kind="properties", values={"print": "yes"}),
        dict(kind="properties", values={"mass": -10}),
        dict(kind="properties", values={"grain": True}),
        dict(kind="pin", points=[[8000, 8000]]),
    ]:
        before = copy.deepcopy(d)
        try:
            workshop.operate(d, dict(op, panel=part["id"]))
        except ValueError:
            pass
        else:
            raise AssertionError(op)
        assert before == d
    report = {}
    solutions = {}
    for solver in ["native", "nedo", "nedo-compact"]:
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "model"
            t = time.perf_counter()
            export = assembly.export(state, dst, 64, solver=solver)
            elapsed = time.perf_counter() - t
            frame = json.loads((dst / "frame.json").read_bytes())
            assert frame["solver"] == solver and frame["ticks"] == 64
            assert frame["checksum"] == packet["source"]
            assert production.measure(
                (dst / "pattern.zip").read_bytes(), state["document"]
            ) == production.measure((folder / "cloth.zip").read_bytes(), state["document"])
            assert (dst / "step.bin").exists() == (solver == "native")
            rows = np.array(frame["nodes"])
            expected = np.fromfile(folder / (solver + ".bin"), dtype="<f8").reshape(-1, 8)
            assert np.max(abs(expected - rows)) < 1e-6
            assert mesh == immutable and np.array_equal(rows[pins], start[pins])
            assert (rows[~pins, 1] - start[~pins, 1]).mean() > 1
            s = export["simulation"]["strain"][part["id"]]
            actual = json.loads((folder / (solver + ".json")).read_bytes())
            assert all(abs(s[k] - v) < 1e-6 for k, v in actual.items())
            solutions[solver] = rows[:, :3]
            report[solver] = dict(s, seconds=round(elapsed, 4), depth_mm=float(np.ptp(rows[:, 2])))
            print(solver, report[solver], flush=True)
    for k in ["nedo", "nedo-compact"]:
        assert np.linalg.norm(solutions[k] - solutions["native"]) > 1
    print(
        "compact vs full RMS position mm",
        np.sqrt(np.mean(np.sum((solutions["nedo"] - solutions["nedo-compact"]) ** 2, axis=1))),
    )
    for bad, mode in [
        (mesh, "continuous"),
        (dict(mesh, joins=[[1, 2]]), "off"),
        (dict(mesh, body={"faces": [[1, 2, 3]]}), "off"),
    ]:
        try:
            physics.step(bad, 8, mode, "nedo")
        except ValueError as e:
            assert "mankensiz" in str(e)
        else:
            raise AssertionError("unsupported state")
    return report


if __name__ == "__main__":
    known()
    for name in ["result", "back", "remix"]:
        packet = json.loads((root / "examples/assembly" / (name + ".json")).read_bytes())
        peak = inspect(packet)
        # Regression bound on the archived stitched front, not a physical limit.
        if name == "result":
            assert peak < 60
    if len(sys.argv) > 1:
        compare(Path(sys.argv[1]))
