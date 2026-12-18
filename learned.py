"""Optional NeDO CPU solver. One independent panel, mm Verlet rows in and out."""

import json
import math
from pathlib import Path
import subprocess
import numpy as np

ENGINE = Path(__file__).resolve().parent / "sdk/nedo/target/release/lilipli-nedo"
MODELS = ("nedo", "nedo-compact")
SCALE = np.array([0.001, -0.001, 0.001])


def batch(mesh, ticks, mode, solver):
    from physics import matrix

    if solver not in MODELS or type(ticks) != int or not 1 <= ticks <= 8:
        raise ValueError("invalid nedo model or step count.")
    if not ENGINE.is_file():
        raise ValueError("nedo cpu unavailable.")
    if (
        mode != "off"
        or len(mesh["parts"]) != 1
        or mesh["joins"]
        or mesh["bindings"]
        or mesh.get("body")
        or mesh.get("profile")
    ):
        raise ValueError("for nedo, use a single unsewn panel without a form and turn off self-contact.")
    part = mesh["parts"][0]
    nodes = matrix(mesh["nodes"], 8)
    rest = matrix(part["xy"], 2)
    faces = matrix(part["faces"], 3)
    if (
        len(rest) != len(nodes)
        or not 3 <= len(rest) <= 1500
        or not 1 <= len(faces) <= 3000
        or part["offset"] != 0
        or part["darts"]
        or not 30 <= part["mass"] <= 900
        or not 1 <= part["stretch"] <= 100
        or not 0 <= part["bend"] <= 100
        or (nodes[:, 6] < 0).any()
        or (faces < 0).any()
        or (faces >= len(rest)).any()
        or (faces % 1).any()
    ):
        raise ValueError("nedo needs a valid mesh without darts and at most 1500 nodes.")
    # Centering in f64 preserves sub-mm detail when the panel is far from the origin.
    center = nodes[:, :3].mean(axis=0)
    pinned = nodes[:, 6] == 0
    data = dict(
        rest=(np.column_stack((rest - rest.mean(axis=0), np.zeros(len(rest)))) * SCALE).tolist(),
        faces=faces.astype(int).tolist(),
        positions=((nodes[:, :3] - center) * SCALE).tolist(),
        velocities=((nodes[:, :3] - nodes[:, 3:6]) * SCALE * 240).tolist(),
        pinned=pinned.tolist(),
        density=part["mass"] / 1000,
        stretch=part["stretch"],
        bend=part["bend"],
        damping=-240 * math.log(1 - 2.6 / part["mass"]),
        ticks=ticks,
        compact=solver == "nedo-compact",
    )
    try:
        proc = subprocess.run(
            [ENGINE], input=json.dumps(data, allow_nan=False).encode(), capture_output=True, timeout=10
        )
        if proc.returncode:
            raise ValueError("nedo could not solve this mesh. " + proc.stderr.decode(errors="replace")[:92])
        xyz, velocity, residual = json.loads(proc.stdout)
        pos, v = matrix(xyz, 3), matrix(velocity, 3)
        if pos.shape != nodes[:, :3].shape or v.shape != pos.shape or not math.isfinite(residual):
            raise ValueError("invalid nedo output.")
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError("nedo failed. reduce the mesh size.") from e
    result = nodes.copy()
    result[:, :3] = pos / SCALE + center
    result[:, 3:6] = result[:, :3] - v / SCALE / 240
    result[pinned] = nodes[pinned]
    return result
