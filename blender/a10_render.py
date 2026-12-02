"""Stage + render helpers for the A-10 model (Cycles / OptiX)."""
import math
import time

import bpy
from mathutils import Vector

OUT = "/srv/blender/out"

SHOTS = {  # name -> (camera location, look-at target, focal length mm)
    "hero": ((13.5, 12.0, 4.6), (-0.6, 0.6, 2.2), 35),
    "high": ((9.0, 15.0, 11.0), (-1.0, 0.0, 2.2), 32),
    "rear": ((-17.0, -10.5, 5.2), (-2.5, 0.0, 2.6), 40),
    "nose": ((10.6, -3.6, 2.2), (5.6, 0.0, 2.3), 45),
    "below": ((6.0, -11.0, 0.35), (-0.5, -1.5, 1.9), 30),
    "tail": ((-12.0, 6.6, 4.4), (-6.0, 1.8, 3.2), 50),
}


def world_sky(sun_elev=42.0, sun_az=-30.0, sky_strength=0.16, sun_energy=4.0, exposure=-0.35):
    sc = bpy.context.scene
    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    sky = nt.nodes.new("ShaderNodeTexSky")
    kinds = [i.identifier for i in sky.bl_rna.properties["sky_type"].enum_items]
    for k in ("MULTIPLE_SCATTERING", "NISHITA", "SINGLE_SCATTERING", "HOSEK_WILKIE", "PREETHAM"):
        if k in kinds:
            sky.sky_type = k
            break
    for attr, val in (("sun_elevation", math.radians(sun_elev)), ("sun_rotation", math.radians(sun_az + 90)),
                      ("sun_disc", False), ("altitude", 300.0)):
        if hasattr(sky, attr):
            setattr(sky, attr, val)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = sky_strength
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    sun = bpy.data.objects.get("A10_Sun")
    if sun:
        th = math.radians(90 - sun_elev)
        sun.rotation_euler = (0.0, th, math.radians(sun_az) + math.pi)
        sun.data.energy = sun_energy
        sun.data.angle = math.radians(0.8)
    sc.view_settings.exposure = exposure
    ground()
    for name in ("Cube", "Light"):
        o = bpy.data.objects.get(name)
        if o:
            o.hide_render = True
    return {"sky": sky.sky_type}


def ground(slab=5.0):
    """Concrete apron: 400 m plane, 5 m slabs with dark expansion joints and per-slab tone variation."""
    import a10_build
    g = bpy.data.objects.get("A10_Ground")
    if g is None:
        return
    g.scale = (5.0, 5.0, 1.0)
    m = g.active_material
    nb = a10_build.NodeBuilder(m)
    out = nb.node("ShaderNodeOutputMaterial")
    bsdf = nb.node("ShaderNodeBsdfPrincipled")
    geo = nb.node("ShaderNodeNewGeometry")
    sep = nb.node("ShaderNodeSeparateXYZ")
    nb.put(sep.inputs[0], geo.outputs["Position"])
    px, py = sep.outputs[0], sep.outputs[1]

    def joint(c):
        f = nb.math("FRACT", nb.math("DIVIDE", c, slab))
        d = nb.math("MINIMUM", f, nb.math("SUBTRACT", 1.0, f))
        return nb.mrange(nb.math("MULTIPLY", d, slab), 0.006, 0.02, 1.0, 0.0)

    j = nb.math("MAXIMUM", joint(px), joint(py))
    cell = nb.node("ShaderNodeTexVoronoi")
    cell.inputs["Scale"].default_value = 1.0 / slab
    snap = nb.node("ShaderNodeVectorMath", operation="SNAP")
    nb.put(snap.inputs[0], geo.outputs["Position"])
    snap.inputs[1].default_value = (slab, slab, slab)
    white = nb.node("ShaderNodeTexWhiteNoise")
    nb.put(white.inputs["Vector"], snap.outputs[0])
    fine = nb.noise(geo.outputs["Position"], 3.0, 10.0, 0.65)
    stain = nb.noise(geo.outputs["Position"], 0.08, 4.0, 0.6)
    tone = nb.math("ADD", nb.mrange(white.outputs["Value"], 0, 1, 0.90, 1.08), nb.mrange(fine, 0.3, 0.7, -0.08, 0.08))
    tone = nb.math("MULTIPLY", tone, nb.mrange(stain, 0.35, 0.65, 0.78, 1.05))
    col = nb.mix(1.0, (0.20, 0.195, 0.185), tone, "MULTIPLY")
    col = nb.mix(j, col, (0.03, 0.03, 0.03))
    nb.put(bsdf.inputs["Base Color"], col)
    bsdf.inputs["Roughness"].default_value = 0.88
    bump = nb.node("ShaderNodeBump", invert=True)
    bump.inputs["Strength"].default_value = 0.25
    nb.put(bump.inputs["Height"], j)
    nb.put(bsdf.inputs["Normal"], bump.outputs["Normal"])
    nb.put(out.inputs["Surface"], bsdf.outputs["BSDF"])
    nt = m.node_tree
    nt.nodes.remove(cell)


def camera(shot):
    loc, target, lens = SHOTS[shot]
    sc = bpy.context.scene
    cam = sc.camera
    cam.location = loc
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.clip_start, cam.data.clip_end = 0.05, 500
    return cam


def render(shot="hero", res=(1600, 900), samples=128, tag="v2"):
    sc = bpy.context.scene
    camera(shot)
    sc.render.engine = "CYCLES"
    sc.cycles.device = "GPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = f"{OUT}/a10_{tag}_{shot}.png"
    t = time.time()
    bpy.ops.render.render(write_still=True)
    return {"file": sc.render.filepath, "seconds": round(time.time() - t, 1)}
