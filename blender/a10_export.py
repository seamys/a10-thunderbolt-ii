"""Export the A-10 (and its stores) to a single GLB for the web viewer.

The procedural paint (two-tone grey + projected panel lines) cannot be expressed in glTF, so it is
baked: all painted faces are merged into one mesh "Paint", lightmap-packed (one UV cell per face),
and their diffuse colour is baked into a texture. Everything else keeps its plain Principled material.

Nodes in the GLB (children of "A10"):
  Paint      baked airframe skin                 Parts     everything else that is not painted
  Markings   decals (insignia, tail codes, ...)  Canopy    canopy glass
  Rotor_L/R  fan + spinner, origin on the engine axis (spin about local X)
  Stores     the loadout from a10_stores (toggle visibility)

    import a10_export; a10_export.export()
"""
import math
import os
import time

import bmesh
import bpy
from mathutils import Matrix, Vector

OUT = "/srv/blender/out/site/model"
TEX = 4096
EXP = "A-10 Export"
SKIP = {"A-10 Cutters", "A-10 Projectors", "A-10 Export"}
PAINT = {"A10_Paint", "A10_Paint_Fuselage"}


def _walk(c):
    for o in c.objects:
        yield o
    for ch in c.children:
        yield from _walk(ch)


def _objects():
    out = []
    for ch in bpy.data.collections["A-10"].children:
        if ch.name in SKIP or ch.hide_render:
            continue
        out += [o for o in _walk(ch) if o.type in ("MESH", "CURVE") and not o.hide_render]
    return out


def _coll():
    c = bpy.data.collections.get(EXP)
    if c is None:
        c = bpy.data.collections.new(EXP)
        bpy.context.scene.collection.children.link(c)
    c.hide_viewport = False
    c.hide_render = False
    for o in list(c.objects):
        me = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if me is not None and getattr(me, "users", 1) == 0 and isinstance(me, bpy.types.Mesh):
            bpy.data.meshes.remove(me)
    return c


def _merge(name, sources, dg, col, pivot=None, keep=None):
    """Evaluate `sources` (modifiers applied), bake world transforms in, merge into one mesh.
    keep(material_name) -> bool filters faces by material."""
    bm = bmesh.new()
    mats, index = [], {}
    for o in sources:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=False, depsgraph=dg)
        me.transform(o.matrix_world)
        remap = []
        for m in me.materials:
            key = m.name if m else "_none"
            if key not in index:
                index[key] = len(mats)
                mats.append(m)
            remap.append(index[key])
        start = len(bm.faces)
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        for f in bm.faces[start:]:
            f.material_index = remap[f.material_index] if remap else 0
        bpy.data.meshes.remove(me)
    if keep is not None:
        drop = [f for f in bm.faces if not keep(mats[f.material_index].name if mats[f.material_index] else "_none")]
        bmesh.ops.delete(bm, geom=drop, context="FACES")
    if not bm.faces:
        bm.free()
        return None
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    if pivot is not None:
        me.transform(Matrix.Translation(-Vector(pivot)))
        ob.location = pivot
    return ob


def _unwrap(ob):
    view = bpy.context.view_layer
    for o in view.objects:
        o.select_set(False)
    view.objects.active = ob
    ob.select_set(True)
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    with bpy.context.temp_override(window=win, area=area, region=area.regions[-1], active_object=ob,
                                   object=ob, selected_objects=[ob], selected_editable_objects=[ob]):
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        # Per-face lightmap packing. Smart UV Project keeps the wing and fuselage sides as 16-17 m long
        # islands, which Blender's packer can only stack into a thin column (~3 % of the texture used).
        # Lightmap packing uses ~70 % at a uniform ~5 mm per texel; the bake margin hides the cell seams.
        bpy.ops.uv.lightmap_pack(PREF_CONTEXT="ALL_FACES", PREF_PACK_IN_ONE=True, PREF_NEW_UVLAYER=False,
                                 PREF_BOX_DIV=48, PREF_MARGIN_DIV=0.05)
        bpy.ops.object.mode_set(mode="OBJECT")
    return _uv_fill(ob)


def _uv_fill(ob):
    """Fraction of the 0..1 UV square covered by faces (texture utilisation)."""
    me = ob.data
    uv = me.uv_layers.active.data
    area = 0.0
    for p in me.polygons:
        pts = [uv[i].uv for i in p.loop_indices]
        a = 0.0
        for k in range(len(pts)):
            x0, y0 = pts[k]
            x1, y1 = pts[(k + 1) % len(pts)]
            a += x0 * y1 - x1 * y0
        area += abs(a) / 2
    return round(area, 3)


