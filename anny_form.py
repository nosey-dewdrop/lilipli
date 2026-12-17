"""Optional offline generator. No model import on the workshop path.

Anny 0.6.2, stock Anny topology, neutral MPFB2 shape, no SMPL assets.
Fit a dress form by radial intersections at a fixed stack of torso sections.
Keep the first skin crossing, trim the upper arms and smooth the armhole.
Only radii in mm are needed to reconstruct the measured form.
"""

from pathlib import Path
import math, json, sys, time
import numpy as np
from dressform import N, SECTIONS


def measure(v, faces):
    tri = v[faces]
    # Anny metres X lateral, -Y anterior, Z up.
    theta = np.arange(N) * 2 * math.pi / N
    rays = np.stack([np.sin(theta), -np.cos(theta)], axis=1)
    radii = []
    for y, *_ in SECTIONS:
        h = 534 - y * 0.74
        t = tri[(tri[:, :, 2].min(axis=1) < h) & (tri[:, :, 2].max(axis=1) >= h)]
        a = t.reshape(-1, 3)
        b = np.roll(t, -1, axis=1).reshape(-1, 3)
        mask = (a[:, 2] < h) != (b[:, 2] < h)
        a, b = a[mask], b[mask]
        q = a[:, :2] + (b[:, :2] - a[:, :2]) * ((h - a[:, 2]) / (b[:, 2] - a[:, 2]))[:, None]
        q = q.reshape(-1, 2, 2)
        q[:, :, 1] += np.interp(h, [-130, 0, 200, 300, 450, 535], [0, 10, 35, 30, 0, 0])
        layer = []
        for ray in rays:
            cross = q @ np.array([-ray[1], ray[0]])
            i, j = cross.T
            hit = (i < 0) != (j < 0)
            alpha = i[hit] / (i[hit] - j[hit])
            a, b = q[hit, 0] @ ray, q[hit, 1] @ ray
            hits = a + (b - a) * alpha
            radius = min(hits[hits > 0])
            cap = np.interp(h, [270, 345, 430, 480, 535], [170, 145, 185, 158, 58])
            layer.append(min(radius, cap / max(abs(ray[0]), 0.001)))
        radii.append(layer)
    r = np.array(radii)
    for _ in range(2):
        r[1:-1] = 0.5 * r[1:-1] + 0.25 * (r[2:] + r[:-2])
    if not (30 < r.min() and r.max() < 220):
        raise ValueError("Unexpected torso scale")
    return r.round(3).tolist()


def generate():
    import anny, torch

    torch.set_num_threads(3)
    start = time.perf_counter()
    model = anny.Anny().to(dtype=torch.float32)
    t = time.perf_counter()
    with torch.no_grad():
        result = model(
            phenotype_kwargs={key: 0.5 for key in model.phenotype_labels},
            pose_parameters=torch.eye(4)[None, None].repeat(1, model.bone_count, 1, 1),
        )
    v = result["vertices"][0].numpy() * 1000
    f = np.asarray(model.faces)
    assert v.shape == (13718, 3) and f.shape == (27420, 3)
    end = time.perf_counter()
    data = measure(v, f)
    print("s · model, forward, conversion", t - start, end - t, time.perf_counter() - end)
    return data


if __name__ == "__main__":
    data = generate()
    with Path(sys.argv[1]).open("x") as out:
        json.dump(data, out, separators=(",", ":"))
        out.write("\n")
