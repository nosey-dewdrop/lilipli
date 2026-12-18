"""Lilipli tailor form 1. Original procedural geometry, mm, world Y points down.

The chart is a periodic index into the piecewise-linear surface. Its coordinates
are never treated as pattern lengths. Keep the vertex order stable for archives.
"""

import math
from functools import lru_cache
import numpy as np
from shapely import Polygon, Point

VERSION = "tailor-1"
MEASURED = "anny-1"
N = 48
STEP = 20
PERIOD = N * STEP
# height, half breadth, front depth, back depth, shoulder rise toward side,
# depth-axis translation. Neck, clavicle, armhole, bust, lumbar, hip.
SECTIONS = [
    (4, 55, 48, 50, 0, -12),
    (28, 56, 50, 51, 0, -12),
    (51, 61, 57, 55, 0, -11),
    (67, 86, 67, 62, -4, -9),
    (80, 117, 77, 70, -8, -7),
    (94, 148, 86, 77, -13, -5),
    (109, 174, 94, 83, -16, -3),
    (124, 189, 100, 89, -18, -2),
    (143, 193, 106, 94, -16, -1),
    (162, 187, 110, 99, -12, 0),
    (183, 176, 112, 103, -7, 0),
    (202, 168, 114, 106, -3, 0),
    (222, 163, 116, 107, 0, 0),
    (242, 160, 118, 107, 0, 0),
    (262, 158, 117, 105, 0, 0),
    (282, 155, 113, 102, 0, 0),
    (302, 151, 108, 99, 0, 0),
    (324, 147, 106, 96, 0, 0),
    (349, 140, 105, 93, 0, 1),
    (375, 134, 103, 91, 0, 1),
    (400, 129, 100, 89, 0, 1),
    (422, 126, 98, 88, 0, 1),
    (442, 127, 99, 89, 0, 2),
    (464, 132, 103, 94, 0, 3),
    (487, 140, 109, 101, 0, 4),
    (510, 150, 115, 112, 0, 4),
    (535, 161, 119, 124, 0, 3),
    (560, 170, 121, 132, 0, 0),
    (585, 177, 122, 138, 0, -1),
    (610, 181, 122, 140, 0, -2),
    (635, 183, 120, 139, 0, -2),
    (660, 182, 117, 135, 0, -1),
    (690, 180, 115, 129, 0, 0),
    (720, 177, 113, 124, 0, 0),
    (750, 174, 111, 119, 0, 0),
    (780, 171, 109, 115, 0, 0),
]
HEIGHT = (len(SECTIONS) - 1) * STEP


@lru_cache(maxsize=3)
def form(size, version=VERSION):
    if version not in (VERSION, MEASURED):
        raise ValueError("unknown dress form.")
    if version == MEASURED:
        from pathlib import Path
        import json

        radial = json.loads(Path(__file__).with_name("anny-1.json").read_bytes())
    vertices = []
    for row, (y, width, front, back, dy, shift) in enumerate(SECTIONS):
        for i in range(N):
            t = 2 * math.pi * i / N
            s, c = math.sin(t), math.cos(t)
            if version == MEASURED:
                r = radial[row][i]
                centre = np.interp(534 - y * 0.74, [-130, 0, 200, 300, 450, 535], [0, 10, 35, 30, 0, 0])
                vertices.append([r * s, y * 0.74, r * c + centre])
                continue
            x = width * s
            # Twin bust and scapular pads. A recessed centre back and different
            # anterior/posterior slopes keep even the horizontal sections distinct.
            pad = math.exp(-(((abs(x) - 78) / 53) ** 2) - ((y - 239) / 57) ** 2)
            blade = math.exp(-(((abs(x) - 86) / 62) ** 2) - ((y - 177) / 88) ** 2)
            z = shift + c * (
                (front + 40 * pad) if c >= 0 else (back + 12 * blade - 6 * math.exp(-((x / 28) ** 2)))
            )
            vertices.append([x * size, y + dy * s * s, z * size])
    faces = []
    for j in range(len(SECTIONS) - 1):
        for i in range(N):
            a = j * N + i
            b = j * N + (i + 1) % N
            faces.extend([[a, b, b + N], [a, b + N, a + N]])
    # Caps close the collision volume, but are not drafting surfaces.
    end = len(vertices)
    vertices.extend([[0, vertices[0][1], -12 * size], [0, vertices[-1][1], 0]])
    for i in range(N):
        k = (i + 1) % N
        faces.extend([[end, k, i], [end + 1, end - N + i, end - N + k]])
    vertices = np.array(vertices)
    faces = np.array(faces)
    tri = vertices[faces]
    normals = np.zeros_like(vertices)
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    for k in range(3):
        np.add.at(normals, faces[:, k], fn)
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    return dict(
        version=version,
        cols=N,
        step=STEP,
        rows=len(SECTIONS),
        vertices=np.round(vertices, 8).tolist(),
        faces=faces.tolist(),
        normals=np.round(normals, 8).tolist(),
    )


