"""Three-view line drawings of the A-10 rendered with Freestyle (visible + dashed hidden lines).

All three views share one scale (PX_PER_M) and the camera centre is recorded, so the web page
can place dimension lines in metres:  px = (m - centre) * PX_PER_M + size / 2.

    import a10_drawing; a10_drawing.render_all()
Writes /srv/blender/out/site/drawing/{top,side,front}.png (RGBA, black lines) + views.json.
"""
import json
import math
import os

import bpy
from mathutils import Vector

OUT = "/srv/blender/out/site/drawing"
PX_PER_M = 100
LINE_PX = 2.3
# view -> camera location, rotation (deg), centre of frame in world metres (u = screen right, v = screen up), frame size in m
VIEWS = {
    # nose to the right, looking down; screen right = +X, screen up = +Y (port)
    "top": {"loc": (0.1, 0.0, 30.0), "rot": (0, 0, 0), "size": (18.6, 18.6), "uv": ("x", "y")},
    # starboard side, nose to the right: camera on -Y looking +Y; screen right = +X, up = +Z
    "side": {"loc": (0.1, -30.0, 2.25), "rot": (90, 0, 0), "size": (18.6, 5.8), "uv": ("x", "z")},
    # from the nose, looking aft: camera on +X looking -X; screen right = +Y (port on the right), up = +Z
    "front": {"loc": (30.0, 0.0, 2.25), "rot": (90, 0, 90), "size": (18.6, 5.8), "uv": ("y", "z")},
}


def _hidden_state():
    sc = bpy.context.scene
    keep = {}
    for name in ("Studio_Floor", "A10_Ground"):
        o = bpy.data.objects.get(name)
        if o:
            keep[name] = o.hide_render
            o.hide_render = True
    return keep


def _holdout():
    m = bpy.data.materials.get("Drawing_Holdout") or bpy.data.materials.new("Drawing_Holdout")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    h = nt.nodes.new("ShaderNodeHoldout")
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(h.outputs[0], o.inputs["Surface"])
    return m


def _linestyle(name, alpha, dashed, thickness):
    ls = bpy.data.linestyles.get(name) or bpy.data.linestyles.new(name)
    ls.color = (0, 0, 0)
    ls.alpha = alpha
    ls.thickness = thickness
    ls.thickness_position = "CENTER"
    ls.caps = "ROUND"
    ls.chaining = "PLAIN"
    ls.use_chain_count = False
    ls.use_dashed_line = dashed
    if dashed:
        ls.dash1, ls.gap1 = 7, 5
    return ls


def _freestyle(vl):
    fs = vl.freestyle_settings
    fs.mode = "EDITOR"
    fs.crease_angle = math.radians(138)
    fs.use_smoothness = True
    for ls in list(fs.linesets):
        fs.linesets.remove(ls)
    vis = fs.linesets.new("Visible")
    vis.select_by_visibility = True
    vis.visibility = "VISIBLE"
    vis.select_by_edge_types = True
    vis.select_silhouette = vis.select_border = vis.select_crease = True
    vis.select_external_contour = True
    vis.linestyle = _linestyle("Draw_Visible", 1.0, False, LINE_PX)
    hid = fs.linesets.new("Hidden")
    hid.select_by_visibility = True
    hid.visibility = "HIDDEN"
    hid.select_by_edge_types = True
    hid.select_silhouette = hid.select_border = True
    hid.select_crease = False
    hid.linestyle = _linestyle("Draw_Hidden", 0.28, True, LINE_PX * 0.6)


def render_all(samples=1):
    sc = bpy.context.scene
    vl = sc.view_layers[0]
    os.makedirs(OUT, exist_ok=True)
    saved = {
        "camera": sc.camera, "film": sc.render.film_transparent, "fs": sc.render.use_freestyle,
        "override": vl.material_override, "samples": sc.cycles.samples, "res": (sc.render.resolution_x, sc.render.resolution_y),
        "fmt": sc.render.image_settings.file_format, "mode": sc.render.image_settings.color_mode,
        "view": sc.view_settings.view_transform, "line_unit": sc.render.line_thickness_mode,
        "denoise": sc.cycles.use_denoising,
    }
    hidden = _hidden_state()
    cam = bpy.data.objects.get("Drawing_Cam")
    if cam is None:
        cam = bpy.data.objects.new("Drawing_Cam", bpy.data.cameras.new("Drawing_Cam"))
        sc.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.clip_start, cam.data.clip_end = 0.1, 100
    sc.camera = cam
    sc.render.use_freestyle = True
    sc.render.line_thickness_mode = "ABSOLUTE"
    sc.render.film_transparent = True
    vl.material_override = _holdout()
    _freestyle(vl)
    sc.cycles.samples = samples
    sc.cycles.use_denoising = False
    sc.view_settings.view_transform = "Standard"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.resolution_percentage = 100
    meta = {"px_per_m": PX_PER_M, "views": {}}
    try:
        for name, v in VIEWS.items():
            w_m, h_m = v["size"]
            sc.render.resolution_x = round(w_m * PX_PER_M)
            sc.render.resolution_y = round(h_m * PX_PER_M)
            cam.data.ortho_scale = max(w_m, h_m)
            cam.location = v["loc"]
            cam.rotation_euler = [math.radians(a) for a in v["rot"]]
            sc.render.filepath = f"{OUT}/{name}.png"
            bpy.ops.render.render(write_still=True)
            loc = Vector(v["loc"])
            centre = {"x": loc.x, "y": loc.y, "z": loc.z}
            meta["views"][name] = {
                "file": f"{name}.png", "w": sc.render.resolution_x, "h": sc.render.resolution_y,
                "u_axis": v["uv"][0], "v_axis": v["uv"][1],
                "u0": centre[v["uv"][0]], "v0": centre[v["uv"][1]],
            }
    finally:
        sc.camera = saved["camera"]
        sc.render.film_transparent = saved["film"]
        sc.render.use_freestyle = saved["fs"]
        vl.material_override = saved["override"]
        sc.cycles.samples = saved["samples"]
        sc.cycles.use_denoising = saved["denoise"]
        sc.render.resolution_x, sc.render.resolution_y = saved["res"]
        sc.render.image_settings.file_format = saved["fmt"]
        sc.render.image_settings.color_mode = saved["mode"]
        sc.view_settings.view_transform = saved["view"]
        sc.render.line_thickness_mode = saved["line_unit"]
        for n, h in hidden.items():
            bpy.data.objects[n].hide_render = h
    with open(f"{OUT}/views.json", "w") as fh:
        json.dump(meta, fh, indent=1)
    return meta
