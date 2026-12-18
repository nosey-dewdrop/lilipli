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


def folded():
    # One U-shaped sheet, 4x3 points per leaf and a narrow return.
    xs = [0, 10, 20, 30, 30, 20, 10, 0]
    v = [[x, y, 8.0 * int(i >= 4)] for i, x in enumerate(xs) for y in (0, 10, 20)]
    faces = []
    for i in range(len(xs) - 1):
        for j in (0, 1):
            k = i * 3 + j
            faces.extend([[k, k + 3, k + 4], [k, k + 4, k + 1]])
    edges = {tuple(sorted([f[k], f[k - 1]])) for f in faces for k in range(3)}
    rows = [[*p, *p, int(k >= 12), 1] for k, p in enumerate(v)]
    for row in rows[12:]:
        row[5] += 16
    return dict(
        nodes=rows,
        parts=[dict(offset=0, faces=faces)],
        links=[[i, j, float(np.linalg.norm(np.subtract(v[i], v[j]))), 0.8] for i, j in sorted(edges)],
    )


def moving_layers():
    data = {}
    for mode in ("discrete", "continuous"):
        sheet = folded()
        measured = []
        for _ in range(11):
            a = time.perf_counter()
            frame = physics.step(sheet, 1, mode)
            measured.append(1000 * (time.perf_counter() - a))
        # Witness strictly above the fixed lower sheet, 10 mm in from the return.
        probe = frame[-5]
        assert 0 < probe[0] < 30 and 0 < probe[1] < 20
        assert (probe[2] < 0) == (mode == "discrete")
        # Simulate the held (kinematic) triangle moving from +8 to -8 in a tick.
        m = scene(False, 16)
        for i, row in enumerate(m["nodes"]):
            row[6] = int(i < 3)
            if i >= 3:
                row[5] = 8
                row[2] = -8
        pulled = physics.step(m, 1, mode)
        assert np.all(pulled[3:, 2] == -8)
        tri = pulled[:3, :3]
        weights = np.linalg.solve(np.column_stack([tri[:, :2], np.ones(3)]).T, [0, 0, 1])
        assert min(weights) > 0
        clearance = -8 - float(weights @ tri[:, 2])
        assert (clearance < 0) == (mode == "discrete")
        # A real seam constraint joins two material edges. Contact must not pry it open.
        m = scene(False, 0)
        m["links"] = [[0, 3, 0, 1], [1, 4, 0, 1]]
        tied = physics.step(m, 8, mode)
        assert np.linalg.norm(tied[:2, :3] - tied[3:5, :3]) < 1e-6
        data[mode] = dict(
            fold_probe_mm=float(probe[2]),
            pull_probe_mm=clearance,
            median_ms=statistics.median(measured),
            free_lip_mm=frame[-3:, 2].tolist(),
        )
    return data


def chart(results):
    """The measured end points of a single tick, at the same scale."""
    rows = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="650" viewBox="0 0 1080 650">',
        '<rect width="1080" height="650" fill="#faf8f3"/>',
        '<g font-family="Helvetica,Arial,sans-serif" fill="#153d38">',
    ]

    def label(x, y, t, size=18, bold=400):
        rows.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{bold}">{t}</text>')

    label(44, 55, "Lilipli   /   Bir fizik adımında hızlı katlama", 34, 700)
    label(
        44,
        90,
        "1/240 s   ·   Başlangıç +8 mm   ·   Hareket 16 mm   ·   Yeşil çizgi sabit kumaşın düzlemi",
    )
    for j, key in enumerate(["VF-fast", "EE-fast"]):
        x = 45 + j * 512
        label(x, 152, "Köşe – üçgen" if j == 0 else "Kenar – kenar", 24, 700)
        rows.append(f'<path d="M{x} 302h452" stroke="#148577" stroke-width="3"/>')
        for k, mode in enumerate(("discrete", "continuous")):
            data = results[key][mode]
            u = x + 80 + 215 * k
            end = 302 - 12 * data["signed_mm"]
            c = "#ab472f" if k == 0 else "#007565"
            label(u - 45, 188, "Ayrık" if k == 0 else "Sürekli", 20)
            rows.append(
                f'<path d="M{u - 43} 206 L{u + 50} {end}" stroke="{c}" stroke-width="4"/><circle cx="{u - 43}" cy="206" r="6" fill="{c}"/><circle cx="{u + 50}" cy="{end}" r="7" fill="{c}"/>'
            )
            label(u + 60, end + 5, f"{data['signed_mm']:+.2f}")
            label(u - 53, 447, f"Geçiş  {data['crossings']}", 20, 700)
            label(u - 53, 477, f"Min. {data['min_gap_mm']:.3f} mm")
            label(u - 53, 506, f"{data['median_ms']:.3f} ms")
    label(
        44,
        562,
        "Noktalar izlenen konumun başlangıç ve bitiş yüksekliğini gösterir. Çizgiler iki ölçümü birleştirir.",
        17,
    )
    label(
        44,
        592,
        "Minimum aralık iki üçgen arasında 4.097 anda ölçüldü. Örnekleme belirsizliği en çok 0,002 mm.",
        17,
    )
    label(
        44, 622, "Süre 11 çağrının medyanıdır. Python veri aktarımı ve Rust süreç açılışı dahildir.", 17
    )
    return "".join(rows) + "</g></svg>"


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
    tests["moving"] = moving_layers()
    if "--svg" in sys.argv:
        with open(sys.argv[sys.argv.index("--svg") + 1], "x", encoding="utf-8") as f:
            f.write(chart(tests))
    print(json.dumps(tests, indent=2))
