"""Dark product studio for the A-10 site renders.

The camera and every light sit on one rig that orbits the aircraft, so the light stays fixed
relative to the camera (a real turntable). The floor is a near-black, slightly glossy plane.

Interactive:  import a10_studio; a10_studio.setup(); a10_studio.still("gun", res=(960, 640), samples=32)
Headless:     blender -b a10_studio.blend --python-expr "import sys; sys.path.insert(0,'/srv/blender/work/a10'); import a10_studio; a10_studio.batch()"
"""
import math
import os
import time

import bpy
from mathutils import Vector

COLL = "A-10 Studio"
OUT = "/srv/blender/out/site"
TARGET = Vector((-0.2, 0.0, 2.05))      # orbit centre (aircraft mid-point, a little above the wing)
BASE_AZ = 38.0                          # turntable frame 1: front-left three-quarter (nose +X, port +Y)
CAM_DIST, CAM_Z, CAM_LENS = 31.0, 6.6, 50.0
TT_FRAMES = 180

# camera-relative light layout: (name, rel. azimuth deg, elevation deg, distance, size x, size y, watts, colour)
LIGHTS = [
    ("Key", -52.0, 40.0, 21.0, 8.0, 4.5, 8000.0, (1.0, 0.97, 0.93)),
    ("Top", 0.0, 89.0, 15.0, 10.0, 6.0, 3000.0, (1.0, 1.0, 1.0)),
    ("Rim_R", 150.0, 18.0, 21.0, 1.4, 10.0, 7000.0, (0.86, 0.93, 1.0)),
    ("Rim_L", -158.0, 24.0, 21.0, 1.4, 10.0, 5600.0, (0.86, 0.93, 1.0)),
    ("Fill", 38.0, 24.0, 26.0, 5.0, 4.0, 1100.0, (1.0, 0.96, 0.9)),
]

# detail stills: name -> (camera location, look-at, focal length mm, resolution)
STILLS = {
    "hero":      ((21.0, 16.5, 3.6), (-0.3, 0.3, 2.0), 55, (2400, 1350)),
    "gun":       ((10.6, 2.3, 1.45), (7.9, 0.0, 1.8), 70, (2000, 1333)),
    "cockpit":   ((8.6, 3.9, 4.9), (4.55, 0.0, 3.35), 50, (2000, 1333)),
    "intake":    ((3.4, 4.6, 3.9), (-1.75, 1.45, 3.17), 55, (2000, 1333)),
    "tail":      ((-15.5, -8.0, 5.4), (-6.4, -1.0, 3.1), 50, (2000, 1333)),
    "gear":      ((5.0, 4.4, 0.6), (0.2, 2.6, 0.9), 50, (2000, 1333)),
    "wing":      ((2.6, 13.0, 9.6), (-0.6, 6.4, 2.4), 42, (2000, 1333)),
    "underside": ((10.4, -4.2, 0.35), (5.3, 0.0, 1.45), 35, (2000, 1333)),
    "exhaust":   ((-10.5, 0.6, 4.6), (-4.5, 0.6, 3.2), 50, (2000, 1333)),
    "loadout-port": ((6.5, 13.5, 0.9), (0, 2.6, 1.35), 32, (2400, 1350)),
    "loadout-starboard": ((6.5, -13.5, 0.9), (0, -2.6, 1.35), 32, (2400, 1350)),
}


def _coll():
    c = bpy.data.collections.get(COLL)
    if c is None:
        c = bpy.data.collections.new(COLL)
        bpy.context.scene.collection.children.link(c)
    return c


def _link(ob):
    if ob.name not in _coll().objects:
        _coll().objects.link(ob)
    return ob


def _aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()


def _polar(rel_az, elev, dist):
    a = math.radians(BASE_AZ + rel_az)
    e = math.radians(elev)
    return TARGET + Vector((dist * math.cos(e) * math.cos(a), dist * math.cos(e) * math.sin(a), dist * math.sin(e)))


