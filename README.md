# A-10 Thunderbolt II — a study in one-to-one scale

A single-page site about the Fairchild Republic A-10, built around one digital model.
Every image on the page, including the 360° turntable, the general-arrangement drawing, the detail plates and the paint plan, is rendered from the same Blender model, which was itself generated from Python.

**Live:** https://seamys.github.io/a10-thunderbolt-ii/

## Repository layout

| Path | What it is |
|---|---|
| `site/` | The static site, deployed as-is to GitHub Pages. It is plain hand-written HTML, CSS and JavaScript: no framework, no build step, no external requests. |
| `site/img/tt/{1920,960}/` | Turntable: 180 frames, 2° apart, in two sizes. The page picks one size from the screen width. |
| `site/img/stills/` | Detail plates, hero image and the orthographic paint plan |
| `site/img/drawing/` | Three-view line art (Freestyle), all at 100 px/m |
| `blender/a10_build.py` | Parametric model. The fuselage is lofted through superellipse cross-sections, the wing and tail through NACA sections, and booleans cut the cockpit and wheel wells. It also holds the procedural paint, the decals and the markings. |
| `blender/a10_studio.py` | Dark studio and render batch: floor, five-light rig orbiting with the camera, detail stills, plan view, turntable |
| `blender/a10_drawing.py` | Freestyle three-view renderer (visible lines solid, hidden lines dashed) |
| `blender/a10_render.py`, `a10_views.py` | Outdoor render presets and viewport helpers used while modelling |
| `tools/build_assets.py` | Resizes and encodes raw renders into `site/img/` (needs Pillow) |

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

## Deployment

`.github/workflows/pages.yml` publishes `site/` to GitHub Pages on every push to `main` that touches it. The same folder can be served by any static web server; all paths are relative.

## Credits and licences

- **Code** (`site/*.html`, `site/assets/*.js`, `site/assets/*.css`, `blender/`, `tools/`): MIT, see [LICENSE](LICENSE).
- **Renders and drawings** (`site/img/`): [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The model's panel lines are projected from [Fairchild Republic A-10 Thunderbolt II three-view](https://commons.wikimedia.org/wiki/File:Fairchild_Republic_A-10_Thunderbolt_II_3-view.svg) by Kaboldy, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/), via Wikimedia Commons, so the images are shared alike.
- **Typefaces** (`site/assets/fonts/`): Instrument Serif, Geist and Geist Mono, SIL Open Font License 1.1. The licence texts sit next to the font files.
- Aircraft specifications on the page are published figures. Dimensions on the drawing are measured on the model.

The model was built and rendered by an AI agent driving Blender through the Model Context Protocol.
