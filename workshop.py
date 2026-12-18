"""Lilipli material-space document. Lengths in mm, angles in radians.
Coordinates grow down on the table and mannequin. Camera state never enters drafting.
"""

import math
import dressform as tailor
import re
import uuid
from contextvars import ContextVar
from itertools import count
from design import digest

# A replayed topology change must yield the same descendants. Outside a
# transaction standalone constructors still allocate fresh IDs.
_transaction = ContextVar("topology", default=None)

from copy import deepcopy
from bisect import bisect_right
from shapely import (
    Polygon,
    Point,
    LineString,
    MultiPoint,
    delaunay_triangles,
    constrained_delaunay_triangles,
    unary_union,
)
from shapely.ops import split


def uid():
    tx = _transaction.get()
    if tx:
        namespace, seq = tx
        return "p" + uuid.uuid5(namespace, str(next(seq))).hex[:16]
    return "p" + uuid.uuid4().hex[:12]


def empty():
    return dict(unit="mm", avatar=None, panels=[], seams=[], regions=[], draft=[])


def require(condition, text):
    if not condition:
        raise ValueError(text)


def vec(v, n=2):
    require(
        type(v) == list and len(v) == n and all(type(x) in (float, int) and abs(x) < 10000 for x in v),
        "invalid coordinate.",
    )
    return v


def part(points, name="panel", **kwargs):
    p = dict(
        id=uid(),
        name=name,
        edges=[dict(id=uid(), a=list(a)) for a in points],
        pose=[0, 0, 0, 0, 0],
        pins=[],
        guides=[],
        color="#278879",
        print=False,
        mass=170,
        stretch=85,
        bend=22,
        allowance=10,
        count=1,
        grain=0,
        fold=None,
    )
    p.update(kwargs)
    return p


def edge_path(e, b):
    a = vec(e["a"])
    vec(b)
    if not e.get("c"):
        dx, dy = b[0] - a[0], b[1] - a[1]
        return [
            a,
            *[vec([a[0] + u * dx - v * dy, a[1] + u * dy + v * dx]) for u, v in e.get("knots", [])],
            b,
        ]
    c = vec(e["c"])
    if e.get("weights"):
        require(len(e["weights"]) <= 1024, "invalid curve sample count.")
        points = [a]
        for pair in e["weights"]:
            v, w = vec(pair)
            points.append(vec([x + (y - x) * v + (z - x) * w for x, y, z in zip(a, c, b)]))
        return [*points, b]
    # Quadratic interpolation error at most |a-2c+b| / (4 n^2) mm.
    n = max(4, math.ceil(math.sqrt(math.hypot(*(x - 2 * y + z for x, y, z in zip(a, c, b))) / 0.4)))
    return [
        [(1 - t) ** 2 * x + 2 * t * (1 - t) * y + t * t * z for x, y, z in zip(a, c, b)]
        for t in (i / n for i in range(n + 1))
    ]


def paths(p):
    es = p["edges"]
    require(3 <= len(es) <= 768, "close the boundary with at least three points.")
    return {e["id"]: LineString(edge_path(e, es[(i + 1) % len(es)]["a"])) for i, e in enumerate(es)}


def boundary(p):
    return Polygon([a for path in paths(p).values() for a in list(path.coords)[:-1]])


def identifier(x):
    return isinstance(x, str) and re.fullmatch("[a-zA-Z0-9_-]{1,60}", x)


def darts(p):
    """Keep the fabric under a dart. Only the two legs are brought together."""
    if not p.get("darts"):
        return []
    shape = boundary(p)
    ls = paths(p)
    results = []
    for dart in p["darts"]:
        line = ls.get(dart["edge"])
        require(line is not None and len(line.coords) == 2, "select a straight edge for the dart.")
        width, depth = dart["width"], dart["depth"]
        require(1 <= depth <= 1000 and 1 <= width < line.length, "dart does not fit the edge.")
        center = dart.get("center", 0.5)
        half = width / line.length / 2
        require(half < center < 1 - half, "dart tip outside the edge.")
        a, b = [
            list(line.interpolate(t, normalized=True).coords[0]) for t in (center - half, center + half)
        ]
        x, y = line.interpolate(center, normalized=True).coords[0]
        side = 1 if shape.exterior.is_ccw else -1
        tip = [x - side * (b[1] - a[1]) * depth / width, y + side * (b[0] - a[0]) * depth / width]
        triangle = Polygon([a, tip, b])
        require(
            shape.contains(Point(tip)) and shape.buffer(1e-6).covers(triangle), "dart crosses the boundary."
        )
        require(not any(triangle.intersects(Polygon(t)) for t in results), "darts overlap.")
        results.append([a, tip, b])
    return results


