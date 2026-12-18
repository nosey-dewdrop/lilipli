"""One little-endian f64 codec for Rust --step. Lengths in mm. Never modifies the mesh."""

from pathlib import Path
import subprocess
import numpy as np

ENGINE = Path(__file__).resolve().parent / "target/release/lilipli"
MODES = {"off": 0, "discrete": 1, "continuous": 2}


def matrix(data, n):
    a = np.asarray(data, dtype="<f8")
    if a.size == 0 and a.shape == (0,):
        return a.reshape(0, n)
    if a.ndim != 2 or a.shape[1] != n or not np.isfinite(a).all():
        raise ValueError("Ağ satırı geçersiz.")
    return a


def encode(mesh, ticks, mode):
    if mode not in MODES or type(ticks) != int or not 1 <= ticks <= 12:
        raise ValueError("Fizik adımı veya temas modu geçersiz.")
    nodes = matrix(mesh["nodes"], 8)
    links = matrix(mesh["links"], 4)
    profile = matrix(mesh.get("profile", []), 2)
    if len(profile) > 64:
        raise ValueError("Profil çok uzun.")
    body = mesh.get("body")
    if body or mode != "off":
        if len(profile):
            raise ValueError("Dönel gövdede üçgen teması desteklenmiyor.")
        body = body or {}
        vertices = matrix(body.get("vertices", []), 3)
        skin = matrix(body.get("faces", []), 3)
        cloth = [matrix(part["faces"], 3) + part["offset"] for part in mesh["parts"]]
        # Tag 65 replaces the legacy profile by a counted triangle payload.
        tag = 65
        tail = [[len(vertices), len(skin), sum(map(len, cloth)), MODES[mode]], vertices, skin, *cloth]
    else:
        tag, tail = len(profile), [profile]
    return (
        np.concatenate(
            [np.ravel(v) for v in [[len(nodes), len(links), tag, ticks], nodes, links, *tail]]
        )
        .astype("<f8")
        .tobytes()
    )


def step(mesh, ticks=8, mode="off"):
    if type(ticks) != int or not 1 <= ticks <= 10000:
        raise ValueError("1–10000 adım seçin.")
    frame = dict(mesh)
    while ticks:
        batch = min(ticks, 8)
        try:
            proc = subprocess.run(
                [ENGINE, "--step"], input=encode(frame, batch, mode), capture_output=True, timeout=10
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError("Rust çözücüsünü derleyin veya ağı küçültün.") from exc
        if proc.returncode or len(proc.stdout) != 64 * len(mesh["nodes"]):
            raise ValueError("Fizik çerçevesi geçersiz. " + proc.stderr.decode(errors="replace")[:90])
        frame["nodes"] = np.frombuffer(proc.stdout, dtype="<f8").reshape(-1, 8)
        ticks -= batch
    return frame["nodes"]
