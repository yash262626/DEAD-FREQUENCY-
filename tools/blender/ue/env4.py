"""DEAD FREQUENCY environment kit for Unreal Engine 5.8 - Blender stage runner.

    xvfb-run -a blender -b --factory-startup -noaudio --python tools/blender/ue/env4.py -- <stage> [args]

Stages:
    build            every kit piece (kit_assets.py) with UVs, wear mask, collision -> SourceArt/Environment/Kit/Kit.blend
    sheets [cat]     per-category contact sheets: two lit angles + a wireframe per piece
    export           one FBX per piece (mesh + UCX_ collision) -> Kit/Export; validate by re-import
    scene            corridor and communications room assembled from the kit, lit; beauty renders
"""
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bl_util as U  # noqa: E402
import kit as K  # noqa: E402
import kit_assets as KA  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
ENV = os.path.join(ROOT, "unreal", "DeadFrequency", "SourceArt", "Environment")
CC0 = os.path.join(ENV, "CC0", "Textures")
KIT = os.path.join(ENV, "Kit")
WORK = os.path.join(ROOT, "tools", "blender", "work", "ue", "kit")
os.makedirs(WORK, exist_ok=True)


def log(*a):
    print("[env4]", *a, flush=True)


# Unreal material slot names and the Blender preview material for each key
MATS = {
    "concrete": ("M_Concrete_Dirty", ("tex", "dirty_concrete", "4k", None, 1.0)),
    "paint_wall": ("M_Paint_Wall", ("tex", "painted_concrete_02", "2k", (0.56, 0.66, 0.6), 1.0)),
    "floor": ("M_Concrete_Floor", ("tex", "concrete_floor_worn_001", "4k", None, 0.85)),
    "metal_paint": ("M_Metal_PaintedGreen", ("tex", "green_metal_rust", "2k", None, 1.0)),
    "metal_rust": ("M_Metal_Rust", ("tex", "rusty_metal_02", "2k", None, 1.0)),
    "metal_plate": ("M_Metal_Plate", ("tex", "metal_plate_02", "2k", None, 1.0)),
    "shutter": ("M_Metal_Shutter", ("tex", "painted_metal_shutter", "2k", (0.7, 0.72, 0.7), 1.0)),
    "ceiling": ("M_Ceiling_Tiles", ("tex", "ceiling_interior", "2k", None, 1.0)),
    "linoleum": ("M_Linoleum", ("tex", "old_linoleum_flooring_01", "2k", (0.42, 0.47, 0.44), 1.0)),
    "grate": ("M_Metal_Grate", ("tex", "metal_grate_rusty", "2k", None, 1.0)),
    "rubber": ("M_Rubber", ("flat", (0.018, 0.018, 0.02), 0.7, 0.0)),
    "plastic": ("M_Plastic_Bakelite", ("flat", (0.035, 0.026, 0.02), 0.32, 0.0)),
    "brass": ("M_Brass", ("flat", (0.55, 0.42, 0.2), 0.38, 1.0)),
    "glass": ("M_Glass", ("flat", (0.03, 0.035, 0.035), 0.06, 0.0)),
    "screen": ("M_Screen_CRT", ("crt",)),
    "lamp": ("M_Lamp_Emissive", ("emit", (0.9, 0.92, 0.85), (1.0, 0.95, 0.85), 12.0)),
    "lamp_red": ("M_Lamp_Red", ("emit", (0.6, 0.05, 0.03), (1.0, 0.08, 0.04), 40.0)),
    "paint_yellow": ("M_Paint_Hazard", ("flat", (0.62, 0.45, 0.04), 0.62, 0.0)),
    "paint_red": ("M_Paint_Red", ("flat", (0.42, 0.04, 0.03), 0.5, 0.0)),
}
_cache = {}


def material(key):
    if key in _cache:
        return _cache[key]
    name, spec = MATS[key]
    if spec[0] == "tex":
        m = K.tex_mat(name, CC0, spec[1], spec[2], tint=spec[3], rough_mult=spec[4])
        if key == "floor":
            wet_layer(m)
        if key == "linoleum":                       # comms-room vinyl: desaturate the orange tiles to grey-green
            nt = m.node_tree
            mix = [n for n in nt.nodes if n.bl_idname == "ShaderNodeMix" and n.data_type == "RGBA"][0]
            src = mix.inputs[6].links[0].from_socket
            hsv = nt.nodes.new("ShaderNodeHueSaturation")
            hsv.inputs["Saturation"].default_value = 0.2
            nt.links.new(src, hsv.inputs["Color"])
            nt.links.new(hsv.outputs["Color"], mix.inputs[6])
    elif spec[0] == "crt":
        m = crt_mat(name)
    elif spec[0] == "flat":
        m = K.flat_mat(name, spec[1], rough=spec[2], metal=spec[3])
    else:
        m = K.flat_mat(name, spec[1], rough=0.3, emit=spec[2], emit_strength=spec[3])
    _cache[key] = m
    return m


