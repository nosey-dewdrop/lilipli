"""Drive normal browser controls. Record a single page across app restarts and actors."""

import os, sys, json, signal, subprocess, math, io, zipfile, xml.etree.ElementTree as ET
from pathlib import Path
from playwright.sync_api import sync_playwright
from pypdf import PdfReader
import ezdxf

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import workshop as w
from design import unpack

out = Path(sys.argv[1]).resolve()
out.mkdir()
record = "--video" in sys.argv
alt = "--alt" in sys.argv
mount = "--assembly" in sys.argv
procs = []
log = (out / "servers.log").open("w")


def start(name):
    cmd = [root / "launch", "--actor", name, "--port", "0"]
    proc = subprocess.Popen(
        cmd,
        cwd=out,
        env=dict(os.environ, LILIPLI_HOME=str(out / "data")),
        stdout=subprocess.PIPE,
        stderr=log,
        text=True,
    )
    procs.append(proc)
    print("start", proc.pid, cmd, file=log, flush=True)
    url = proc.stdout.readline().strip().split()[-1]
    assert url.startswith("http://127.0.0.1:")
    return url


def stop():
    proc = procs.pop()
    proc.send_signal(signal.SIGINT)
    status = proc.wait(timeout=10)
    print("exit", proc.pid, status, file=log, flush=True)
    assert status == 0


def read(name, n):
    return json.loads((out / "data" / "profiles" / name / f"v{n}.json").read_bytes())


def verify(blob, packet):
    d = unpack(packet)
    lines, lengths, issues = w.validate(d)
    assert not issues
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        plan = json.loads(z.read("layout.json"))
        assert plan["version"] == packet["version"] and plan["checksum"] == packet["source"]
        assert plan["seams"] == d["seams"] and plan["spec"]["lengths_mm"] == lengths
        svg = ET.fromstring(z.read("pieces.svg"))
        assert svg.attrib["width"].endswith("mm") and "100 mm" in "".join(svg.itertext())
        doc = ezdxf.read(io.StringIO(z.read("pieces.dxf").decode()))
        assert doc.units == ezdxf.units.MM
        assert "M0 -7v4m0 -2h100m0 -2v4" in z.read("pieces.svg").decode()
        assert any(
            e.dxf.start.distance(e.dxf.end) == 100 and e.dxf.start.y == 6
            for e in doc.modelspace().query("LINE")
        )
        assert any(
            e.dxf.text == "100 mm / v" + str(plan["version"]) for e in doc.modelspace().query("TEXT")
        )
        assert "100 mm · v" + str(plan["version"]) in "".join(svg.itertext())
        entities = {e.dxf.layer: e for e in doc.modelspace().query("LWPOLYLINE")}
        assert len(plan["pieces"]) == len(d["panels"])
        errors = []
        for p in plan["pieces"]:
            pid = p["id"]
            q = next(x for x in d["panels"] if x["id"] == pid)
            assert p["name"] == q["name"] and p["grain_deg"] == q["grain"] and p["fold"] == q["fold"]
            assert p["count"] == q["count"] and p["allowance"] == q["allowance"]
            assert len(p["marks"]) >= 3 * sum(s[k][0] == pid for s in d["seams"] for k in ("a", "b"))
            if q.get("darts"):
                assert p["darts"] and entities[pid + "_dart"]
                assert svg.find("./{*}g[@id='" + pid + "']/{*}polyline[@data-role='dart']") is not None
            dx, dy = p["offset_mm"]
            actual = list(w.boundary(q).exterior.coords)
            assert len(actual) == len(p["sew"])
            assert max(math.dist((x + dx, y + dy), a) for (x, y), a in zip(actual, p["sew"])) < 1e-6
            group = svg.find("./{*}g[@id='" + pid + "']")
            assert len(p["labels"]) == len({(round(x, 5), round(y, 5)) for x, y in p["marks"]})
            assert len(group.findall("./{*}line[@data-role='arrow']")) == 2
            assert len(group.findall("./{*}line[@data-role='notch']")) == len(p["labels"])
            for layer in ["cut", "sew", "grain"]:
                tag = group.find("./{*}polyline[@data-role='" + layer + "']")
                pts = [tuple(map(float, v.split(","))) for v in tag.attrib["points"].split()]
                assert len(pts) == len(p[layer])
                errors.extend(math.dist(a, b) for a, b in zip(pts, p[layer]))
                ent = entities[pid + "_" + layer]
                xy = [(x, -y) for x, y in ent.get_points("xy")]
                if ent.closed:
                    xy.append(xy[0])
                assert len(xy) == len(pts)
                assert max(math.dist(a, b) for a, b in zip(xy, p[layer])) < 1e-6
        assert max(errors) < 0.0001
        for kind, width, height in [("A4", 210, 297), ("A0", 841, 1189)]:
            pages = PdfReader(io.BytesIO(z.read(kind + ".pdf"))).pages
            assert len(pages) == math.prod(plan["tiles"][kind])
            for page in pages:
                for a, b in [(page.mediabox.width, width), (page.mediabox.height, height)]:
                    assert abs(float(a) * 25.4 / 72 - b) < 0.001
                assert (
                    "100 mm" in page.extract_text()
                    and "lilipli v" + str(plan["version"]) in page.extract_text()
                )
                if any(p.get("darts") for p in plan["pieces"]):
                    assert "d1" in page.extract_text()
                content = page.get_contents().get_data()
                assert b"12 10 m 112 10 l" in content and b"2.834646" in content
                paths = []
                for operands, op in page.get_contents().operations:
                    if op == b"m":
                        points = [tuple(map(float, operands))]
                    if op == b"l":
                        points.append(tuple(map(float, operands)))
                    if op == b"S" and len(points) > 3:
                        paths.append(points)
                    if op == b"S":
                        points = []
                expected = [q[key] for q in plan["pieces"] for key in ("cut", "sew")]
                assert len(paths) == len(expected)
                for src, dst in zip(expected, paths):
                    assert len(src) == len(dst)
                    assert max(math.dist(a, b) for a, b in zip(src, dst)) < 0.001
        print(
            "package",
            plan["tiles"],
            len(lengths),
            "seams",
            len(errors),
            "coords, max error mm",
            max(errors),
            flush=True,
        )
        return plan