def _floor_material():
    m = bpy.data.materials.get("Studio_Floor") or bpy.data.materials.new("Studio_Floor")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.35  # gentle roughness breakup
    noise.inputs["Detail"].default_value = 6.0
    rng = nt.nodes.new("ShaderNodeMapRange")
    rng.inputs["To Min"].default_value = 0.30
    rng.inputs["To Max"].default_value = 0.45
    nt.links.new(noise.outputs["Fac"], rng.inputs["Value"])
    nt.links.new(rng.outputs[0], bsdf.inputs["Roughness"])
    bsdf.inputs["Base Color"].default_value = (0.006, 0.0063, 0.007, 1.0)
    bsdf.inputs["Specular IOR Level"].default_value = 0.12  # keep grazing reflections from flooding the floor
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def setup():
    """Build (or refresh) the studio and switch the scene to it. Idempotent."""
    sc = bpy.context.scene
    for name in ("A10_Ground", "A10_Sun", "Cube", "Light"):
        o = bpy.data.objects.get(name)
        if o:
            o.hide_render = True
            o.hide_set(True)
    # world: almost black, faint cool lift so deep shadows are not dead
    w = sc.world
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.0016, 0.0019, 0.0024, 1.0)
    bg.inputs["Strength"].default_value = 1.0
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    # floor
    floor = bpy.data.objects.get("Studio_Floor")
    if floor is None:
        me = bpy.data.meshes.new("Studio_Floor")
        r = 120.0
        me.from_pydata([(-r, -r, 0), (r, -r, 0), (r, r, 0), (-r, r, 0)], [], [(0, 1, 2, 3)])
        floor = bpy.data.objects.new("Studio_Floor", me)
        _link(floor)
        me.materials.append(_floor_material())
    # rig with camera + lights
    rig = bpy.data.objects.get("Studio_Rig") or _link(bpy.data.objects.new("Studio_Rig", None))
    rig.animation_data_clear()
    rig.rotation_euler = (0, 0, 0)
    rig.location = (0, 0, 0)
    cam = bpy.data.objects.get("Studio_Cam")
    if cam is None:
        cam = _link(bpy.data.objects.new("Studio_Cam", bpy.data.cameras.new("Studio_Cam")))
    cam.parent = rig
    cam.location = _polar(0.0, math.degrees(math.atan2(CAM_Z - TARGET.z, CAM_DIST)), math.hypot(CAM_DIST, CAM_Z - TARGET.z))
    _aim(cam, TARGET)
    cam.data.lens = CAM_LENS
    cam.data.clip_start, cam.data.clip_end = 0.1, 600
    for (name, raz, el, dist, sx, sy, watts, col) in LIGHTS:
        ln = "Studio_" + name
        data = bpy.data.lights.get(ln) or bpy.data.lights.new(ln, "AREA")
        data.shape = "RECTANGLE"
        data.size, data.size_y = sx, sy
        data.energy = watts
        data.color = col
        ob = bpy.data.objects.get(ln) or _link(bpy.data.objects.new(ln, data))
        ob.parent = rig
        ob.location = _polar(raz, el, dist)
        _aim(ob, TARGET)
    det = bpy.data.objects.get("Detail_Cam")
    if det is None:
        det = _link(bpy.data.objects.new("Detail_Cam", bpy.data.cameras.new("Detail_Cam")))
    det.data.clip_start, det.data.clip_end = 0.05, 600
    # render defaults
    sc.render.engine = "CYCLES"
    sc.cycles.device = "GPU"
    sc.cycles.use_denoising = True
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.exposure = 0.0
    sc.render.film_transparent = False
    sc.camera = cam
    return {"lights": len(LIGHTS)}


def _render(path, res, samples, fmt="WEBP", quality=82):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.cycles.samples = samples
    sc.render.image_settings.file_format = fmt
    if fmt in ("WEBP", "JPEG"):
        sc.render.image_settings.quality = quality
    sc.render.image_settings.color_mode = "RGB"
    sc.render.filepath = path
    t = time.time()
    bpy.ops.render.render(write_still=True)
    return round(time.time() - t, 1)