def validate(d):
    require(
        d["unit"] == "mm" and len(d["panels"]) <= 80 and len(d["seams"]) <= 1200, "document limit exceeded."
    )
    require(d["avatar"] in (None, 1, 1.15, 0.88), "invalid dress form.")
    for seq in [d["draft"], d.get("pen", []), d.get("trace", {}).get("points", [])]:
        require(type(seq) == list and len(seq) <= 1024, "line too long.")
        for q in seq:
            vec(q)
    require(d.get("form") in (None, tailor.VERSION, tailor.MEASURED), "invalid form version.")
    if d.get("form"):
        for q in d.get("pen", []):
            tailor.anchor(q)
    ids = set()
    for r in d["regions"]:
        require(
            identifier(r["id"]) and r["id"] not in ids and 3 <= len(r["points"]) <= 150, "invalid region."
        )
        ids.add(r["id"])
        for q in r["points"]:
            vec(q)
        if d.get("form"):
            for q in r["points"]:
                tailor.anchor(q)
        require(Polygon(r["points"]).is_valid, "region crosses itself.")
    lines = {}
    issues = []
    lengths = []
    for p in d["panels"]:
        pid = p["id"]
        require(identifier(pid) and pid not in ids, "invalid panel id.")
        ids.add(pid)
        require(
            isinstance(p["name"], str) and 0 < len(p["name"]) <= 42 and p["name"].isprintable(),
            "invalid panel name.",
        )
        require(re.fullmatch("#[a-fA-F0-9]{6}", p["color"]), "invalid color.")
        require(
            30 <= p["mass"] <= 900 and 1 <= p["stretch"] <= 100 and 0 <= p["bend"] <= 100,
            "invalid material property.",
        )
        require(
            0 <= p["allowance"] <= 60
            and type(p["count"]) == int
            and 1 <= p["count"] <= 20
            and -180 <= p["grain"] <= 180,
            "invalid allowance, grain or quantity.",
        )
        vec(p["pose"], 5)
        if "patch" in p:
            tailor.validate_patch(p)
        if "chart" in p:
            c = p["chart"]
            vec([c[k] for k in ("dx", "dy", "center", "radius", "offset")], 5)
            require(
                c["radius"] > 0
                and any(
                    len(c["profile"]) == len(profile(size))
                    and all(math.dist(vec(a), b) < 1e-7 for a, b in zip(c["profile"], profile(size)))
                    for size in (1, 1.15, 0.88)
                )
                and len(c["inverse"]) == len(c["profile"])
                and all(
                    math.dist(vec(a), [s, y]) < 1e-7
                    for a, (y, s) in zip(c["inverse"], meridian(c["profile"]))
                ),
                "invalid form map.",
            )
        for q in p["pins"]:
            vec(q)
        for guide in p["guides"]:
            for q in guide:
                vec(q)
        ls = paths(p)
        require(
            len(ls) == len(p["edges"]) and all(identifier(k) and v.length > 0.05 for k, v in ls.items()),
            "invalid or short edge.",
        )
        require(not p.get("fold") or p["fold"] in ls, "fold edge deleted.")
        shape = boundary(p)
        require(shape.is_valid and shape.area >= 4, "boundary is open, self-intersecting or too small.")
        darts(p)
        for e, v in ls.items():
            lines[pid, e] = v
        for e in p["edges"]:
            require(all(0 <= t <= 1 for t in e.get("marks", [])), "notch outside the edge.")
    if d.get("trace"):
        require(d["trace"]["id"] in ids, "style line panel missing.")
    occupied = {}
    for s in d["seams"]:
        require(
            identifier(s["id"]) and s["id"] not in ids and type(s["ease"]) == bool,
            "invalid seam id.",
        )
        ids.add(s["id"])
        lens = []
        for pid, e, x, y in (s["a"], s["b"]):
            key = pid, e
            require(
                key in lines and 0 <= x <= 1 and 0 <= y <= 1 and abs(x - y) > 1e-7,
                "invalid seam range.",
            )
            lo, hi = sorted([x, y])
            require(
                all(min(hi, r) - max(lo, l) < 1e-6 for l, r in occupied.get(key, [])),
                "cannot sew the same range twice.",
            )
            occupied.setdefault(key, []).append((lo, hi))
            lens.append(lines[key].length * abs(x - y))
        lengths.append(lens)
        if abs(lens[0] - lens[1]) > 1 and not s["ease"]:
            issues.append(
                f"seam {len(lengths)} difference {abs(lens[0] - lens[1]):.1f} mm. adjust the edge or choose ease."
            )
    return lines, lengths, issues


def profile(size):
    # Axially symmetric dress form, y in mm below neck, radius in mm.
    return [
        [y, r * size]
        for y, r in [
            (0, 56),
            (52, 59),
            (96, 163),
            (148, 179),
            (234, 168),
            (344, 139),
            (414, 127),
            (490, 146),
            (593, 183),
            (710, 180),
            (805, 164),
        ]
    ]


def interp(rows, y):
    i = max(0, min(len(rows) - 2, bisect_right([q[0] for q in rows], y) - 1))
    (a, b), (c, d) = rows[i : i + 2]
    return b + (d - b) * (y - a) / (c - a)


def meridian(rows):
    out = [[rows[0][0], 0]]
    for a, b in zip(rows, rows[1:]):
        out.append([b[0], out[-1][1] + math.dist(a, b)])
    return out


def world(p, uv, mapped=None):
    x, y = uv
    if "patch" in p:
        x, y, z = mapped if mapped is not None else tailor.mapping(tailor.table(p), [uv])[0]
    elif "wrap" in p:
        # A strip or annular sector, described in the material plane.
        ox, oy, radius, span, width, angle, height = vec(p["wrap"], 7)
        if span:
            theta = math.atan2(x - ox, y - oy) * math.pi / span
            drop = math.hypot(x - ox, y - oy) - radius
            r = (radius + drop) * span / math.pi
        else:
            theta = (x - ox) * math.pi / width
            drop = y - oy
            r = width / math.pi
        r = max(r, interp(profile(1), height + drop) + 6)
        x, y, z = r * math.sin(theta + angle), height + drop, r * math.cos(theta + angle)
    elif "chart" in p:
        c = p["chart"]
        h = interp(c["inverse"], y - c["dy"])
        theta = (x - c["dx"]) / c["radius"] + c["center"]
        r = interp(c["profile"], h) + c["offset"]
        x, y, z = r * math.sin(theta), h, r * math.cos(theta)
    else:
        x, y, z = x - 400, y, 218
    dx, dy, dz, yaw, roll = p["pose"]
    a, b = math.cos(roll), math.sin(roll)
    x, y = a * x - b * (y - 400), 400 + b * x + a * (y - 400)
    a, b = math.cos(yaw), math.sin(yaw)
    return [dx + a * x + b * z, dy + y, dz - b * x + a * z]