def wet_layer(m, coverage=0.42):
    """Preview of the wet-floor material: puddles where a large noise is low (darker, mirror-smooth, flat)."""
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.006
    nz.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = coverage
    ramp.inputs["From Max"].default_value = coverage + 0.12
    ramp.inputs["To Min"].default_value = 1.0
    ramp.inputs["To Max"].default_value = 0.0
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Value"])
    rough_in = b.inputs["Roughness"].links[0].from_socket
    mixr = nt.nodes.new("ShaderNodeMix")
    mixr.data_type = "FLOAT"
    nt.links.new(ramp.outputs[0], mixr.inputs["Factor"])
    nt.links.new(rough_in, mixr.inputs[2])
    mixr.inputs[3].default_value = 0.1
    nt.links.new(mixr.outputs[0], b.inputs["Roughness"])
    col_in = b.inputs["Base Color"].links[0].from_socket
    mixc = nt.nodes.new("ShaderNodeMix")
    mixc.data_type = "RGBA"
    mixc.blend_type = "MULTIPLY"
    nt.links.new(ramp.outputs[0], mixc.inputs["Factor"])
    nt.links.new(col_in, mixc.inputs[6])
    mixc.inputs[7].default_value = (0.62, 0.62, 0.62, 1)
    nt.links.new(mixc.outputs[2], b.inputs["Base Color"])
    nrm_in = b.inputs["Normal"].links[0].from_socket
    mixn = nt.nodes.new("ShaderNodeMix")
    mixn.data_type = "VECTOR"
    nt.links.new(ramp.outputs[0], mixn.inputs["Factor"])
    nt.links.new(nrm_in, mixn.inputs[4])
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    nt.links.new(geo.outputs["Normal"], mixn.inputs[5])
    nt.links.new(mixn.outputs[1], b.inputs["Normal"])