def anchor(q):
    x, y = q
    if not 0 <= y <= HEIGHT:
        raise ValueError("point outside the drawing area on the form.")
    i, j = math.floor(x / STEP), min(HEIGHT // STEP - 1, math.floor(y / STEP))
    a, b = x / STEP - i, y / STEP - j
    f = 2 * (j * N + i % N)
    return [f, 1 - a, a - b, b] if a >= b else [f + 1, 1 - b, a, b - a]


def sample(body, q, offset=0):
    f, *w = anchor(q)
    ids = body["faces"][f]
    return [
        sum(t * (body["vertices"][i][k] + offset * body["normals"][i][k]) for t, i in zip(w, ids))
        for k in range(3)
    ]


def crossings(a, b):
    # All grid lines and triangle diagonals crossed by a chart segment.
    times = {0.0, 1.0}
    for lo, hi in zip([*a, a[0] - a[1]], [*b, b[0] - b[1]]):
        for k in range(math.floor(min(lo, hi) / STEP) + 1, math.ceil(max(lo, hi) / STEP)):
            t = (k * STEP - lo) / (hi - lo)
            if 1e-8 < t < 1 - 1e-8:
                times.add(round(t, 10))
    return [[u + (v - u) * t for u, v in zip(a, b)] for t in sorted(times)]


def patch(body, points):
    """Clip the integration domain to the selected polygon. Use the complete
    basis functions in partially cut triangles to avoid skinny boundary cells."""
    shape = Polygon(points)
    x, y, u, v = shape.bounds
    if not shape.is_valid or shape.area < 5 or u - x >= PERIOD or y < 0 or v > HEIGHT:
        raise ValueError("region overlaps itself, is too small or extends beyond the form.")
    cells = []
    ids = {}
    fraction = []
    centres = []
    for j in range(math.floor(y / STEP), math.ceil(v / STEP)):
        for i in range(math.floor(x / STEP), math.ceil(u / STEP)):
            for idx in (((0, 0), (1, 0), (1, 1)), ((0, 0), (1, 1), (0, 1))):
                tri = [((i + h) * STEP, (j + k) * STEP) for h, k in idx]
                piece = shape.intersection(Polygon(tri))
                if piece.area < 1e-8:
                    continue
                cells.append([ids.setdefault(q, len(ids)) for q in tri])
                fraction.append(piece.area * 2 / STEP**2)
                centres.append(list(piece.representative_point().coords[0]))
    if not cells or len(ids) > 1300:
        raise ValueError("split the region into smaller areas.")
    xyz = np.array([sample(body, q) for q in ids])
    return np.array(list(ids), float), xyz, np.array(cells), np.array(fraction), centres


@lru_cache(maxsize=1)
def has_igl():
    from importlib.metadata import version, PackageNotFoundError

    try:
        return version("libigl") == "2.6.3" and version("scipy") == "1.18.1"
    except PackageNotFoundError:
        return False


def metric_frame(uv, xyz, faces, weights):
    t = xyz[faces]
    a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    x = np.linalg.norm(a, axis=1)
    y = (a * b).sum(axis=1) / x
    h = np.linalg.norm(np.cross(a, b), axis=1) / x
    if not np.all(np.isfinite(h)) or min(h) < 1e-7:
        raise ValueError("invalid surface triangle.")
    area = x * h * weights / 2
    basis = np.zeros((len(faces), 2, 3))
    basis[:, 0, 1] = 1 / x
    basis[:, 1, 1] = -y / (x * h)
    basis[:, 1, 2] = 1 / h
    basis[:, :, 0] = -basis[:, :, 1:].sum(axis=2)
    # Express both derivative rows in the chart's increasing-U tangent frame.
    du = np.einsum("tij,tj->ti", basis, uv[faces, 1])
    du /= np.linalg.norm(du, axis=1)[:, None]
    axes = np.stack([np.column_stack([du[:, 1], -du[:, 0]]), du], axis=1)
    basis = axes @ basis
    return basis, area


def solve(uv, xyz, faces, weights, method="arap"):
    """Free-boundary local/global isometric fit. Each triangle has a metric
    frame in mm. Fit gradients to proper rotations with one fixed translation."""
    basis, area = metric_frame(uv, xyz, faces, weights)
    if method == "lscm":
        if not has_igl():
            raise ValueError("lscm requires libigl 2.6.3 and scipy 1.18.1.")
        try:
            import igl
        except ImportError as exc:
            raise ValueError("could not load libigl. select arap.") from exc
        B = igl.boundary_loop(faces)
        if len(B) < 3:
            raise ValueError("lscm requires an open boundary.")
        anchors = B[[0, len(B) // 2]]
        candidate, _ = igl.lscm(xyz, faces, anchors, uv[anchors])
        # LSCM is defined only up to similarity. Match area and orient to chart.
        u, _, vt = np.linalg.svd((candidate - candidate.mean(0)).T @ (uv - uv.mean(0)))
        candidate = candidate @ (u @ vt)
        det = np.linalg.det(basis @ candidate[faces])
        if not np.isfinite(det).all() or det.min() <= 0:
            raise ValueError("lscm folded over. split the region or select arap.")
        candidate *= np.sqrt(area.sum() / (area @ det))
        return candidate, basis, area
    if method != "arap":
        raise ValueError("invalid flattening method.")
    return relax(uv - uv[0], faces, basis, area, 1), basis, area


def relax(flat, faces, basis, area, fixed):
    weighted = basis.transpose(0, 2, 1) * area[:, None, None]
    stiffness = np.zeros((len(flat), len(flat)))
    np.add.at(stiffness, (faces[:, :, None], faces[:, None, :]), weighted @ basis)
    try:
        inverse = np.linalg.inv(stiffness[fixed:, fixed:])
    except np.linalg.LinAlgError:
        raise ValueError("disconnected map. split the region.") from None
    pins = stiffness[fixed:, :fixed] @ flat[:fixed]
    for _ in range(60):
        grad = basis @ flat[faces]
        c = grad[:, 0, 0] + grad[:, 1, 1]
        s = grad[:, 0, 1] - grad[:, 1, 0]
        norm = np.maximum(np.hypot(c, s), 1e-12)
        rotation = np.stack([c, s, -s, c], axis=1).reshape(-1, 2, 2) / norm[:, None, None]
        rhs = np.zeros_like(flat)
        np.add.at(rhs, faces, weighted @ rotation)
        update = inverse @ (rhs[fixed:] - pins)
        error = np.max(np.abs(update - flat[fixed:]))
        flat[fixed:] = update
        if error < 0.00005:
            break
    return flat


def audit(flat, faces, basis, area, grain):
    grad = basis @ flat[faces]
    det = np.linalg.det(grad)
    if not np.isfinite(grad).all() or np.min(det) <= 1e-6:
        raise ValueError("inverted or collapsed triangle. narrow the region.")
    metrics = np.column_stack((directional(np.linalg.inv(grad), grain), (det - 1) * 100))
    total = float((area * det).sum() / area.sum() - 1) * 100
    return metrics, total


def directional(jacobian, grain):
    """From flat grain axes to physical tangent vectors in two or three dimensions."""
    a = math.radians(grain)
    axes = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
    # Directional probes as in garment-flattening measureStretchScore,
    # expressed as a Jacobian, with the ratio reversed for cloth strain.
    physical = axes @ jacobian
    lengths = np.linalg.norm(physical, axis=2)
    sine = (physical[:, 0] * physical[:, 1]).sum(axis=1) / np.prod(lengths, axis=1)

    return np.column_stack(
        (
            (lengths[:, 1] - 1) * 100,
            (lengths[:, 0] - 1) * 100,
            np.degrees(np.arcsin(np.clip(sine, -1, 1))),
        )
    )


def strain(part, positions):
    """Flat to current 3D deformation. This includes actual ease and never edits the chart.
    Report the face with largest absolute axial strain and the signed local probes."""
    xy = np.asarray(part["xy"], dtype=float)
    xyz = np.asarray(positions, dtype=float)
    f = np.asarray(part["faces"])
    if (
        xy.ndim != 2
        or xy.shape[1] != 2
        or not 3 <= len(xy) <= 12000
        or xyz.shape != (len(xy), 3)
        or f.ndim != 2
        or not 1 <= len(f) <= 26000
        or f.shape[1] != 3
        or f.dtype.kind not in "iu"
        or f.min() < 0
        or f.max() >= len(xy)
        or not np.isfinite(xy).all()
        or not np.isfinite(xyz).all()
        or not -180 <= part["grain"] <= 180
    ):
        raise ValueError("invalid mesh for strain measurement.")
    rest = xy[f[:, 1:]] - xy[f[:, :1]]
    live = xyz[f[:, 1:]] - xyz[f[:, :1]]
    if np.min(np.abs(np.linalg.det(rest))) < 1e-8:
        raise ValueError("zero-area pattern triangle.")
    projected = np.linalg.norm(np.cross(live[:, 0], live[:, 1]), axis=1)
    if np.min(projected) < 1e-8:
        return dict(face=int(np.argmin(projected)), collapsed=True)
    probes = directional(np.linalg.solve(rest, live), part["grain"])
    i = int(np.argmax(np.abs(probes[:, :2]).max(axis=1)))
    edges = np.unique(np.sort(f[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    a, b = edges.T
    changes = np.linalg.norm(xyz[b] - xyz[a], axis=1) / np.linalg.norm(xy[b] - xy[a], axis=1) - 1
    warp, weft, shear = probes[i]
    return dict(
        face=i,
        warp_pct=float(warp),
        weft_pct=float(weft),
        shear_deg=float(shear),
        area_pct=float((projected[i] / abs(np.linalg.det(rest[i])) - 1) * 100),
        mean_abs_edge_pct=float(np.abs(changes).mean() * 100),
        max_abs_edge_pct=float(np.abs(changes).max() * 100),
    )


def mapping(table, points):
    """Barycentric evaluation in a triangular map, including a tangent
    continuation beyond the original boundary for newly edited material."""
    src, dst, faces = table
    t = src[faces]
    inv = np.linalg.inv(t[:, 1:] - t[:, :1])
    result = []
    for p in points:
        tail = np.einsum("ij,ijk->ik", p - t[:, 0], inv)
        bary = np.column_stack([1 - tail.sum(axis=1), tail])
        score = bary.min(axis=1)
        k = score.argmax()
        result.append((bary[k] @ dst[faces[k]]).tolist())
    return result


def table(p):
    data = p["patch"]
    return np.array(data["flat"]), np.array(data["xyz"]), np.array(data["faces"], dtype=int)


def develop(region, size, offset, ease, grain, limit, shear, origin, version=VERSION, method="arap"):
    from workshop import part

    body = form(size, version)
    points = region["points"]
    uv, xyz, faces, weights, centres = patch(body, points)
    flat, basis, areas = solve(uv, xyz, faces, weights, method)
    metrics, total = audit(flat, faces, basis, areas, grain)
    # Ease is a deliberate cross-grain enlargement, excluded from the fit error.
    theta = math.radians(grain)
    u = np.array([math.cos(theta), math.sin(theta)])
    flat += ease / 100 * np.outer(flat @ u, u)
    flat += np.asarray(origin) - flat.min(axis=0)
    tab = (uv, flat, faces)
    chains = []
    for a, b in zip(points, points[1:] + points[:1]):
        chain = mapping(tab, crossings(a, b))
        chains.append(chain)
    outline = Polygon([q for chain in chains for q in chain[:-1]])
    if not outline.is_valid or outline.area < 4:
        raise ValueError("overlapping map. split the region.")
    p = part([seq[0] for seq in chains], grain=grain)
    perimeter = 0
    for i, (edge, path) in enumerate(zip(p["edges"], chains)):
        a, b = points[i], points[(i + 1) % len(points)]
        edge["surface"] = [a, b]
        projected = [sample(body, q) for q in crossings(a, b)]
        perimeter += sum(math.dist(x, y) for x, y in zip(projected, projected[1:]))
        # Intermediate knots in the chord frame survive dragging and numeric changes.
        dx, dy = np.subtract(path[-1], path[0])
        den = dx * dx + dy * dy
        if den < 0.01:
            raise ValueError("edge too short.")
        knots = []
        for q in path[1:-1]:
            x, y = np.subtract(q, path[0])
            if abs(x * dy - y * dx) / math.sqrt(den) > 0.00001 or len(path) > 3:
                knots.append([float((x * dx + y * dy) / den), float((y * dx - x * dy) / den)])
        if knots:
            edge["knots"] = knots
    score = np.max(np.abs(metrics[:, :3]) / [limit, limit, shear], axis=1)
    worst = int(np.argmax(score))
    marker = mapping(tab, [centres[worst]])[0]
    # Only the part of the worst cell that actually belongs to the design.
    clipped = Polygon(uv[faces[worst]]).intersection(Polygon(points))
    cell = next(
        g
        for g in getattr(clipped, "geoms", [clipped])
        if g.geom_type == "Polygon" and g.covers(Point(centres[worst]))
    )
    coords = list(cell.exterior.coords)
    highlight = mapping(tab, coords)
    surface = [sample(body, q, offset + 2) for q in coords]
    info = dict(
        method=method,
        warp=float(abs(metrics[:, 0]).max()),
        weft=float(abs(metrics[:, 1]).max()),
        shear=float(abs(metrics[:, 2]).max()),
        area=float(abs(metrics[:, 3]).max()),
        totalArea=total,
        area_mm2=float(areas.sum()),
        length=100 * (outline.length / perimeter - 1),
        worst=worst,
        marker=marker,
        cell=highlight,
        surface=surface,
        point=sample(body, centres[worst], offset + 2),
        at=centres[worst],
        local=metrics[worst].tolist(),
        limit=limit,
        shearLimit=shear,
        grain=grain,
        ease=ease,
        failed=bool(score[worst] > 1),
        count=len(faces),
    )
    p["report"] = info
    p["patch"] = dict(
        version=version,
        size=size,
        offset=offset,
        outline=points,
        anchors=[anchor(q) for q in points],
        uv=uv.tolist(),
        flat=flat.tolist(),
        xyz=[sample(body, q, offset) for q in uv],
        faces=faces.tolist(),
        strain=metrics.round(6).tolist(),
    )
    return p


def validate_patch(p):
    data = p["patch"]
    if data["version"] not in (VERSION, MEASURED) or data["size"] not in (1, 0.88, 1.15):
        raise ValueError("unsupported dress form version.")
    if not 0 <= data["offset"] <= 80 or len(data["flat"]) > 1300:
        raise ValueError("check the surface scale.")
    body = form(data["size"], data["version"])
    if [anchor(q) for q in data["outline"]] != data["anchors"]:
        raise ValueError("missing surface link.")
    xy, xyz, faces = table(p)
    if (
        xy.shape != (len(xyz), 2)
        or xyz.shape != (len(data["uv"]), 3)
        or faces.ndim != 2
        or faces.shape[1] != 3
        or len(faces) != len(data["strain"])
        or faces.min() < 0
        or faces.max() >= len(xyz)
        or np.any(~np.isfinite(xy))
        or np.any(abs(xy) > 20000)
    ):
        raise ValueError("invalid surface map.")
    expected = np.array([sample(body, q, data["offset"]) for q in data["uv"]])
    if not np.allclose(xyz, expected, rtol=0, atol=1e-6):
        raise ValueError("surface position mismatch.")
    t = xy[faces]
    if np.min(np.linalg.det(t[:, 1:] - t[:, :1])) <= 1e-7:
        raise ValueError("inverted or invalid map.")
    if "extension" in data:
        info = data["extension"]
        if (
            not isinstance(info, dict)
            or info.get("method") != "fixed-arap-1"
            or type(info.get("first")) is not int
            or not 0 < info["first"] < len(faces)
            or info.get("added") != len(faces) - info["first"]
        ):
            raise ValueError("invalid extension record.")
    if p["report"]["failed"]:
        raise ValueError("unresolved map.")


def compare_at(p, previous):
    data = p["patch"]
    q = previous["at"]
    if not Polygon(data["outline"]).buffer(0.00001).covers(Point(q)):
        return
    t = np.array(data["uv"])[np.array(data["faces"])]
    tail = np.einsum("ij,ijk->ik", q - t[:, 0], np.linalg.inv(t[:, 1:] - t[:, :1]))
    idx = int(np.column_stack([1 - tail.sum(axis=1), tail]).min(axis=1).argmax())
    p["report"]["comparison"] = dict(
        at=q,
        point=previous["point"],
        before=previous["local"],
        after=data["strain"][idx],
        marker=mapping((np.array(data["uv"]), np.array(data["flat"]), np.array(data["faces"])), [q])[0],
    )


def matches(a, b):
    if not a or not b:
        return False
    return all(
        abs(math.remainder(x - u, PERIOD)) < 1e-5 and abs(y - v) < 1e-5 for (x, y), (u, v) in zip(a, b)
    )


def prepare(d, op):
    from workshop import seam, boundary, require

    ids = op["ids"]
    require(d["avatar"] and ids and set(ids).issubset({r["id"] for r in d["regions"]}), "select a region.")
    grain = op.get("grain", 0)
    limit, shear = op.get("limit", 6), op.get("shear", 6)
    require(
        -180 <= grain <= 180 and 0 < limit <= 40 and 0 < shear <= 40,
        "check grain angle and distortion limits.",
    )
    require(0 <= op["offset"] <= 80 and 0 <= op["ease"] <= 25, "invalid offset or ease.")
    panels = []
    right = max([boundary(p).bounds[2] + 40 for p in d["panels"]] + [65])
    for region in d["regions"]:
        if region["id"] not in ids:
            continue
        p = develop(
            region,
            d["avatar"],
            op["offset"],
            op["ease"],
            grain,
            limit,
            shear,
            [right, 145],
            d["form"],
            op.get("method", "arap"),
        )
        p["name"] = "surface " + str(len(d["panels"]) + len(panels) + 1)
        p["report"]["region"] = region["id"]
        if op.get("previous"):
            compare_at(p, op["previous"])
        right = boundary(p).bounds[2] + 40
        panels.append(p)
    if any(p["report"]["failed"] for p in panels):
        return panels
    for p in panels:
        if op["auto"]:
            for q in d["panels"]:
                if (
                    not q.get("patch")
                    or q["patch"]["version"] != d["form"]
                    or q["patch"]["size"] != d["avatar"]
                ):
                    continue
                for a in p["edges"]:
                    for b in q["edges"]:
                        if not b.get("surface"):
                            continue
                        for rev in (0, 1):
                            if matches(a["surface"], b["surface"][::-1] if rev else b["surface"]):
                                d["seams"].append(
                                    seam([p["id"], a["id"], 0, 1], [q["id"], b["id"], rev, 1 - rev])
                                )
        d["panels"].append(p)
    d["regions"] = [q for q in d["regions"] if q["id"] not in ids]
    return []


def divide(d, op):
    from shapely import LineString, Point
    from shapely.ops import split
    from workshop import uid, require

    r = next((v for v in d["regions"] if v["id"] == op["id"]), None)
    require(r, "select a region to split.")
    poly = Polygon(r["points"])
    x, y = poly.centroid.coords[0]
    angle = math.radians(op.get("angle", 0))
    u, v = math.cos(angle), math.sin(angle)
    shifts = [(a - x) * -v + (b - y) * u for a, b in r["points"]]
    shift = op.get("position", 50) / 100
    require(0 < shift < 1 and math.isfinite(angle), "split position must be between 0 and 100.")
    shift = min(shifts) * (1 - shift) + max(shifts) * shift
    x -= v * shift
    y += u * shift
    pieces = split(poly, LineString([(x - 3000 * u, y - 3000 * v), (x + 3000 * u, y + 3000 * v)]))
    require(len(pieces.geoms) == 2, "a split must create two regions. adjust the angle or position.")
    d["regions"].remove(r)
    # Split the corresponding edge of each unflattened neighbour at the T junction.
    junctions = pieces.geoms[0].boundary.intersection(pieces.geoms[1].boundary)
    for other in d["regions"]:
        old = other["points"]
        new = []
        for a, b in zip(old, old[1:] + old[:1]):
            new.append(a)
            for raw in junctions.coords:
                q = [raw[0] + round((a[0] - raw[0]) / PERIOD) * PERIOD, raw[1]]
                if (
                    LineString([a, b]).distance(Point(q)) < 1e-6
                    and min(math.dist(a, q), math.dist(b, q)) > 0.001
                ):
                    new.append(q)
        other["points"] = new
    for g in pieces.geoms:
        d["regions"].append(dict(id=uid(), points=[list(q) for q in g.exterior.coords[:-1]]))


def current(p, shape):
    """Measure only the material covered by the saved piecewise-affine chart.
    No extrapolated triangle, draped node or archived strain is a measurement."""
    from shapely import polygons, intersection, area

    result = dict(area_mm2=shape.area, perimeter_mm=shape.length, status="flat")
    if p.get("mappingLost") or p.get("darts") or "chart" in p:
        return dict(
            result,
            status="unmapped",
            reason="dart, join or legacy surface detected. flat measurements are current. flatten again.",
        )
    if "patch" not in p:
        return result
    patch, initial = p["patch"], p["report"]
    xy, _, faces = table(p)
    cells = intersection(polygons(xy[faces]), shape)
    areas = area(cells)
    keep = np.flatnonzero(areas > 1e-7)
    if not len(keep):
        return dict(result, status="unmapped", reason="panel outside the saved surface.")
    covered = float(areas[keep].sum())
    if covered > shape.area + 1e-4:
        return dict(result, status="unmapped", reason="overlapping map layers.")
    # Undo the original cross-grain ease before probing today's grain direction.
    a = math.radians(initial["grain"])
    u = np.array([math.cos(a), math.sin(a)])
    flat = xy - initial["ease"] / (100 + initial["ease"]) * np.outer(xy @ u, u)
    body = form(patch["size"], patch["version"])
    xyz = np.array([sample(body, q) for q in patch["uv"]])
    selected = faces[keep]
    physical = xyz[selected]
    dx = physical[:, 1:] - physical[:, :1]
    normal = np.linalg.norm(np.cross(dx[:, 0], dx[:, 1]), axis=1)
    if np.min(normal) < 1e-8:
        raise ValueError("invalid surface triangle.")
    projected = flat[selected]
    weight = (
        areas[keep]
        * np.linalg.det(projected[:, 1:] - projected[:, :1])
        / np.linalg.det(xy[selected][:, 1:] - xy[selected][:, :1])
    )
    basis, _ = metric_frame(np.asarray(patch["uv"]), xyz, selected, np.ones(len(keep)))
    metrics, total = audit(flat, selected, basis, weight / np.linalg.det(basis @ projected), p["grain"])
    scores = np.max(
        abs(metrics[:, :3]) / [initial["limit"], initial["limit"], initial["shearLimit"]], axis=1
    )
    k = int(scores.argmax())
    worst = int(keep[k])
    cell = cells[worst]
    geom = max(
        (g for g in getattr(cell, "geoms", [cell]) if g.geom_type == "Polygon"), key=lambda g: g.area
    )
    marker = list(geom.representative_point().coords[0])
    path = list(geom.exterior.coords)
    surface = mapping(table(p), [marker, *path])
    warp, weft, shear, dilation = map(float, abs(metrics).max(axis=0))
    report = dict(
        method=initial["method"],
        grain=p["grain"],
        ease=initial["ease"],
        warp=warp,
        weft=weft,
        shear=shear,
        area=dilation,
        limit=initial["limit"],
        shearLimit=initial["shearLimit"],
        totalArea=total,
        local=metrics[k].tolist(),
        count=len(keep),
        worst=worst,
        marker=marker,
        cell=path,
        point=surface[0],
        surface=surface[1:],
        failed=bool(scores[k] > 1),
    )
    comp = initial.get("comparison")
    if comp and shape.covers(Point(comp["marker"])):
        report["comparison"] = comp
    missing = max(0.0, shape.area - covered)
    if missing > 1e-4:
        from shapely import union_all

        zone = shape.difference(union_all(cells[keep]))
        result["uncovered"] = [
            list(g.exterior.coords)
            for g in getattr(zone, "geoms", [zone])
            if g.geom_type == "Polygon" and g.area > 1e-8
        ]
    if "extension" in patch:
        first = patch["extension"]["first"]
        selected = keep >= first
        if selected.any():
            w, v, s, a = map(float, abs(metrics[selected]).max(axis=0))
            result["extension"] = dict(
                area_mm2=float(areas[keep[selected]].sum()),
                count=int(selected.sum()),
                warp=w,
                weft=v,
                shear=s,
                area=a,
            )
            report["zones"] = [
                list(g.exterior.coords)
                for i in keep[selected]
                for g in getattr(cells[i], "geoms", [cells[i]])
                if g.geom_type == "Polygon" and g.area > 1e-8
            ]
            report["zones3"] = [mapping(table(p), pts) for pts in report["zones"]]
    return dict(
        result, status="partial" if missing > 1e-4 else "mapped", outside_mm2=missing, report=report
    )


def _adjacent(data, shape):
    """Grow one regular-grid ring at exposed edges inside the material."""
    from shapely import LineString
    from collections import Counter

    xy, _, faces = table({"patch": data})
    coords = [tuple(q) for q in data["uv"]]
    if len(set(coords)) != len(coords) or any(t % STEP for q in coords for t in q):
        raise ValueError("could not map the form grid.")
    edges = Counter(tuple(sorted((f[k], f[k - 1]))) for f in faces for k in range(3))
    tips = set()
    for (a, b), count in edges.items():
        if count == 1 and shape.intersects(LineString(xy[[a, b]])):
            tips.update((coords[a], coords[b]))
    seen = {tuple(sorted(coords[i] for i in tri)) for tri in faces}
    lookup = dict(zip(coords, range(len(coords))))
    new = []
    for x, y in sorted(tips):
        for u in (x - STEP, x):
            for v in (y - STEP, y):
                if not 0 <= v < HEIGHT:
                    continue
                a, b, c, d = (u, v), (u + STEP, v), (u + STEP, v + STEP), (u, v + STEP)
                for tri in ((a, b, c), (a, c, d)):
                    key = tuple(sorted(tri))
                    if (x, y) not in tri or key in seen:
                        continue
                    seen.add(key)
                    new.append([lookup.setdefault(q, len(lookup)) for q in tri])
    if not new or len(lookup) > 1300:
        raise ValueError("form boundary reached. narrow or split the edge.")
    uv = np.array(list(lookup), float)
    extra = np.array(new, dtype=int)
    orientation = np.linalg.det(uv[faces][:, 1:] - uv[faces][:, :1])
    if np.all(orientation < 0):
        extra = extra[:, [0, 2, 1]]
    elif not np.all(orientation > 0):
        raise ValueError("inconsistent surface orientation.")
    return uv, extra


def extend(p, shape):
    """Constrained ARAP in mm. Keep every accepted sample fixed, solve only new vertices."""
    from shapely import polygons, union_all

    before = current(p, shape)
    if before["status"] != "partial":
        raise ValueError("select a partially mapped form.")
    data = p["patch"]
    body = form(data["size"], data["version"])
    grain = p["report"]["grain"]
    angle = math.radians(grain)
    u = np.array([math.cos(angle), math.sin(angle)])
    ease = p["report"]["ease"] / 100
    start = len(data["faces"])
    for _ in range(10):
        xy, _, faces = table(p)
        n = len(xy)
        uv, new = _adjacent(data, shape)
        xyz = np.array([sample(body, q) for q in uv])
        fixed = xy - ease / (1 + ease) * np.outer(xy @ u, u)
        guess = np.vstack((fixed, np.array(mapping((uv[:n], fixed, faces), uv[n:])).reshape(-1, 2)))
        basis, areas = metric_frame(uv, xyz, new, np.ones(len(new)))
        plane = relax(guess, new, basis, areas, n) if len(uv) > n else guess
        metrics, _ = audit(plane, new, basis, areas, grain)
        material = plane + ease * np.outer(plane @ u, u)
        material[:n] = xy
        material[n:] = material[n:].round(9)
        # Discard unused cells. Only supported material becomes a permanent correspondence.
        cells = polygons(material[new])
        keep = [i for i, cell in enumerate(cells) if cell.intersection(shape).area > 1e-8]
        if not keep:
            break
        ids = sorted(set(new[keep].flat) - set(range(n)))
        index = {v: i + n for i, v in enumerate(ids)}
        remap = [[index.get(i, int(i)) for i in f] for f in new[keep]]
        data["faces"].extend(remap)
        data["flat"].extend(material[ids].tolist())
        data["uv"].extend(uv[ids].tolist())
        data["xyz"].extend(sample(body, q, data["offset"]) for q in uv[ids])
        data["strain"].extend(metrics[keep].round(6).tolist())
        if np.ptp(np.array(data["uv"])[:, 0]) >= PERIOD:
            raise ValueError("region wraps around the form. split the map.")
        flat, _, tri = table(p)
        tiles = polygons(flat[tri])
        if sum(t.area for t in tiles) - union_all(tiles).area > 1e-4:
            raise ValueError("new triangles overlap. change the boundary.")
        now = current(p, shape)
        if now["status"] == "mapped":
            data["extension"] = dict(
                method="fixed-arap-1",
                first=start,
                added=len(data["faces"]) - start,
                covered_mm2=round(before["outside_mm2"], 6),
            )
            return
        if now["status"] != "partial":
            break
    raise ValueError("cannot map the remaining area safely. narrow or split the region.")