def seam(a, b, ease=False):
    return dict(id=uid(), a=a, b=b, ease=ease)


def develop(region, size, offset, ease, dx):
    """Develop the meridian at true length. Choose the minimax constant weft scale.
    Error is bounded over the entire interval using every profile breakpoint.
    """
    pts = region["points"]
    require(
        3 <= len(pts) <= 150 and Polygon(pts).is_valid,
        "draw a closed region without crossings on the form.",
    )
    for q in pts:
        vec(q)
    lo, hi = min(y for x, y in pts), max(y for x, y in pts)
    require(
        0 <= lo < hi <= 805 and max(x for x, y in pts) - min(x for x, y in pts) < math.tau,
        "region extends beyond the form.",
    )
    rows = profile(size)
    mer = meridian(rows)
    ys = sorted({lo, hi, *(y for y, r in rows if lo < y < hi)})
    radii = [interp(rows, y) + offset for y in ys]
    radius = 2 * min(radii) * max(radii) / (min(radii) + max(radii))
    mid = sum(x for x, y in pts) / len(pts)
    factor = radius * (1 + ease / 100)
    xy = [[dx + (x - mid) * factor, interp(mer, y)] for x, y in pts]
    chart = dict(
        profile=rows,
        inverse=[[s, y] for y, s in mer],
        radius=factor,
        center=mid,
        dx=dx,
        dy=0,
        offset=offset,
    )
    p = part(xy, "surface", chart=chart)
    for i, e in enumerate(p["edges"]):
        e["surface"] = [pts[i], pts[(i + 1) % len(pts)]]
    # Integrate intrinsic circumference over horizontal slices. Ease is intentional.
    shape = Polygon(xy)
    area = 0
    for a, b in zip(ys, ys[1:]):
        y0, y1 = interp(mer, a), interp(mer, b)
        slab = shape.intersection(Polygon([(-10000, y0), (10000, y0), (10000, y1), (-10000, y1)]))
        if slab.area:
            area += (
                slab.area * (interp(rows, interp(chart["inverse"], slab.centroid.y)) + offset) / factor
            )

    def intrinsic(a, b):
        # Integrate the metric dr^2 + dh^2 + r^2 dTheta^2 along each drawn edge.
        n = 100
        return sum(
            math.dist(
                world(p, [x + (u - x) * j / n for x, u in zip(a, b)]),
                world(p, [x + (u - x) * (j + 1) / n for x, u in zip(a, b)]),
            )
            for j in range(n)
        )

    perimeter = sum(intrinsic(a, b) for a, b in zip(xy, xy[1:] + xy[:1]))
    err, worst = max((abs(radius / r - 1), y) for y, r in zip(ys, radii))
    p["report"] = dict(
        warp=0,
        weft=100 * err,
        area=100 * (shape.area / area - 1),
        length=100 * (shape.length / perimeter - 1),
        worst=worst,
        ease=ease,
    )
    return p


def flatten(d, chosen, offset, ease, auto):
    require(
        d["avatar"] and chosen and 0 <= offset <= 80 and 0 <= ease <= 25,
        "select a region and check the offset.",
    )
    require(set(chosen).issubset({r["id"] for r in d["regions"]}), "region not found.")
    for region in d["regions"]:
        if region["id"] not in chosen:
            continue
        p = develop(region, d["avatar"], offset, ease, 230 + 340 * (len(d["panels"]) % 2))
        # Translate the material chart and its inverse together, never the body.
        occupied = [boundary(q).bounds for q in d["panels"]]
        x, y, u, v = boundary(p).bounds
        shift = 0
        for l, t, r, b in sorted(occupied):
            if y < b + 25 and v > t - 25 and x + shift < r + 25 and u + shift > l - 25:
                shift = r + 25 - x
        if shift:
            for e in p["edges"]:
                e["a"][0] += shift
            p["chart"]["dx"] += shift
        info = p["report"]
        require(
            info["weft"] <= 8.0,
            f"weft distortion %{info['weft']:.1f} · from neck {info['worst']:.0f} mm. split the region and flatten again.",
        )
        p["name"] += " " + str(len(d["panels"]) + 1)
        if auto:
            for q in d["panels"]:
                for a in p["edges"]:
                    for b in q["edges"]:
                        if not b.get("surface"):
                            continue
                        for reverse in (False, True):
                            pairs = zip(a["surface"], b["surface"][::-1] if reverse else b["surface"])
                            if all(
                                abs(math.remainder(u - v, math.tau)) < 1e-5 and abs(y - z) < 0.001
                                for (u, y), (v, z) in pairs
                            ):
                                d["seams"].append(
                                    seam(
                                        [p["id"], a["id"], 0, 1],
                                        [q["id"], b["id"], int(reverse), int(not reverse)],
                                    )
                                )
        d["panels"].append(p)
    d["regions"] = [q for q in d["regions"] if q["id"] not in chosen]
    return d


def bisect_region(d, key):
    r = next(r for r in d["regions"] if r["id"] == key)
    shape = Polygon(r["points"])
    x, y, u, v = shape.bounds
    result = split(shape, LineString([(x - 1, (v + y) / 2), (u + 1, (v + y) / 2)]))
    require(len(result.geoms) > 1, "split failed.")
    d["regions"].remove(r)
    for geom in result.geoms:
        d["regions"].append(dict(id=uid(), points=[list(q) for q in geom.exterior.coords[:-1]]))
    return d


