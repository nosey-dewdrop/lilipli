"""One little-endian f64 codec for Rust --step. Lengths in mm. Never modifies the mesh."""

from pathlib import Path
import math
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
    if body or mode != "off" or (mesh.get("parts") and not len(profile)):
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


def step(mesh, ticks=8, mode="off", solver="native"):
    if solver != "native":
        import learned

        if solver not in learned.MODELS:
            raise ValueError("Bilinmeyen fizik motoru.")
    if type(ticks) != int or not 1 <= ticks <= 10000:
        raise ValueError("1–10000 adım seçin.")
    frame = dict(mesh)
    while ticks:
        batch = min(ticks, 8)
        if solver != "native":
            frame["nodes"] = learned.batch(frame, batch, mode, solver)
            ticks -= batch
            continue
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


def measure(parts, xyz):
    """Read an entire live frame in panel order. Collapse takes precedence over extension."""
    from dressform import strain

    pos = matrix(xyz, 3)
    if not 0 < len(pos) <= 12000 or not isinstance(parts, list):
        raise ValueError("Ölçülecek kumaş yok.")
    values = {}
    start = 0
    for part in parts:
        name = part["id"]
        if not isinstance(name, str) or not name or name in values or part["offset"] != start:
            raise ValueError("Parça sırası veya kimliği uyuşmuyor.")
        end = start + len(part["xy"])
        values[name] = strain(part, pos[start:end])
        start = end
    if start != len(pos):
        raise ValueError("Gerinim noktaları montajla uyuşmuyor.")

    def peak(key):
        v = values[key]
        return math.inf if v.get("collapsed") else max(abs(v["warp_pct"]), abs(v["weft_pct"]))

    return dict(strain=values, peak=max(values, key=peak))


def samples(mesh, pair):
    """Compile material coordinates once, independent of the frame or renderer.
    Each sample is [left index, right index, interpolation fraction]."""
    key = pair["id"]
    if key in mesh["bindings"]:
        return [[[i, i, 0] for i in col] for col in zip(*mesh["bindings"][key])]
    count = pair["samples"]
    if type(count) != int or not 2 <= count <= 12000:
        raise ValueError("Örnek sayısı geçersiz.")

    def side(ref):
        pid, edge, x, y = ref
        part = next((p for p in mesh["parts"] if p["id"] == pid), None)
        if part is None or edge not in part["edges"]:
            raise ValueError("Ölçülecek kenar bulunamadı.")
        ix = np.asarray(part["edges"][edge], dtype=int)
        xy = np.asarray(part["xy"])[ix]
        distances = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
        along = np.linspace(x, y, count) * distances[-1]
        k = np.clip(np.searchsorted(distances, along, side="right") - 1, 0, len(ix) - 2)
        t = (along - distances[k]) / (distances[k + 1] - distances[k])
        return [
            [int(ix[i] + part["offset"]), int(ix[i + 1] + part["offset"]), float(w)]
            for i, w in zip(k, t)
        ]

    return [side(pair["a"]), side(pair["b"])]


def gap_mm(mesh, frame, pair):
    """Mean distance between corresponding material samples, including an open seam."""
    refs = samples(mesh, pair)
    if not refs:
        return None
    a, b = (np.asarray([frame[i, :3] * (1 - w) + frame[j, :3] * w for i, j, w in side]) for side in refs)
    return float(np.mean(np.linalg.norm(a - b, axis=1)))


def wasm_key():
    import hashlib

    digest = hashlib.sha256()
    for path in sorted((ENGINE.parents[2] / "src").glob("*.rs")):
        digest.update(path.read_bytes())
    return digest.hexdigest()


WASM = ENGINE.parent / "step.wasm"


def wasm_available():
    return (
        WASM.is_file()
        and WASM.with_suffix(".source").is_file()
        and WASM.with_suffix(".source").read_text() == wasm_key()
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Build the optional WebAssembly solver")
    parser.add_argument("--sysroot", type=Path, help="Alternate wasm32 standard library root")
    args = parser.parse_args()
    cmd = [
        "rustc",
        "--edition=2024",
        "--target",
        "wasm32-unknown-unknown",
        "--crate-type",
        "cdylib",
        "-O",
    ]
    if args.sysroot:
        host = subprocess.check_output(["rustc", "--print", "sysroot"], text=True).strip()
        triple = next(
            s[6:]
            for s in subprocess.check_output(["rustc", "-vV"], text=True).splitlines()
            if s.startswith("host: ")
        )
        cmd += ["--sysroot", str(args.sysroot), "-C", f"linker={host}/lib/rustlib/{triple}/bin/rust-lld"]
    WASM.parent.mkdir(exist_ok=True, parents=True)
    tag = wasm_key()
    subprocess.run([*cmd, str(ENGINE.parents[2] / "src/lib.rs"), "-o", WASM], check=True)
    WASM.with_suffix(".source").write_text(tag)
    print("WASM", WASM.stat().st_size, "bytes")
