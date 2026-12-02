"""External display pieces for the A-10 scale model.

Every store is a body of revolution along +X (nose forward) with flat plate fins.
The shapes and their placement are approximate artistic reconstructions.

    import a10_stores; a10_stores.build()        # (re)build collection "A-10 Stores"
    a10_stores.show(False)                       # hide the stores (clean aircraft)
"""
import math

import bmesh
import bpy
from mathutils import Vector

import a10_build as B

COL = "Stores"

# station -> pylon object; the loadout below only uses wing stations
STATIONS = {1: "A10_Pylon_W04", 2: "A10_Pylon_W03", 3: "A10_Pylon_W02", 4: "A10_Pylon_W01",
            5: "A10_Pylon_F09", 6: "A10_Pylon_F10", 7: "A10_Pylon_F11",
            8: "A10_Pylon_W05", 9: "A10_Pylon_W06", 10: "A10_Pylon_W07", 11: "A10_Pylon_W08"}

LOADOUT = {1: "alq184", 2: "lau131", 3: "agm65", 4: "gbu12",
           8: "gbu38", 9: "agm65", 10: "sniper", 11: "aim9x2"}


# ----------------------------------------------------------------------------- materials
def materials():
    P = B._principled
    return {
        "olive": P("A10_Store_Olive", (0.090, 0.096, 0.041), rough=0.55),
        "white": P("A10_Store_White", (0.42, 0.43, 0.43), rough=0.42),
        "grey": P("A10_Store_Grey", B.FS36375, rough=0.6),
        "rail": P("A10_Store_Rail", B.FS36118, rough=0.5),
        "yellow": P("A10_Band_Yellow", (0.85, 0.55, 0.03), rough=0.5),
        "brown": P("A10_Band_Brown", (0.18, 0.08, 0.03), rough=0.5),
        "glass": P("A10_Seeker_Glass", (0.015, 0.017, 0.02), rough=0.06, **{"Specular IOR Level": 1.0}),
        "tube": P("A10_Rocket_Tube", (0.02, 0.02, 0.02), rough=0.7),
        "metal": P("A10_Store_Metal", (0.55, 0.55, 0.56), rough=0.3, metal=1.0),
    }


# ----------------------------------------------------------------------------- geometry helpers
def body(name, nose_x, yc, zc, profile, mat, n=32):
    """Body of revolution: profile = [(s, r)], s measured aft from the nose."""
    rings = [B.circle_x(nose_x - s, yc, zc, max(r, 1e-3), n) for s, r in profile]
    return B.loft(name, rings, [mat], col=COL, sharp=50)


def band(name, nose_x, yc, zc, s, r, width, mat):
    return B.cylinder(name, (nose_x - s + width / 2, yc, zc), (nose_x - s - width / 2, yc, zc), r, mat, col=COL, segs=32)


def fin(name, nose_x, yc, zc, s_root, c_root, s_tip, c_tip, r0, span, phi_deg, mat, t=0.008):
    """Flat trapezoid fin. s_* = distance of the leading edge aft of the nose, c_* = chord."""
    phi = math.radians(phi_deg)
    rad = Vector((0.0, math.cos(phi), math.sin(phi)))
    tan = Vector((0.0, -math.sin(phi), math.cos(phi)))
    c = Vector((0.0, yc, zc))
    pts2 = [(s_root, r0), (s_root + c_root, r0), (s_tip + c_tip, r0 + span), (s_tip, r0 + span)]
    bm = bmesh.new()
    vs = []
    for side in (-1, 1):
        for s, r in pts2:
            vs.append(bm.verts.new(c + Vector((nose_x - s, 0, 0)) + rad * r + tan * (side * t / 2)))
    a, b = vs[:4], vs[4:]
    bm.faces.new(a[::-1])
    bm.faces.new(b)
    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return B.finish(name, bm, [mat], COL, smooth=False)


def fins(prefix, nose_x, yc, zc, spec, mat, phis=(45, 135, 225, 315)):
    return [fin(f"{prefix}_{k}", nose_x, yc, zc, *spec, phi, mat) for k, phi in enumerate(phis)]


def brace(prefix, x, yc, z_top, z_bot, half_len, mat):
    """Pylon-to-store contact block (rack lugs and sway braces, simplified)."""
    h = z_top - z_bot
    return [B.box(f"{prefix}_Brace_{k}", (x + dx, yc, z_top - h / 2), (0.06, 0.16, h), mat, col=COL)
            for k, dx in enumerate((-half_len, half_len))]