def rebind(d, old, new, sew=False):
    """Intersect old seam parameter intervals with the surviving subedges on both sides."""
    source = {(p["id"], k): v for p in old for k, v in paths(p).items()}
    oldids = {p["id"] for p in old}
    spans = {k: [] for k in source}
    fresh = []
    for p in new:
        for e, path in paths(p).items():
            start, end = Point(path.coords[0]), Point(path.coords[-1])
            for key, line in source.items():
                if (
                    max(
                        line.distance(start),
                        line.distance(end),
                        line.distance(path.interpolate(0.5, normalized=True)),
                    )
                    < 1e-5
                ):
                    t, u = [line.project(pt, normalized=True) for pt in (start, end)]
                    if abs(t - u) < 1e-9:
                        continue
                    spans[key].append((t, u, p["id"], e))
                    orig = next(
                        edge
                        for panel in old
                        if panel["id"] == key[0]
                        for edge in panel["edges"]
                        if edge["id"] == key[1]
                    )
                    dest = next(edge for edge in p["edges"] if edge["id"] == e)
                    dest["marks"] = [
                        max(0, min(1, (m - t) / (u - t)))
                        for m in orig.get("marks", [])
                        if min(t, u) <= m <= max(t, u)
                    ]
                    if any(q.get("fold") == key[1] for q in old):
                        p["fold"] = e
                    break
            else:
                fresh.append((p["id"], e, path))

    def segments(side):
        pid, e, x, y = side
        if pid not in oldids:
            return [(0, 1, side)]
        out = []
        for t, u, np, ne in spans[pid, e]:
            low, high = sorted([(t - x) / (y - x), (u - x) / (y - x)])
            a, b = max(0, low), min(1, high)
            if b - a > 1e-7:
                out.append((a, b, [np, ne, *[(x + v * (y - x) - t) / (u - t) for v in (a, b)]]))
        return out

    def sub(span, a, b):
        l, r, (pid, e, t, u) = span
        return [pid, e, *[max(0, min(1, t + (z - l) / (r - l) * (u - t))) for z in (a, b)]]

    for original in old:
        for dart, pts in zip(original.get("darts", []), darts(original)):
            center = dart.get("center", 0.5)
            for a, b, np, ne in spans[original["id"], dart["edge"]]:
                dest = next(p for p in new if p["id"] == np)
                if min(a, b) < center < max(a, b) and boundary(dest).buffer(0.0001).covers(Polygon(pts)):
                    dest["darts"].append(dict(dart, edge=ne, center=(center - a) / (b - a)))
                    break
            else:
                raise ValueError("cut crosses a dart. move the dart first.")
    result = []
    for s in d["seams"]:
        kept = False
        for a in segments(s["a"]):
            for b in segments(s["b"]):
                l = max(a[0], b[0])
                r = min(a[1], b[1])
                if r - l > 1e-7:
                    pair = seam(sub(a, l, r), sub(b, l, r), s["ease"])
                    if not kept:
                        pair["id"] = s["id"]
                    kept = True
                    result.append(pair)
    if sew:
        for i, (pid, e, line) in enumerate(fresh):
            for qid, f, other in fresh[:i]:
                if pid != qid and line.equals(other):
                    rev = int(line.coords[0] != other.coords[0])
                    result.append(seam([pid, e, 0, 1], [qid, f, rev, 1 - rev]))
    d["seams"] = result
    d["panels"] = [p for p in d["panels"] if p["id"] not in oldids] + new
    return d


def retain_curves(parent, child):
    """Group consecutive GEOS chords back into a single editable quadratic.

    Preserve the exact cut polyline in barycentric coordinates of the new
    control triangle. This avoids resampling drift on adjacent seam intervals.
    """
    curves = {e["id"]: e for e in parent["edges"] if e.get("c") or e.get("knots")}
    if not curves:
        return
    lines = {k: l for k, l in paths(parent).items() if k in curves}
    edges = child["edges"]
    keys = []
    for i, e in enumerate(edges):
        a, b = Point(e["a"]), Point(edges[(i + 1) % len(edges)]["a"])
        keys.append(
            next(
                (
                    k
                    for k, l in lines.items()
                    if l.distance(a) < 1e-6
                    and l.distance(b) < 1e-6
                    and l.distance(Point((a.x + b.x) / 2, (a.y + b.y) / 2)) < 1e-6
                ),
                None,
            )
        )
    start = next((i for i, k in enumerate(keys) if k is None or k != keys[i - 1]), 0)
    edges = edges[start:] + edges[:start]
    keys = keys[start:] + keys[:start]
    result = []
    i = 0
    while i < len(edges):
        j = i + 1
        if keys[i]:
            while j < len(edges) and keys[j] == keys[i]:
                j += 1
        if j == i + 1:
            result.append(edges[i])
        else:
            e = edges[i]
            a, b = e["a"], edges[j % len(edges)]["a"]
            base = lines[keys[i]]
            original = curves[keys[i]]
            if original.get("knots"):
                dx, dy = b[0] - a[0], b[1] - a[1]
                den = dx * dx + dy * dy
                e["knots"] = []
                for sample in edges[i + 1 : j]:
                    m, h = [v - w for v, w in zip(sample["a"], a)]
                    e["knots"].append([(m * dx + h * dy) / den, (h * dx - m * dy) / den])
                result.append(e)
                i = j
                continue
            t, u = [base.project(Point(v), normalized=True) for v in (a, b)]
            # The sampled subarc midpoint gives a stable editing handle.
            path = list(base.coords)
            n = len(path) - 1

            def parameter(q):
                def segment(k):
                    line = LineString(path[k : k + 2])
                    return line.distance(Point(q)), (k + line.project(Point(q), normalized=True)) / n

                return min(segment(k) for k in range(n))[1]

            f = (parameter(a) + parameter(b)) / 2
            c = [
                2 * ((1 - f) ** 2 * x + 2 * f * (1 - f) * y + f * f * z) - (v + w) / 2
                for x, y, z, v, w in zip(path[0], original["c"], path[-1], a, b)
            ]
            if abs(u - t) > 1 - 1e-7:
                c = original["c"]
            x, y = c[0] - a[0], c[1] - a[1]
            r, s = b[0] - a[0], b[1] - a[1]
            det = x * s - y * r
            if abs(det) < 1e-8:
                result.extend(edges[i:j])
            else:
                e["c"] = list(c)
                e["weights"] = []
                for sample in edges[i + 1 : j]:
                    m, h = [v - w for v, w in zip(sample["a"], a)]
                    e["weights"].append([(m * s - h * r) / det, (x * h - y * m) / det])
                result.append(e)
        i = j
    if len(result) >= 3:
        child["edges"] = result