def _bake_paint(ob, size=TEX, samples=16):
    img = bpy.data.images.get("A10_Paint_Baked")
    if img and (img.size[0] != size):
        bpy.data.images.remove(img)
        img = None
    img = img or bpy.data.images.new("A10_Paint_Baked", size, size, alpha=False)
    # bake through copies of the paint materials so the originals stay untouched
    copies = []
    for i, m in enumerate(ob.data.materials):
        c = m.copy()
        c.name = m.name + "_BAKE"
        n = c.node_tree.nodes.new("ShaderNodeTexImage")
        n.image = img
        c.node_tree.nodes.active = n
        ob.data.materials[i] = c
        copies.append(c)
    sc = bpy.context.scene
    saved = (sc.render.engine, sc.cycles.samples, sc.cycles.device)
    sc.render.engine = "CYCLES"
    sc.cycles.device = "GPU"
    sc.cycles.samples = samples
    view = bpy.context.view_layer
    for o in view.objects:
        o.select_set(False)
    view.objects.active = ob
    ob.select_set(True)
    t = time.time()
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, margin=12, use_clear=True, target="IMAGE_TEXTURES")
    secs = round(time.time() - t, 1)
    sc.render.engine, sc.cycles.samples, sc.cycles.device = saved
    # single export material using the baked texture
    em = bpy.data.materials.get("A10_Paint_Web") or bpy.data.materials.new("A10_Paint_Web")
    em.use_nodes = True
    nt = em.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    bsdf.inputs["Roughness"].default_value = 0.58
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    ob.data.materials.clear()
    ob.data.materials.append(em)
    for c in copies:
        bpy.data.materials.remove(c)
    os.makedirs(OUT, exist_ok=True)
    img.filepath_raw = f"{OUT}/paint_basecolor.png"
    img.file_format = "PNG"
    img.save()
    return secs


def export(size=TEX, path=None):
    t0 = time.time()
    dg = bpy.context.evaluated_depsgraph_get()
    col = _coll()
    objs = _objects()
    stores = [o for o in objs if any(c.name == "A-10 Stores" for c in o.users_collection)]
    marks = [o for o in objs if any(c.name == "A-10 Markings" for c in o.users_collection)
             or o.name in ("A10_Refuel_Slipway", "A10_Refuel_Receptacle")]
    rotors = {s: [bpy.data.objects[f"A10_Fan_{s}"], bpy.data.objects[f"A10_Spinner_{s}"]] for s in "LR"}
    canopy = [bpy.data.objects["A10_Canopy_Glass"]]
    special = set(stores) | set(marks) | set(canopy) | {o for v in rotors.values() for o in v}
    rest = [o for o in objs if o not in special]

    root = bpy.data.objects.new("A10", None)
    col.objects.link(root)
    made = {}
    made["Paint"] = _merge("Paint", rest, dg, col, keep=lambda n: n in PAINT)
    made["Parts"] = _merge("Parts", rest, dg, col, keep=lambda n: n not in PAINT)
    made["Markings"] = _merge("Markings", marks, dg, col)
    made["Canopy"] = _merge("Canopy", canopy, dg, col)
    for s, parts in rotors.items():
        pts = [o.matrix_world @ Vector(v) for o in parts for v in o.bound_box]
        c = Vector([(min(p[i] for p in pts) + max(p[i] for p in pts)) / 2 for i in range(3)])
        made[f"Rotor_{s}"] = _merge(f"Rotor_{s}", parts, dg, col, pivot=c)
    st_root = bpy.data.objects.new("Stores", None)
    col.objects.link(st_root)
    st_root.parent = root
    made["Stores"] = _merge("Stores_Mesh", stores, dg, col) if stores else None
    for k, ob in made.items():
        if ob is None:
            continue
        ob.parent = st_root if k == "Stores" else root

    uv_fill = _unwrap(made["Paint"])
    bake_s = _bake_paint(made["Paint"], size)

    view = bpy.context.view_layer
    for o in view.objects:
        o.select_set(False)
    for o in col.objects:
        o.select_set(True)
    view.objects.active = root
    path = path or f"{OUT}/a10.glb"
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
        export_texcoords=True, export_normals=True, export_materials="EXPORT",
        export_image_format="WEBP", export_image_quality=88,
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
        export_draco_position_quantization=16, export_draco_normal_quantization=12,
        export_draco_texcoord_quantization=14, export_extras=False, export_animations=False,
    )
    stats = {k: (len(o.data.vertices), len(o.data.materials)) for k, o in made.items() if o is not None}
    col.hide_viewport = True
    col.hide_render = True
    return {"file": path, "bytes": os.path.getsize(path), "bake_s": bake_s, "uv_fill": uv_fill,
            "total_s": round(time.time() - t0, 1), "nodes": stats,
            "rotor_pivots": {s: [round(v, 4) for v in made[f"Rotor_{s}"].location] for s in "LR"}}