# ----------------------------------------------------------------------------- stores
def gbu12(p, x, y, z_top, M):
    """GBU-12 Paveway II: Mk 82 body with laser seeker and folded rear wings. ~3.27 m, 273 mm."""
    r = 0.1365
    zc = z_top - 0.03 - r
    nose = x + 1.55
    prof = [(0, 0.03), (0.03, 0.07), (0.08, 0.09), (0.45, 0.10), (0.55, 0.105), (0.62, 0.12), (0.9, r), (2.35, r),
            (2.6, 0.12), (2.9, 0.10), (3.2, 0.085), (3.27, 0.075)]
    body(f"{p}_Body", nose, y, zc, prof, M["olive"])
    band(f"{p}_Band", nose, y, zc, 1.05, r + 0.002, 0.05, M["yellow"])
    fins(f"{p}_Canard", nose, y, zc, (0.16, 0.20, 0.26, 0.08, 0.10, 0.12), M["olive"])
    fins(f"{p}_Wing", nose, y, zc, (2.72, 0.50, 2.82, 0.38, 0.11, 0.21), M["olive"])
    brace(p, x, y, z_top + 0.01, zc + r - 0.01, 0.18, M["rail"])


def gbu38(p, x, y, z_top, M):
    """GBU-38 JDAM: Mk 82 body with GPS/INS tail kit. ~2.35 m, 273 mm."""
    r = 0.1365
    zc = z_top - 0.03 - r
    nose = x + 1.10
    prof = [(0, 0.02), (0.04, 0.035), (0.12, 0.065), (0.3, 0.10), (0.55, 0.128), (0.75, r), (1.75, r)]
    body(f"{p}_Body", nose, y, zc, prof, M["olive"])
    body(f"{p}_Tail", nose, y, zc, [(1.75, r), (1.95, 0.13), (2.2, 0.11), (2.35, 0.085)], M["grey"])
    band(f"{p}_Band", nose, y, zc, 0.62, 0.133, 0.05, M["yellow"])
    fins(f"{p}_Fin", nose, y, zc, (1.98, 0.34, 2.06, 0.24, 0.11, 0.24), M["grey"])
    for k, phi in enumerate((0, 180)):
        fin(f"{p}_Strake_{k}", nose, y, zc, 0.95, 0.5, 1.05, 0.4, r - 0.005, 0.06, phi, M["grey"])
    brace(p, x, y, z_top + 0.01, zc + r - 0.01, 0.18, M["rail"])


def agm65(p, x, y, z_top, M):
    """AGM-65 Maverick on a LAU-117 launcher. ~2.49 m, 305 mm, 0.72 m span."""
    rail_h = 0.20
    B.box(f"{p}_LAU117", (x + 0.1, y, z_top - rail_h / 2), (2.1, 0.17, rail_h), M["rail"], col=COL, bevel=0.02)
    r = 0.1525
    zc = z_top - rail_h - 0.025 - r
    nose = x + 1.30
    body(f"{p}_Dome", nose, y, zc, [(0, 0.02), (0.03, 0.08), (0.08, 0.125), (0.15, r)], M["glass"])
    body(f"{p}_Body", nose, y, zc, [(0.15, r), (2.40, r), (2.49, 0.12)], M["white"])
    band(f"{p}_Band_HE", nose, y, zc, 0.85, r + 0.002, 0.05, M["yellow"])
    band(f"{p}_Band_Motor", nose, y, zc, 1.55, r + 0.002, 0.05, M["brown"])
    fins(f"{p}_Wing", nose, y, zc, (1.25, 0.95, 2.08, 0.10, r - 0.005, 0.21), M["white"])
    fins(f"{p}_Fin", nose, y, zc, (2.26, 0.22, 2.33, 0.13, r - 0.005, 0.16), M["white"])
    for dx in (-0.55, 0.55):
        B.box(f"{p}_Hanger_{dx:+.0f}", (x + 0.1 + dx, y, zc + r + 0.02), (0.08, 0.06, 0.05), M["rail"], col=COL)


def aim9(p, nose, y, zc, M):
    """AIM-9M Sidewinder. ~2.87 m, 127 mm."""
    r = 0.0635
    body(f"{p}_Dome", nose, y, zc, [(0, 0.015), (0.015, 0.04), (0.05, r)], M["glass"], n=24)
    body(f"{p}_Body", nose, y, zc, [(0.05, r), (2.84, r), (2.87, 0.05)], M["white"], n=24)
    band(f"{p}_Band_HE", nose, y, zc, 0.62, r + 0.002, 0.04, M["yellow"])
    band(f"{p}_Band_Motor", nose, y, zc, 1.05, r + 0.002, 0.04, M["brown"])
    fins(f"{p}_Canard", nose, y, zc, (0.30, 0.28, 0.54, 0.05, r - 0.003, 0.125), M["white"])
    fins(f"{p}_Wing", nose, y, zc, (2.42, 0.42, 2.62, 0.22, r - 0.003, 0.245), M["white"])


