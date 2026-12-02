"""A-10 Thunderbolt II - parametric build script (Blender 5.x, run through the Blender MCP service).

All dimensions are measured from the Wikimedia Commons 3-view
"Fairchild Republic A-10 Thunderbolt II 3-view.svg" (author Kaboldy, CC BY-SA 3.0),
scaled to the official span of 17.53 m (length 16.26 m, height 4.47 m).

Axes: +X forward (nose), +Y port (left wing), +Z up, ground at z = 0, metres.

Usage inside Blender:
    import sys, importlib
    sys.path.insert(0, "/srv/blender/work/a10")
    import a10_build; importlib.reload(a10_build); a10_build.build()
"""
import math

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

ROOT = "A-10"


# =============================================================================== maths helpers
def pchip(pairs):
    """Monotone cubic interpolation through (x, y) pairs (x strictly increasing)."""
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    n = len(xs)
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    m = [0.0] * n
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, n - 1):
        if d[i - 1] * d[i] <= 0:
            m[i] = 0.0
        else:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])

    def f(x):
        if x <= xs[0]:
            return ys[0]
        if x >= xs[-1]:
            return ys[-1]
        lo, hi = 0, n - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if xs[mid] <= x:
                lo = mid
            else:
                hi = mid
        i = lo
        t = (x - xs[i]) / h[i]
        h00 = (1 + 2 * t) * (1 - t) ** 2
        h10 = t * (1 - t) ** 2
        h01 = t * t * (3 - 2 * t)
        h11 = t * t * (t - 1)
        return h00 * ys[i] + h10 * h[i] * m[i] + h01 * ys[i + 1] + h11 * h[i] * m[i + 1]

    return f


def lerp(a, b, t):
    return a + (b - a) * t


def frange(a, b, step):
    n = max(1, int(round((b - a) / step)))
    return [a + (b - a) * i / n for i in range(n + 1)]


def naca(u, t, m=0.0, p=0.4):
    """Upper and lower surface ordinate of a NACA 4-digit style section, chord-normalised."""
    u = min(max(u, 0.0), 1.0)
    yt = 5 * t * (0.2969 * math.sqrt(u) - 0.1260 * u - 0.3516 * u ** 2 + 0.2843 * u ** 3 - 0.1036 * u ** 4)
    if m == 0:
        yc = 0.0
    elif u < p:
        yc = m / p ** 2 * (2 * p * u - u * u)
    else:
        yc = m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * u - u * u)
    return yc + yt, yc - yt


def foil(u0, u1, t, m=0.0, n=16, nose=False):
    """Closed loop of (u, v) for the chord slice u0..u1 (upper u1->u0, then lower u0->u1)."""
    if u0 <= 1e-6:
        us = [u1 * (1 - math.cos(0.5 * math.pi * i / n)) for i in range(n + 1)]
    else:
        us = [u0 + (u1 - u0) * i / n for i in range(n + 1)]
    up = [(u, naca(u, t, m)[0]) for u in reversed(us)]
    lo = [(u, naca(u, t, m)[1]) for u in us]
    if u0 <= 1e-6:
        return up + lo[1:]
    if nose:
        uu, ll = naca(u0, t, m)
        mid, rr = (uu + ll) / 2, (uu - ll) / 2
        bulge = [(u0 - rr * math.sin(a), mid + rr * math.cos(a)) for a in (math.pi / 4, math.pi / 2, 3 * math.pi / 4)]
        return up + bulge + lo
    return up + lo


def se_ring(x, yc, zc, w, hu, hd, pu, pd, n):
    """Superellipse cross-section in the Y-Z plane at station x (separate upper/lower half)."""
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        c, s = math.cos(t), math.sin(t)
        p = pu if s >= 0 else pd
        y = w * math.copysign(abs(c) ** (2 / p), c)
        z = (hu if s >= 0 else hd) * math.copysign(abs(s) ** (2 / p), s)
        pts.append((x, yc + y, zc + z))
    return pts


