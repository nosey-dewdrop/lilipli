"""One real 1/240 s Rust step, crossing the centre of a stationary patch."""

import sys, statistics, time, json
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import physics


def scene(edge, speed, shift=0, sewn=False):
    a, b = (
        ([[-22, 0], [22, 0], [22, -4]], [[0, -22], [0, 22], [4, 22]])
        if edge
        else ([[-23, -18], [23, -18], [0, 21]], [[0, 0], [4, 0], [0, 4]])
    )
    start = 8 if speed > 1 else 2.4
    rows = [[x, y, 0, x, y, 0, 0, 1] for x, y in a] + [
        [x + shift, y, start, x + shift, y, start + speed, 1, 1] for x, y in b
    ]
    links = [[i, j, 0, 0] for i in range(3) for j in range(3, 6)] if sewn else []
    return dict(nodes=rows, parts=[dict(offset=0, faces=[[0, 1, 2], [3, 4, 5]])], links=links)


def measure(frame, edge):
    # Signed height at the projected test point or intersection of the first two edges.
    if not edge:
        return frame[3, 2]
    a, b = frame[3:5, :3]
    assert a[1] < 0 < b[1]
    return a[2] + (b[2] - a[2]) * a[1] / (a[1] - b[1])


def swept_gap(m, r):
    # Independent sampling of both triangles, including every projected edge
    # pair. For these rigid translations a crossing is also known analytically.
    a = np.asarray(m["nodes"], float)[:, :3]
    b = r[:, :3]
    grid = 4096
    q = a[None, :, :] + np.linspace(0, 1, grid + 1)[:, None, None] * (b - a)
    speeds = np.linalg.norm(b - a, axis=1)
    error = (speeds[:3].max() + speeds[3:].max()) / (2 * grid)

    def dot(u, v):
        return np.sum(u * v, axis=1)

    def distances(u, v, r, face):
        aa, ab, bb, ac, bc = dot(u, u), dot(u, v), dot(v, v), dot(u, r), dot(v, r)
        den = aa * bb - ab * ab
        s = (bb * ac - ab * bc) / np.maximum(den, 1e-12)
        t = (aa * bc - ab * ac) / np.maximum(den, 1e-12)
        inside = (den > 1e-12) & (s >= 0) & (t >= 0) & ((s + t <= 1) if face else ((s <= 1) & (t <= 1)))
        x = r - s[:, None] * u - t[:, None] * v
        return np.min(np.where(inside, dot(x, x), np.inf))

    best = np.inf
    for i in [0, 3]:
        x, y, z = q[:, i : i + 3].transpose(1, 0, 2)
        for j in range(3):
            p = q[:, 3 - i + j]
            best = min(best, distances(y - x, z - x, p - x, True))
            for k in range(3):
                start = q[:, i + k]
                u = q[:, i + (k + 1) % 3] - start
                r = p - start
                d = r - np.clip(dot(u, r) / dot(u, u), 0, 1)[:, None] * u
                best = min(best, dot(d, d).min())
                if not i:
                    best = min(best, distances(u, p - q[:, 3 + (j + 1) % 3], r, False))
    return float(np.sqrt(best)), float(error)


def benchmark(m, edge, mode):
    times = []
    for i in range(11):
        start = time.perf_counter()
        r = physics.step(m, 1, mode)
        times.append((time.perf_counter() - start) * 1000)
    z = measure(r, edge)
    gap, bound = swept_gap(m, r)
    return dict(
        crossings=int(z < 0),
        signed_mm=float(z),
        min_gap_mm=gap,
        sampling_bound_mm=bound,
        median_ms=statistics.median(times),
    )


if __name__ == "__main__":
    tests = {}
    for edge in [False, True]:
        for label, speed, shift, sewn in [
            ("fast", 16, 0, False),
            ("slow", 0.8, 0, False),
            ("clear", 16, 80, False),
            ("neighbor", 16, 0, True),
        ]:
            m = scene(edge, speed, shift, sewn)
            name = ("EE" if edge else "VF") + "-" + label
            t = tests[name] = {mode: benchmark(m, edge, mode) for mode in list(physics.MODES)[1:]}
            if "--ipc" in sys.argv and label == "fast":
                import ipctk

                ids = [3, 4, 0, 1] if edge else [3, 0, 1, 2]
                for mode in t:
                    f = physics.step(m, 1, mode)
                    a = np.asarray(m["nodes"], float)[ids, :3].copy()
                    b = f[ids, :3].copy()
                    for method in (ipctk.AdditiveCCD, ipctk.TightInclusionCCD):
                        c = method()
                        hit, toi = (c.edge_edge_ccd if edge else c.point_triangle_ccd)(*a, *b, 0.0)
                        assert hit == (mode == "discrete")
                        t[mode][method.__name__] = dict(hit=hit, toi_bound=toi if hit else None)
            if shift or sewn:
                for v in t.values():
                    v.pop("crossings")
            if "continuous" in t:
                a, b = t.values()
                if shift or sewn:
                    assert abs(a["signed_mm"] - b["signed_mm"]) < 1e-8
                else:
                    if label == "fast":
                        assert a["crossings"] == 1
                    assert b["min_gap_mm"] >= 1.99, (name, t)
    print(json.dumps(tests, indent=2))