def child(p, shape, suffix):
    q = deepcopy(p)
    q.update(
        id=uid(),
        name=p["name"][:34] + suffix,
        fold=None,
        guides=[],
        darts=[],
        edges=[dict(id=uid(), a=list(a)) for a in shape.exterior.coords[:-1]],
        pins=[v for v in p["pins"] if shape.buffer(0.01).covers(Point(v))],
    )
    retain_curves(p, q)
    for guide in p["guides"]:
        if len(guide) < 2:
            if guide and shape.covers(Point(guide[0])):
                q["guides"].append(guide)
            continue
        fragment = shape.intersection(LineString(guide))
        for g in getattr(fragment, "geoms", [fragment]):
            if g.geom_type == "LineString" and g.length > 0:
                q["guides"].append([list(v) for v in g.coords])
    return q


def cut(d, key, points, sew):
    p = next(p for p in d["panels"] if p["id"] == key)
    shape = boundary(p)
    require(len(points) >= 2, "select two points for the cut.")
    path = list(LineString(points).simplify(0.35).coords)

    def end(a, b):
        length = math.dist(a, b)
        require(length > 0.01, "invalid cut direction.")
        return [x + 5000 * (x - y) / length for x, y in zip(a, b)]

    line = LineString([end(path[0], path[1]), *path[1:-1], end(path[-1], path[-2])])
    require(line.is_simple, "cut crosses itself.")
    pieces = list(split(shape, line).geoms)
    require(len(pieces) == 2 and min(q.area for q in pieces) > 10, "cut must create two regions.")
    require(abs(sum(q.area for q in pieces) - shape.area) < 1e-5, "cut did not preserve area.")
    return rebind(d, [p], [child(p, q, " " + str(i + 1)) for i, q in enumerate(pieces)], sew)


def join(d, ids):
    old = [p for p in d["panels"] if p["id"] in ids]
    require(len(old) == 2, "select two panels.")
    a, b = map(boundary, old)
    merged = a.union(b)
    require(
        merged.geom_type == "Polygon" and not merged.interiors and a.intersection(b).area < 0.001,
        "select two non-overlapping panels with a shared edge on the table.",
    )
    q = child(old[0], merged, " +")
    if old[0].get("patch") != old[1].get("patch") or old[1].get("mappingLost"):
        q["mappingLost"] = True
    q["pins"] += old[1]["pins"]
    return rebind(d, old, [q])


def subdivision(seam, lines, lengths):
    # Both sides must retain the exact interval endpoints, order and equal
    # arc fractions. Avoid placing a stitch almost on a control sample.
    minimum = max(1, math.ceil(max(lengths) / 22))
    if minimum == 1:
        return 1
    corners = []
    for pid, edge, x, y in (seam["a"], seam["b"]):
        path = lines[pid, edge]
        for q in list(path.coords)[1:-1]:
            fraction = (path.project(Point(q), normalized=True) - x) / (y - x)
            if 0 < fraction < 1:
                corners.append((fraction, abs(y - x) * path.length))
    if not corners:
        return minimum

    def clearance(n):
        best = 3.0
        for f, length in corners:
            k = round(n * f)
            if 0 < k < n and abs(k / n - f) > 1e-8:
                best = min(best, abs(k / n - f) * length)
        return best

    return max(range(minimum, minimum + 4), key=clearance)


