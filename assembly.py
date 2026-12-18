"""Replay a local editable design. The CLI and editor share workshop.operate and physics.step."""

import argparse, hashlib, json, sys, tempfile
from pathlib import Path
import design, workshop, physics, production


def replay(packet, journal=None):
    if not isinstance(packet, dict) or packet.get("format") != "lilipli-workshop-2":
        raise ValueError("Atölye belgesi seçin.")
    d = design.unpack(packet)
    batch = journal if journal is not None else {"source": packet["source"], "operations": []}
    if (
        not isinstance(batch, dict)
        or batch.get("source") != packet["source"]
        or not isinstance(batch.get("operations"), list)
    ):
        raise ValueError("İşlemler başka sürüme ait.")
    result = workshop.operate(d)
    events = []
    for i, op in enumerate(batch["operations"], 1):
        try:
            if not isinstance(op, dict):
                raise ValueError("İşlem geçersiz.")
            result = workshop.operate(wire(result["design"]), op)
            if result.get("proposal"):
                raise ValueError("Açınım sapması yüksek. Alanı düzeltin.")
            events.append(
                dict(
                    kind=op["kind"], bindings={s: len(a) for s, a in result["mesh"]["bindings"].items()}
                )
            )
        except ValueError as exc:
            raise ValueError(f"{i}. işlem · {exc}") from exc
    parent = dict(packet, checksum=packet["source"])
    if events:
        # Use the same portable numeric representation as the browser JSON save.
        data = design.revision(wire(result["design"]), parent)
        target = batch.get("version", packet["version"] + 1)
        if type(target) != int or target <= packet["version"]:
            raise ValueError("Hedef sürüm geçersiz.")
        doc = design.seal(data, target, packet["version"])
        if "checksum" in batch and doc["checksum"] != batch["checksum"]:
            raise ValueError("Tekrar edilen belge hedef sürümden farklı.")
        packet = design.workshop_packet(doc, packet["remix"])
    else:
        doc = dict(schema=2, design=d, version=packet["version"], checksum=packet["source"])
    return dict(document=doc, packet=packet, mesh=workshop.mesh(doc["design"]), events=events)


def wire(x):
    if isinstance(x, dict):
        return {k: wire(v) for k, v in x.items()}
    if isinstance(x, list):
        return [wire(v) for v in x]
    if type(x) == float and x.is_integer() and abs(x) < 2**53:
        return int(x)
    return x


def inspect(state):
    doc, m = state["document"], state["mesh"]
    return dict(
        version=doc["version"],
        checksum=doc["checksum"],
        unit="mm",
        pieces=[
            dict(
                id=p["id"],
                measurement=m["measurements"][p["id"]],
                edges_mm={k: l.length for k, l in workshop.paths(p).items()},
            )
            for p in doc["design"]["panels"]
        ],
        seams=[
            dict(s, lengths_mm=a, delta_mm=abs(a[0] - a[1]), links=m["bindings"][s["id"]])
            for s, a in zip(doc["design"]["seams"], m["lengths"])
        ],
        issues=m["issues"],
        decisions=m["decisions"],
        events=state["events"],
    )


def export(state, dest, ticks=8, mode="off", solver="native"):
    m = state["mesh"]
    metrics = inspect(state)
    if m["issues"]:
        raise ValueError(
            json.dumps(dict(issues=m["issues"], decisions=m["decisions"]), ensure_ascii=False)
        )
    if dest.exists():
        raise ValueError("Yeni bir çıktı klasörü seçin.")
    positions = physics.step(m, ticks, mode, solver)
    from dressform import strain

    metrics["simulation"] = dict(
        solver=solver,
        ticks=ticks,
        contact=mode,
        strain={
            p["id"]: strain(p, positions[p["offset"] : p["offset"] + len(p["xy"]), :3])
            for p in m["parts"]
        },
    )
    for pair in metrics["seams"]:
        pair["gap_mm"] = physics.gap_mm(m, positions, pair)
    blob = production.package(state["document"])
    production.measure(blob, state["document"])
    initial = physics.encode(m, min(8, ticks), mode) if solver == "native" else None
    frame = dict(
        solver=solver,
        initial=dict(sha256=hashlib.sha256(initial).hexdigest(), ticks=min(8, ticks), bytes=len(initial))
        if initial
        else None,
        version=metrics["version"],
        checksum=metrics["checksum"],
        nodes=positions.tolist(),
        parts=m["parts"],
        ticks=ticks,
        contact=mode,
        unit="mm",
    )
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp) / "result"
        folder.mkdir()
        for name, value in [("design", state["packet"]), ("metrics", metrics), ("frame", frame)]:
            (folder / (name + ".json")).write_text(
                json.dumps(value, ensure_ascii=False, allow_nan=False)
            )
        (folder / "pattern.zip").write_bytes(blob)
        if initial:
            (folder / "step.bin").write_bytes(initial)
        folder.rename(dest)
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", type=Path)
    parser.add_argument("--ops", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--steps", type=int, default=8)
    parser.add_argument("--contact", choices=physics.MODES, default="off")
    from learned import MODELS

    parser.add_argument("--solver", choices=("native", *MODELS), default="native")
    args = parser.parse_args()
    if args.solver != "native" and not args.out:
        parser.error("Simülasyon için --out gerekli.")
    try:
        state = replay(
            json.loads(args.design.read_bytes()), json.loads(args.ops.read_bytes()) if args.ops else None
        )
        report = (
            export(state, args.out, args.steps, args.contact, args.solver)
            if args.out
            else inspect(state)
        )
        print(json.dumps(report, ensure_ascii=False, allow_nan=False))
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
