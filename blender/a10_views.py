"""Viewport helpers for checking the A-10 build against the 3-view references."""
import math

import bpy
from mathutils import Euler, Vector

VIEWS = {  # name -> (euler degrees, reference empty to show)
    "side": ((90, 0, 0), "A10_Ref_Side"),       # from -Y (starboard side), nose to the right
    "top": ((0, 0, 0), "A10_Ref_Top"),          # from +Z, nose to the right
    "front": ((90, 0, 90), "A10_Ref_Front"),    # from +X, looking aft
}


def space():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "VIEW_3D":
                return a.spaces[0]


def refs(show_name=None, front=True):
    for o in bpy.data.collections["A-10 Reference"].objects:
        o.hide_set(o.name != show_name)
        o.empty_image_depth = "FRONT" if front else "BACK"
        o.color = (1.0, 0.25, 0.1, 1.0) if front else (1, 1, 1, 0.85)


def ortho(view, center=(0, 0, 2.3), dist=19.0, wire=False, xray=False):
    sp = space()
    r3 = sp.region_3d
    eul, ref = VIEWS[view]
    refs(ref)
    r3.view_perspective = "ORTHO"
    r3.view_rotation = Euler([math.radians(a) for a in eul], "XYZ").to_quaternion()
    r3.view_location = Vector(center)
    r3.view_distance = dist
    sp.overlay.show_overlays = True
    sp.overlay.show_floor = False
    sp.overlay.show_axis_x = sp.overlay.show_axis_y = False
    sp.shading.type = "WIREFRAME" if wire else "SOLID"
    sp.shading.show_xray = xray
    sp.shading.xray_alpha = 0.35
    return {"view": view}


def persp(target=(-0.5, 0, 2.3), pitch=68, yaw=135, dist=21.0, shading="SOLID", overlays=False):
    sp = space()
    r3 = sp.region_3d
    refs(None)
    r3.view_perspective = "PERSP"
    r3.view_location = Vector(target)
    r3.view_rotation = Euler((math.radians(pitch), 0, math.radians(yaw)), "XYZ").to_quaternion()
    r3.view_distance = dist
    sp.shading.type = shading
    sp.shading.show_xray = False
    sp.overlay.show_overlays = overlays
    return {"view": "persp"}