def mesh(d):
    lines, lengths, issues = validate(d)
    if d.get("draft") or d.get("regions") or d.get("pen"):
        issues.append("finish the open drawing or region on the form.")
    extra = {k: set() for k in lines}
    samples = []
    dartlinks = []
    for p in d["panels"]:
        for dart in p.get("darts", []):
            key = p["id"], dart["edge"]
            half = dart["width"] / lines[key].length / 2
            extra[key].update([dart.get("center", 0.5) + sign * half for sign in (-1, 1)])
    decisions = []
    for s, lens in zip(d["seams"], lengths):
        if abs(lens[0] - lens[1]) > 1 and not s["ease"]:
            decisions.append(
                dict(id=s["id"], delta_mm=abs(lens[0] - lens[1]), choices=["resize", "ease"])
            )
        n = subdivision(s, lines, lens)
        for i in range(n + 1):
            pair = []
            for pid, e, x, y in (s["a"], s["b"]):
                t = x + (y - x) * i / n
                extra[pid, e].add(t)
                pair.append((pid, e, t))
            samples.append((s["id"], pair))
    nodes = []
    links = []
    parts = []
    idx = {}
    for p in d["panels"]:
        pid = p["id"]
        ring = []
        ranges = {}
        offset = len(nodes)
        for e in p["edges"]:
            key = pid, e["id"]
            path = lines[key]
            required = sorted(
                extra[key] | {0.0, 1.0} | {path.project(Point(q), normalized=True) for q in path.coords}
            )
            ts = set(required)
            for x, y in zip(required, required[1:]):
                n = max(1, math.ceil((y - x) * path.length / 25))
                ts.update(x + (y - x) * i / n for i in range(1, n))
            ranges[e["id"]] = []
            for t in sorted(ts):
                if t >= 1 - 1e-9:
                    continue
                q = list(path.interpolate(t, normalized=True).coords[0])
                if not ring or math.dist(q, ring[-1]) > 1e-6:
                    ring.append(q)
                idx[pid, e["id"], t] = offset + len(ring) - 1
                ranges[e["id"]].append(len(ring) - 1)
        for i, e in enumerate(p["edges"]):
            nxt = ranges[p["edges"][(i + 1) % len(p["edges"])]["id"]][0]
            ranges[e["id"]].append(nxt)
            idx[pid, e["id"], 1] = offset + nxt
        poly = Polygon(ring)
        require(poly.is_valid, "invalid mesh boundary.")
        x, y, u, v = poly.bounds
        step = max(24, math.sqrt((u - x) * (v - y) / 800))
        points = ring + [
            [a, b]
            for a in range(int(x + step), int(u), int(step))
            for b in range(int(y + step), int(v), int(step))
            if poly.contains(Point(a, b)) and poly.boundary.distance(Point(a, b)) >= step * 0.22
        ]
        crease = darts(p)
        for a, tip, b in crease:
            n = max(2, math.ceil(math.dist(tip, a) / 15))
            for i in range(n + 1):
                pair = []
                for pt in (a, b):
                    q = [x + (y - x) * i / n for x, y in zip(pt, tip)]
                    found = next(
                        (k for k, vtx in enumerate(points) if math.dist(vtx, q) < 0.00001), None
                    )
                    if found is None:
                        found = len(points)
                        points.append(q)
                    pair.append(offset + found)
                if pair[0] != pair[1]:
                    dartlinks.append(pair)
        coords = {tuple(q): i for i, q in enumerate(points)}
        triangles = [g for g in delaunay_triangles(MultiPoint(points)).geoms if poly.covers(g)]
        missing = poly.difference(unary_union(triangles))
        if missing.area > 1e-7:
            triangles.extend(constrained_delaunay_triangles(missing).geoms)
        require(abs(sum(g.area for g in triangles) - poly.area) < 0.001, "incorrect triangulated area.")
        faces = []
        seen = {}
        for g in triangles:
            face = [coords[q] for q in list(g.exterior.coords)[:3]]
            faces.append(face)
            for i, c in enumerate(face):
                a, b = sorted([face[i - 1], face[i - 2]])
                if (a, b) in seen:
                    w = seen[a, b]
                    links.append(
                        [offset + w, offset + c, math.dist(points[w], points[c]), p["bend"] * 0.003]
                    )
                else:
                    seen[a, b] = c
                    links.append(
                        [offset + a, offset + b, math.dist(points[a], points[b]), p["stretch"] * 0.01]
                    )
        pins = {min(range(len(points)), key=lambda i: math.dist(q, points[i])) for q in p["pins"]}
        if "patch" in p:
            surface = tailor.mapping(tailor.table(p), points)
            xyz = [world(p, q, s) for q, s in zip(points, surface)]
        else:
            xyz = [world(p, q) for q in points]
        for j, q in enumerate(xyz):
            nodes.append([*q, *q, 0 if j in pins else 170 / p["mass"], 1 - 2.6 / p["mass"]])
        parts.append(
            dict(
                id=pid,
                xy=points,
                grain=p["grain"],
                mass=p["mass"],
                stretch=p["stretch"],
                bend=p["bend"],
                offset=offset,
                faces=faces,
                edges=ranges,
                pins=sorted(pins),
                darts=crease,
            )
        )
    joins = dartlinks
    bindings = {s["id"]: [] for s in d["seams"]}
    for sid, pair in samples:
        a, b = [idx[k] if k in idx else idx[k[0], k[1], 1] for k in pair]
        if a != b:
            joins.append([a, b])
            bindings[sid].append([a, b])
    links.extend([a, b, 0, 1] for a, b in joins)
    require(len(nodes) <= 12000, "use a coarser mesh.")
    return dict(
        measurements={p["id"]: tailor.current(p, boundary(p)) for p in d["panels"]},
        parts=parts,
        nodes=nodes,
        links=links,
        joins=joins,
        lengths=lengths,
        bindings=bindings,
        decisions=decisions,
        issues=issues,
        profile=profile(d["avatar"]) if d["avatar"] and not d.get("form") else [],
        lscm=tailor.has_igl(),
        body=tailor.form(d["avatar"], d["form"]) if d.get("form") and d["avatar"] else None,
    )


def find(items, key, kind):
    item = next((v for v in items if v["id"] == key), None)
    require(item is not None, kind + " not found · " + str(key))
    return item