def run(page):
    p = page
    p.set_default_timeout(6000)
    errors = []
    p.on("pageerror", lambda e: errors.append(e.stack))
    p.on("dialog", lambda msg: msg.accept())

    def pause(n=350):
        p.wait_for_timeout(n if record else 40)

    def wait(error=False):
        p.wait_for_selector("body[data-busy=no]")
        assert not errors, errors
        if not error:
            assert not p.locator("#status.error:visible,#feedback.error:visible").count(), p.inner_text(
                "#bar"
            )
        pause(320)

    def go(url):
        p.goto(url)
        wait()
        pause(900)

    def snap(name):
        print(name, p.inner_text("#bar"), p.inner_text("#stats"), p.inner_text("#live"), flush=True)
        p.screenshot(path=out / (name + ".png"))
        pause(950)

    def click(id, error=False):
        p.click("#" + id)
        wait(error)

    def mode(name):
        p.click("[data-mode=" + name + "]")
        pause()

    def choose(key, index):
        p.select_option("#" + key, index=index)
        wait()

    scale = 1
    center = 400

    def screen(x, y):
        r = p.locator("#scene").bounding_box()
        k = min(r["width"] / 650, r["height"] / 970) * scale
        return r["x"] + r["width"] / 2 + x * k, r["y"] + r["height"] / 2 + (y - center) * k

    def board(x, y):
        r = p.locator("#map").bounding_box()
        k = min(r["width"], r["height"]) / 800
        return r["x"] + r["width"] / 2 + (x - 400) * k, r["y"] + r["height"] / 2 + (y - 400) * k

    def point(q):
        p.mouse.move(*q, steps=4)
        p.mouse.click(*q)
        wait()

    def drag(a, b):
        p.mouse.move(*a)
        p.mouse.down()
        p.mouse.move(*b, steps=14)
        pause()
        p.mouse.up()
        wait()

    def version(n):
        return p.locator("#versions").input_value() == str(n)

    def download(id):
        with p.expect_download(timeout=6000) as ev:
            click(id)
        dl = ev.value
        path = out / dl.suggested_filename
        dl.save_as(path)
        return path

    def post(title, allow=True, private=False):
        click("social")
        p.fill("#title", title)
        p.set_checked("#allow", allow)
        p.select_option("#visibility", "private" if private else "public")
        click("publish")
        pause(800)
        click("back")

    home = start("ada")
    go(home)
    click("new")
    snap("empty")
    if "--partial" in sys.argv:
        for x, y, u, v in [(110, 155, 300, 415), (385, 140, 535, 255), (390, 285, 510, 430)]:
            mode("rect")
            point(board(x, y))
            point(board(u, v))
        choose("panel", 0)
        choose("edge", 1)
        click("notch")
        click("save")
        download("file").rename(out / "start.json")
        for j in (1, 2):
            choose("panel", 0)
            choose("edge", 1)
            p.fill("#from", str(10 if j == 1 else 50))
            p.fill("#to", str(50 if j == 1 else 90))
            click("first")
            choose("panel", j)
            choose("edge", 3)
            p.fill("#from", "10")
            p.fill("#to", "90")
            click("second")
            p.check("#reverse")
            click("sew", True)
            assert "difference" in p.inner_text("#status")
            snap("decision" + str(j))
            p.get_by_text("ease", exact=True).click()
            wait()
        snap("partial")
        mode("slash")
        point(board(160, 226))
        point(board(215, 226))
        click("cut")
        snap("split")
        click("tick")
        snap("partial-solve")
        download("journal")
        click("save")
        packet = json.loads(download("file").read_bytes())
        d = packet["recipe"]
        assert len(d["panels"]) == 4 and len(d["seams"]) == 3
        assert all(s["ease"] and s["b"][2] > s["b"][3] for s in d["seams"])
        assert sum(len(e.get("marks", [])) for panel in d["panels"] for e in panel["edges"]) == 1
        with (out / "cli.log").open("wb") as file:
            subprocess.run(
                [
                    sys.executable,
                    root / "assembly.py",
                    "start.json",
                    "--ops",
                    "operations.json",
                    "--out",
                    "replayed",
                ],
                cwd=out,
                stdout=file,
                check=True,
            )
        assert json.loads((out / "replayed" / "design.json").read_bytes()) == packet
        verify(download("export").read_bytes(), packet)
        return
    if "--views" in sys.argv:
        import dressform as form

        body = form.form(1)
        measurements = []
        for n, (yaw, tilt) in enumerate([(0, 0), (20, 0), (20, 60)], 1):
            click("new")
            choose("avatar", 1)
            if yaw:
                click("right")
            if tilt:
                click("shoulder")
            center, scale = (140, 1.48) if tilt else (400, 1)
            a, b = math.radians(yaw), math.radians(tilt)
            queries = [[45, 92], [98, 92], [98, 130], [45, 130]]
            for q in queries:
                x, y, z = form.sample(body, q)
                point(
                    screen(
                        x * math.cos(a) - z * math.sin(a),
                        center
                        + (y - center) * math.cos(b)
                        + (x * math.sin(a) + z * math.cos(a)) * math.sin(b),
                    )
                )
            click("close3")
            snap("view" + str(n))
            click("flatten")
            click("save")
            piece = read("ada", n)["design"]["panels"][0]
            paths = w.paths(piece)
            lengths = [line.length for line in paths.values()]
            err = max(
                math.dist(form.sample(body, x), form.sample(body, y))
                for x, y in zip(queries, piece["patch"]["outline"])
            )
            print("view", yaw, tilt, err, lengths)
            assert err < 0.01
            measurements.append(lengths)
        assert max(max(v) - min(v) for v in zip(*measurements)) < 0.01
        click("new")
        choose("avatar", 1)
        center, scale = 400, 1
        for _ in range(5):
            click("right")
        side = [[255, 296], [255, 355], [367, 357], [367, 292]]
        for k, q in enumerate(side):
            if k == 2:
                click("rear")
            x, y, z = form.sample(body, q)
            a = math.radians(100 if k < 2 else 180)
            point(screen(x * math.cos(a) - z * math.sin(a), y))
        click("close3")
        click("flatten")
        click("save")
        patch = read("ada", 4)["design"]["panels"][0]["patch"]
        assert (
            len(patch["outline"]) == len(side)
            and max(math.dist(a, b) for a, b in zip(side, patch["outline"])) < 0.01
        )
        snap("side-to-back")
        for name in ("atelier-v2", "atelier-dart", "wander-front", "wander-back"):
            p.set_input_files("#upload", root / "examples" / (name + ".json"))
            wait()
            p.set_input_files("#upload", root / "examples" / (name + ".zip"))
            wait()
            assert p.locator("#check").is_visible()
            snap(name)
            click("leave")
        return
    if "--form" in sys.argv:
        if not mount:
            click("save")
        choose("avatar", 5 if alt else 1)
        if alt:
            click("rear")
            for x, y in [(-116, 146), (-45, 108), (28, 169), (39, 278), (-80, 323)]:
                point(screen(x, y))
            click("close3")
            snap("back")
        else:
            point(screen(8, 150))
            point(screen(116, 155))
            click("arc3")
            snap("front")
            click("shoulder")
            snap("shoulder")
            click("home")
            click("right")
            point(screen(85, 310))
            point(screen(-31, 318))
            click("close3")
            snap("turned")
            click("home")
            for x, y in [(8, 150), (8, 318), (-38, 296), (-50, 166)]:
                point(screen(x, y))
            click("close3")
        snap("drawn")
        if "--igl" in sys.argv:
            p.select_option("#method", "lscm")
        if not alt:
            p.fill("#limit", "11")
            p.fill("#shear", "9")
            click("flatten", True)
            assert "limit exceeded" in p.inner_text("#dev")
            click("focus3", True)
            snap("proposal")
            click("split")
            snap("divided")
        click("flatten", True)
        print(p.inner_text("#dev"), p.inner_text("#pairs"))
        assert not p.locator("#regionBox").is_visible()
        snap("flat")
        while p.get_by_text("ease", exact=True).count():
            p.get_by_text("ease", exact=True).first.click()
            wait(True)
        choose("panel", 0)
        choose("edge", 0 if alt else 2)
        click("bendEdge")
        snap("curve-edit")
        if not alt:
            click("home")
        mode("pin")
        point(screen(-60, 164) if alt else screen(29, 176))
        if not alt:
            point(screen(-21, 177))
            point(screen(96, 182))
        click("focus3")
        p.check("#self")
        if mount:
            import numpy as np

            if "--wasm" in sys.argv:
                p.select_option("#backend", "compare")

            def tick():
                click("reset")
                with p.expect_response(lambda r: r.url.endswith("/step")) as response:
                    click("tick")
                if "--wasm" in sys.argv:
                    print("compare", p.inner_text("#delta"))
                    assert p.locator("#delta").is_visible() and "0.0000000 mm" in p.inner_text("#delta")
                reply = response.value
                assert reply.status == 200
                req = reply.request.post_data_json
                assert req["mode"] == "continuous"
                return req["mesh"], np.frombuffer(reply.body(), dtype="<f8").reshape(-1, 8)

            choose("panel", 0)
            click("print")
            click("save")
            assert version(1)
            initial = read("ada", 1)
            download("file").rename(out / "start.json")
            snap("initial")
            choose("edge", 0 if alt else 2)
            target = round(float(p.input_value("#mm"))) + 5
            p.fill("#mm", str(target))
            click("resize")
            assert abs(float(p.input_value("#mm")) - target) < 0.01
            click("remeasure")
            print("current", p.inner_text("#metrics"))
            snap("resized")
            if "--extend" in sys.argv:
                assert p.locator("[data-gap]").count() > 0
                click("extend")
                snap("preview")
                click("cancelExt")
                assert p.locator("[data-gap]").count() > 0
                click("extend")
                click("confirmExt")
                assert p.locator("[data-gap]").count() == 0
                assert p.locator("[data-extension]").count() > 0
                click("undo")
                assert p.locator("[data-gap]").count() > 0
                click("redo")
                click("remeasure")
                assert "mapped" in p.inner_text("#metrics") and "outside" not in p.inner_text("#metrics")
                assert abs(float(p.input_value("#mm")) - target) < 0.01
                snap("extended")
            if not alt:
                choose("panel", 1)
                choose("edge", 3)
                click("notch")
                click("home")
                mode("style")
                point(screen(23, 221))
                point(screen(50, 232))
                click("focus3")
                snap("style")
                click("cutsew")
                snap("joined")
                assert "4 panels" in p.inner_text("#meta")
                p.fill("#depth", "60")
                p.press("#depth", "Tab")
                wait()
                p.locator("#pairs .row").last.get_by_text("unpick").click()
                wait()
                snap("apart")
                free, freeframe = tick()
                snap("released")
                released_text = p.inner_text("#live")
                click("sew")
                snap("restored")
            mesh, positions = tick()
            snap("computed")
            with p.expect_response(lambda r: r.url.endswith("/strain")) as measure:
                click("strain")
            strain = measure.value.json()["document"]
            if p.locator("#hotspot").is_visible():
                click("hotspot")
            assert p.input_value("#panel") == strain["peak"] and "peak" in p.inner_text("#loaded")
            assert "sewn" in p.inner_text("#live") or alt
            assert p.locator("[data-load]").count() == 1
            snap("strain")
            computed_text = p.inner_text("#live")
            if "--wasm" in sys.argv:
                p.select_option("#backend", "wasm")
                requests = []

                def count(r):
                    requests.append(r.url)

                p.on("request", count)
                p.context.set_offline(True)
                try:
                    for _ in range(3):
                        click("tick")
                    assert not requests and "wasm · 8 steps" in p.inner_text("#delta")
                    snap("offline")
                finally:
                    p.context.set_offline(False)
                    p.remove_listener("request", count)
                p.select_option("#backend", "compare")
            click("save")
            assert version(2)
            download("journal")
            assert read("ada", 1) == initial
            saved = download("file").rename(out / "edited.json")
            packet = json.loads(saved.read_bytes())
            pattern = download("export").rename(out / "edited.zip")
            plan = verify(pattern.read_bytes(), packet)
            if not alt:
                ops = json.loads((out / "operations.json").read_bytes())["operations"]
                assert ops[-1]["id"] == ops[-2]["id"] and ops[-1]["kind"] == "sew"
                key = ops[-1]["id"]
                assert key not in free["bindings"] and len(mesh["bindings"][key]) > 1

                def gap(m, frame):
                    flat = {a["id"]: a for a in m["parts"]}

                    def nearest(node):
                        a = next(
                            x for x in mesh["parts"] if x["offset"] <= node < x["offset"] + len(x["xy"])
                        )
                        q = a["xy"][node - a["offset"]]
                        part = flat[a["id"]]
                        # Compare identical material points even if seam samples disappeared.
                        edge = next(op[1] for op in [ops[-1]["a"], ops[-1]["b"]] if op[0] == a["id"])
                        seq = part["edges"][edge]
                        for u, v in zip(seq, seq[1:]):
                            x, y = np.array(part["xy"])[[u, v]]
                            dif = y - x
                            t = np.clip((q - x) @ dif / (dif @ dif), 0, 1)
                            if np.linalg.norm(q - (x + t * dif)) < 1e-6:
                                return (1 - t) * frame[part["offset"] + u, :3] + t * frame[
                                    part["offset"] + v, :3
                                ]
                        raise AssertionError((q, seq))

                    return np.mean(
                        [np.linalg.norm(nearest(i) - nearest(j)) for i, j in mesh["bindings"][key]]
                    )

                print("8 steps mm, free/sewn", gap(free, freeframe), gap(mesh, positions))
                assert gap(free, freeframe) > gap(mesh, positions) + 1
                assert f"open {gap(free, freeframe):.2f} mm" in released_text
                assert f"sewn {gap(mesh, positions):.2f} mm" in computed_text
            cmd = [
                sys.executable,
                root / "assembly.py",
                "start.json",
                "--ops",
                "operations.json",
                "--out",
                "replayed",
                "--steps",
                "8",
                "--contact",
                "continuous",
            ]
            with (out / "cli.log").open("wb") as file:
                subprocess.run(cmd, cwd=out, stdout=file, check=True)
            result = out / "replayed"
            actual = json.loads((result / "design.json").read_bytes())
            assert actual == packet, (actual["source"], packet["source"])
            assert verify((result / "pattern.zip").read_bytes(), actual) == plan
            report = json.loads((result / "metrics.json").read_bytes())
            assert report["checksum"] == packet["source"]
            assert report["simulation"]["peak"] == strain["peak"]
            assert set(report["simulation"]["strain"]) == set(strain["strain"])
            for measured_part, values in strain["strain"].items():
                actual_probe = report["simulation"]["strain"][measured_part]
                assert all(abs(v - actual_probe[k]) < 1e-6 for k, v in values.items())
            if not alt:
                assert abs(report["seams"][-1]["gap_mm"] - gap(mesh, positions)) < 1e-6
            delta = np.max(
                np.abs(np.asarray(json.loads((result / "frame.json").read_bytes())["nodes"]) - positions)
            )
            print("CLI version, frame error mm", packet["source"], delta)
            assert delta < 1e-6
        else:
            click("run")
            p.wait_for_function("document.querySelector('#live').textContent.includes('steps')")
            pause(1250)
            click("run")
            assert "steps" in p.inner_text("#live")
            snap("contact")
            click("reset")
            if not alt:
                click("home")
                mode("style")
                point(screen(23, 221))
                point(screen(50, 232))
                click("focus3")
                snap("style")
                click("cutsew")
                snap("joined")
                joined = int(p.inner_text("#live").split()[3])
                assert "4 panels" in p.inner_text("#meta")
                p.locator("#pairs .row").last.get_by_text("unpick").click()
                wait()
                snap("apart")
                assert int(p.inner_text("#live").split()[3]) < joined
                click("run")
                p.wait_for_function("document.querySelector('#live').textContent.includes('steps')")
                pause(700)
                click("run")
                snap("free")
                click("undo")
                click("redo")
                for _ in range(4):
                    click("undo")
                click("reset")
                assert "3 panels · 2 seams" in p.inner_text("#meta")

    else:
        mode("curve")
        contour = (
            [(180, 135), (537, 169), (628, 359), (502, 629), (156, 555)]
            if not alt
            else [(180, 211), (510, 170), (650, 600), (208, 560)]
        )
        for q in contour:
            point(board(*q))
        click("finish")
        snap("free")
        assert "1 panel" in p.inner_text("#meta")
        if alt:
            before = p.input_value("#mm")
            p.fill("#mm", "-40")
            click("resize", True)
            assert "pozitif" in p.inner_text("#status") and p.input_value("#mm") == before
            click("straight")
            click("undo")
        mode("pin")
        point(screen(-145, 203))
        if "--learned" in sys.argv:
            click("save")
            download("file").rename(out / "cloth.json")
            packet = json.loads((out / "cloth.json").read_bytes())
            assert packet["recipe"]["panels"][0]["pins"]
            verify(download("export").rename(out / "cloth.zip").read_bytes(), packet)
            for backend in ["native", "nedo", "nedo-compact"]:
                click("reset")
                p.select_option("#backend", backend)
                for _ in range(7):
                    click("tick")
                with p.expect_response(lambda r: r.url.endswith("/step")) as ev:
                    click("tick")
                resp = ev.value
                assert resp.ok, resp.text()
                p.wait_for_function("document.querySelector('#live').textContent.includes('steps')")
                assert "64 steps" in p.inner_text("#live")
                (out / (backend + ".bin")).write_bytes(resp.body())
                with p.expect_response(lambda r: r.url.endswith("/strain")) as data:
                    click("strain")
                assert p.locator("[data-load]").count() == 1
                (out / (backend + ".json")).write_text(
                    json.dumps(next(iter(data.value.json()["document"]["strain"].values())))
                )
                click("right")
                click("right")
                snap(backend)
                click("home")
            click("reset")
            assert not p.locator("#loaded").is_visible()
            p.check("#self")
            click("tick", True)
            assert "self-contact" in p.inner_text("#status")
            assert read("ada", 1)["design"] == packet["recipe"]
            p.uncheck("#self")
            click("reset")
            click("clearPins")
            point(screen(-120, 214))
            for key, value in [("mass", "215"), ("grain", "17")]:
                p.fill("#" + key, value)
                p.press("#" + key, "Tab")
                wait()
            click("print")
            click("save")
            revised = json.loads(download("file").rename(out / "grain.json").read_bytes())
            assert revised["version"] == 2
            q = revised["recipe"]["panels"][0]
            assert q["grain"] == 17 and q["mass"] == 215 and q["print"] and len(q["pins"]) == 1
            assert q["pins"] != packet["recipe"]["panels"][0]["pins"]
            assert read("ada", 1)["design"] == packet["recipe"]
            download("journal")
            plan = verify(download("export").rename(out / "grain.zip").read_bytes(), revised)
            click("reset")
            with p.expect_response(lambda r: r.url.endswith("/step")) as ev:
                click("tick")
            click("strain")
            snap("grain")
            import numpy as np

            with (out / "cli.log").open("wb") as file:
                subprocess.run(
                    [
                        sys.executable,
                        root / "assembly.py",
                        "cloth.json",
                        "--ops",
                        "operations.json",
                        "--solver",
                        "nedo-compact",
                        "--out",
                        "replayed",
                    ],
                    cwd=out,
                    stdout=file,
                    check=True,
                )
            folder = out / "replayed"
            assert json.loads((folder / "design.json").read_bytes()) == revised
            assert verify((folder / "pattern.zip").read_bytes(), revised) == plan
            simulated = json.loads((folder / "frame.json").read_bytes())
            assert simulated["solver"] == "nedo-compact"
            assert (
                np.max(
                    abs(
                        np.array(simulated["nodes"])
                        - np.frombuffer(ev.value.body(), dtype="<f8").reshape(-1, 8)
                    )
                )
                < 1e-6
            )
            return
        movements = []
        if "--pull" in sys.argv:
            p.check("#self")

            def witness(request):
                if request.url.endswith("/step"):
                    q = request.post_data_json
                    if q["mode"] == "continuous":
                        movements.append(
                            max([math.dist(r[:3], r[3:6]) for r in q["mesh"]["nodes"] if not r[6]] + [0])
                        )

            p.on("request", witness)
        mode("pull")
        if "--pull" in sys.argv:
            p.mouse.move(*screen(80, 400))
            p.mouse.down()
            p.mouse.move(*screen(237, 330))
            p.mouse.up()
            p.wait_for_function(
                "document.querySelector('#live').textContent.includes('steps') && parseInt(document.querySelector('#live').textContent)>=32"
            )
        else:
            drag(screen(80, 400), screen(237, 330))
        p.wait_for_function("document.querySelector('#live').textContent.includes('steps')")
        pause(700)
        click("run")
        snap("pulled")
        if "--pull" in sys.argv:
            print("held sweep mm", movements)
            assert max(movements) > 160 and movements[-1] == 0
            return
        mode("edit")
        knob = p.locator("[data-control]").first.bounding_box()
        v = (knob["x"] + knob["width"] / 2, knob["y"] + knob["height"] / 2)
        before = p.input_value("#mm")
        drag(v, (v[0] - 5, v[1] - 31))
        assert before != p.input_value("#mm")
        snap("curve")
        if alt:
            # Draw on the deformed cloth, then cut along the saved rest coordinates.
            click("fold")
            mode("style")
            point(screen(-145, 290))
            point(screen(-52, 290))
            click("guide")
            click("useGuide")
            click("cut")
            assert "2 panels" in p.inner_text("#meta")
            assert p.locator("#edge option").count() < 10
            snap("fold-cut")
            click("undo")
            click("cancel")
        click("delete")
        click("save")
        assert read("ada", 1)["design"]["panels"] == []
        stop()
        go(start("ada"))
        assert version(1)
        choose("avatar", 4)
        if alt:
            for x, y in [(-80, 142), (75, 150)]:
                point(screen(x, y))
            click("arc3")
            point(screen(82, 229))
            point(screen(-94, 215))
            click("close3")
            click("correct")
            drag(screen(82, 229), screen(91, 237))
            click("flatten")
            assert "1 panel" in p.inner_text("#meta")
            snap("surface-curve")
            click("new")
            choose("avatar", 4)
            for x, y in [(-90, 230), (90, 230), (85, 410), (-70, 410)]:
                point(screen(x, y))
            click("close3")
            click("flatten", True)
            assert "weft" in p.inner_text("#status")
            snap("rejected")
            click("split")
            click("flatten", True)
            assert "difference" in p.inner_text("#status")
            p.locator("#pairs").get_by_text("ease").click()
            wait()
            snap("corrected")
            click("new")
            choose("avatar", 4)
        click("left")
        for x, y in [(-111, 145), (61, 145), (54, 260), (-109, 264)]:
            point(screen(x, y))
        click("close3")
        click("right")
        click("right")
        for x, y in [(-61, 145), (112, 153), (104, 260), (-54, 260)]:
            point(screen(x, y))
        click("close3")
        snap("regions")
        click("flatten")
        click("home")
        mode("orbit")
        a = screen(0, 400)
        drag(a, (a[0], a[1] + 96))
        center = 400 - 96 * 970 / p.locator("#scene").bounding_box()["height"]
        for _ in range(3):
            click("more")
            scale *= 1.25
        snap("flat")
        assert "2 panels · 1 seam" in p.inner_text("#meta")
        click("bendEdge")
        snap("crease")
        mode("style")
        point(screen(-119, 213))
        point(screen(-28, 213))
        snap("line")
        click("cutsew" if alt else "cut")
        snap("cut")
        assert "3 panels" in p.inner_text("#meta")
        mode("move")
        drag(screen(-80, 245), screen(-160, 327))
        snap("separated")
        if alt:
            # Keep a real dart on an unsewn straight edge of the second surface.
            choose("panel", 0)
            choose("edge", 1)
            p.get_by_text("dart · straight edge").click()
            p.fill("#intake", "18")
            p.fill("#dartDepth", "48")
            click("dart")
            snap("dart")
            p.get_by_text("dart · straight edge").click()
            choose("panel", 2)
            click("origin")
            p.locator("#pairs .row").last.get_by_text("unpick").click()
            wait()
            assert "2 seams" in p.inner_text("#meta")
        if not alt:
            # Match the two new horizontal edges by their visible coordinates.
            shared = []
            for i in [1, 2]:
                choose("panel", i)
                group = p.locator("#map g").nth(i)
                paths = group.locator("path[data-key]").evaluate_all(
                    "els=>els.filter(e=>e.getAttribute('stroke')!='transparent').map(e=>[e.getPointAtLength(0).y,e.getPointAtLength(e.getTotalLength()).y,e.getTotalLength()])"
                )
                print("edges", i, paths, flush=True)
                shared.append(paths)
            choices = [
                (abs(y - z) + abs(v - u) + abs(y - v) + abs(n - m), i, j)
                for i, (y, z, n) in enumerate(shared[0])
                for j, (v, u, m) in enumerate(shared[1])
            ]
            score, i, j = min(choices)
            assert score < 0.1
            choose("panel", 1)
            choose("edge", i)
            click("first")
            choose("panel", 2)
            choose("edge", j)
            click("second")
            snap("direction")
            click("sew")
            snap("sewn")
            assert "3 seams" in p.inner_text("#meta")
            mode("pin")
            point(screen(82, 164))
            click("run")
            p.wait_for_function("document.querySelector('#live').textContent.includes('steps')")
            pause(1250)
            click("run")
            snap("held")
            p.locator("#pairs .row").last.get_by_text("unpick").click()
            wait()
            assert "2 seams" in p.inner_text("#meta")
            snap("opened")
            click("undo")
            assert "3 seams" in p.inner_text("#meta")
            click("redo")
            assert "2 seams" in p.inner_text("#meta")
            click("run")
            pause(900)
            click("run")
            snap("released")
            click("reset")
            click("undo")
            assert "3 seams" in p.inner_text("#meta")
            choose("panel", 2)
            click("origin")
            snap("assembled")
    if not mount:
        choose("panel", 0)
        click("print")
        click("save")
    assert version(2)
    original = read("ada", 2)
    if "--form" in sys.argv:
        panels = original["design"]["panels"]
        if mount:
            assert len(panels) == (1 if alt else 4)
        else:
            assert all(t["pins"] for t in panels)
            assert (len(panels), len(original["design"]["seams"])) == ((1, 0) if alt else (3, 2))
        if not alt:
            c = next(t["report"]["comparison"] for t in panels if "comparison" in t["report"])
            assert abs(c["after"][0]) < abs(c["before"][0]) * 0.4
            print("same location", c)

    stop()
    go(start("ada"))
    assert version(2)
    assert json.loads(download("file").read_bytes())["recipe"] == original["design"]
    snap("restart")
    post("curve", True)
    if alt:
        click("save")
        post("closed", False)
        click("save")
        post("hidden", False, True)
    stop()
    go(start("deniz"))
    click("social")
    snap("discover")
    if alt:
        assert "hidden" not in p.inner_text("#cards") and "remix disabled" in p.inner_text("#cards")
        import sqlite3

        with sqlite3.connect(out / "data" / "network.sqlite") as db:
            ids = dict(db.execute("SELECT title,id FROM posts"))
        for dest, title in [
            ("preview", "hidden"),
            ("remix", "hidden"),
            ("download", "hidden"),
            ("remix", "closed"),
        ]:
            res = p.request.post(p.url + dest, data={"id": ids[title]})
            assert res.status == 403 and "recipe" not in res.text()
    card = p.locator("article").filter(has_text="curve")
    card.get_by_text("save").click()
    wait()
    card.get_by_text("open my copy").click()
    wait()
    assert read("deniz", 1)["design"] == original["design"] and original["design"]["panels"][0]["print"]
    choose("panel", 0)
    edge_no = 2 if "--form" in sys.argv and not alt else 0
    choose("edge", edge_no)
    old = float(p.input_value("#mm"))
    target = 212 if alt else 224
    if "--form" in sys.argv:
        target = round(old) + 12
    assert abs(old - target) > 5
    p.fill("#mm", str(target))
    pause(850)
    click("resize")
    pause(800)
    assert abs(float(p.input_value("#mm")) - target) < 0.1
    click("notch")
    if "--extend" in sys.argv and p.locator("#extend").is_visible():
        click("extend")
        click("confirmExt")
    click("save")
    snap("remix")
    changed = read("deniz", 2)
    if "--form" in sys.argv:
        assert all(
            t["report"]["method"] == ("lscm" if "--igl" in sys.argv else "arap")
            for t in changed["design"]["panels"]
        )
    assert changed["credit"]["source"] == original["checksum"]
    assert read("ada", 2) == original
    assert changed["design"]["seams"] == original["design"]["seams"]
    packet = json.loads(download("file").read_bytes())
    path = download("export")
    plan = verify(path.read_bytes(), packet)
    first = packet["recipe"]["panels"][0]
    piece = next(x for x in plan["pieces"] if x["id"] == first["id"])
    assert abs(piece["edges"][edge_no]["length_mm"] - target) < 0.1
    print("edge", old, target, piece["edges"][edge_no]["length_mm"], flush=True)
    with p.expect_file_chooser() as picker:
        click("open")
    picker.value.set_files(path)
    wait()
    p.select_option("#checkEdge", index=edge_no)
    assert abs(float(p.inner_text("#readout").split()[-2]) - target) < 0.1
    snap("package")
    pause(1200)
    click("leave")
    post("new curve")
    stop()
    go(start("ada"))
    p.select_option("#versions", "2")
    wait()
    choose("panel", 0)
    choose("edge", edge_no)
    assert float(p.input_value("#mm")) == old
    snap("original")
    if alt or mount:
        p.set_input_files("#upload", path)
        wait(True)
        assert "selected version" in p.inner_text("#status")
    if alt:
        p.set_input_files("#upload", root / "examples/stripe.json")
        wait()
        snap("legacy")
        click("save")
        assert len(read("ada", 5)["design"]["panels"]) == 4
        p.set_input_files("#upload", out / "lilipli-v2.lilipli.json")
        wait()
        assert read("ada", 6)["design"] == changed["design"]
        assert read("ada", 6)["source"] == changed["checksum"]
        snap("imported")
        p.set_input_files("#upload", path)
        wait()
        assert p.locator("#check").is_visible()
        click("leave")
        p.set_input_files("#upload", root / "examples/cut.json")
        wait()
        click("save")
        converted = read("ada", 7)["design"]
        assert len(converted["panels"]) == 5 and len(converted["seams"]) > 100
        assert not w.validate(converted)[2]
        snap("legacy-cut")
    if "--form" in sys.argv:
        stop()
        go(start("selin"))
        p.set_input_files("#upload", out / "lilipli-v2.lilipli.json")
        wait()
        assert read("selin", 1)["design"] == changed["design"]
        p.set_input_files("#upload", path)
        wait()
        assert p.locator("#checkPanel option").first.get_attribute("value") == first["id"]
        p.select_option("#checkPanel", value=first["id"])
        p.select_option("#checkEdge", value=first["edges"][edge_no]["id"])
        assert abs(float(p.inner_text("#readout").split()[-2]) - target) < 0.1
        snap("clean")
        click("leave")
    assert not errors, errors


with sync_playwright() as pw:
    chrome = os.environ.get("CHROME") or next(
        (Path.home() / "Library/Caches/ms-playwright").glob(
            "chromium_headless_shell-*/chrome-headless-shell-mac-arm64/chrome-headless-shell"
        ),
        None,
    )
    browser = pw.chromium.launch(
        executable_path=str(chrome) if chrome else None,
        args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"],
    )
    size = dict(width=1420, height=850)
    ctx = browser.new_context(
        viewport=size, **(dict(record_video_dir=str(out), record_video_size=size) if record else {})
    )
    page = ctx.new_page()
    try:
        run(page)
    except Exception:
        print(page.inner_text("#bar"), page.inner_text("#feedback"), flush=True)
        page.screenshot(path=out / "fail.png")
        raise
    finally:
        ctx.close()
        browser.close()
        while procs:
            stop()