def crt_mat(name):
    """Preview of a powered-down-but-live CRT: dark green phosphor glow with scanlines and noise."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.01, 0.014, 0.012, 1)
    b.inputs["Roughness"].default_value = 0.08
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Z"
    wave.inputs["Scale"].default_value = 1.4
    wave.inputs["Distortion"].default_value = 0.0
    wave.inputs["Detail"].default_value = 0.0
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.06
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    nt.links.new(wave.outputs["Fac"], mul.inputs[0])
    nt.links.new(nz.outputs["Fac"], mul.inputs[1])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.004, 0.02, 0.01, 1)
    ramp.color_ramp.elements[1].color = (0.09, 0.32, 0.16, 1)
    nt.links.new(mul.outputs[0], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 1.0
    return m


def build_asset(name, coll):
    import bmesh
    spec = KA.ASSETS[name]
    bm = bmesh.new()
    cols = spec["fn"](bm)
    ob = K.to_object(name, bm, [material(k) for k in spec["mats"]], coll)
    for centre, radii in KA.HOLES.get(name, []):
        cut_hole(ob, centre, radii)
    K.uv_box(ob, spec["uv_scale"])
    K.uv_unique(ob)
    K.wear_mask(ob, 0.0, spec["height"])
    ucx = K.ucx(name, cols, coll)
    for u in ucx:
        u.parent = ob
    ob["df_category"] = spec["cat"]
    return ob, ucx


def cut_hole(ob, centre, radii, seed=0):
    """Subtract a rough, lumpy cutter (exact boolean): broken concrete, not a clean shape."""
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=1.0, location=centre)
    c = bpy.context.active_object
    c.scale = radii
    rng = np.random.default_rng(int(centre[0] * 7 + centre[2]))
    ph = rng.uniform(0, 6, 3)
    for v in c.data.vertices:
        n = v.co.normalized()
        v.co *= 1.0 + 0.1 * math.sin(n.x * 4.0 + ph[0]) * math.cos(n.z * 3.0 + ph[1]) + 0.05 * math.sin(n.y * 9.0 + ph[2]) + rng.uniform(-0.03, 0.03)
    c.data.materials.append(ob.data.materials[0])                  # broken faces show the wall's concrete
    bpy.context.view_layer.update()
    mod = ob.modifiers.new("cut", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.material_mode = "TRANSFER"
    mod.object = c
    for o in bpy.context.scene.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier="cut")
    bpy.data.objects.remove(c, do_unlink=True)


def stage_build():
    U.reset_scene()
    t = time.time()
    colls = {}
    report = {}
    for name, spec in KA.ASSETS.items():
        cat = spec["cat"]
        if cat not in colls:
            colls[cat] = bpy.data.collections.new(cat)
            bpy.context.scene.collection.children.link(colls[cat])
        t0 = time.time()
        ob, ucx = build_asset(name, colls[cat])
        tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
        dims = [round(d, 1) for d in ob.dimensions]
        report[name] = {"category": cat, "triangles": tris, "size_cm": dims, "materials": [m.name for m in ob.data.materials],
                        "collision_hulls": len(ucx), "uv_channels": [u.name for u in ob.data.uv_layers]}
        log("%-26s %6d tris  %s  (%.1fs)" % (name, tris, dims, time.time() - t0))
    # lay the pieces out on a grid so the source file is browsable
    x = 0.0
    for cat, c in colls.items():
        y = 0.0
        for ob in [o for o in c.objects if not o.name.startswith("UCX_")]:
            ob.location = (x, y, 0)
            y += max(ob.dimensions.y, 60.0) + 120.0
        x += 600.0
    os.makedirs(KIT, exist_ok=True)
    with open(os.path.join(KIT, "kit_report.json"), "w") as f:
        json.dump(report, f, indent=1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(KIT, "Kit.blend"), compress=True, relative_remap=True)
    log("built %d pieces in %.0fs" % (len(report), time.time() - t))


# ------------------------------------------------------------------------------------------------ sheets


def studio_for(ob):
    for o in list(bpy.data.objects):
        if o.type in ("LIGHT", "CAMERA"):
            bpy.data.objects.remove(o, do_unlink=True)
    dims = ob.dimensions
    size = max(dims.x, dims.y, dims.z)
    c = ob.matrix_world @ (sum((Vector(b) for b in ob.bound_box), Vector()) / 8.0)
    r = size * 2.2 + 60.0
    U.studio(tuple(c), radius=r, key=0.32 * (r / 420.0) ** 0, dark=True)
    return c, size


def stage_sheets(cats="all"):
    bpy.ops.wm.open_mainfile(filepath=os.path.join(KIT, "Kit.blend"))
    sc = bpy.context.scene
    U.eevee((900, 700), samples=32)
    sc.view_settings.exposure = -0.4
    pieces = [o for o in sc.objects if o.type == "MESH" and not o.name.startswith("UCX_")]
    for o in pieces:
        o.hide_render = True
    by_cat = {}
    for o in pieces:
        by_cat.setdefault(o.get("df_category", "Misc"), []).append(o)
    floor = U.floor(0.0, size=20000, color=(0.05, 0.05, 0.055), rough=0.7)
    for cat, obs in by_cat.items():
        if cats != "all" and cat not in cats.split(","):
            continue
        shots, labels = [], []
        for ob in sorted(obs, key=lambda o: o.name):
            ob.hide_render = False
            loc = ob.location.copy()
            ob.location = (0, 0, 0)
            bpy.context.view_layer.update()
            c, size = studio_for(ob)
            floor.location.z = min((ob.matrix_world @ Vector(b)).z for b in ob.bound_box) - 0.1
            dist = size * 1.6 + 40.0
            for k, (az, el) in enumerate(((-38.0, 18.0), (142.0, 22.0))):
                a, e = math.radians(az), math.radians(el)
                cam = U.camera("cam", tuple(c + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * dist),
                               tuple(c), lens=45)
                p = os.path.join(WORK, "%s_%d.png" % (ob.name, k))
                U.render(p, cam)
                shots.append(p)
                labels.append("%s  %s" % (ob.name, ("front", "back")[k]))
                bpy.data.objects.remove(cam, do_unlink=True)
            w = K and wire_overlay(ob, max(0.08, size / 900.0))
            a, e = math.radians(-38.0), math.radians(18.0)
            cam = U.camera("cam", tuple(c + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * dist), tuple(c), lens=45)
            keep = list(ob.data.materials)
            clay = U.principled("ClayW", (0.6, 0.58, 0.56), rough=0.6)
            ob.data.materials.clear()
            for _ in keep:
                ob.data.materials.append(clay)
            p = os.path.join(WORK, "%s_wire.png" % ob.name)
            U.render(p, cam)
            ob.data.materials.clear()
            for m in keep:
                ob.data.materials.append(m)
            shots.append(p)
            labels.append("%s  wireframe" % ob.name)
            bpy.data.objects.remove(cam, do_unlink=True)
            bpy.data.objects.remove(w, do_unlink=True)
            ob.location = loc
            ob.hide_render = True
            log("sheet frames for", ob.name)
        U.contact_sheet(shots, os.path.join(WORK, "sheet_kit_%s.jpg" % cat), 3, labels=labels, thumb=(900, 700))
        for p in shots:
            os.remove(p)


def wire_overlay(ob, thickness):
    w = ob.copy()
    w.data = ob.data.copy()
    w.name = ob.name + "_wire"
    bpy.context.scene.collection.objects.link(w)
    for m in list(w.modifiers):
        w.modifiers.remove(m)
    mod = w.modifiers.new("wire", "WIREFRAME")
    mod.thickness = thickness
    mod.use_relative_offset = False
    mod.offset = 1.0
    w.data.materials.clear()
    w.data.materials.append(U.principled("WireM", (0.02, 0.02, 0.025), rough=0.8))
    w.hide_render = False
    return w


# ------------------------------------------------------------------------------------------------ export


def stage_export():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(KIT, "Kit.blend"))
    out = os.path.join(KIT, "Export")
    os.makedirs(out, exist_ok=True)
    pieces = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.name in KA.ASSETS]
    for ob in pieces:
        loc = ob.location.copy()
        ob.location = (0, 0, 0)
        bpy.context.view_layer.update()
        hulls = [c for c in ob.children if c.name.startswith("UCX_")]
        for h in hulls:                                       # flat FBX hierarchy: hulls beside the mesh, same space
            mw = h.matrix_world.copy()
            h.parent = None
            h.matrix_world = mw
        bpy.context.view_layer.update()
        K.export_fbx(os.path.join(out, ob.name + ".fbx"), [ob] + hulls)
        for h in hulls:
            mw = h.matrix_world.copy()
            h.parent = ob
            h.matrix_parent_inverse = ob.matrix_world.inverted()
            h.matrix_world = mw
        ob.location = loc
    log("exported %d pieces" % len(pieces))
    report = []
    for f in sorted(os.listdir(out)):
        if not f.endswith(".fbx"):
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.fbx(filepath=os.path.join(out, f))
        meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
        main = [o for o in meshes if not o.name.startswith("UCX_")]
        coll = [o for o in meshes if o.name.startswith("UCX_")]
        ok_names = all(c.name.startswith("UCX_" + f[:-4] + "_") for c in coll)
        d = max(main[0].dimensions) if main else 0
        report.append({"file": f, "meshes": [o.name for o in main], "collision_hulls": len(coll), "ucx_named_ok": ok_names,
                       "tris": sum(len(p.vertices) - 2 for o in main for p in o.data.polygons),
                       "uv_channels": [u.name for u in main[0].data.uv_layers] if main else [],
                       "vertex_colors": [c.name for c in main[0].data.color_attributes] if main else [],
                       "largest_dimension_m": round(d, 3)})
    with open(os.path.join(out, "validation.json"), "w") as fp:
        json.dump(report, fp, indent=1)
    bad = [r for r in report if not r["ucx_named_ok"] or not r["collision_hulls"] or len(r["uv_channels"]) < 2]
    log("validated %d FBX files, %d with problems" % (len(report), len(bad)))
    for r in bad:
        log("PROBLEM", r)


# ------------------------------------------------------------------------------------------------ scene


def place(name, loc, rot_deg=0.0, coll=None, mat_override=None):
    """Linked duplicate of a kit piece (shares its mesh), placed on the grid."""
    src = bpy.data.objects[name]
    ob = src.copy()
    if mat_override:
        ob.data = src.data.copy()
        for i, m in enumerate(ob.data.materials):
            if m.name in mat_override:
                ob.data.materials[i] = mat_override[m.name]
    ob.location = loc
    ob.rotation_euler = (0, 0, math.radians(rot_deg))
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.hide_render = False
    ob.hide_set(False)
    return ob


def build_scene():
    """Corridor C3 (x 0..1200, interior y -150..150, 320 high) and the comms room behind its left wall."""
    sc = bpy.context.scene
    for o in sc.objects:
        o.hide_render = True
        o.hide_set(True)
    coll = bpy.data.collections.new("Assembly")
    sc.collection.children.link(coll)
    P = lambda n, loc, r=0.0, **k: place(n, loc, r, coll, **k)
    # corridor shell
    for i, x in enumerate((0.0, 400.0, 800.0)):
        P("SM_Floor_Drain_400" if i == 1 else "SM_Floor_400", (x, -200.0, 0))
        P("SM_Ceiling_400", (x, -200.0, 320.0))
    P("SM_Wall_400", (0, 150.0, 0))
    P("SM_Wall_Doorway_400", (400.0, 150.0, 0))
    P("SM_Wall_Damaged_400", (800.0, 150.0, 0))
    for x, n in ((400.0, "SM_Wall_400"), (800.0, "SM_Wall_400"), (1200.0, "SM_Wall_400")):
        P(n, (x, -150.0, 0), 180.0)
    P("SM_Pillar_40", (400.0, -128.0, 0))
    P("SM_Pillar_40", (800.0, -128.0, 0))
    # services
    for x in (0.0, 400.0, 800.0):
        P("SM_Pipe_Straight_400", (x, -125.0, 268.0))
        P("SM_Pipe_Bundle_400", (x, 150.0, 292.0))
        P("SM_CableTray_400", (x, -55.0, 300.0))
    for x in (100.0, 300.0, 500.0, 700.0, 900.0, 1100.0):
        P("SM_Pipe_Bracket", (x, -150.0, 268.0), 180.0)
    P("SM_Pipe_Valve", (1040.0, -125.0, 268.0 - 0.0)).location.x = 1040.0
    for x in (0.0, 200.0, 400.0, 600.0, 800.0, 1000.0):
        P("SM_Duct_200", (x, 85.0, 318.0))
    P("SM_Cable_Hanging_400", (400.0, -95.0, 288.0))
    for x in (200.0, 600.0, 1000.0):
        P("SM_Lamp_Fluorescent", (x, -20.0, 320.0))
    P("SM_Lamp_Emergency_Red", (960.0, 150.0, 245.0))
    P("SM_Lamp_Bulkhead", (180.0, 150.0, 225.0))
    P("SM_BreakerPanel", (300.0, -150.0, 0), 180.0)
    P("SM_JunctionBox", (160.0, -150.0, 0), 180.0)
    P("SM_IsolatorSwitch", (470.0, -150.0, 0), 180.0)
    P("SM_Vent_Grille_60x40", (700.0, -150.0, 250.0), 180.0)
    P("SM_DoorFrame_140x230", (600.0, 150.0, 0))
    P("SM_Door_Steel", (532.0, 150.0, 0), 72.0)
    P("SM_Debris_Pile", (965.0, 150.0, 0))
    P("SM_Debris_Chunks", (880.0, 40.0, 0))
    P("SM_Debris_Chunks", (300.0, -40.0, 0), 140.0)
    # communications room: x 300..900, y 180..780
    lin = {"M_Concrete_Floor": material("linoleum")}
    P("SM_Floor_400", (300.0, 180.0, 0), mat_override=lin)
    P("SM_Floor_400", (500.0, 180.0, 0), mat_override=lin)
    P("SM_Floor_400", (300.0, 380.0, 0), mat_override=lin)
    P("SM_Floor_400", (500.0, 380.0, 0), mat_override=lin)
    for x in (300.0, 500.0):
        for y in (180.0, 380.0):
            P("SM_Ceiling_400", (x, y, 320.0))
    P("SM_Wall_400", (300.0, 780.0, 0))
    P("SM_Wall_200", (700.0, 780.0, 0))
    P("SM_Wall_400", (300.0, 180.0, 0), 90.0)
    P("SM_Wall_200", (300.0, 580.0, 0), 90.0)
    P("SM_Wall_400", (900.0, 580.0, 0), -90.0)
    P("SM_Wall_200", (900.0, 780.0, 0), -90.0)
    for x in (430.0, 650.0):
        P("SM_Console_Operator_200", (x, 735.0, 0))
        for dx in (-60.0, 0.0, 60.0):
            P("SM_CRT_Monitor", (x + dx, 750.0, 130.0))
    for y in (300.0, 370.0, 440.0, 520.0):
        P("SM_RadioRack", (858.0, y, 0), -90.0)
    P("SM_Receiver_Main", (380.0, 400.0, 75.0), 90.0)
    P("SM_Console_Operator_200", (380.0, 420.0, 0), 90.0)
    for p in ((450.0, 420.0), (750.0, 420.0)):
        P("SM_Lamp_Fluorescent", (p[0], p[1], 320.0))
    P("SM_Cable_Hanging_400", (420.0, 640.0, 300.0))
    return coll


def scene_lights():
    from mathutils import Vector
    sc = bpy.context.scene

    def area(name, loc, size, power, color, rot=(0, 0, 0), shape="RECTANGLE", size_y=None):
        ld = bpy.data.lights.new(name, "AREA")
        ld.shape = shape
        ld.size = size
        if size_y:
            ld.size_y = size_y
        ld.energy = power
        ld.color = color
        o = bpy.data.objects.new(name, ld)
        sc.collection.objects.link(o)
        o.location = loc
        o.rotation_euler = rot
        return o

    def point(name, loc, power, color, radius=5.0):
        ld = bpy.data.lights.new(name, "POINT")
        ld.energy = power
        ld.color = color
        ld.shadow_soft_size = radius
        o = bpy.data.objects.new(name, ld)
        sc.collection.objects.link(o)
        o.location = loc
        return o
    s = 1.0e4                                                        # cm-scale scene: watts x 10^4
    for i, x in enumerate((200.0, 600.0, 1000.0)):
        area("Fluo%d" % i, (x, -20.0, 285.0), 120.0, (55.0 if i != 1 else 22.0) * s, (1.0, 0.93, 0.8), size_y=14.0)
    point("RedLamp", (960.0, 138.0, 245.0), 25.0 * s, (1.0, 0.08, 0.04), 6.0)
    point("Bulkhead", (180.0, 138.0, 225.0), 10.0 * s, (1.0, 0.82, 0.6), 6.0)
    for i, p in enumerate(((450.0, 420.0), (750.0, 420.0))):
        area("RoomFluo%d" % i, (p[0], p[1], 285.0), 120.0, 40.0 * s, (0.85, 0.95, 1.0), size_y=14.0)
    point("Screens", (540.0, 690.0, 150.0), 6.0 * s, (0.4, 0.9, 0.6), 30.0)
    w = bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes["Background"].inputs["Color"].default_value = (0.002, 0.002, 0.0025, 1)
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = 0.0012
    vol.inputs["Color"].default_value = (0.8, 0.82, 0.85, 1)
    vol.inputs["Anisotropy"].default_value = 0.35
    nt.links.new(vol.outputs[0], nt.nodes["World Output"].inputs["Volume"])


def stage_scene(views="corridor,corridor_back,room,doorway"):
    bpy.ops.wm.open_mainfile(filepath=os.path.join(KIT, "Kit.blend"))
    sc = bpy.context.scene
    build_scene()
    scene_lights()
    U.eevee(tuple(int(v) for v in os.environ.get("DF_RES", "1920x1080").split("x")), samples=int(os.environ.get("DF_SAMPLES", "96")), sss=False, bloom=True, ao=True)
    e = sc.eevee
    e.use_volumetric_lights = True
    e.volumetric_tile_size = "4"
    e.volumetric_samples = 64
    e.volumetric_start = 10.0
    e.volumetric_end = 2400.0
    e.use_volumetric_shadows = True
    e.use_ssr = True
    e.use_ssr_refraction = False
    e.gtao_distance = 60.0
    e.bloom_intensity = 0.04
    sc.view_settings.look = "AgX - Base Contrast"
    sc.view_settings.exposure = 0.3
    cams = {
        "corridor": ((1160.0, -40.0, 165.0), (100.0, 40.0, 130.0), 18.0),
        "corridor_back": ((60.0, 60.0, 160.0), (1100.0, -40.0, 150.0), 18.0),
        "room": ((600.0, 230.0, 168.0), (690.0, 700.0, 110.0), 16.0),
        "doorway": ((620.0, -120.0, 160.0), (590.0, 600.0, 120.0), 22.0),
    }
    outs = []
    for name in views.split(","):
        loc, tgt, lens = cams[name]
        cam = U.camera("cam_" + name, loc, tgt, lens=lens, clip_end=20000.0)
        p = os.path.join(WORK, "scene_%s.png" % name)
        t = time.time()
        U.render(p, cam)
        outs.append(p)
        log("rendered %s (%.0fs)" % (name, time.time() - t))
    U.contact_sheet(outs, os.path.join(WORK, "sheet_scene.jpg"), 2, thumb=(960, 540), labels=views.split(","))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(KIT, "Kit_Assembly.blend"), compress=True, relative_remap=True)


def stage_layout():
    """Slice layout for Unreal: every placed piece, light, material and gameplay marker, in Blender space (cm).
    Unreal space (after the FBX axis conversion) is (x, -y, z) with yaw negated; build_slice.py converts."""
    bpy.ops.wm.open_mainfile(filepath=os.path.join(KIT, "Kit.blend"))
    sc = bpy.context.scene
    coll = build_scene()
    scene_lights()
    pieces = []
    for ob in coll.objects:
        if ob.type != "MESH":
            continue
        piece = ob.name.split(".")[0]
        src = bpy.data.objects.get(piece)
        override = {}
        if src is not None and ob.data is not src.data:
            for a, b in zip(src.data.materials, ob.data.materials):
                if a and b and a.name != b.name:
                    override[a.name] = b.name
        pieces.append({"piece": piece, "loc": [round(v, 3) for v in ob.location],
                       "yaw": round(math.degrees(ob.rotation_euler.z), 3), "materials": override})
    lights = []
    for ob in sc.objects:
        if ob.type != "LIGHT":
            continue
        ld = ob.data
        d = {"name": ob.name, "type": ld.type, "loc": [round(v, 3) for v in ob.location],
             "rot_deg": [round(math.degrees(v), 3) for v in ob.rotation_euler],
             "blender_watts": round(ld.energy / 1.0e4, 3), "color": [round(c, 4) for c in ld.color]}
        if ld.type == "AREA":
            d["size"] = [ld.size, ld.size_y if ld.shape in ("RECTANGLE", "ELLIPSE") else ld.size]
        else:
            d["radius"] = ld.shadow_soft_size
        lights.append(d)
    mats = {}
    for key, (name, spec) in MATS.items():
        if spec[0] == "tex":
            mats[name] = {"kind": "tex", "set": spec[1], "res": spec[2], "tint": list(spec[3]) if spec[3] else None,
                          "rough_mult": spec[4]}
        elif spec[0] == "flat":
            mats[name] = {"kind": "flat", "color": list(spec[1]), "rough": spec[2], "metal": spec[3]}
        elif spec[0] == "emit":
            mats[name] = {"kind": "emit", "color": list(spec[1]), "emit": list(spec[2]), "strength": spec[3]}
        else:
            mats[name] = {"kind": spec[0]}
    mats["M_Linoleum"]["desaturate"] = 0.2
    mats["M_Glass"]["translucent"] = True
    markers = {
        "player_start": {"loc": [1150.0, -20.0, 0.0], "yaw": 180.0},
        "listener_spawn": {"loc": [620.0, 560.0, 0.0], "yaw": -90.0},
        "patrol": [[1000.0, 0.0, 0.0], [600.0, 0.0, 0.0], [150.0, 0.0, 0.0], [600.0, 300.0, 0.0], [450.0, 560.0, 0.0],
                   [760.0, 640.0, 0.0]],
        "nav_bounds": {"min": [-60.0, -160.0, -20.0], "max": [1260.0, 800.0, 330.0]},
        "fog": {"density": 0.035, "height_falloff": 0.2, "albedo": [0.8, 0.82, 0.85], "scattering": 0.35},
    }
    out = os.path.join(ROOT, "unreal", "DeadFrequency", "Content", "Data", "Slice")
    os.makedirs(out, exist_ok=True)
    data = {"units": "cm, Blender space (Unreal = x, -y, z; yaw negated)", "pieces": pieces, "lights": lights,
            "materials": mats, "markers": markers}
    with open(os.path.join(out, "slice_layout.json"), "w") as f:
        json.dump(data, f, indent=1)
    log("layout: %d pieces, %d lights, %d materials" % (len(pieces), len(lights), len(mats)))


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    globals()["stage_" + (argv[0] if argv else "build")](*argv[1:])