def resize(p, e, length):
    require(
        type(length) in (float, int) and 0 < length < 10000, "length must be positive and in mm."
    )
    edges = p["edges"]
    end = edges[(edges.index(e) + 1) % len(edges)]
    for _ in range(5):
        old = LineString(edge_path(e, end["a"])).length
        if abs(old - length) < 1e-6:
            return

        def scale(q):
            return [a + (b - a) * length / old for a, b in zip(e["a"], q)]

        end["a"] = scale(end["a"])
        if e.get("c"):
            e["c"] = scale(e["c"])
    require(abs(LineString(edge_path(e, end["a"])).length - length) < 0.01, "curve measurement did not converge.")


def operate(d, op=None):
    if op is not None:
        require(isinstance(op, dict) and isinstance(op.get("kind"), str), "invalid operation.")
    token = None
    if op and op["kind"] in ("cut", "join", "sew", "split", "flatten", "create"):
        seed = digest([[p["id"] for p in d["panels"]], [s["id"] for s in d["seams"]], op])
        token = _transaction.set((uuid.UUID(hex=seed[:32]), count()))
    try:
        return _operate(d, deepcopy(op))
    except (KeyError, IndexError, StopIteration, TypeError) as exc:
        raise ValueError("missing or invalid operation field.") from exc
    finally:
        if token is not None:
            _transaction.reset(token)


def _operate(d, op):
    d = deepcopy(d)
    validate(d)
    if op:
        k = op["kind"]
        if k in ("resize", "notch", "bend", "straight", "dart"):
            p = find(d["panels"], op["panel"], "panel")
            e = find(p["edges"], op["edge"], "edge")
            if k == "resize":
                resize(p, e, op["mm"])
            elif k == "notch":
                e["marks"] = op["marks"]
            elif k == "dart":
                p["darts"] = [a for a in p.get("darts", []) if a["edge"] != e["id"]]
                if not op.get("remove"):
                    p["darts"].append(dict(edge=e["id"], width=op["width"], depth=op["depth"]))
            else:
                for key in ("knots", "weights", "c"):
                    e.pop(key, None)
                if k == "bend":
                    a, b = e["a"], p["edges"][(p["edges"].index(e) + 1) % len(p["edges"])]["a"]
                    e["c"] = vec(
                        op.get(
                            "control",
                            [
                                (a[0] + b[0]) / 2 + 0.24 * (b[1] - a[1]),
                                (a[1] + b[1]) / 2 - 0.24 * (b[0] - a[0]),
                            ],
                        )
                    )
        elif k in ("unsew", "ease"):
            s = find(d["seams"], op["id"], "seam")
            if k == "unsew":
                d["seams"].remove(s)
            else:
                s["ease"] = op["ease"]
        elif k == "sew":
            require(type(op.get("reverse", False)) == bool, "invalid seam direction.")
            b = op["b"]
            if op.get("reverse"):
                b = [*b[:2], b[3], b[2]]
            s = seam(op["a"], b, op.get("ease", False))
            if "id" in op:
                s["id"] = op["id"]
            d["seams"].append(s)
        elif k == "extend":
            panel = find(d["panels"], op["panel"], "panel")
            require(
                d.get("form")
                and panel.get("patch", {}).get("version") == d["form"]
                and d["avatar"] == panel["patch"]["size"],
                "select the original form for this panel.",
            )
            tailor.extend(panel, boundary(panel))
        elif k == "place":
            find(d["panels"], op["panel"], "panel")["pose"] = vec(op["pose"], 5)
        elif k == "pin":
            p = find(d["panels"], op["panel"], "panel")
            if "point" in op:
                require("points" not in op, "choose one pin operation.")
                q = vec(op["point"])
                # Toggle by material point. Vertex indices change on remeshing.
                part_mesh = find(mesh(d)["parts"], p["id"], "panel")
                xy = part_mesh["xy"]

                def nearest(a):
                    return min(range(len(xy)), key=lambda i: math.dist(a, xy[i]))

                j = nearest(q)
                require(math.dist(q, xy[j]) < 1e-5, "pin missing from this mesh.")
                if j in part_mesh["pins"]:
                    p["pins"] = [a for a in p["pins"] if nearest(a) != j]
                else:
                    p["pins"].append(xy[j])
            else:
                points = op["points"]
                require(type(points) == list and len(points) <= 12000, "invalid pin list.")
                shape = boundary(p).buffer(0.001)
                require(all(shape.covers(Point(vec(q))) for q in points), "pin outside fabric.")
                p["pins"] = points
        elif k == "properties":
            p = find(d["panels"], op["panel"], "panel")
            changes = op["values"]
            require(type(changes) == dict and changes, "select a property.")
            for key, value in changes.items():
                if key == "print":
                    require(type(value) == bool, "invalid print selection.")
                elif key in ("name", "color"):
                    require(type(value) == str, "invalid panel data.")
                elif key == "fold":
                    require(
                        value is None or any(e["id"] == value for e in p["edges"]),
                        "invalid fold edge.",
                    )
                else:
                    require(
                        key in ("grain", "mass", "stretch", "bend", "allowance", "count")
                        and type(value) in (float, int),
                        "invalid numeric property.",
                    )
                p[key] = value
        elif k == "delete":
            pid = find(d["panels"], op["panel"], "panel")["id"]
            d["panels"] = [p for p in d["panels"] if p["id"] != pid]
            d["seams"] = [s for s in d["seams"] if pid not in (s["a"][0], s["b"][0])]
            if d.get("trace", {}).get("id") == pid:
                del d["trace"]
        elif k == "create":
            p = part([e["a"] for e in op["edges"]], f"panel {len(d['panels']) + 1}")
            for e, v in zip(p["edges"], op["edges"]):
                if "c" in v:
                    e["c"] = v["c"]
            d["panels"].append(p)
            d["draft"] = []
        elif k == "cut":
            cut(d, op["panel"], op["points"], op["sew"])
        elif k == "join":
            join(d, op["ids"])
        elif k == "flatten":
            if d.get("form"):
                proposal = tailor.prepare(d, op)
                if proposal:
                    return dict(design=d, mesh=mesh(d), proposal=proposal)
            else:
                flatten(d, op["ids"], op["offset"], op["ease"], op["auto"])
        elif k == "split":
            if d.get("form"):
                tailor.divide(d, op)
            else:
                bisect_region(d, op["id"])
        else:
            raise ValueError("unknown operation")
    if d.get("form"):
        d["penAnchors"] = [tailor.anchor(q) for q in d.get("pen", [])]
        for r in d["regions"]:
            r["anchors"] = [tailor.anchor(q) for q in r["points"]]
    return dict(design=d, mesh=mesh(d))