def aim9x2(p, x, y, z_top, M):
    """LAU-105 dual-rail adapter with two AIM-9M."""
    B.box(f"{p}_LAU105", (x + 0.1, y, z_top - 0.07), (1.2, 0.66, 0.10), M["rail"], col=COL, bevel=0.02)
    for side, dy in (("A", 0.27), ("B", -0.27)):
        yy = y + dy
        B.box(f"{p}_Rail_{side}", (x + 0.2, yy, z_top - 0.17), (2.3, 0.08, 0.10), M["rail"], col=COL, bevel=0.015)
        aim9(f"{p}_AIM9_{side}", x + 1.55, yy, z_top - 0.22 - 0.0635 - 0.01, M)


def lau131(p, x, y, z_top, M):
    """LAU-131 seven-tube 70 mm rocket launcher."""
    r = 0.125
    zc = z_top - 0.03 - r
    nose = x + 0.85
    body(f"{p}_Fairing", nose, y, zc, [(0, 0.035), (0.08, 0.085), (0.22, 0.12), (0.3, r)], M["white"])
    body(f"{p}_Body", nose, y, zc, [(0.3, r), (1.55, r), (1.65, 0.115)], M["grey"])
    tail = nose - 1.65
    pos = [(0.0, 0.0)] + [(0.075 * math.cos(math.radians(a)), 0.075 * math.sin(math.radians(a))) for a in range(0, 360, 60)]
    for k, (dy, dz) in enumerate(pos):
        B.cylinder(f"{p}_Tube_{k}", (tail + 0.01, y + dy, zc + dz), (tail - 0.012, y + dy, zc + dz), 0.034, M["tube"], col=COL, segs=16)
    brace(p, x, y, z_top + 0.01, zc + r - 0.01, 0.2, M["rail"])


def sniper(p, x, y, z_top, M):
    """AN/AAQ-33 Sniper targeting pod. ~2.39 m, 300 mm."""
    r = 0.15
    zc = z_top - 0.08 - r
    nose = x + 1.25
    body(f"{p}_Head", nose, y, zc, [(0, 0.05), (0.06, 0.10), (0.16, 0.14), (0.3, r)], M["grey"])
    body(f"{p}_Window", nose, y, zc, [(0.07, 0.106), (0.12, 0.128), (0.2, 0.146), (0.26, 0.151)], M["glass"])
    body(f"{p}_Body", nose, y, zc, [(0.3, r), (2.2, r), (2.32, 0.13), (2.39, 0.09)], M["grey"])
    B.box(f"{p}_Adapter", (x + 0.05, y, z_top - 0.045), (0.9, 0.12, 0.09), M["rail"], col=COL, bevel=0.015)


def alq184(p, x, y, z_top, M):
    """AN/ALQ-184 self-protection jamming pod (proportions approximate)."""
    r = 0.15
    zc = z_top - 0.05 - r
    nose = x + 1.85
    body(f"{p}_Radome_F", nose, y, zc, [(0, 0.04), (0.12, 0.10), (0.3, 0.14), (0.45, r)], M["rail"])
    body(f"{p}_Body", nose, y, zc, [(0.45, r), (3.25, r)], M["grey"])
    body(f"{p}_Radome_A", nose, y, zc, [(3.25, r), (3.45, 0.13), (3.62, 0.09), (3.7, 0.04)], M["rail"])
    B.box(f"{p}_Gondola", (x - 0.1, y, zc - r - 0.03), (1.6, 0.12, 0.08), M["grey"], col=COL, bevel=0.03)
    B.box(f"{p}_Adapter", (x, y, z_top - 0.025), (1.0, 0.12, 0.06), M["rail"], col=COL, bevel=0.015)


BUILDERS = {"gbu12": gbu12, "gbu38": gbu38, "agm65": agm65, "aim9x2": aim9x2,
            "lau131": lau131, "sniper": sniper, "alq184": alq184}


def clear():
    c = bpy.data.collections.get(f"{B.ROOT} {COL}")
    if not c:
        return
    for o in list(c.objects):
        me = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)


def build(loadout=None):
    clear()
    M = materials()
    made = {}
    for st, kind in (loadout or LOADOUT).items():
        py = bpy.data.objects[STATIONS[st]]
        pts = [py.matrix_world @ Vector(v) for v in py.bound_box]
        x = (min(p.x for p in pts) + max(p.x for p in pts)) / 2
        y = (min(p.y for p in pts) + max(p.y for p in pts)) / 2
        z_top = min(p.z for p in pts)
        before = set(B.coll(COL).objects)
        BUILDERS[kind](f"A10_Store_S{st:02d}_{kind.upper()}", x, y, z_top, M)
        made[st] = (kind, len(set(B.coll(COL).objects) - before))
    return made


def show(on=True):
    c = bpy.data.collections.get(f"{B.ROOT} {COL}")
    if c:
        c.hide_render = not on
        c.hide_viewport = not on
    return {"stores": on}