def circle_x(x, yc, zc, r, n=48):
    return [(x, yc + r * math.cos(2 * math.pi * i / n), zc + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def circle_y(y, xc, zc, r, n=48):
    return [(xc + r * math.cos(2 * math.pi * i / n), y, zc + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


# =============================================================================== scene helpers
def root_coll():
    c = bpy.data.collections.get(ROOT)
    if c is None:
        c = bpy.data.collections.new(ROOT)
        bpy.context.scene.collection.children.link(c)
    return c


def coll(sub):
    name = f"{ROOT} {sub}"
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        root_coll().children.link(c)
    return c


def clear():
    def walk(c):
        for o in list(c.objects):
            data = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if data is not None and data.users == 0:
                if isinstance(data, bpy.types.Mesh):
                    bpy.data.meshes.remove(data)
                elif isinstance(data, bpy.types.Curve):
                    bpy.data.curves.remove(data)
        for ch in c.children:
            walk(ch)

    walk(root_coll())


def finish(name, bm, mats, col, smooth=True, sharp=None):
    if sharp is not None:
        lim = math.radians(sharp)
        for e in bm.edges:
            if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > lim:
                e.smooth = False
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    me.update()
    ob = bpy.data.objects.new(name, me)
    coll(col).objects.link(ob)
    return ob


def loft(name, rings, mats, col="Airframe", closed_ring=True, closed_path=False, caps=(True, True),
         seg_mats=None, cap_mats=(0, 0), sharp=None, smooth=True):
    bm = bmesh.new()
    vs = [[bm.verts.new(p) for p in r] for r in rings]
    n, R = len(rings[0]), len(rings)
    segs = [(i, i + 1) for i in range(R - 1)]
    if closed_path:
        segs.append((R - 1, 0))
    for ia, ib in segs:
        a, b = vs[ia], vs[ib]
        for i in range(n if closed_ring else n - 1):
            j = (i + 1) % n
            f = bm.faces.new((a[i], a[j], b[j], b[i]))
            if seg_mats:
                f.material_index = seg_mats[ia]
    if closed_ring and not closed_path:
        for k, (idx, on) in enumerate(((0, caps[0]), (R - 1, caps[1]))):
            if not on:
                continue
            ring = vs[idx]
            cv = bm.verts.new(sum((v.co for v in ring), Vector()) / n)
            for i in range(n):
                f = bm.faces.new((ring[i], ring[(i + 1) % n], cv))
                f.material_index = cap_mats[k]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return finish(name, bm, mats, col, smooth=smooth, sharp=sharp)


def cylinder(name, p0, p1, r0, mat, col="Details", r1=None, segs=24, cap=True, smooth=True):
    r1 = r0 if r1 is None else r1
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    bm = bmesh.new()
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=segs, radius1=r0, radius2=r1,
                          depth=d.length, matrix=Matrix.Translation((p0 + p1) / 2) @ rot)
    return finish(name, bm, [mat], col, smooth=smooth, sharp=40)


def box(name, center, size, mat, col="Details", rot=(0, 0, 0), bevel=0.0):
    bm = bmesh.new()
    M = Matrix.Translation(center) @ Euler(rot).to_matrix().to_4x4() @ Matrix.Diagonal((*size, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=M)
    if bevel:
        bmesh.ops.bevel(bm, geom=list(bm.verts) + list(bm.edges), offset=bevel, segments=2,
                        affect="EDGES", profile=0.5)
    return finish(name, bm, [mat], col, smooth=bool(bevel), sharp=40 if bevel else None)


def sphere(name, center, r, mat, col="Details", scale=(1, 1, 1)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=r,
                              matrix=Matrix.Translation(center) @ Matrix.Diagonal((*scale, 1.0)))
    return finish(name, bm, [mat], col)


def grid(name, x0, x1, y0, y1, z, nx, ny, mat, col="Details"):
    bm = bmesh.new()
    vs = [[bm.verts.new((lerp(x0, x1, i / nx), lerp(y0, y1, j / ny), z)) for j in range(ny + 1)] for i in range(nx + 1)]
    for i in range(nx):
        for j in range(ny):
            bm.faces.new((vs[i][j], vs[i + 1][j], vs[i + 1][j + 1], vs[i][j + 1]))
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for lp in f.loops:
            lp[uv].uv = ((lp.vert.co.x - x0) / (x1 - x0), (lp.vert.co.y - y0) / (y1 - y0))
    return finish(name, bm, [mat], col)


def tube(name, pts, radius, mat, col="Details"):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts):
        p.co = (*q, 1.0)
    cu.bevel_depth = radius
    cu.bevel_resolution = 3
    cu.use_fill_caps = True
    cu.materials.append(mat)
    ob = bpy.data.objects.new(name, cu)
    coll(col).objects.link(ob)
    return ob


def boolean(target, cutter, name=None):
    m = target.modifiers.new(name or cutter.name, "BOOLEAN")
    m.operation = "DIFFERENCE"
    m.solver = "EXACT"
    m.object = cutter
    if hasattr(m, "material_mode"):
        m.material_mode = "TRANSFER"
    cutter.display_type = "WIRE"
    cutter.hide_render = True
    return m


def solidify(ob, thickness, offset=0.0):
    m = ob.modifiers.new("Solidify", "SOLIDIFY")
    m.thickness = thickness
    m.offset = offset
    return m


# =============================================================================== materials
def _principled(name, color, rough=0.5, metal=0.0, **extra):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    for k, v in extra.items():
        key = k.replace("_", " ")
        if key in b.inputs:
            b.inputs[key].default_value = v
    m.diffuse_color = (*color, 1.0)
    return m


# FS 595 colours converted sRGB -> linear
FS36320 = (0.130, 0.150, 0.171)     # Dark Ghost Gray  (upper surfaces)
FS36375 = (0.288, 0.319, 0.351)     # Light Ghost Gray (lower surfaces)
FS36118 = (0.074, 0.084, 0.093)     # Gunship Gray     (false canopy, markings)
FS36231 = (0.090, 0.095, 0.100)     # Dark Gull Gray   (cockpit)


SOOT =(0.028, 0.026, 0.024)


class NodeBuilder:
    """Tiny helper to write shader graphs as expressions."""

    def __init__(self, mat):
        self.nt = mat.node_tree
        self.nt.nodes.clear()
        self.k = 0

    def node(self, kind, **props):
        n = self.nt.nodes.new(kind)
        for key, val in props.items():
            setattr(n, key, val)
        n.location = (-1900 + 260 * (self.k // 7), 600 - 170 * (self.k % 7))
        self.k += 1
        return n

    def put(self, sock, v):
        if isinstance(v, (int, float)):
            sock.default_value = v
        elif isinstance(v, tuple):
            sock.default_value = v if len(v) == len(sock.default_value) else (*v, 1.0)
        else:
            self.nt.links.new(v, sock)

    def math(self, op, a, b=None, clamp=False):
        n = self.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        self.put(n.inputs[0], a)
        if b is not None:
            self.put(n.inputs[1], b)
        return n.outputs[0]

    def mrange(self, v, a, b, c=0.0, d=1.0):
        n = self.node("ShaderNodeMapRange", clamp=True)
        self.put(n.inputs["Value"], v)
        n.inputs["From Min"].default_value = a
        n.inputs["From Max"].default_value = b
        n.inputs["To Min"].default_value = c
        n.inputs["To Max"].default_value = d
        return n.outputs[0]

    def mix(self, fac, a, b, blend="MIX"):
        n = self.node("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        self.put(n.inputs[0], fac)
        sa = [s for s in n.inputs if s.name == "A" and s.type == "RGBA"][0]
        sb = [s for s in n.inputs if s.name == "B" and s.type == "RGBA"][0]
        self.put(sa, a)
        self.put(sb, b)
        return [s for s in n.outputs if s.type == "RGBA"][0]

    def noise(self, vec, scale, detail=4.0, rough=0.55):
        n = self.node("ShaderNodeTexNoise")
        self.put(n.inputs["Vector"], vec)
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        return n.outputs["Fac"]

    def box(self, px, pz, x0, x1, z0=None, z1=None):
        """1 inside x0<x<x1 (and z0<z<z1 when given), else 0."""
        m = self.math("MULTIPLY", self.math("GREATER_THAN", px, x0), self.math("LESS_THAN", px, x1))
        if z0 is not None:
            m = self.math("MULTIPLY", m, self.math("GREATER_THAN", pz, z0))
        if z1 is not None:
            m = self.math("MULTIPLY", m, self.math("LESS_THAN", pz, z1))
        return m


PROJ = {}


def projectors():
    """Empties whose object space maps world points onto the 3-view line-art images (u, v in 0..1)."""
    for key, ref in (("side", "A10_Ref_Side"), ("top", "A10_Ref_Top")):
        e = bpy.data.objects.get(ref)
        if e is None:
            continue
        im = e.data
        w, h = im.size
        s = e.empty_display_size / max(w, h)
        W, H = w * s, h * s
        p = bpy.data.objects.new(f"A10_Proj_{key.title()}", None)
        p.empty_display_type = "CUBE"
        p.empty_display_size = 0.5
        coll("Projectors").objects.link(p)
        ox, oy = e.empty_image_offset
        p.matrix_world = e.matrix_world @ Matrix.Translation((ox * W, oy * H, 0)) @ Matrix.Diagonal((W, H, 1.0, 1.0))
        PROJ[key] = (p, im)


def paint_material(name, fuselage=False):
    """Two-tone Ghost Grey (FS 36320 over FS 36375) with panel lines projected from the 3-view line art."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nb = NodeBuilder(m)
    out = nb.node("ShaderNodeOutputMaterial")
    bsdf = nb.node("ShaderNodeBsdfPrincipled")
    geo = nb.node("ShaderNodeNewGeometry")
    nrm = nb.node("ShaderNodeSeparateXYZ")
    pos = nb.node("ShaderNodeSeparateXYZ")
    nb.put(nrm.inputs[0], geo.outputs["Normal"])
    nb.put(pos.inputs[0], geo.outputs["Position"])
    ny, nz = nrm.outputs[1], nrm.outputs[2]
    px, pz = pos.outputs[0], pos.outputs[2]
    P = geo.outputs["Position"]

    def line_art(key):
        p, im = PROJ[key]
        tc = nb.node("ShaderNodeTexCoord", object=p)
        tex = nb.node("ShaderNodeTexImage", image=im, interpolation="Cubic", extension="CLIP")
        nb.put(tex.inputs["Vector"], tc.outputs["Object"])
        return tex.outputs["Alpha"]

    w_side = nb.math("POWER", nb.math("ABSOLUTE", ny), 3.0)
    w_top = nb.math("POWER", nb.mrange(nz, 0.15, 1.0), 1.5)
    if fuselage:
        # in the side view other parts sit in front of the fuselage: nacelles, wing + gear pods, fins
        occl = nb.math("MAXIMUM", nb.box(px, pz, -4.95, -1.40, 2.36),
                       nb.math("MAXIMUM", nb.box(px, pz, -1.98, 2.30, None, 2.68), nb.math("LESS_THAN", px, -5.65)))
        w_side = nb.math("MULTIPLY", w_side, nb.math("SUBTRACT", 1.0, occl))
    line = nb.math("MAXIMUM", nb.math("MULTIPLY", line_art("side"), w_side), nb.math("MULTIPLY", line_art("top"), w_top))
    line = nb.math("MULTIPLY", line, 0.85)

    # soft, slightly wavy demarcation: dark ghost grey on top and on the sides, light ghost grey underneath
    wob = nb.noise(P, 0.55, 3.0)
    tone = nb.mrange(nb.math("ADD", nz, nb.math("MULTIPLY", nb.math("SUBTRACT", wob, 0.5), 0.30)), -0.42, -0.22)
    col = nb.mix(tone, FS36375, FS36320)
    mottle = nb.noise(P, 2.2, 8.0, 0.62)
    col = nb.mix(1.0, col, nb.mrange(mottle, 0.30, 0.70, 0.90, 1.07), "MULTIPLY")
    grime = nb.noise(P, 9.0, 6.0, 0.7)
    col = nb.mix(nb.mrange(grime, 0.55, 0.85, 0.0, 0.18), col, SOOT)
    col = nb.mix(line, col, (0.42, 0.42, 0.42), "MULTIPLY")
    rough = nb.math("ADD", nb.mrange(mottle, 0.3, 0.7, 0.56, 0.68), nb.math("MULTIPLY", line, 0.12))
    if fuselage:
        # gun gas staining that streaks aft from the GAU-8 muzzle along the lower nose
        mp = nb.node("ShaderNodeMapping", vector_type="POINT")
        nb.put(mp.inputs["Vector"], P)
        mp.inputs["Location"].default_value = (-8.25 / 2.6, -0.10 / 0.75, -1.70 / 0.55)
        mp.inputs["Scale"].default_value = (1 / 2.6, 1 / 0.75, 1 / 0.55)
        ln = nb.node("ShaderNodeVectorMath", operation="LENGTH")
        nb.put(ln.inputs[0], mp.outputs[0])
        streak_map = nb.node("ShaderNodeMapping", vector_type="POINT")
        nb.put(streak_map.inputs["Vector"], P)
        streak_map.inputs["Scale"].default_value = (0.35, 7.0, 7.0)
        streak = nb.mrange(nb.noise(streak_map.outputs[0], 1.6, 5.0, 0.6), 0.35, 0.65, 0.45, 1.0)
        soot = nb.math("MULTIPLY", nb.mrange(ln.outputs["Value"], 0.30, 1.0, 0.92, 0.0), streak)
        col = nb.mix(soot, col, SOOT)
        rough = nb.math("ADD", rough, nb.math("MULTIPLY", soot, 0.15))
    bump = nb.node("ShaderNodeBump", invert=True)
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.004
    nb.put(bump.inputs["Height"], line)
    nb.put(bsdf.inputs["Base Color"], col)
    nb.put(bsdf.inputs["Roughness"], rough)
    nb.put(bsdf.inputs["Normal"], bump.outputs["Normal"])
    nb.put(out.inputs["Surface"], bsdf.outputs["BSDF"])
    bsdf.location, out.location = (900, 300), (1200, 300)
    m.diffuse_color = (*FS36320, 1.0)
    return m


def materials():
    M = {}
    M["paint"] = paint_material("A10_Paint")
    M["paint_fus"] = paint_material("A10_Paint_Fuselage", fuselage=True)
    M["star"] = _principled("A10_Marking_Light", FS36375, 0.6)
    M["lip"] = _principled("A10_Intake_Lip", (0.62, 0.63, 0.64), 0.28, 1.0)
    M["inner"] = _principled("A10_Duct_Dark", (0.03, 0.03, 0.035), 0.7)
    M["fan"] = _principled("A10_Fan_Titanium", (0.42, 0.42, 0.44), 0.32, 1.0)
    M["exhaust"] = _principled("A10_Exhaust", (0.10, 0.085, 0.07), 0.45, 1.0)
    M["glass"] = _principled("A10_Canopy_Glass", (0.90, 0.94, 0.95), 0.02, 0.0,
                             Transmission_Weight=1.0, IOR=1.52)
    M["hud"] = _principled("A10_HUD_Glass", (0.55, 0.85, 0.6), 0.02, 0.0, Transmission_Weight=1.0, IOR=1.5)
    M["cockpit"] = _principled("A10_Cockpit", FS36231, 0.7)
    M["seat"] = _principled("A10_Seat", (0.025, 0.025, 0.022), 0.8)
    M["cushion"] = _principled("A10_Seat_Cushion", (0.05, 0.055, 0.03), 0.9)
    M["yellow"] = _principled("A10_Warning_Yellow", (0.8, 0.55, 0.02), 0.5)
    M["panel"] = _principled("A10_Panel_Black", (0.015, 0.015, 0.015), 0.6)
    M["gear"] = _principled("A10_Gear_White", (0.70, 0.71, 0.70), 0.45)
    M["chrome"] = _principled("A10_Chrome", (0.9, 0.9, 0.9), 0.12, 1.0)
    M["tire"] = _principled("A10_Tire", (0.018, 0.018, 0.018), 0.85)
    M["hub"] = _principled("A10_Wheel_Hub", (0.45, 0.46, 0.46), 0.4, 0.6)
    M["well"] = _principled("A10_Wheel_Well", (0.55, 0.56, 0.56), 0.6)
    M["steel"] = _principled("A10_Gun_Steel", (0.06, 0.06, 0.065), 0.35, 1.0)
    M["dark"] = _principled("A10_Dark", FS36118, 0.6)
    M["black"] = _principled("A10_Black", (0.01, 0.01, 0.01), 0.5)
    M["red"] = _principled("A10_Light_Red", (0.6, 0.02, 0.02), 0.2, Emission_Color=(1, 0.05, 0.03, 1), Emission_Strength=0.5)
    M["green"] = _principled("A10_Light_Green", (0.02, 0.5, 0.1), 0.2, Emission_Color=(0.1, 1, 0.3, 1), Emission_Strength=0.5)
    M["white"] = _principled("A10_Light_White", (0.9, 0.9, 0.9), 0.2, Emission_Color=(1, 1, 1, 1), Emission_Strength=0.3)
    M["form"] = _principled("A10_Formation_Light", (0.19, 0.23, 0.12), 0.35)
    return M


# =============================================================================== fuselage
W_KEYS = [(-8.05, 0.08), (-7.9, 0.25), (-7.5, 0.38), (-7.0, 0.41), (-6.5, 0.43), (-6.0, 0.46), (-5.5, 0.50),
          (-5.0, 0.58), (-4.5, 0.63), (-4.0, 0.67), (-3.0, 0.68), (6.0, 0.68), (6.5, 0.63), (7.0, 0.555),
          (7.5, 0.41), (7.75, 0.32), (7.9, 0.22), (8.0, 0.06)]
BOT_KEYS = [(-8.05, 2.36), (-7.9, 2.20), (-7.5, 2.12), (-7.0, 2.08), (-6.5, 2.04), (-6.0, 2.00), (-5.5, 1.96),
            (-5.0, 1.94), (-4.5, 1.90), (-4.0, 1.89), (-3.0, 1.84), (-2.0, 1.75), (-1.0, 1.62), (0.0, 1.60),
            (1.0, 1.62), (3.0, 1.62), (4.0, 1.61), (5.0, 1.60), (6.0, 1.58), (6.5, 1.56), (7.0, 1.53),
            (7.5, 1.62), (7.75, 1.66), (7.9, 1.80), (8.0, 1.92)]
PUP_KEYS = [(-8.05, 2.3), (-2.0, 2.4), (1.0, 2.6), (2.6, 3.2), (3.3, 3.4), (6.5, 3.4), (7.2, 2.8), (8.0, 2.4)]
PDN_KEYS = [(-8.05, 2.5), (-2.0, 3.0), (0.0, 3.4), (7.0, 3.4), (8.0, 2.6)]
CROWN_AFT = [(-8.05, 2.42), (-7.9, 2.50), (-7.5, 2.58), (-7.0, 2.66), (-6.5, 2.74), (-6.0, 2.82), (-5.5, 2.88),
             (-5.0, 2.92), (-4.0, 2.94), (-3.0, 2.98), (-2.0, 3.05), (-1.0, 3.15), (0.0, 3.24), (1.0, 3.28),
             (2.0, 3.36), (2.65, 3.42)]
CROWN_FWD = [(6.7, 2.80), (7.0, 2.69), (7.5, 2.50), (7.75, 2.38), (7.9, 2.22), (8.0, 2.02)]
F_MID = 0.42                         # height fraction of the widest point

# canopy: x, half-width at the rail, glass top z, rail (sill) z  - from side + plan view
CAN_KEYS = [(3.30, 0.37, 3.53, 3.44), (3.60, 0.42, 3.63, 3.38), (4.00, 0.46, 3.72, 3.31),
            (4.60, 0.48, 3.80, 3.20), (5.08, 0.48, 3.83, 3.09), (5.46, 0.45, 3.75, 3.00),
            (5.90, 0.38, 3.36, 2.92), (6.20, 0.32, 3.10, 2.87), (6.44, 0.27, 2.93, 2.83)]
CAN_X0, CAN_X1, BOW_X = 3.30, 6.44, 5.46

Wf = pchip(W_KEYS)
Bf = pchip(BOT_KEYS)
PUf = pchip(PUP_KEYS)
PDf = pchip(PDN_KEYS)
WCf = pchip([(k[0], k[1]) for k in CAN_KEYS])
TOPf = pchip([(k[0], k[2]) for k in CAN_KEYS])
EDGEf = pchip([(k[0], k[3]) for k in CAN_KEYS])


def _crown_for_rail(x, wc, edge):
    """Crown height that puts the fuselage surface at |y| = wc exactly at the canopy rail (+1 cm)."""
    w, bot, pu = Wf(x), Bf(x), PUf(x)
    c = min(wc / w, 0.999) ** (pu / 2)
    g = math.sqrt(1 - c * c) ** (2 / pu)
    e = edge + 0.012
    return (e - bot * (1 - F_MID) * (1 - g)) / (F_MID * (1 - g) + g)


Cf = pchip(CROWN_AFT + [(k[0], _crown_for_rail(k[0], k[1], k[3])) for k in CAN_KEYS] + CROWN_FWD)


def fus_params(x):
    w, top, bot = Wf(x), Cf(x), Bf(x)
    zm = bot + F_MID * (top - bot)
    return w, top, bot, zm, PUf(x), PDf(x)


def fus_ring(x, n=64):
    w, top, bot, zm, pu, pd = fus_params(x)
    return se_ring(x, 0.0, zm, w, top - zm, zm - bot, pu, pd, n)


def fus_side_y(x, z):
    """|y| of the fuselage skin at height z (port side)."""
    w, top, bot, zm, pu, pd = fus_params(x)
    best = None
    prev = None
    for i in range(401):
        t = -math.pi / 2 + math.pi * i / 400
        c, s = math.cos(t), math.sin(t)
        p = pu if s >= 0 else pd
        y = w * abs(c) ** (2 / p)
        zz = zm + (top - zm if s >= 0 else zm - bot) * math.copysign(abs(s) ** (2 / p), s)
        if prev and (prev[1] - z) * (zz - z) <= 0:
            k = (z - prev[1]) / ((zz - prev[1]) or 1e-9)
            best = lerp(prev[0], y, k)
            break
        prev = (y, zz)
    return best if best is not None else w


def build_fuselage(M):
    xs = frange(-8.05, 8.0, 0.1)
    fus = loft("A10_Fuselage", [fus_ring(x) for x in xs], [M["paint_fus"]], col="Airframe")
    # cockpit opening: closed cutter following the canopy footprint
    rings = []
    for x in frange(3.36, 5.95, 0.08):
        zlo, zhi = EDGEf(x) - 0.72, 4.6
        rings.append(se_ring(x, 0, (zlo + zhi) / 2, WCf(x) - 0.035, (zhi - zlo) / 2, (zhi - zlo) / 2, 8, 8, 32))
    cut = loft("A10_Cut_Cockpit", rings, [M["cockpit"]], col="Cutters", smooth=False)
    boolean(fus, cut)
    # nose-gear well (gear offset to starboard)
    well = box("A10_Cut_NoseWell", (5.23, -0.30, 1.45), (0.74, 0.44, 0.9), M["well"], col="Cutters")
    boolean(fus, well)
    return fus


# =============================================================================== canopy + cockpit
def glass_p(x):
    return lerp(2.1, 3.2, min(max((x - 5.40) / 0.16, 0.0), 1.0))


def canopy_arc(x, n=33, grow=0.0):
    wc, top, edge, p = WCf(x), TOPf(x), EDGEf(x), glass_p(x)
    pts = []
    for i in range(n):
        t = math.pi * i / (n - 1)
        c, s = math.cos(t), math.sin(t)
        pts.append((x, (wc + grow) * math.copysign(abs(c) ** (2 / p), c), edge + (top - edge + grow) * abs(s) ** (2 / p)))
    return pts


def build_canopy(M):
    xs = frange(CAN_X0, CAN_X1, 0.04)
    g = loft("A10_Canopy_Glass", [canopy_arc(x) for x in xs], [M["glass"]], col="Canopy", closed_ring=False)
    solidify(g, 0.012)

    def band(name, x0, x1, go, gi):
        rings = [canopy_arc(x0, grow=go), canopy_arc(x1, grow=go), canopy_arc(x1, grow=gi), canopy_arc(x0, grow=gi)]
        return loft(name, rings, [M["paint"]], col="Canopy", closed_ring=False, closed_path=True, sharp=40)

    band("A10_Canopy_Bow", BOW_X - 0.05, BOW_X + 0.04, 0.035, -0.02)
    band("A10_Windscreen_Frame", CAN_X1 - 0.07, CAN_X1, 0.03, -0.015)
    band("A10_Canopy_Aft_Frame", CAN_X0 + 0.005, CAN_X0 + 0.10, 0.03, -0.02)
    for s, tag in ((1, "L"), (-1, "R")):
        tube(f"A10_Canopy_Rail_{tag}", [(x, s * (WCf(x) + 0.005), EDGEf(x) + 0.005) for x in frange(CAN_X0, CAN_X1, 0.05)],
             0.024, M["paint"], col="Canopy")
        # windscreen posts between the flat front panel and the side panels
        t = 1.05 if s > 0 else math.pi - 1.05
        pts = []
        for x in frange(BOW_X, CAN_X1 - 0.03, 0.05):
            wc, top, edge, p = WCf(x), TOPf(x), EDGEf(x), glass_p(x)
            c, sn = math.cos(t), math.sin(t)
            pts.append((x, (wc + 0.006) * math.copysign(abs(c) ** (2 / p), c), edge + (top - edge + 0.006) * sn ** (2 / p)))
        tube(f"A10_Windscreen_Post_{tag}", pts, 0.016, M["paint"], col="Canopy")


def build_cockpit(M):
    c = "Cockpit"
    th = math.radians(-15)
    box("A10_Seat_Bucket", (4.12, 0, 2.76), (0.50, 0.52, 0.16), M["seat"], c, bevel=0.02)
    box("A10_Seat_Back", (3.84, 0, 3.04), (0.14, 0.50, 0.72), M["seat"], c, rot=(0, th, 0), bevel=0.02)
    box("A10_Seat_Cushion", (3.92, 0, 3.02), (0.06, 0.40, 0.55), M["cushion"], c, rot=(0, th, 0), bevel=0.02)
    box("A10_Seat_Headbox", (3.79, 0, 3.43), (0.20, 0.36, 0.20), M["seat"], c, rot=(0, th, 0), bevel=0.03)
    for s in (1, -1):
        box(f"A10_Seat_Rail_{s:+d}", (3.87, s * 0.27, 2.98), (0.10, 0.04, 0.85), M["seat"], c, rot=(0, th, 0))
        cylinder(f"A10_Eject_Handle_{s:+d}", (4.36, s * 0.20, 2.78), (4.36, s * 0.20, 2.93), 0.016, M["yellow"], c)
        box(f"A10_Console_{s:+d}", (4.62, s * 0.33, 2.88), (1.0, 0.13, 0.08), M["panel"], c)
    cylinder("A10_Stick", (4.60, 0, 2.62), (4.54, 0, 3.00), 0.022, M["black"], c)
    box("A10_Stick_Grip", (4.54, 0, 3.05), (0.05, 0.045, 0.11), M["black"], c, bevel=0.01)
    box("A10_Throttle", (4.55, 0.31, 3.00), (0.08, 0.04, 0.12), M["black"], c, bevel=0.01)
    box("A10_Instrument_Panel", (5.38, 0, 3.02), (0.06, 0.80, 0.45), M["panel"], c, rot=(0, math.radians(12), 0))
    box("A10_Glareshield", (5.58, 0, 3.28), (0.48, 0.78, 0.05), M["cockpit"], c, bevel=0.015)
    box("A10_HUD_Base", (5.64, 0, 3.34), (0.16, 0.20, 0.08), M["panel"], c, bevel=0.01)
    box("A10_HUD_Combiner_1", (5.66, 0, 3.46), (0.008, 0.20, 0.18), M["hud"], c, rot=(0, math.radians(-20), 0))
    box("A10_HUD_Combiner_2", (5.71, 0, 3.45), (0.008, 0.20, 0.16), M["hud"], c, rot=(0, math.radians(-20), 0))


# =============================================================================== wing
XH = -0.58                                          # hinge line of flaps and decelerons (plan view)
XLEf = pchip([(0.0, 1.25), (3.0, 1.15), (4.5, 1.06), (6.5, 0.80), (8.3, 0.62), (8.5, 0.53), (8.65, 0.40),
              (8.74, 0.22), (8.765, 0.05)])
XTEf = pchip([(0.0, -1.80), (3.2, -1.78), (4.5, -1.69), (5.5, -1.63), (6.5, -1.57), (7.5, -1.50), (8.2, -1.46),
              (8.5, -1.44), (8.765, -1.42)])
_ZTIP = pchip([(8.3, 2.0 + 5.3 * math.tan(math.radians(6.6))), (8.5, 2.585), (8.65, 2.50), (8.765, 2.37)])
WING_M = 0.015


def wz(y):
    y = abs(y)
    if y <= 3.0:
        return 2.0
    if y <= 8.3:
        return 2.0 + (y - 3.0) * math.tan(math.radians(6.6))
    return _ZTIP(y)


def wt(y):
    return lerp(0.16, 0.13, min(abs(y) / 8.765, 1.0))


def wchord(y):
    return XLEf(abs(y)) - XTEf(abs(y))


def u_hinge(y):
    return (XLEf(abs(y)) - XH) / wchord(y)


def wing_pt(y, u, v):
    c = wchord(y)
    return (XLEf(abs(y)) - u * c, y, wz(y) + v * c)


def wing_surface_z(y, x, upper=True):
    c = wchord(y)
    u = (XLEf(abs(y)) - x) / c
    up, lo = naca(u, wt(y), WING_M)
    return wz(y) + (up if upper else lo) * c


def build_wing(M):
    P = M["paint"]
    ys = [0.0, 0.7, 1.4, 2.1, 2.765, 3.0, 3.6, 4.3, 4.99, 5.7, 6.4, 7.1, 7.8, 8.15, 8.30, 8.42, 8.53, 8.62,
          8.69, 8.735, 8.765]
    span = [-y for y in reversed(ys[1:])] + ys
    rings = [[wing_pt(y, u, v) for (u, v) in foil(0.0, u_hinge(y), wt(y), WING_M, n=18)] for y in span]
    loft("A10_Wing", rings, [P], col="Wing", sharp=35)
    gap = 0.02
    surfaces = [("Flap_Inner", 0.70, 2.70, 4), ("Flap_Outer", 2.83, 4.93, 4), ("Deceleron", 5.05, 7.98, 5)]
    for s, tag in ((1, "L"), (-1, "R")):
        for nm, ya, yb, k in surfaces:
            yy = frange(ya + 0.012, yb - 0.012, (yb - ya) / k)
            rr = [[wing_pt(s * y, u, v) for (u, v) in foil(u_hinge(y) + gap / wchord(y), 1.0, wt(y), WING_M, n=8, nose=True)]
                  for y in yy]
            loft(f"A10_{nm}_{tag}", rr, [P], col="Wing", sharp=35)
        # fixed trailing edge outboard of the deceleron
        yy = [7.995, 8.15, 8.30, 8.42, 8.53, 8.62, 8.69, 8.735, 8.765]
        rr = [[wing_pt(s * y, u, v) for (u, v) in foil(u_hinge(y), 1.0, wt(y), WING_M, n=8)] for y in yy]
        loft(f"A10_Wing_Tip_TE_{tag}", rr, [P], col="Wing", sharp=35)
        # flap / deceleron hinge fairings that stick out past the trailing edge
        for y in (2.765, 4.99):
            x0, x1 = XH + 0.05, XTEf(y) - 0.10
            uu, ll = naca(u_hinge(y), wt(y), WING_M)
            zc = wz(y) + 0.5 * (uu + ll) * wchord(y)
            box(f"A10_Hinge_Fairing_{tag}_{y:.2f}", ((x0 + x1) / 2, s * y, zc), (x0 - x1, 0.11, 0.13), P, "Wing", bevel=0.035)
        # deceleron actuator fairings on the upper surface
        for y in (5.88, 7.30):
            zc = wing_surface_z(y, XH + 0.05) + 0.02
            box(f"A10_Deceleron_Actuator_{tag}_{y:.2f}", (XH + 0.05, s * y, zc), (0.34, 0.07, 0.07), P, "Wing", bevel=0.025)
        # wingtip position lights (red port, green starboard)
        yl = 8.70
        sphere(f"A10_Nav_Light_{tag}", (XLEf(yl) - 0.25, s * yl, wz(yl)), 0.05, M["red"] if s > 0 else M["green"], "Wing",
               scale=(1.6, 0.8, 0.8))


# =============================================================================== gear pods
POD_Y = 2.60
POD_KEYS = [(2.28, 0.02, 0.02, 0.02, 1.62), (2.20, 0.17, 0.20, 0.22, 1.64), (2.05, 0.26, 0.32, 0.34, 1.66),
            (1.80, 0.31, 0.40, 0.42, 1.68), (1.30, 0.33, 0.43, 0.45, 1.70), (0.50, 0.33, 0.43, 0.45, 1.70),
            (-0.30, 0.31, 0.40, 0.40, 1.72), (-1.00, 0.26, 0.32, 0.30, 1.78), (-1.60, 0.17, 0.22, 0.18, 1.86),
            (-1.95, 0.04, 0.05, 0.04, 1.92)]


def build_pods(M):
    for s, tag in ((1, "L"), (-1, "R")):
        yc = s * POD_Y
        rings = [se_ring(x, yc, zc, w, hu, hd, 2.3, 2.3, 40) for (x, w, hu, hd, zc) in reversed(POD_KEYS)]
        pod = loft(f"A10_Gear_Pod_{tag}", rings, [M["paint"]], col="Gear")
        cut = box(f"A10_Cut_MainWell_{tag}", (0.48, yc, 1.20), (1.95, 0.34, 0.60), M["well"], col="Cutters")
        boolean(pod, cut)


# =============================================================================== engines
NAC_Y, NAC_Z = 1.45, 3.165
# (x, radius, material: 0 paint / 1 bare-metal lip / 2 dark duct), from the fan face round the lip to the exhaust
NAC_SEQ = [(-1.86, 0.598, 2), (-1.75, 0.603, 2), (-1.62, 0.612, 1), (-1.545, 0.622, 1), (-1.515, 0.640, 1),
           (-1.520, 0.658, 1), (-1.545, 0.675, 1), (-1.60, 0.695, 0), (-1.70, 0.720, 0), (-1.85, 0.742, 0),
           (-2.10, 0.760, 0), (-2.60, 0.768, 0), (-3.30, 0.766, 0), (-3.90, 0.745, 0), (-4.30, 0.705, 0),
           (-4.60, 0.640, 0), (-4.75, 0.565, 0), (-4.81, 0.510, 0), (-4.825, 0.490, 2), (-4.80, 0.470, 2),
           (-4.65, 0.455, 2), (-4.50, 0.450, 2)]


def build_engines(M):
    for s, tag in ((1, "L"), (-1, "R")):
        yc = s * NAC_Y
        rings = [circle_x(x, yc, NAC_Z, r, 56) for (x, r, _) in NAC_SEQ]
        loft(f"A10_Nacelle_{tag}", rings, [M["paint"], M["lip"], M["inner"]], col="Engines",
             seg_mats=[k for (_, _, k) in NAC_SEQ], cap_mats=(2, 2))
        # fan
        bm = bmesh.new()
        for k in range(28):
            Mx = (Matrix.Translation((-1.82, yc, NAC_Z)) @ Matrix.Rotation(2 * math.pi * k / 28, 4, "X")
                  @ Matrix.Translation((0, 0, 0.375)) @ Matrix.Rotation(math.radians(42), 4, "Z")
                  @ Matrix.Diagonal((0.11, 0.012, 0.44, 1.0)))
            bmesh.ops.create_cube(bm, size=1.0, matrix=Mx)
        finish(f"A10_Fan_{tag}", bm, [M["fan"]], "Engines", smooth=False)
        sp = [(-1.88, 0.16), (-1.82, 0.158), (-1.76, 0.145), (-1.70, 0.118), (-1.655, 0.08), (-1.63, 0.04), (-1.622, 0.008)]
        loft(f"A10_Spinner_{tag}", [circle_x(x, yc, NAC_Z, r, 32) for (x, r) in sp], [M["fan"]], col="Engines")
        # exhaust: core nozzle + centre plug
        nz = loft(f"A10_Core_Nozzle_{tag}", [circle_x(x, yc, NAC_Z, r, 40) for (x, r) in
                                             ((-4.45, 0.33), (-4.70, 0.305), (-4.97, 0.26))],
                  [M["exhaust"]], col="Engines", caps=(False, False))
        solidify(nz, 0.02)
        loft(f"A10_Exhaust_Plug_{tag}", [circle_x(x, yc, NAC_Z, r, 32) for (x, r) in
                                         ((-4.45, 0.22), (-4.75, 0.20), (-4.95, 0.15), (-5.05, 0.08), (-5.09, 0.012))],
             [M["exhaust"]], col="Engines")
        # pylon: short, outward-leaning strut from the fuselage shoulder into the nacelle
        secs = []
        for (z, y, xle, c) in ((2.55, 0.45, -1.80, 3.10), (2.75, 0.62, -1.80, 3.35), (2.95, 0.76, -1.80, 3.55),
                               (3.10, 0.86, -1.80, 3.60)):
            secs.append([(xle - u * c, s * y + v * c, z) for (u, v) in foil(0, 1, 0.065, 0, 14)])
        loft(f"A10_Engine_Pylon_{tag}", secs, [M["paint"]], col="Engines", sharp=40)


# =============================================================================== tail
HS_LE, HS_TE, HS_Z, HS_SPAN, HS_HINGE = -5.93, -7.84, 2.26, 2.85, -6.98
FIN_Y = 2.85
FIN_LEf = pchip([(1.59, -6.13), (1.66, -5.95), (1.80, -5.78), (2.02, -5.70), (3.30, -5.91), (4.34, -6.08),
                 (4.42, -6.18), (4.48, -6.40), (4.50, -6.65)])
FIN_TEf = pchip([(1.59, -6.23), (1.66, -6.44), (1.80, -7.06), (2.00, -7.95), (2.30, -7.90), (3.30, -7.73),
                 (4.34, -7.55), (4.50, -7.50)])
FIN_T = 0.12


def rudder_hinge(z):
    return lerp(-7.20, -7.00, (z - 2.0) / 2.34)


def fin_ring(z, yc, u0, u1, n=14, nose=False):
    xle, c = FIN_LEf(z), FIN_LEf(z) - FIN_TEf(z)
    return [(xle - u * c, yc + v * c, z) for (u, v) in foil(u0, u1, FIN_T, 0.0, n, nose)]


def build_tail(M):
    P = M["paint"]
    c = HS_LE - HS_TE
    uh = (HS_LE - HS_HINGE) / c
    hs = [[(HS_LE - u * c, y, HS_Z + v * c) for (u, v) in foil(0, uh, 0.10, 0, 16)] for y in (-HS_SPAN, 0.0, HS_SPAN)]
    loft("A10_HStab", hs, [P], col="Tail", sharp=35)
    for s, tag in ((1, "L"), (-1, "R")):
        el = [[(HS_LE - u * c, s * y, HS_Z + v * c) for (u, v) in foil(uh + 0.02 / c, 1.0, 0.10, 0, 8, True)]
              for y in (0.12, 1.4, 2.76)]
        loft(f"A10_Elevator_{tag}", el, [P], col="Tail", sharp=35)
        yc = s * FIN_Y
        loft(f"A10_Fin_Lower_{tag}", [fin_ring(z, yc, 0, 1) for z in (1.59, 1.63, 1.70, 1.80, 1.92, 2.08)], [P], col="Tail", sharp=35)
        mid = []
        for z in (2.08, 2.4, 2.8, 3.2, 3.6, 4.0, 4.30):
            uhz = (FIN_LEf(z) - rudder_hinge(z)) / (FIN_LEf(z) - FIN_TEf(z))
            mid.append(fin_ring(z, yc, 0, uhz))
        loft(f"A10_Fin_{tag}", mid, [P], col="Tail", sharp=35)
        loft(f"A10_Fin_Cap_{tag}", [fin_ring(z, yc, 0, 1) for z in (4.30, 4.36, 4.42, 4.46, 4.49, 4.50)], [P], col="Tail", sharp=35)
        rud = []
        for z in (2.10, 2.8, 3.5, 4.28):
            ch = FIN_LEf(z) - FIN_TEf(z)
            rud.append(fin_ring(z, yc, (FIN_LEf(z) - rudder_hinge(z) + 0.02) / ch, 1.0, 8, True))
        loft(f"A10_Rudder_{tag}", rud, [P], col="Tail", sharp=35)
        # formation-light strip on the outboard side of each fin
        z0, z1, xs = 2.40, 3.61, -6.445
        u = (FIN_LEf(3.0) - xs) / (FIN_LEf(3.0) - FIN_TEf(3.0))
        half = naca(u, FIN_T)[0] * (FIN_LEf(3.0) - FIN_TEf(3.0))
        box(f"A10_Formation_Light_Fin_{tag}", (xs, yc + s * (half + 0.006), (z0 + z1) / 2), (0.15, 0.012, z1 - z0),
            M["form"], "Tail", bevel=0.004)
        # elevator actuator fairing at the fin / stabiliser junction (outboard side)
        prof = [(-6.05, 0.01), (-6.20, 0.05), (-6.50, 0.085), (-6.90, 0.085), (-7.20, 0.06), (-7.40, 0.015)]
        loft(f"A10_Elevator_Fairing_{tag}", [circle_x(x, yc + s * 0.12, HS_Z - 0.05, r, 20) for (x, r) in prof], [P], col="Tail")
    sphere("A10_Tail_Light", (-8.07, 0, 2.39), 0.04, M["white"], "Tail")


# =============================================================================== landing gear
def tire(name, center, radius, width, M, axis="Y"):
    prof = [(0.66, -0.43), (0.80, -0.50), (0.92, -0.48), (0.98, -0.40), (1.0, -0.25), (0.985, -0.17), (1.0, -0.10),
            (0.985, 0.0), (1.0, 0.10), (0.985, 0.17), (1.0, 0.25), (0.98, 0.40), (0.92, 0.48), (0.80, 0.50), (0.66, 0.43)]
    cx, cy, cz = center
    rings = [circle_y(cy + a * width, cx, cz, rf * radius, 56) for (rf, a) in prof]
    loft(name, rings, [M["tire"]], col="Gear", closed_path=True)
    cylinder(name + "_Hub", (cx, cy - 0.42 * width, cz), (cx, cy + 0.42 * width, cz), 0.64 * radius, M["hub"], "Gear", segs=40)
    for sgn in (1, -1):
        cylinder(f"{name}_Hubcap_{sgn:+d}", (cx, cy + sgn * 0.42 * width, cz), (cx, cy + sgn * 0.47 * width, cz),
                 0.30 * radius, M["hub"], "Gear", segs=32)
        for k in range(8):
            a = 2 * math.pi * k / 8
            px, pz = cx + 0.45 * radius * math.cos(a), cz + 0.45 * radius * math.sin(a)
            cylinder(f"{name}_Bolt_{sgn:+d}_{k}", (px, cy + sgn * 0.42 * width, pz), (px, cy + sgn * 0.445 * width, pz),
                     0.022 * radius / 0.5, M["chrome"], "Gear", segs=8)


def build_gear(M):
    G, CH = M["gear"], M["chrome"]
    for s, tag in ((1, "L"), (-1, "R")):
        yc = s * POD_Y
        tire(f"A10_Main_Wheel_{tag}", (-0.13, yc, 0.50), 0.50, 0.30, M)
        cylinder(f"A10_Main_Strut_{tag}", (0.40, yc, 1.50), (0.40, yc, 0.97), 0.085, G, "Gear")
        cylinder(f"A10_Main_Piston_{tag}", (0.40, yc, 1.00), (0.40, yc, 0.76), 0.058, CH, "Gear")
        cylinder(f"A10_Main_Crossbar_{tag}", (0.40, yc - 0.21, 0.74), (0.40, yc + 0.21, 0.74), 0.05, G, "Gear")
        for k in (1, -1):
            cylinder(f"A10_Main_Arm_{tag}_{k:+d}", (0.40, yc + k * 0.19, 0.74), (-0.13, yc + k * 0.19, 0.50), 0.04, G, "Gear")
        cylinder(f"A10_Main_Axle_{tag}", (-0.13, yc - 0.21, 0.50), (-0.13, yc + 0.21, 0.50), 0.045, CH, "Gear")
        cylinder(f"A10_Main_Torque_A_{tag}", (0.47, yc, 0.97), (0.55, yc, 0.87), 0.02, G, "Gear")
        cylinder(f"A10_Main_Torque_B_{tag}", (0.55, yc, 0.87), (0.47, yc, 0.78), 0.02, G, "Gear")
        cylinder(f"A10_Main_Drag_Brace_{tag}", (0.40, yc, 1.20), (1.05, yc, 1.45), 0.035, G, "Gear")
    yn = -0.30
    tire("A10_Nose_Wheel", (5.00, yn, 0.34), 0.34, 0.20, M)
    cylinder("A10_Nose_Strut", (5.08, yn, 1.62), (5.06, yn, 0.86), 0.07, G, "Gear")
    cylinder("A10_Nose_Piston", (5.06, yn, 0.88), (5.04, yn, 0.62), 0.05, CH, "Gear")
    cylinder("A10_Nose_Fork_Bar", (5.04, yn - 0.15, 0.62), (5.04, yn + 0.15, 0.62), 0.04, G, "Gear")
    for k in (1, -1):
        cylinder(f"A10_Nose_Fork_{k:+d}", (5.04, yn + k * 0.14, 0.62), (5.00, yn + k * 0.14, 0.34), 0.03, G, "Gear")
    cylinder("A10_Nose_Axle", (5.00, yn - 0.16, 0.34), (5.00, yn + 0.16, 0.34), 0.03, CH, "Gear")
    cylinder("A10_Nose_Torque_A", (5.13, yn, 0.86), (5.19, yn, 0.75), 0.016, G, "Gear")
    cylinder("A10_Nose_Torque_B", (5.19, yn, 0.75), (5.12, yn, 0.65), 0.016, G, "Gear")
    cylinder("A10_Taxi_Light", (5.14, yn, 1.22), (5.20, yn, 1.22), 0.055, M["white"], "Gear")
    for k in (1, -1):   # side doors stay open with the gear down; their lower edge is z 1.34 in the 3-view
        box(f"A10_Nose_Door_{k:+d}", (5.23, yn + k * 0.235, 1.49), (0.74, 0.015, 0.30), M["paint"], "Gear", bevel=0.005)


# =============================================================================== gun
GUN_Y, GUN_Z = 0.10, 1.73


def build_gun(M):
    for i in range(7):
        a = 2 * math.pi * i / 7
        y, z = GUN_Y + 0.10 * math.cos(a), GUN_Z + 0.10 * math.sin(a)
        cylinder(f"A10_Gun_Barrel_{i}", (7.50, y, z), (8.30, y, z), 0.028, M["steel"], "Gun", segs=16)
        cylinder(f"A10_Gun_Bore_{i}", (8.301, y, z), (8.305, y, z), 0.014, M["black"], "Gun", segs=12)
    cylinder("A10_Gun_Muzzle_Clamp", (8.10, GUN_Y, GUN_Z), (8.22, GUN_Y, GUN_Z), 0.155, M["steel"], "Gun", segs=40)
    cylinder("A10_Gun_Mid_Clamp", (7.86, GUN_Y, GUN_Z), (7.92, GUN_Y, GUN_Z), 0.15, M["steel"], "Gun", segs=40)
    cylinder("A10_Gun_Hub", (7.50, GUN_Y, GUN_Z), (8.24, GUN_Y, GUN_Z), 0.05, M["steel"], "Gun", segs=20)


# =============================================================================== pylons + details
def store_pylon(name, x_front, y, z_top, M, depth=0.32, length=1.55, width=0.10):
    secs = []
    for (dz, sh) in ((0.0, 0.94), (0.03, 0.985), (depth * 0.5, 1.0), (depth + 0.10, 1.0)):
        L = length * sh
        xf = x_front - (length - L) / 2
        secs.append([(xf - u * L, y + v * L, z_top - depth + dz) for (u, v) in foil(0, 1, width / L, 0, 10)])
    loft(name, secs, [M["paint"]], col="Pylons", sharp=40)
    for k, dx in enumerate((0.42, length - 0.42)):
        box(f"{name}_Lug_{k}", (x_front - dx, y, z_top - depth - 0.025), (0.12, 0.05, 0.05), M["steel"], "Pylons")


def build_pylons(M):
    n = 0
    for s in (1, -1):
        for y in (1.70, 3.66, 4.84, 6.03):
            xf = XLEf(y) - 0.08
            ztop = min(wing_surface_z(y, xf - f * 1.55, upper=False) for f in (0.0, 0.25, 0.5, 0.75, 1.0))
            n += 1
            store_pylon(f"A10_Pylon_W{n:02d}", xf, s * y, ztop, M)
    for y in (0.63, 0.0, -0.63):
        n += 1
        store_pylon(f"A10_Pylon_F{n:02d}", 1.30, y, Bf(0.4) + 0.02, M, depth=0.24, length=1.9)


def blade(name, x, z0, h, c0, c1, sweep, M, down=False, thick=0.025):
    secs = []
    for f in (0.0, 0.5, 1.0):
        ch = lerp(c0, c1, f)
        xle = x + c0 / 2 - sweep * f
        z = z0 - h * f if down else z0 + h * f
        secs.append([(xle - u * ch, v * ch, z) for (u, v) in foil(0, 1, thick / ch, 0, 8)])
    loft(name, secs, [M["paint"]], col="Details", sharp=40)


def build_details(M):
    for (x, h, c0, c1, sw) in ((0.99, 0.12, 0.20, 0.10, 0.06), (1.76, 0.26, 0.32, 0.12, 0.16), (2.12, 0.08, 0.12, 0.07, 0.03),
                               (2.69, 0.09, 0.10, 0.06, 0.03)):
        blade(f"A10_Dorsal_Antenna_{x:.2f}", x, Cf(x) - 0.03, h + 0.03, c0, c1, sw, M)
    for (x, h, c0, c1, sw) in ((-4.90, 0.30, 0.18, 0.08, 0.20), (-4.55, 0.25, 0.16, 0.08, 0.16), (-4.28, 0.42, 0.14, 0.12, 0.02),
                               (3.52, 0.20, 0.14, 0.07, 0.08)):
        blade(f"A10_Ventral_Antenna_{x:.2f}", x, Bf(x) + 0.03, h + 0.03, c0, c1, sw, M, down=True)
    for (x, z) in ((7.25, 2.19), (7.73, 2.04)):
        for s in (1, -1):
            y = fus_side_y(x, z)
            cylinder(f"A10_Static_Port_{x:.2f}_{s:+d}", (x, s * (y - 0.01), z), (x, s * (y + 0.006), z), 0.035, M["dark"], "Details")
    # air-refuelling receptacle slipway on top of the nose
    fus = bpy.data.objects["A10_Fuselage"]
    for name, x0, x1, y0, y1, mat in (("A10_Refuel_Slipway", 6.84, 7.40, -0.26, 0.26, M["dark"]),
                                      ("A10_Refuel_Receptacle", 7.04, 7.20, -0.07, 0.07, M["black"])):
        g = grid(name, x0, x1, y0, y1, 3.4, 12, 10, mat)
        sw = g.modifiers.new("Shrinkwrap", "SHRINKWRAP")
        sw.target = fus
        sw.wrap_method = "PROJECT"
        sw.use_project_z = True
        sw.use_negative_direction = True
        sw.use_positive_direction = False
        sw.offset = 0.003 if mat is M["dark"] else 0.005


# =============================================================================== markings (conformal decals)
FONT_PATH = "/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf"


def _densify(bm, rounds):
    bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="BEAUTY", ngon_method="EAR_CLIP")
    for _ in range(rounds):
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=1, use_grid_fill=True)


def decal(name, polys, mat, matrix, target, offset=0.003, rounds=3, bm=None):
    """Flat 2D shapes in local XY, placed by `matrix`, wrapped onto `target` along local Z."""
    if bm is None:
        bm = bmesh.new()
        for poly in polys:
            bm.faces.new([bm.verts.new((u, v, 0.0)) for (u, v) in poly])
    bm.normal_update()
    flip = [f for f in bm.faces if f.normal.z < 0]
    if flip:
        bmesh.ops.reverse_faces(bm, faces=flip)
    _densify(bm, rounds)
    ob = finish(name, bm, [mat], "Markings", smooth=True)
    ob.matrix_world = matrix
    sw = ob.modifiers.new("Shrinkwrap", "SHRINKWRAP")
    sw.target = target
    sw.wrap_method = "PROJECT"
    sw.use_project_z = True
    sw.use_negative_direction = True
    sw.use_positive_direction = True
    sw.offset = offset
    ob.visible_shadow = False
    return ob


def text_bmesh(body, size):
    cu = bpy.data.curves.new("A10_tmp_text", "FONT")
    cu.body = body
    cu.size = size
    cu.align_x, cu.align_y = "CENTER", "CENTER"
    try:
        cu.font = bpy.data.fonts.load(FONT_PATH, check_existing=True)
    except Exception:
        pass
    tmp = bpy.data.objects.new("A10_tmp_text", cu)
    bpy.context.scene.collection.objects.link(tmp)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(tmp, do_unlink=True)
    bpy.data.curves.remove(cu)
    bm = bmesh.new()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    return bm


def circle2d(r, n=72, cx=0.0, cy=0.0):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def star2d(r):
    pts = []
    for i in range(10):
        a = math.pi / 2 + math.pi * i / 5
        rr = r if i % 2 == 0 else r * 0.381966
        pts.append((rr * math.cos(a), rr * math.sin(a)))
    return pts


def insignia(name, R, matrix, target, M):
    """Low-visibility star-and-bar: FS 36118 disc and bars with an FS 36375 star."""
    y0, y1 = -0.191 * R, 0.309 * R
    shapes = [circle2d(R), [(0.80 * R, y0), (2 * R, y0), (2 * R, y1), (0.80 * R, y1)],
              [(-2 * R, y0), (-0.80 * R, y0), (-0.80 * R, y1), (-2 * R, y1)]]
    decal(name + "_Field", shapes, M["dark"], matrix, target, offset=0.003)
    decal(name + "_Star", [star2d(R)], M["star"], matrix, target, offset=0.0045)


def build_markings(M):
    fus = bpy.data.objects["A10_Fuselage"]
    # false canopy under the nose (FS 36118), between the nose-gear well and the gun
    hw = pchip([(5.65, 0.0), (5.70, 0.17), (5.85, 0.30), (6.30, 0.38), (6.80, 0.33), (7.10, 0.22), (7.30, 0.0)])
    xs = frange(5.65, 7.30, 0.05)
    poly = [(x, -hw(x)) for x in xs] + [(x, hw(x)) for x in reversed(xs[1:-1])]
    decal("A10_False_Canopy", [poly], M["dark"], Matrix.Translation((0, 0, 1.0)) @ Matrix.Rotation(math.pi, 4, "X"),
          fus, offset=0.003)

    rx90 = Matrix.Rotation(math.pi / 2, 4, "X")
    rz180 = Matrix.Rotation(math.pi, 4, "Z")
    for s, tag in ((1, "L"), (-1, "R")):
        side = rz180 @ rx90 if s > 0 else rx90          # local Z points outboard, local X towards the viewer's right
        nac = bpy.data.objects[f"A10_Nacelle_{tag}"]
        insignia(f"A10_Insignia_Nacelle_{tag}", 0.25,
                 Matrix.Translation((-3.05, s * (NAC_Y + 0.95), NAC_Z)) @ side, nac, M)
        fin = bpy.data.objects[f"A10_Fin_{tag}"]
        for out in (1, -1):                              # both faces of each fin
            facing = s * out
            rot = rz180 @ rx90 if facing > 0 else rx90
            yy = s * FIN_Y + facing * 0.30
            decal(f"A10_Tail_Code_{tag}{'o' if out > 0 else 'i'}", None, M["dark"],
                  Matrix.Translation((-6.56, yy, 4.03)) @ rot, fin, bm=text_bmesh("DM", 0.50), rounds=2)
            decal(f"A10_Tail_Serial_{tag}{'o' if out > 0 else 'i'}", None, M["dark"],
                  Matrix.Translation((-6.53, yy, 3.73)) @ rot, fin, bm=text_bmesh("AF 80-271", 0.15), rounds=1)
    # wing insignia: upper surface of the left wing, lower surface of the right wing
    y, x = 6.85, -0.20
    dih = math.radians(6.6)
    up = Matrix.Translation((x, y, wing_surface_z(y, x) + 0.10)) @ Matrix.Rotation(dih, 4, "X") @ Matrix.Rotation(-math.pi / 2, 4, "Z")
    insignia("A10_Insignia_Wing_Upper_L", 0.36, up, bpy.data.objects["A10_Wing"], M)
    lo = (Matrix.Translation((x, -y, wing_surface_z(-y, x, upper=False) - 0.10)) @ Matrix.Rotation(-dih, 4, "X")
          @ Matrix.Rotation(math.pi / 2, 4, "Z") @ Matrix.Rotation(math.pi, 4, "X"))
    insignia("A10_Insignia_Wing_Lower_R", 0.36, lo, bpy.data.objects["A10_Wing"], M)


# =============================================================================== entry point
def build():
    clear()
    projectors()
    M = materials()
    build_fuselage(M)
    build_canopy(M)
    build_cockpit(M)
    build_wing(M)
    build_pods(M)
    build_engines(M)
    build_tail(M)
    build_gear(M)
    build_gun(M)
    build_pylons(M)
    build_details(M)
    build_markings(M)
    for sub in ("Cutters", "Projectors"):
        for o in coll(sub).objects:
            o.hide_set(True)
    for m in list(bpy.data.materials):
        if m.users == 0 and m.name.startswith("A10_"):
            bpy.data.materials.remove(m)
    bpy.context.view_layer.update()
    counts = {c.name: len(c.objects) for c in root_coll().children}
    verts = sum(len(o.data.vertices) for o in root_coll().all_objects if o.type == "MESH")
    return {"collections": counts, "mesh_vertices": verts}
