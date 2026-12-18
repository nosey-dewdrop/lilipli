# lilipli

**[download mac connection (zip)](https://raw.githubusercontent.com/nosey-dewdrop/lilipli/00a33bbde47e05c6b9d9209d984508f11eff2ecd/examples/lilipli-mac.zip)** · [inspect the helper](lilipli-ssh) · [connection help](#connect-from-your-own-mac)

[watch the studio recording](https://raw.githubusercontent.com/nosey-dewdrop/lilipli/6c2f68c0309b51304357e94ce61dc8e0ce500c32/examples/studio/studio.mp4) · [editable design](examples/studio/design.json) · [pattern pack](examples/studio/pattern.zip) · [remix](examples/studio/remix.json) · [remix pack](examples/studio/remix.zip)

![studio with the same high-strain triangle selected on the fabric and the pattern](examples/studio/studio.png)

## wander

lilipli is a technical prototype for freeform garment design. draw a panel on an empty table or trace a surface on a dress form. the same editable document drives the 2d pattern, 3d cloth, seams, local sharing and full-scale exports. no account, image or learned model is required. damla decides when wander ends. product design and platform choices remain open.

write new interface copy, documentation, reports and commit messages in lowercase english. keep user content, earlier records, third-party notices, file format tokens and case-sensitive identifiers intact.

## connect from your own mac

1. open this page in safari on your own mac, outside the remote desktop. download the zip above. open it in finder and double-click `lilipli.command`.
2. choose the number of the remote mac or enter your usual ssh command. the direct host and port must already be verified in your local known hosts file. the helper uses password authentication.
3. enter the password only at the local macos password prompt. the helper stores it in the local keychain. only use it in a trusted account. it keeps the destination in `~/.ssh/lilipli-wander/target`.
4. leave terminal running and open [the forwarded studio](http://127.0.0.1:18765). detach with ctrl+b, then d. open the same file to reconnect.

the helper is unsigned. if macos blocks it, check [apple’s guidance](https://support.apple.com/en-us/102445). stop if the file is reported as damaged or harmful. no global security changes are required.

the helper expects a running `lilipli` tmux session, a remote tmux executable at `~/.local/bin/tmux` and the studio bound to loopback on port 8765. for this setup, start the remote server once with the following command after setup. skip this step if the studio is already running.

```sh
./launch --actor ada --port 8765 --tunnel-port 18765
```

the extra port allows the forwarded browser origin. it creates no additional listener. the client checks a quiet connection every 10 seconds, allows 12 unanswered checks and retries detected network drops after 3 to 60 seconds. a rejected password, a changed host key or three short sessions stops retries. the helper cannot keep a network up while the device is asleep. it does not manage a separate desktop app connection.

## run the studio locally

use python 3.12 and a rust toolchain with the 2024 edition. run commands from the repository root. the export setup creates a local virtual environment using the locked python dependencies.

```sh
./setup-export
cargo build --offline --locked --release
./launch --actor ada --port 8765
```

open [the studio](http://127.0.0.1:8765/). choose **new design**. use **line / polygon** and **close · fabric**, or add a form, use **3d pen**, close a region and select **flatten**. the camera controls let you continue a line across views. check local warp, weft, shear and area before accepting a map. split a region or adjust its outline if distortion is high.

- **map to form** previews missing triangles after an edge edit. **apply** keeps existing material points and seam ranges fixed. cancel or undo the change if it does not fit.
- **pick a** and **pick b** select edge ranges. choose direction and whether to ease the difference. use **sew**, **unpick** and **cut and sew** to change the physical connections.
- **8 steps**, **measure drape** and **show peak strain** locate the same triangle on the table and on the cloth. dragging simulated cloth does not change the pattern.
- **save version** creates a new revision. download the starting design before editing, then download edits and the new pattern pack. **open · json / zip** accepts the matching revision. the pack includes sewing and cutting paths, grain, applicable marks, svg, dxf and tiled a4 and a0 pdfs. print at 100% and check the 100 mm ruler.
- for local discovery, start a second process with `./launch --actor deniz --port 8766` against the same data directory. publish a saved version with remix permission and open the copy under the second profile. local profiles simulate permissions. there is no hosted identity or payment service.

## replay the same design

use a new output directory each time. this example starts from the saved source and applies the edits captured by the browser.

```sh
.venv/bin/python assembly.py examples/studio/start.json --ops examples/studio/operations.json --contact continuous --steps 8 --out target/studio
```

the output contains design.json, metrics.json, frame.json, pattern.zip and the native step.bin input. the expected design checksum starts with `38fc2f221d`. an unresolved seam decision returns an error. replay checks the source and target revisions.

```python
import json
from pathlib import Path
import assembly, physics

base = Path("examples/studio")
state = assembly.replay(json.loads((base / "start.json").read_bytes()),
                        json.loads((base / "operations.json").read_bytes()))
mesh = state["mesh"]
nodes = physics.step(mesh, 8, "continuous")
print(physics.measure(mesh["parts"], nodes[:, :3]))
```

| task | shared code | input and result |
| --- | --- | --- |
| version and attribution | [design](design.py), [network](network.py), [shelf](shelf.py) | validate portable documents, check permissions and preserve the source checksum |
| edit and assemble | [workshop](workshop.py), [assembly](assembly.py) | operations on panel, edge and seam ids produce a new design, material mesh and links |
| surface and strain | [dress form](dressform.py), [studio](web/studio.js), [space](web/space.js) | anchor strokes to triangles, flatten in mm and measure coverage, strain in percent and shear in degrees |
| simulation | [physics](physics.py), [frame](src/frame.rs), [cloth](src/cloth.rs), [contact](src/contact.rs) | material coordinates, poses, pins and seam pairs produce cloth positions in mm |
| production | [production](production.py), [cutting](cutting.py), [panels](panels.py) | derive the layout from the selected version and check the bundle against that document |
| interface | [app](app.py), [browser worker](web/frame-worker.js), [cli](assembly.py) | the web and terminal paths share the editing and simulation code |

## optional engines

- **wasm and swift**. run `sdk/build-wasm`, then select **compare rust and wasm**. on an apple silicon mac with xcode, run `sdk/build-apple`, then `node tests/portable.mjs target/studio target/step`. [swift](sdk/frame.swift), [c](sdk/lilipli.h) and [javascript](sdk/wasm.mjs) advance prepared frames. document editing, meshing and export still use python. mobile cross-compilation and touch emulation do not establish device performance.
- **nedo**. build with `cargo build --locked --release --manifest-path sdk/nedo/Cargo.toml`, restart and select a cpu solver. [the adapter](learned.py) supports one unsewn panel without a form, darts or self-contact and up to 1500 nodes. see [model provenance](licenses/nedo.txt) and the [comparison recording](examples/wander/models.mp4). in the recorded test, mean edge error fell but peak error and runtime rose. rust remains the default.
- **forms and flattening**. the studio can use procedural geometry or [anny sections](anny-1.json) prepared with [the offline converter](anny_form.py). arap works without libigl. the optional lscm comparison uses libigl 2.6.3 and scipy 1.18.1. see [form provenance](licenses/anny.txt) and [flattening notes](licenses/garment-flattening.txt).
- **legacy tools**. the [skirt editor](http://127.0.0.1:8765/skirt) and `target/release/lilipli 55 80 firm 104` still use the original parametric engine. [scene export](scene.py), [height estimates](estimate.py), [optional image calibration](reference.py) and [the independent cloth example](examples/apron.rs) remain separate. the [reference tests](tests/reference_flow.py) reject unscaled measurements. see [third-party notices](licenses/).

## verification

```sh
cargo test --locked --offline
.venv/bin/python tests/assembly.py
.venv/bin/python tests/language.py
.venv/bin/python tests/tunnel.py
.venv/bin/python tests/remap.py
.venv/bin/python tests/drape.py
.venv/bin/python tests/network_flow.py
.venv/bin/python tests/fastfold.py --svg target/fold.svg
```

browser tests require the test dependencies and chromium. use fresh output directories.

```sh
uv pip install --python .venv/bin/python -r requirements-test.txt
.venv/bin/python -m playwright install chromium --only-shell
.venv/bin/python -m playwright install ffmpeg
.venv/bin/python tests/atelier.py target/front --form --assembly --extend --wasm --video
.venv/bin/python tests/touch.py target/touch
```

**verified** · english studio `00a33bb`, [recording and designs](examples/studio/) `6c2f68c`, forwarded host check `3939ab9`. replay produced the same revision and zero coordinate difference over eight steps on 232 nodes. the source seam remained 149 mm, the permitted remix measured 161 mm. five archived packs retained their panel names, measurements and seam graph. a loopback ssh test exercised drawing, saving and reopening through a forwarded port with a simulated keychain. personal mac installation and physical fitting are unverified.

**open question** · the front panel still shows 48.51% warp strain at surface 3, triangle 50 (zero-based index 49). compare mesh density and seam loading separately before interpreting fit. [earlier measurements](reports/) and the [previous guide](https://github.com/nosey-dewdrop/lilipli/blob/d855984a10ab91c6c05de62412c16f3588e87659/README.md) preserve previous commands and evidence.