def still(name, res=None, samples=160, fmt="WEBP", quality=84, tag=""):
    """Render one detail still with the light rig turned to face the detail camera."""
    loc, target, lens, full = STILLS[name]
    sc = bpy.context.scene
    rig = bpy.data.objects["Studio_Rig"]
    rig.animation_data_clear()
    az = math.degrees(math.atan2(loc[1] - TARGET.y, loc[0] - TARGET.x))
    rig.rotation_euler = (0, 0, math.radians(az - BASE_AZ))
    det = bpy.data.objects["Detail_Cam"]
    det.location = loc
    _aim(det, target)
    det.data.lens = lens
    sc.camera = det
    os.makedirs(f"{OUT}/stills", exist_ok=True)
    ext = {"WEBP": "webp", "JPEG": "jpg", "PNG": "png"}[fmt]
    path = f"{OUT}/stills/{name}{tag}.{ext}"
    fill = bpy.data.objects["Studio_Fill"]
    saved_fill = fill.location.copy(), fill.rotation_euler.copy(), fill.data.energy
    try:
        if name.startswith("loadout-"):
            # Skim a broad fill below the near wing to reveal details in the overhang.
            fill.location = _polar(-12, -3, 9)
            _aim(fill, (0, 0, 1.45))
            fill.data.energy = 520
        secs = _render(path, res or full, samples, fmt, quality)
    finally:
        fill.location, fill.rotation_euler, fill.data.energy = saved_fill
        rig.rotation_euler = (0, 0, 0)
        sc.camera = bpy.data.objects["Studio_Cam"]
    return {"file": path, "seconds": secs}


def turntable_frame(i, res=(1600, 900), samples=48, path=None):
    """Render frame i (0-based) of the turntable as a single still (for tests)."""
    sc = bpy.context.scene
    rig = bpy.data.objects["Studio_Rig"]
    rig.animation_data_clear()
    rig.rotation_euler = (0, 0, 2 * math.pi * i / TT_FRAMES)
    sc.camera = bpy.data.objects["Studio_Cam"]
    path = path or f"{OUT}/test/tt_{i:03d}.webp"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    secs = _render(path, res, samples)
    rig.rotation_euler = (0, 0, 0)
    return {"file": path, "seconds": secs}


def turntable(res=(1920, 1080), samples=64, quality=82, frames=None, start=0):
    """Render the 360-degree turntable as numbered stills (frame i = i * 360/TT_FRAMES degrees)."""
    sc = bpy.context.scene
    rig = bpy.data.objects["Studio_Rig"]
    rig.animation_data_clear()
    sc.camera = bpy.data.objects["Studio_Cam"]
    sc.render.use_persistent_data = True
    os.makedirs(f"{OUT}/turntable", exist_ok=True)
    t = time.time()
    n = frames or TT_FRAMES
    for i in range(start, n):
        rig.rotation_euler = (0, 0, 2 * math.pi * i / TT_FRAMES)
        secs = _render(f"{OUT}/turntable/f_{i:03d}.webp", res, samples, "WEBP", quality)
        print(f"frame {i:03d} {secs} s", flush=True)
    rig.rotation_euler = (0, 0, 0)
    sc.render.use_persistent_data = False
    return {"frames": n - start, "seconds": round(time.time() - t, 1)}


def plan(res=(2400, 2400), samples=128, quality=86):
    """Orthographic top-down colour render (paint scheme plate), nose to the right."""
    sc = bpy.context.scene
    cam = bpy.data.objects.get("Plan_Cam")
    if cam is None:
        cam = _link(bpy.data.objects.new("Plan_Cam", bpy.data.cameras.new("Plan_Cam")))
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 18.6
    cam.data.clip_start, cam.data.clip_end = 0.1, 100
    cam.location = (0.1, 0.0, 30.0)
    cam.rotation_euler = (0, 0, 0)
    rig = bpy.data.objects["Studio_Rig"]
    rig.rotation_euler = (0, 0, math.radians(180 - BASE_AZ))   # key light from the nose side
    sc.camera = cam
    os.makedirs(f"{OUT}/stills", exist_ok=True)
    secs = _render(f"{OUT}/stills/plan.webp", res, samples, "WEBP", quality)
    rig.rotation_euler = (0, 0, 0)
    sc.camera = bpy.data.objects["Studio_Cam"]
    return {"file": f"{OUT}/stills/plan.webp", "seconds": secs}


def batch():
    """Headless batch: stills, then the turntable. Writes a log next to the outputs."""
    log = []
    setup()
    for name in STILLS:
        if name.startswith("loadout-"):
            continue  # These plates use the separate scene with the display stores fitted.
        r = still(name)
        log.append(f"still {name}: {r['seconds']} s")
        print(log[-1], flush=True)
    r = plan()
    log.append(f"plan: {r['seconds']} s")
    print(log[-1], flush=True)
    r = turntable()
    log.append(f"turntable {r['frames']} frames: {r['seconds']} s")
    print(log[-1], flush=True)
    with open(f"{OUT}/batch.log", "w") as fh:
        fh.write("\n".join(log) + "\n")