def migrate(doc):
    """Import the original measured boundaries, sewing paths and material marks."""
    d = empty()
    d["avatar"] = 1
    lookup = {}
    from cutting import cut_plan

    plan = cut_plan(dict(doc, lines=[]))
    placements = {}
    for i, src in enumerate(plan["panels"]):
        raw = src["points"]
        xy = [[x * 1000, y * 1000] for x, y in raw]
        left = min(x for x, y in xy)
        top = min(y for x, y in xy)
        dx = 35 - left
        dy = 40 - top + i * 80
        if i == 3:
            dx += max(x for x, y in xy) - left + 50
        placements[src["id"]] = (dx, dy)
        p = part([[x + dx, y + dy] for x, y in xy], src["id"], id=src["id"])
        width = doc["spec"]["waist_m"] * 500
        span = doc["spec"].get("sector_rad", 0.82)
        radius = width / span
        angle = math.pi if "back" in src["id"] else 0
        if len(xy) == 4:
            wrap = [dx + width / 2, dy, 0, 0, width, angle, 360]
            p["pins"] = [list(e["a"]) for e in p["edges"][:2]]
        else:
            wrap = [dx, dy - radius * math.cos(span / 2), radius, span, width, angle, 400]
        p.update(
            print=doc.get("print") == "stripe"
            or (doc.get("print") == "front" and src["id"].startswith("front")),
            wrap=wrap,
            bend=60 if doc["spec"].get("fabric") == "firm" else 22,
        )
        d["panels"].append(p)
        edges = p["edges"]
        if len(xy) == 4:
            groups = dict(bottom=[2], right=[1], left=[3])
        else:
            n = len(xy) // 2
            groups = dict(waist=list(range(n - 1)), right=[n - 1], left=[len(xy) - 1])
        for kind, indexes in groups.items():
            lookup[src["id"] + "." + kind] = [
                (p["id"], edges[j]["id"], math.dist(xy[j], xy[(j + 1) % len(xy)])) for j in indexes
            ]
        for m in plan.get("notches", []):
            if m["edge"].split(".")[0] != p["id"]:
                continue
            q = Point(m["point_m"][0] * 1000 + dx, m["point_m"][1] * 1000 + dy)
            key, path = min(paths(p).items(), key=lambda x: x[1].distance(q))
            next(e for e in edges if e["id"] == key).setdefault("marks", []).append(
                path.project(q, normalized=True)
            )
    for a, b in plan["seams"]:
        la, lb = lookup[a], lookup[b]
        require(len(la) == 1 or len(lb) == 1, "seam split required.")
        total = sum(x[2] for x in lb)
        f = 0
        for pid, e, length in lb:
            nxt = min(1, f + length / total)
            d["seams"].append(seam([*la[0][:2], 1 - f, 1 - nxt], [pid, e, 0, 1]))
            f = nxt
    for stroke in doc.get("lines", []):
        if stroke.get("cut"):
            continue
        pid = stroke["panel"]
        dx, dy = placements[pid]
        grid = doc["cloth"]["local_m"]
        cols = doc["cloth"]["columns"] // 2 + 1
        rows = len(grid) // cols
        guide = []
        for u, v, *_ in stroke["points"]:
            x, y = u * (cols - 1), v * (rows - 1)
            col, row = min(int(x), cols - 2), min(int(y), rows - 2)

            def uv(j):
                a, b = grid[j * cols + col : j * cols + col + 2]
                return [m + (n - m) * (x - col) for m, n in zip(a, b)]

            guide.append(
                [
                    offset + 1000 * (m + (n - m) * (y - row))
                    for m, n, offset in zip(uv(row), uv(row + 1), (dx, dy))
                ]
            )
        next(p for p in d["panels"] if p["id"] == pid)["guides"].append(guide)
    if any(s.get("cut") for s in doc.get("lines", [])):
        from panels import cuts

        for pid, info in cuts(doc).items():
            dx, dy = placements[pid]
            parent = next(p for p in d["panels"] if p["id"] == pid)
            children = []
            for i, src in enumerate(info["panels"]):
                shape = Polygon([(dx + 1000 * x, dy + 1000 * y) for x, y in src["points"]])
                q = child(parent, shape, " " + str(i + 1))
                q["id"] = src["id"]
                children.append(q)
            rebind(d, [parent], children, True)
    return d


def preview(doc):
    d = doc["design"]
    polys = []
    for p in d["panels"]:
        pts = [q for line in paths(p).values() for q in list(line.coords)[:-1]]
        xyz = tailor.mapping(tailor.table(p), pts) if "patch" in p else [None] * len(pts)
        coords = [world(p, q, s)[:2] for q, s in zip(pts, xyz)]
        polys.append(dict(points=coords, color=p["color"], print=p["print"]))
    return polys
