# A-10 Thunderbolt II — a study in one-to-one scale

A single-page site about the Fairchild Republic A-10, built around one digital model.
Every image on the page, including the 360° turntable, the general-arrangement drawing, the detail plates and the paint plan, is rendered from the same Blender model, which was itself generated from Python.

The English and Simplified Chinese editions share a 3D exhibit. Drag to orbit, scroll to zoom or use two fingers to pan and zoom on a touch screen. Presets include the underside and cockpit. Toggle the display stores, open a part label or switch the engine animation between off, idle and maximum. The gauge values illustrate the animation. The drawings and studio photographs also open at full resolution.

**Live:** https://seamys.github.io/a10-thunderbolt-ii/

## Repository layout

| Path | What it is |
|---|---|
| `site/` | The static site, deployed as-is to GitHub Pages. It is plain hand-written HTML, CSS and JavaScript: no framework, no build step, no external requests. |
| `site/img/tt/{1920,960}/` | Turntable: 180 frames, 2° apart, in two sizes. The page picks one size from the screen width. |
| `site/img/stills/` | Detail plates, hero image and the orthographic paint plan |
| `site/img/drawing/` | Three-view line art (Freestyle), all at 100 px/m |
| `site/viewer.js`, `site/viewer.css`, `site/model/a10.glb` | Orbit viewer, studio lighting, part annotations and the textured glTF model |
| `site/assets/i18n.js` | Chinese translations, browser language detection and the saved language preference |
| `site/vendor/three/` | Self-hosted three.js r187, controls, loaders and Draco decoder |
| `blender/a10_build.py` | Parametric model. The fuselage is lofted through superellipse cross-sections, the wing and tail through NACA sections, and booleans cut the cockpit and wheel wells. It also holds the procedural paint, the decals and the markings. |
| `blender/a10_studio.py` | Dark studio and render batch: floor, five-light rig orbiting with the camera, detail stills, plan view, turntable |
| `blender/a10_drawing.py` | Freestyle three-view renderer (visible lines solid, hidden lines dashed) |
| `blender/a10_stores.py`, `blender/a10_export.py` | Build the visible display pieces and bake the painted model into a compressed GLB |
| `blender/a10_render.py`, `a10_views.py` | Outdoor render presets and viewport helpers used while modelling |
| `tools/build_assets.py` | Resizes and encodes raw renders into `site/img/` (needs Pillow) |
| `tools/shot.mjs`, `tools/check-viewer.mjs` | Chromium screenshots and interactive checks for desktop and narrow viewports |

Axes in Blender: +X forward, +Y port, +Z up, ground at z = 0, metres.

## Rebuilding the images

Blender 5.x with Cycles. The renders here were made with OptiX on an RTX 2080 Ti.

1. **Reference.** Download the three-view below and set it up as image empties named `A10_Ref_Side`, `A10_Ref_Top` and `A10_Ref_Front` in a collection `A-10 Reference`, scaled so that the span is 17.53 m. The paint shader projects the panel lines from these empties. If the empties are missing, the model still builds, just without panel lines.
2. **Model.** With `blender/` on `sys.path`, run `import a10_build; a10_build.build()`.
3. **Renders.** Run `import a10_studio; a10_studio.setup()`, then save the file and run the batch headless:
   ```bash
   blender -b a10_studio.blend --python-expr \
     "import sys; sys.path.insert(0, 'blender'); import a10_studio; a10_studio.batch()"
   ```
   The batch takes about 25 minutes, almost all of it the turntable at about 7 s per 1920 × 1080 frame. Outputs go to `a10_studio.OUT`.
4. **Drawings.** Run `import a10_drawing; a10_drawing.render_all()`. The dimension overlay in `site/assets/site.js` (`VIEWS`, `DIMS`) assumes the scale and view centres defined in `a10_drawing.VIEWS`, so change both together.
5. **Web assets.** Run `python3 tools/build_assets.py <render output dir> site`.

For the interactive model, start from the saved aircraft and run the following in a separate Blender scene file with the scripts on the Python path. Set the output directories to writable locations on your machine.

```python
from pathlib import Path
import a10_export, a10_stores, a10_studio

out = Path("render-output").resolve()
a10_studio.OUT = str(out)
a10_export.OUT = str(out / "model")
a10_stores.build()
a10_export.export()
a10_studio.setup()
for view in ("loadout-port", "loadout-starboard"):
    a10_studio.still(view)
```

Copy `render-output/model/a10.glb` to `site/model/` and run `python3 tools/build_assets.py render-output site` for the two studio plates. The GLB embeds its baked paint. The fan nodes have separate pivots and the display pieces share one visibility group.

## Deployment

`.github/workflows/pages.yml` tests the exhibit at a project subpath in desktop and mobile Chromium, saves the screenshots with the workflow run, and publishes `site/` when the checks pass. Serve the same folder locally with `python3 -m http.server --directory site 8000`. To run the checks yourself, use Node 22+ and set `CHROME` to a Chromium executable.

```sh
CHECK_VIEWER=1 EXTRA_FLAGS="--use-angle=swiftshader --enable-unsafe-swiftshader" \
  node tools/shot.mjs http://127.0.0.1:8000/ /tmp/a10 1440 900 top '#viewer-app'
```

## Credits and licences

- **Code** (`site/*.html`, `site/assets/*.js`, `site/assets/*.css`, `blender/`, `tools/`): MIT, see [LICENSE](LICENSE).
- **Renders and drawings** (`site/img/`): [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The model's panel lines are projected from [Fairchild Republic A-10 Thunderbolt II three-view](https://commons.wikimedia.org/wiki/File:Fairchild_Republic_A-10_Thunderbolt_II_3-view.svg) by Kaboldy, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/), via Wikimedia Commons, so the images are shared alike.
- **3D exhibit model** (`site/model/a10.glb`), including its baked paint and panel-line adaptations, is shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) with the same attribution as the renders.
- **Viewer libraries.** three.js r187 is distributed under the [MIT License](site/vendor/three/LICENSE). The bundled Google Draco decoder uses [Apache License 2.0](site/vendor/three/examples/jsm/libs/draco/LICENSE).
- **Typefaces** (`site/assets/fonts/`). Instrument Serif, Geist, Geist Mono and Study Serif SC (a subset of Noto Serif CJK SC Regular) use the SIL Open Font License 1.1. The licence texts sit next to the font files.
- Aircraft specifications on the page are published figures. Dimensions on the drawing are measured on the model.

The model was built and rendered by an AI agent driving Blender through the Model Context Protocol.
