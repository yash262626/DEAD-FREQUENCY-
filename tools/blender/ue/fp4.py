"""First-person assets for Unreal 5.8: gloved arms (skeletal), the HX-7 receiver (skeletal: knob + antenna),
the flashlight (static), and the first-person animation set.

    xvfb-run -a blender -b --factory-startup -noaudio --python tools/blender/ue/fp4.py -- <stage>

Stages: arms (sculpt) -> arms_mesh (retopo, UVs) -> arms_bake -> arms_textures -> props -> rig -> anim -> export
        -> validate; render stages: preview, sheets, fpview.
"""
import json
import math
import os
import sys
import time

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bl_util as U  # noqa: E402
import listener4 as L  # noqa: E402  (shared helpers: uv, bake, rig utilities)
import sdf  # noqa: E402

ROOT = L.ROOT
WORK = os.path.join(ROOT, "tools", "blender", "work", "ue", "fp")
BAKE = os.path.join(WORK, "bake")
ART = os.path.join(ROOT, "unreal", "DeadFrequency", "SourceArt", "FirstPerson")
TEX = os.path.join(ART, "Textures")
os.makedirs(WORK, exist_ok=True)


def log(*a):
    print("[fp4]", *a, flush=True)


# ------------------------------------------------------------------------------------------------ arms


def stage_arms(h="0.18"):
    import fp_arms as A
    t = time.time()
    g = A.build(float(h), log=log)
    v, q = sdf.surface_nets(g)
    log("arms: %d verts, %d quads (%.0fs)" % (len(v), len(q), time.time() - t))
    sdf.save_npz(os.path.join(WORK, "arms_hi.npz"), v, q)
    with open(os.path.join(WORK, "arms_joints.json"), "w") as f:
        json.dump({k: np.asarray(v_).tolist() for k, v_ in A.JOINTS.items()}, f, indent=1)


def stage_arms_mesh(faces="14000"):
    import fp_arms as A
    U.reset_scene()
    d = np.load(os.path.join(WORK, "arms_hi.npz"))
    hi = U.mesh_from_numpy("FP_Arms_hi", d["verts"], d["faces"])
    U.shade_smooth(hi)
    lo = hi.copy()
    lo.data = hi.data.copy()
    lo.name = "SK_FP_Arms"
    bpy.context.scene.collection.objects.link(lo)
    L.select_only(lo)
    lo.data.remesh_voxel_size = 0.22
    bpy.ops.object.voxel_remesh()
    bpy.ops.object.quadriflow_remesh(target_faces=int(faces), use_mesh_symmetry=False, seed=3)
    for it in range(2):
        m = lo.modifiers.new("relax", "SMOOTH")
        m.factor, m.iterations = 0.4, 2
        w = lo.modifiers.new("project", "SHRINKWRAP")
        w.target = hi
        w.wrap_method = "NEAREST_SURFACEPOINT"
        for mod in list(lo.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
    L.clean_mesh(lo)
    U.shade_smooth(lo)
    J = {k: np.asarray(v) for k, v in json.load(open(os.path.join(WORK, "arms_joints.json"))).items()}
    A.JOINTS.update(J)
    # parts: 0 sleeve, 1 glove (per vertex and per face); seams between them, along the sleeve's underside,
    # and round each glove's side (back / palm)
    V = U.get_verts(lo)
    vpart = A.part_of(V)
    at = lo.data.attributes.new("part", "INT", "POINT")
    at.data.foreach_set("value", vpart)
    F, EF = L.face_data(lo)
    fpart = A.part_of(F)
    hand = ((fpart == 1) | (fpart == 2)).astype(np.int32)
    region = hand * 4
    for side, sx in (("l", 1), ("r", -1)):
        el, wr = J["lowerarm_" + side], J["hand_" + side]
        a, t, n = np.asarray(J["hand_axes_" + side])
        on = np.sign(F[:, 0]) == sx
        fwd = (wr - el) / np.linalg.norm(wr - el)
        under = np.array([0, 0, -1.0]) - fwd * np.dot([0, 0, -1.0], fwd)
        under /= np.linalg.norm(under)
        oth = np.cross(fwd, under)
        ang = np.arctan2((F - el) @ oth, (F - el) @ under)
        region[on & (hand == 0) & (ang > 0)] += 1
        region[on & (hand == 1) & (((F - wr) @ n) > 0.4)] += 2
        region[on] += 100 * (side == "l")
    ok = (EF[:, 0] >= 0) & (EF[:, 1] >= 0)
    seam = np.zeros(len(EF), bool)
    seam[ok] = region[EF[ok, 0]] != region[EF[ok, 1]]
    # the sleeve's underside cut only (not the opposite line where the angle wraps)
    E = L.mesh_edges(lo)
    lo.data.edges.foreach_set("use_seam", seam)
    L.select_only(lo)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.004)
    bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")
    # the gloves fill the screen in first person: 1.6x their texel density
    me = lo.data
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    tot = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_total", tot)
    lf = np.repeat(np.arange(len(me.polygons)), tot)
    for r in np.unique(region):
        if hand[region == r].mean() > 0.5:
            sel = region[lf] == r
            c = uv[sel].mean(axis=0)
            uv[sel] = c + (uv[sel] - c) * 1.6
    me.uv_layers.active.data.foreach_set("uv", uv.reshape(-1))
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    L.pack(0.004)
    bpy.ops.object.mode_set(mode="OBJECT")
    tot = np.empty(len(lo.data.polygons), np.int32)
    lo.data.polygons.foreach_get("loop_total", tot)
    L.uv_layout_png(lo, os.path.join(WORK, "uv_arms.png"), 1400, region % 8)
    log("arms game mesh: %d faces, uv coverage %.1f%%" % (len(lo.data.polygons), 100 * L.uv_coverage(lo)))
    tri = lo.modifiers.new("tri", "TRIANGULATE")
    tri.quad_method = "FIXED"
    L.select_only(lo)
    bpy.ops.object.modifier_apply(modifier="tri")
    hi.hide_render = True
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK, "arms_uv.blend"), compress=True)
    del E


def bake_pass(target, sources, kind, size, name, samples=1, extrusion=0.3, max_ray=0.6, margin=16):
    os.makedirs(BAKE, exist_ok=True)
    sc = bpy.context.scene
    sc.cycles.samples = samples
    img = bpy.data.images.new(name, size, size, alpha=False, float_buffer=True, is_data=True)
    for m in target.data.materials:
        nt = m.node_tree
        node = nt.nodes.get("BakeTarget") or nt.nodes.new("ShaderNodeTexImage")
        node.name = "BakeTarget"
        node.image = img
        nt.nodes.active = node
    for o in sc.objects:
        o.select_set(False)
    for o in sources:
        o.hide_render = False
        o.select_set(True)
    target.select_set(True)
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.bake(type=kind, use_selected_to_active=bool(sources), cage_extrusion=extrusion,
                        max_ray_distance=max_ray, margin=margin, normal_space="TANGENT", use_clear=True)
    img.filepath_raw = os.path.join(BAKE, name + ".exr")
    img.file_format = "OPEN_EXR"
    img.save()
    log("baked", name)


def stage_arms_bake(size="2048"):
    bpy.ops.wm.open_mainfile(filepath=os.path.join(WORK, "arms_uv.blend"))
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.use_denoising = False
    sc.world = sc.world or bpy.data.worlds.new("World")
    sc.world.light_settings.distance = 4.0
    lo, hi = bpy.data.objects["SK_FP_Arms"], bpy.data.objects["FP_Arms_hi"]
    sm = hi.modifiers.new("unterrace", "SMOOTH")
    sm.factor, sm.iterations = 0.5, 2
    lo.data.materials.clear()
    lo.data.materials.append(U.principled("M_FP_Arms", (0.4, 0.3, 0.2)))
    # leather grain and canvas weave as bump on the bake source
    hi.data.materials.clear()
    hi.data.materials.append(L.skin_detail_mat("fp_hi", pores=12.0, wrinkle=1.8, strength=0.18))
    size = int(size)
    bake_pass(lo, [hi], "NORMAL", size, "normal")
    bake_pass(lo, [hi], "AO", size // 2, "ao", samples=64)
    keep = list(lo.data.materials)
    L.set_mat(lo, L.emit_mat("pos", lambda n, l: n.new("ShaderNodeNewGeometry").outputs["Position"]))
    bake_pass(lo, [], "EMIT", size // 2, "position")

    def part_col(n, l):
        a = n.new("ShaderNodeAttribute")
        a.attribute_name = "part"
        return a.outputs["Fac"]
    L.set_mat(lo, L.emit_mat("part", part_col))
    bake_pass(lo, [], "EMIT", size // 2, "part", margin=6)
    lo.data.materials.clear()
    for m in keep:
        lo.data.materials.append(m)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK, "arms_baked.blend"), compress=True)


def stage_arms_textures(size="4096"):
    import fp_tex as FT
    import texgen as T
    size = int(size)
    os.makedirs(TEX, exist_ok=True)
    t = time.time()
    n = load_exr_from(BAKE, "normal", size)[..., :3]
    ao = load_exr_from(BAKE, "ao", size)[..., 0]
    pos = load_exr_from(BAKE, "position", size)[..., :3]
    J = {k: np.asarray(v) for k, v in json.load(open(os.path.join(WORK, "arms_joints.json"))).items()}
    import fp_arms as A
    part = A.part_of(pos.reshape(-1, 3), J).reshape(pos.shape[:2])
    m = FT.arms_maps(n, ao, pos, part, J)
    L.save_png(T.lin_to_srgb(m["BaseColor"]), os.path.join(TEX, "T_FP_Arms_BC.png"))
    L.save_png(T.normal_dx(m["Normal"]), os.path.join(TEX, "T_FP_Arms_N.png"))
    L.save_png(m["ORM"], os.path.join(TEX, "T_FP_Arms_ORM.png"))
    L.save_png(m["SSS"], os.path.join(TEX, "T_FP_Arms_SSS.png"), gray=True)
    log("arms textures %dpx, texel %.2f mm (%.0fs)" % (size, m["tex"] * 10, time.time() - t))
    with open(os.path.join(WORK, "arms_tex.json"), "w") as f_:
        json.dump({"size": size, "texel_mm": round(m["tex"] * 10, 3)}, f_)


# ------------------------------------------------------------------------------------------------ props


PROP_MATS = {
    "body": ("M_HX7_Body", (0.12, 0.13, 0.09), 0.55, 0.0), "rubber": ("M_HX7_Rubber", (0.02, 0.02, 0.02), 0.75, 0.0),
    "display": ("M_HX7_Display", (0.05, 0.07, 0.04), 0.05, 0.0), "metal": ("M_HX7_Metal", (0.55, 0.55, 0.53), 0.32, 1.0),
    "label": ("M_HX7_Label", (0.75, 0.7, 0.55), 0.5, 0.0), "button": ("M_HX7_Button", (0.08, 0.08, 0.07), 0.45, 0.0),
    "grille": ("M_HX7_Grille", (0.01, 0.01, 0.01), 0.6, 0.0),
    "alu": ("M_Torch_Body", (0.06, 0.065, 0.07), 0.35, 1.0), "chrome": ("M_Torch_Reflector", (0.9, 0.9, 0.9), 0.04, 1.0),
    "lens": ("M_Torch_Lens", (0.9, 0.9, 0.9), 0.02, 0.0), "bulb": ("M_Torch_Bulb", (1.0, 0.95, 0.8), 0.2, 0.0),
}


def prop_mat(key):
    name, col, rough, metal = PROP_MATS[key]
    m = bpy.data.materials.get(name)
    if m:
        return m
    if key == "display":
        m = U.principled(name, col, rough=rough)
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Emission Color"].default_value = (0.45, 0.9, 0.35, 1)
        b.inputs["Emission Strength"].default_value = 1.5
        return m
    if key == "bulb":
        m = U.principled(name, col, rough=rough)
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Emission Color"].default_value = (1.0, 0.95, 0.8, 1)
        b.inputs["Emission Strength"].default_value = 20.0
        return m
    m = U.principled(name, col, rough=rough, metal=metal)
    if key == "lens":
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Transmission Weight"].default_value = 1.0
    return m


def stage_props():
    import bmesh
    import fp_props as FPP
    import kit as K
    U.reset_scene()
    out = {}
    bm = bmesh.new()
    parts = FPP.hx7(bm)
    knob_ids = {v.index for v in parts["knob"]} if parts["knob"] else set()
    bm.verts.index_update()
    knob_ids = {v.index for v in parts["knob"] if v.is_valid}
    ant_ids = {v.index for v in parts["antenna"] if v.is_valid}
    hx = K.to_object("SK_HX7", bm, [prop_mat(k) for k in FPP.HX7_MATS])
    K.uv_unique(hx, layer="UVMap", margin=0.012)
    K.wear_mask(hx, 0.0, 20.0)
    # skeleton: root, knob (turns about its own vertical axis), antenna (swings/telescopes)
    import rig as Rg
    ad = bpy.data.armatures.new("SK_HX7_Skeleton")
    arm = bpy.data.objects.new("Armature_HX7", ad)
    bpy.context.scene.collection.objects.link(arm)
    L.select_only(arm)
    bpy.ops.object.mode_set(mode="EDIT")
    r = ad.edit_bones.new("root")
    r.head, r.tail = (0, 0, 0), (0, 0, 4.0)
    k = ad.edit_bones.new("knob")
    k.head, k.tail = (1.6, 0, 17.7), (1.6, 0, 20.2)
    k.parent = r
    a = ad.edit_bones.new("antenna")
    a.head, a.tail = (3.2, 1.0, 18.7), (3.2 + 2.5, 1.0 + 1.6, 18.7 + 14.0)
    a.parent = r
    bpy.ops.object.mode_set(mode="OBJECT")
    del Rg
    groups = {n: hx.vertex_groups.new(name=n) for n in ("root", "knob", "antenna")}
    allv = set(range(len(hx.data.vertices)))
    groups["knob"].add(sorted(knob_ids & allv), 1.0, "REPLACE")
    groups["antenna"].add(sorted(ant_ids & allv), 1.0, "REPLACE")
    groups["root"].add(sorted(allv - knob_ids - ant_ids), 1.0, "REPLACE")
    hx.parent = arm
    mod = hx.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    out["SK_HX7"] = {"tris": sum(len(p.vertices) - 2 for p in hx.data.polygons), "size_cm": [round(x, 2) for x in hx.dimensions]}
    bm = bmesh.new()
    FPP.flashlight(bm)
    fl = K.to_object("SM_Flashlight", bm, [prop_mat(k) for k in FPP.TORCH_MATS])
    K.uv_unique(fl, layer="UVMap", margin=0.012)
    K.wear_mask(fl, 0.0, 30.0)
    K.ucx("SM_Flashlight", [((5.8, 29.0, 5.8), (0, 14.0, 0))])[0].parent = fl
    out["SM_Flashlight"] = {"tris": sum(len(p.vertices) - 2 for p in fl.data.polygons), "size_cm": [round(x, 2) for x in fl.dimensions]}
    fl.location = (30.0, 0, 0)
    log(json.dumps(out))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK, "props.blend"), compress=True)
    with open(os.path.join(WORK, "props_report.json"), "w") as f:
        json.dump(out, f, indent=1)


PBAKE = os.path.join(WORK, "bake_props")
PROPS = {"SK_HX7": ("HX7", "hx7_maps", "HX7_MATS"), "SM_Flashlight": ("Flashlight", "torch_maps", "TORCH_MATS")}


def stage_props_bake(size="2048"):
    """Position, shading normal, edge/AO and material-id bakes in each prop's own UVs (Cycles, CPU)."""
    global BAKE
    BAKE = PBAKE
    os.makedirs(PBAKE, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=os.path.join(WORK, "props.blend"))
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.use_denoising = False
    size = int(size)

    def geo(out):
        return lambda n, l: n.new("ShaderNodeNewGeometry").outputs[out]

    def obj_pos(n, l):
        return n.new("ShaderNodeTexCoord").outputs["Object"]

    def edge_ao(n, l):
        bev = n.new("ShaderNodeBevel")
        bev.samples = 16
        bev.inputs["Radius"].default_value = 0.18
        g = n.new("ShaderNodeNewGeometry")
        dot = n.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        l.new(bev.outputs["Normal"], dot.inputs[0])
        l.new(g.outputs["True Normal"], dot.inputs[1])
        inv = n.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        l.new(dot.outputs["Value"], inv.inputs[1])
        aol = n.new("ShaderNodeAmbientOcclusion")
        aol.samples = 16
        aol.only_local = True
        aol.inputs["Distance"].default_value = 0.6
        aow = n.new("ShaderNodeAmbientOcclusion")
        aow.samples = 16
        aow.inputs["Distance"].default_value = 3.0
        comb = n.new("ShaderNodeCombineXYZ")
        l.new(inv.outputs[0], comb.inputs[0])
        l.new(aol.outputs["AO"], comb.inputs[1])
        l.new(aow.outputs["AO"], comb.inputs[2])
        return comb.outputs[0]

    for name, (short, _, _) in PROPS.items():
        ob = bpy.data.objects[name]
        loc = ob.location.copy()
        ob.location = (0, 0, 0)
        for o in sc.objects:
            o.hide_render = o is not ob
        keep = list(ob.data.materials)
        nm = len(keep)
        for tag, fn, samples in (("P", obj_pos, 1), ("N", geo("Normal"), 1), ("E", edge_ao, 16)):
            m = L.emit_mat("bake_" + tag, fn)
            for i in range(nm):
                ob.data.materials[i] = m
            bake_pass(ob, [], "EMIT", size, "%s_%s" % (short, tag), samples=samples, margin=0)
        for i in range(nm):
            v = (i + 0.5) / nm
            ob.data.materials[i] = L.emit_mat("id_%d" % i, lambda n, l, v=v: _rgb_val(n, v))
        bake_pass(ob, [], "EMIT", size, "%s_ID" % short, samples=1, margin=0)
        for i, m in enumerate(keep):
            ob.data.materials[i] = m
        ob.location = loc
    for o in sc.objects:
        o.hide_render = o.name.startswith("UCX_")


def load_exr_from(folder, name, size, nearest=False):
    """Baked EXR -> float array (H, W, 4), top row first, resized to `size`."""
    from PIL import Image
    img = bpy.data.images.load(os.path.join(folder, name + ".exr"))
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(h, w, 4)[::-1].copy()
    bpy.data.images.remove(img)
    if w != size:
        a = np.stack([np.asarray(Image.fromarray(a[..., c], mode="F").resize((size, size), Image.NEAREST if nearest else Image.BILINEAR))
                      for c in range(4)], axis=-1)
    return a


def _rgb_val(nodes, v):
    c = nodes.new("ShaderNodeRGB")
    c.outputs[0].default_value = (v, v, v, 1.0)
    return c.outputs[0]


def prop_preview_mat(name, short, lens=False, emissive=True, sss=False):
    """Blender material from the exported Unreal maps (DirectX normal flipped back to OpenGL)."""
    import kit as K  # noqa: F401
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]

    def tex(sfx, data=True):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(os.path.join(TEX, "T_%s_%s.png" % (short, sfx)), check_existing=True)
        if data:
            n.image.colorspace_settings.name = "Non-Color"
        return n
    bc, orm, nrm = tex("BC", False), tex("ORM"), tex("N")
    em = tex("E", False) if emissive else None
    nt.links.new(bc.outputs["Color"], b.inputs["Base Color"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(orm.outputs["Color"], sep.inputs[0])
    nt.links.new(sep.outputs[1], b.inputs["Roughness"])
    nt.links.new(sep.outputs[2], b.inputs["Metallic"])
    flip = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(nrm.outputs["Color"], flip.inputs[0])
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(flip.outputs[1], inv.inputs[1])
    comb = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(flip.outputs[0], comb.inputs[0])
    nt.links.new(inv.outputs[0], comb.inputs[1])
    nt.links.new(flip.outputs[2], comb.inputs[2])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(comb.outputs[0], nm.inputs["Color"])
    nt.links.new(nm.outputs[0], b.inputs["Normal"])
    if em:
        nt.links.new(em.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = 3.0
    if sss:
        ss_ = tex("SSS")
        nt.links.new(ss_.outputs["Color"], b.inputs["Subsurface Weight"])
        b.inputs["Subsurface Radius"].default_value = (1.0, 0.4, 0.25)
        b.inputs["Subsurface Scale"].default_value = 0.25
    if lens:
        b.inputs["Transmission Weight"].default_value = 1.0
        b.inputs["Roughness"].default_value = 0.03
    return m


def stage_props_textures(size="2048"):
    """Compose the prop texture sets, then give each prop its Unreal material slots and save props.blend."""
    import fp_props as FPP
    import fp_tex as FT
    global BAKE
    BAKE = PBAKE
    size = int(size)
    os.makedirs(TEX, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=os.path.join(WORK, "props.blend"))
    report = json.load(open(os.path.join(WORK, "props_report.json")))
    for name, (short, fn, mats_attr) in PROPS.items():
        t = time.time()
        B = {k: load_exr_from(PBAKE, "%s_%s" % (short, k), size) for k in ("P", "N", "E", "ID")}
        B = {"P": B["P"][..., :3], "N": B["N"][..., :3], "E": B["E"][..., :3], "ID": B["ID"][..., 0]}
        mats = getattr(FPP, mats_attr)
        out = getattr(FT, fn)(B, mats)
        import texgen as T
        L.save_png(T.lin_to_srgb(out["BaseColor"]), os.path.join(TEX, "T_%s_BC.png" % short))
        L.save_png(T.normal_dx(out["Normal"]), os.path.join(TEX, "T_%s_N.png" % short))
        L.save_png(out["ORM"], os.path.join(TEX, "T_%s_ORM.png" % short))
        L.save_png(T.lin_to_srgb(np.clip(out["Emissive"], 0, 1)), os.path.join(TEX, "T_%s_E.png" % short))
        log("%s maps %dpx, texel %.3f mm (%.0fs)" % (short, size, B["tex"] * 10, time.time() - t))
        # Unreal slots: one opaque material per prop (+ the torch lens as its own translucent slot)
        ob = bpy.data.objects[name]
        me = ob.data
        idx = np.empty(len(me.polygons), np.int32)
        me.polygons.foreach_get("material_index", idx)
        lens_slot = mats.index("lens") if "lens" in mats else -1
        new = np.where(idx == lens_slot, 1, 0).astype(np.int32) if lens_slot >= 0 else np.zeros_like(idx)
        me.materials.clear()
        me.materials.append(prop_preview_mat("M_" + short, short))
        if lens_slot >= 0:
            me.materials.append(prop_preview_mat("M_%s_Lens" % short, short, lens=True))
        me.polygons.foreach_set("material_index", new)
        me.update()
        report[name].update(texel_mm=round(B["tex"] * 10, 3), textures=["T_%s_%s" % (short, s) for s in ("BC", "N", "ORM", "E")],
                            materials=[m.name for m in me.materials])
    with open(os.path.join(WORK, "props_report.json"), "w") as f:
        json.dump(report, f, indent=1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK, "props.blend"), compress=True)


# ------------------------------------------------------------------------------------------------ rig and animation

FP_FINGERS = ("index", "middle", "ring", "pinky")


def fp_bones(J):
    B = []

    def bone(name, parent, head, tail, up):
        B.append({"name": name, "parent": parent, "head": np.asarray(head, float), "tail": np.asarray(tail, float),
                  "up": np.asarray(up, float) / np.linalg.norm(up)})
    bone("root", None, (0, 0, 0), (0, -10.0, 0), (0, 0, 1))
    for s in "lr":
        a, t, n = np.asarray(J["hand_axes_" + s])
        bone("upperarm_" + s, "root", J["upperarm_" + s], J["lowerarm_" + s], (0, 0, 1))
        bone("lowerarm_" + s, "upperarm_" + s, J["lowerarm_" + s], J["hand_" + s], (0, 0, 1))
        bone("hand_" + s, "lowerarm_" + s, J["hand_" + s], J["hand_" + s] + a * 9.4, t)
        for f in FP_FINGERS:
            prev = "hand_" + s
            for k in (1, 2, 3):
                h = J["%s_%02d_%s" % (f, k, s)]
                tl = J["%s_%02d_%s" % (f, k + 1, s)] if k < 3 else J["%s_tip_%s" % (f, s)]
                nm = "%s_%02d_%s" % (f, k, s)
                bone(nm, prev, h, tl, t)
                prev = nm
        prev = "hand_" + s
        for k in (1, 2, 3):
            h = J["thumb_%02d_%s" % (k, s)]
            tl = J["thumb_%02d_%s" % (k + 1, s)] if k < 3 else J["thumb_tip_" + s]
            nm = "thumb_%02d_%s" % (k, s)
            bone(nm, prev, h, tl, n)
            prev = nm
    return B


def fp_finger_weights(ob, arm):
    """Gloved hands: every vertex follows its own digit only (same method as the Listener's hands)."""
    V = U.get_verts(ob)
    part = np.empty(len(V), np.int32)
    ob.data.attributes["part"].data.foreach_get("value", part)
    for s, sx in (("l", 1), ("r", -1)):
        idx = np.nonzero(((part == 1) | (part == 2)) & (np.sign(V[:, 0]) == sx))[0]
        P = V[idx]
        digits = {"palm": ["hand_" + s]}
        for f in FP_FINGERS:
            digits[f] = ["%s_%02d_%s" % (f, k, s) for k in (1, 2, 3)]
        digits["thumb"] = ["thumb_%02d_%s" % (k, s) for k in (1, 2, 3)]
        names = [n for d in digits.values() for n in d]
        D = {}
        for n in names:
            b = arm.data.bones[n]
            h, t = np.array(b.head_local), np.array(b.tail_local)
            ab = t - h
            tt = np.clip(((P - h) @ ab) / (ab @ ab), 0, 1)
            D[n] = np.linalg.norm(P - (h + tt[:, None] * ab), axis=1)
        keys = list(digits)
        best = np.stack([np.min([D[n] for n in digits[k]], axis=0) - (0.8 if k == "palm" else 0.0) for k in keys])
        dig = best.argmin(axis=0)
        W = {n: np.zeros(len(idx)) for n in names + ["lowerarm_" + s]}
        for di, k in enumerate(keys):
            sel = np.nonzero(dig == di)[0]
            if not len(sel):
                continue
            bones = digits[k] + (["hand_" + s] if k != "palm" else ["lowerarm_" + s])
            Dm = np.stack([D.get(n, np.full(len(idx), 99.0))[sel] if n in D else np.full(len(sel), 6.0) for n in bones])
            w = 1.0 / (Dm + 0.25) ** 3
            top2 = np.argsort(-w, axis=0)[:2]
            mask = np.zeros_like(w, bool)
            np.put_along_axis(mask, top2, True, axis=0)
            w = np.where(mask, w, 0.0)
            w /= w.sum(axis=0, keepdims=True)
            for bi, n in enumerate(bones):
                W[n][sel] += w[bi]
        for g in ob.vertex_groups:
            g.remove(idx.tolist())
        for n, w in W.items():
            g = ob.vertex_groups.get(n) or ob.vertex_groups.new(name=n)
            keep = w > 0.01
            for val in np.unique(np.round(w[keep], 2)):
                sel = idx[keep][np.abs(np.round(w[keep], 2) - val) < 1e-9]
                g.add(sel.tolist(), float(val), "REPLACE")


def stage_rig():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(WORK, "arms_baked.blend") if os.path.exists(os.path.join(WORK, "arms_baked.blend"))
                             else os.path.join(WORK, "arms_uv.blend"))
    J = {k: np.asarray(v) for k, v in json.load(open(os.path.join(WORK, "arms_joints.json"))).items()}
    arm = L.build_armature(fp_bones(J))
    arm.name = "Armature"
    ob = bpy.data.objects["SK_FP_Arms"]
    for o in bpy.context.scene.objects:
        o.select_set(False)
    ob.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    fp_finger_weights(ob, arm)
    L.select_only(ob)
    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_smooth(group_select_mode="ALL", factor=0.3, repeat=1)
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    tot = np.array([sum(g.weight for g in v.groups) for v in ob.data.vertices])
    log("arms rig: %d bones, unweighted verts %d" % (len(arm.data.bones), int((tot < 0.99).sum())))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK, "arms_rigged.blend"), compress=True)


FP_CLIPS = {"Idle": (120, True), "Walk": (30, True), "Sprint": (20, True), "Radio_Raise": (18, False),
            "Radio_Tune": (30, True), "Radio_Lower": (18, False), "Torch_Toggle": (12, False), "Interact": (27, False)}
FINGER_R = {1: 1.04, 2: 0.82, 3: 0.74}
THUMB_R = {1: 1.18, 2: 1.0, 3: 0.82}


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def hand_frame(J, s):
    a, t, n = (np.asarray(v, float) for v in J["hand_axes_" + s])
    return np.asarray(J["hand_" + s], float), a, t, n


def grip_frames(J, adj=None):
    """Rest-pose placement (4x4, arms object space) of the HX-7 in the left hand and the torch in the right.
    HX-7: back (belt clip) against the palm, its width along the fingers, standing up along the thumb.
    Torch: lying diagonally across the palm (heel to index base), lens forward, thumb on the barrel."""
    adj = adj or {"HX7": 0.0, "Torch": 0.0}
    wr, a, t, n = hand_frame(J, "l")
    Mh = np.eye(4)
    Mh[:3, 0], Mh[:3, 1], Mh[:3, 2] = a, -n, t
    Mh[:3, 3] = wr + 5.0 * a + (4.6 + adj["HX7"]) * n - 5.0 * t
    wr, a, t, n = hand_frame(J, "r")
    b = _unit(math.cos(math.radians(65)) * a + math.sin(math.radians(65)) * t)       # across the finger bases
    z = -_unit(n - (n @ b) * b)
    Mt = np.eye(4)
    Mt[:3, 0], Mt[:3, 1], Mt[:3, 2] = np.cross(b, z), b, z
    Mt[:3, 3] = wr + 10.6 * a + 0.8 * t + (3.3 + adj["Torch"]) * n - b * 15.3
    for M in (Mh, Mt):
        assert np.linalg.det(M[:3, :3]) > 0.99
    return {"HX7": Mh, "Torch": Mt}


def prop_sdf(kind, Q):
    """Signed distance (cm) to a prop's grip volume; Q (N, 3) in the prop's own space."""
    Q = np.asarray(Q, float)
    if kind == "HX7":
        def rbox(c, h, r):
            q = np.abs(Q - np.asarray(c)) - (np.asarray(h) - r)
            return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(axis=1), 0) - r
        body = rbox((0, 0, 8.75), (4.6, 2.2, 8.75), 0.55)
        clip = rbox((0, 2.75, 9.0), (1.6, 0.55, 4.0), 0.3)
        return np.minimum(body, clip)
    r = np.hypot(Q[:, 0], Q[:, 2])
    y = Q[:, 1]

    def capped(r0, y0, y1):
        dr = r - r0
        dy = np.maximum(y0 - y, y - y1)
        return np.minimum(np.maximum(dr, dy), 0) + np.hypot(np.maximum(dr, 0), np.maximum(dy, 0))
    return np.minimum(capped(1.98, 0.0, 21.6), capped(2.78, 21.6, 28.2))


def to_local(M, P):
    Mi = np.linalg.inv(M)
    return np.asarray(P, float) @ Mi[:3, :3].T + Mi[:3, 3]


def stage_grips():
    """Place the props in the rest-pose hands without palm penetration; put the torch switch under the thumb."""
    import fp_arms as A
    J = {k: np.asarray(v) for k, v in json.load(open(os.path.join(WORK, "arms_joints.json"))).items()}
    V = np.load(os.path.join(WORK, "arms_hi.npz"))["verts"]
    part = A.part_of(V, J)
    adj = {"HX7": 0.0, "Torch": 0.0}
    for it in range(4):
        G = grip_frames(J, adj)
        for kind, side in (("HX7", "l"), ("Torch", "r")):
            wr, a, t, n = hand_frame(J, side)
            sx = 1 if side == "l" else -1
            rel = V - wr
            palm = (np.sign(V[:, 0]) == sx) & (part == 1) & ((rel @ a) < 9.0) & ((rel @ a) > -1.0) & ((rel @ n) > 0.0)
            th = [np.asarray(J["thumb_%02d_%s" % (k, side)], float) for k in (2, 3)] + [np.asarray(J["thumb_tip_" + side], float)]
            near_thumb = np.zeros(len(V), bool)
            for p0, p1 in zip(th[:-1], th[1:]):                   # the thumb is re-posed by the grip fit: not palm
                ab = p1 - p0
                tt = np.clip(((V - p0) @ ab) / (ab @ ab), 0, 1)
                near_thumb |= np.linalg.norm(V - (p0 + tt[:, None] * ab), axis=1) < 1.7
            palm &= ~near_thumb
            dmin = float(prop_sdf(kind, to_local(G[kind], V[palm])).min())
            if dmin < 0.1:
                adj[kind] += 0.1 - dmin
            log("grip %s pass %d: palm clearance %.2f cm, offset %.2f cm" % (kind, it, dmin, adj[kind]))
    G = grip_frames(J, adj)
    tip = to_local(G["Torch"], [J["thumb_tip_r"]])[0]
    sw = {"y": float(np.clip(tip[1], 16.0, 20.8)), "angle_deg": float(np.degrees(np.arctan2(tip[2], tip[0])))}
    log("torch switch under the thumb: y %.1f cm, angle %.0f deg (thumb tip %.1f cm off the axis)" %
        (sw["y"], sw["angle_deg"], float(np.hypot(tip[0], tip[2]))))
    with open(os.path.join(WORK, "grips.json"), "w") as f:
        json.dump({"HX7": G["HX7"].tolist(), "Torch": G["Torch"].tolist(), "adjust_cm": adj, "torch_switch": sw}, f, indent=1)


def add_prop_bones(arm, G):
    """Prop bones in the arms skeleton: the props share it (Leader Pose in Unreal), so they follow the hands."""
    Mh, Mt = G["HX7"], G["Torch"]
    L.select_only(arm)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones

    def P(M, p):
        return (M @ np.array([*p, 1.0]))[:3]

    def mk(name, parent, head, tail, up):
        e = eb.new(name)
        e.head, e.tail = tuple(head), tuple(tail)
        e.align_roll(tuple(up))
        e.parent = eb[parent]
        e.use_deform = True
    nh = -Mh[:3, 1]
    ant = _unit((0.18, 0.12, 1.0))
    mk("prop_l", "hand_l", P(Mh, (0, 0, 0)), P(Mh, (0, 0, 8.0)), nh)
    mk("prop_l_knob", "prop_l", P(Mh, (1.6, 0, 17.7)), P(Mh, (1.6, 0, 20.2)), nh)
    mk("prop_l_antenna", "prop_l", P(Mh, (3.2, 1.0, 18.7)), P(Mh, np.array((3.2, 1.0, 18.7)) + ant * 14.0), nh)
    mk("prop_r", "hand_r", P(Mt, (0, 0, 0)), P(Mt, (0, 10.0, 0)), Mt[:3, 2])
    mk("prop_r_beam", "prop_r", P(Mt, (0, 28.2, 0)), P(Mt, (0, 32.0, 0)), Mt[:3, 2])
    bpy.ops.object.mode_set(mode="OBJECT")


def attach_props(arm, G):
    """Append the textured props, move them into the rest-pose hands and skin them to their bones."""
    from mathutils import Matrix
    with bpy.data.libraries.load(os.path.join(WORK, "props.blend"), link=False) as (src, dst):
        dst.objects = ["SK_HX7", "SM_Flashlight"]
    out = []
    for ob, M, groups, name in ((dst.objects[0], G["HX7"], {"root": "prop_l", "knob": "prop_l_knob", "antenna": "prop_l_antenna"}, "SK_FP_HX7"),
                                (dst.objects[1], G["Torch"], None, "SK_FP_Flashlight")):
        bpy.context.scene.collection.objects.link(ob)
        ob.parent = None
        ob.matrix_world = Matrix.Identity(4)
        for m in list(ob.modifiers):
            ob.modifiers.remove(m)
        ob.data.transform(Matrix(M.tolist()))
        if groups:
            for g in ob.vertex_groups:
                g.name = groups.get(g.name, g.name)
        else:
            ob.vertex_groups.clear()
            g = ob.vertex_groups.new(name="prop_r")
            g.add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")
        ob.name = name
        ob.parent = arm
        mod = ob.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
        out.append(ob)
    for o in list(bpy.data.objects):
        if o.name.startswith(("Armature_HX7", "UCX_")) and o.users_scene == ():
            bpy.data.objects.remove(o, do_unlink=True)
    return out


def palm_normal(P, rig, s):
    sx = 1 if s == "l" else -1
    rest_x = rig.rest[rig.index["hand_" + s]][:3, 0]
    sign = 1.0 if np.dot(rest_x, np.array([-sx, 0, 0])) > 0 else -1.0
    return sign * P.world("hand_" + s)[:3, 0]


JOINT_MAX = {"finger": (90.0, 100.0, 80.0), "thumb": (55.0, 70.0, 80.0)}
JOINT_REST = {"finger": (55.0, 65.0, 35.0), "thumb": (15.0, 25.0, 20.0)}       # loose curl if nothing is touched


def apply_curl(P, rig, s, f, angles, extra_deg=0.0):
    """Flex one digit toward the palm: angles (deg) for its three joints, proximal first."""
    import anim as A
    n_palm = palm_normal(P, rig, s)
    w_extra = (0.4, 0.8, 1.0)
    for k in (1, 2, 3):
        nm = "%s_%02d_%s" % (f, k, s)
        W = P.world(nm)
        ax = np.cross(W[:3, 1], n_palm)
        ax /= max(np.linalg.norm(ax), 1e-6)
        P.set_world_rot(nm, A.axis_angle(ax, math.radians(angles[k - 1] + extra_deg * w_extra[k - 1])) @ W[:3, :3])


def digit_points(P, rig, s, f, first=1):
    R = THUMB_R if f == "thumb" else FINGER_R
    pts, rad = [], []
    for k in range(first, 4):
        nm = "%s_%02d_%s" % (f, k, s)
        W = P.world(nm)
        Ln = float(np.linalg.norm(rig.tail(nm) - rig.head(nm)))
        for u in np.linspace(0.0, 1.0, 6):
            pts.append(W[:3, 3] + W[:3, 1] * Ln * u)
            rad.append(R[k])
    return np.array(pts), np.array(rad)


def fit_grip(rig, kind, M, s):
    """Close each digit round the prop like a grasping hand: every joint flexes a little per step; when a segment
    touches the prop, the joints up to that segment stop and the ones beyond it keep wrapping. A digit that touches
    nothing ends in a loose curl. Starts from a slightly open hand so nothing begins inside the prop."""
    import anim as A
    fit = {}
    speed = (1.0, 1.15, 0.85)
    for f in FP_FINGERS + ("thumb",):
        kind_ = "thumb" if f == "thumb" else "finger"
        mx = JOINT_MAX[kind_]

        def pens(ang):
            P = A.Pose(rig)
            P.solve()
            apply_curl(P, rig, s, f, ang)
            pts, rad = digit_points(P, rig, s, f)
            d = rad - prop_sdf(kind, to_local(M, pts))
            return [float(d[i * 6:(i + 1) * 6].max()) for i in range(3)]
        ang = [-15.0, -10.0, 0.0]
        for _ in range(12):                                   # open further if the start already intersects
            if max(pens(ang)) <= 0.1:
                break
            ang = [a_ - 3.0 for a_ in ang]
        frozen = [False, False, False]
        touched = False
        for step in range(80):
            moved = False
            for k in range(3):
                if frozen[k]:
                    continue
                trial = list(ang)
                trial[k] += 2.0 * speed[k]
                if trial[k] > mx[k]:
                    frozen[k] = True
                    continue
                pe = pens(trial)
                hit = [jj for jj in range(k, 3) if pe[jj] > 0.1]
                if hit:
                    touched = True
                    for q in range(hit[0] + 1):
                        frozen[q] = True
                else:
                    ang = trial
                    moved = True
            if not moved:
                break
        if not touched:                                           # nothing to hold: a relaxed curl, thumb tucked
            ang = [0.7 * m_ for m_ in mx] if kind_ == "thumb" else list(JOINT_REST[kind_])
        fit[f] = [round(a_, 1) for a_ in ang]
    return fit


def fp_setup(rig, J, rest, G):
    """Clip-independent targets: levelled torch, raised-radio placement."""
    import anim as A
    S = {}
    # torch hand: roll the wrist about the palm normal so the beam is level, then aim it at the centre line
    R0 = rest["hand_r"]
    n0 = rig.rest[rig.index["hand_r"]][:3, 0]
    n0 = n0 if np.dot(n0, [1, 0, 0]) > 0 else -n0
    b0 = G["Torch"][:3, 1]
    def _cost(d):
        bb = A.axis_angle(n0, math.radians(d)) @ b0
        return abs(bb[2] + 0.04) + (10.0 if bb[1] > -0.3 else 0.0)          # level, and pointing forward
    best = min(np.arange(-120, 121, 1.0), key=_cost)
    Rn = A.axis_angle(n0, math.radians(best))
    b1 = Rn @ b0
    lens_t = np.array([-11.0, -57.0, -20.0])
    aim = _unit(np.array([0.0, -400.0, -15.0]) - lens_t)
    yaw = math.atan2(aim[0], -aim[1]) - math.atan2(b1[0], -b1[1])
    Rz = A.axis_angle(np.array([0, 0, 1.0]), -yaw)
    S["R_torch"] = Rz @ Rn @ R0
    hand_r = np.asarray(J["hand_r"], float)
    lens_rest = (G["Torch"] @ np.array([0, 28.0, 0, 1.0]))[:3]
    S["torch_hand"] = lens_t - (Rz @ Rn) @ (lens_rest - hand_r)
    # radio hand, raised: display centred left of the view, facing the eye
    hand_l = np.asarray(J["hand_l"], float)
    disp_rest = (G["HX7"] @ np.array([0, -2.65, 14.2, 1.0]))[:3]
    face_rest = -G["HX7"][:3, 1]
    disp_t = np.array([6.5, -37.0, -7.0])
    Rr = A.rot_between(face_rest, _unit(-disp_t))
    S["R_radio_up"] = Rr @ rest["hand_l"]
    S["radio_up_hand"] = disp_t - Rr @ (disp_rest - hand_l)
    # radio hand, idle: low left, tilted a little toward the view
    disp_low = np.array([15.0, -44.0, -30.0])
    Rl = A.rot_between(face_rest, _unit(_unit(-disp_low) * 0.35 + face_rest * 0.65))
    S["R_radio_low"] = Rl @ rest["hand_l"]
    S["radio_low_hand"] = disp_low - Rl @ (disp_rest - hand_l)
    log("torch wrist roll %.0f deg, yaw %.0f deg; radio raise %.0f deg" %
        (best, math.degrees(yaw), math.degrees(math.acos(np.clip((np.trace(Rr) - 1) / 2, -1, 1)))))
    return S


def fp_pose(rig, J, rest, t, clip, f, nf, fit, S):
    import anim as A
    P = A.Pose(rig)
    P.solve()
    ph = f / nf
    u = f / max(nf - 1, 1)
    breathe = np.array([0, 0, 0.6 * math.sin(2 * math.pi * t / 3.6)])
    drift = np.array([A.noise1(t * 0.35, 3) * 0.4, A.noise1(t * 0.3, 5) * 0.3, A.noise1(t * 0.4, 7) * 0.3])
    tgt = {"l": S["radio_low_hand"] + breathe + drift, "r": S["torch_hand"] + breathe * 0.8 + drift * 0.7}
    rot = {"l": S["R_radio_low"], "r": S["R_torch"]}
    extra = {"l": {}, "r": {}}
    curl = {s: {f_: list(v) for f_, v in fit[s].items()} for s in "lr"}
    knob = 0.0
    if clip == "Walk":
        w = 2 * math.pi * ph
        for s, sg in (("l", 1), ("r", -1)):
            tgt[s] = tgt[s] + np.array([0.6 * math.sin(w), 0.9 * sg * math.sin(w), -1.1 * abs(math.sin(w))])
    elif clip == "Sprint":
        w = 2 * math.pi * ph
        for s, sg in (("l", 1), ("r", -1)):
            tgt[s] = tgt[s] + np.array([1.0 * sg, 6.0 * sg * math.sin(w), -2.0 - 2.0 * abs(math.sin(w))])
    elif clip in ("Radio_Raise", "Radio_Lower", "Radio_Tune"):
        k = {"Radio_Raise": A.smoother(u), "Radio_Lower": 1.0 - A.smoother(u), "Radio_Tune": 1.0}[clip]
        arc = np.array([0, 0, 4.0]) * math.sin(math.pi * k)                       # lift through an arc, not a line
        tgt["l"] = tgt["l"] * (1 - k) + (S["radio_up_hand"] + breathe * 0.5) * k + arc
        q0, q1 = A.quat_from_mat(S["R_radio_low"]), A.quat_from_mat(S["R_radio_up"])
        rot["l"] = _slerp_mat(q0, q1, k)
        if clip == "Radio_Tune":
            tgt["l"] = tgt["l"] + np.array([0.25 * math.sin(4 * math.pi * ph), 0, 0.2 * math.sin(2 * math.pi * ph)])
            knob = 360.0 * ph
            extra["l"]["thumb"] = 7.0 * max(0.0, math.sin(4 * math.pi * ph))
    elif clip == "Torch_Toggle":
        press = math.sin(math.pi * min(1.0, u * 1.6)) if u < 0.62 else 0.0
        extra["r"]["thumb"] = 16.0 * press
        tgt["r"] = tgt["r"] + np.array([0, 0, -0.5 * press])
    elif clip == "Interact":
        reach = A.keys(u, [(0.0, 0.0), (0.4, 1.0), (0.6, 1.0), (1.0, 0.0)])
        tgt["r"] = tgt["r"] + np.array([3.0, -20.0, 7.0]) * reach
        open_ = A.keys(u, [(0.0, 0.0), (0.3, 1.0), (0.65, 1.0), (0.9, 0.0), (1.0, 0.0)])
        curl["r"]["index"] = [a_ * (1 - open_) - 8.0 * open_ for a_ in curl["r"]["index"]]
        tgt["l"] = tgt["l"] + np.array([0, 0, -1.5]) * reach
    for s, sx in (("l", 1), ("r", -1)):
        sh = P.world("upperarm_" + s)[:3, 3]
        pole = sh + np.array([sx * 25.0, 5.0, -35.0])
        P.ik("upperarm_" + s, "lowerarm_" + s, tgt[s], pole, z_to_pole=False, end="hand_" + s, end_rot=rot[s])
        for fgr in FP_FINGERS + ("thumb",):
            apply_curl(P, rig, s, fgr, [a_ + 1.5 for a_ in curl[s][fgr]], extra[s].get(fgr, 0.0))
    if knob:
        W = P.world("prop_l_knob")
        P.set_world_rot("prop_l_knob", A.axis_angle(W[:3, 1], math.radians(knob)) @ W[:3, :3])
    return P


def _slerp_mat(q0, q1, k):
    import anim as A
    q0, q1 = np.asarray(q0, float), np.asarray(q1, float)
    if np.dot(q0, q1) < 0:
        q1 = -q1
    d = float(np.clip(np.dot(q0, q1), -1, 1))
    th = math.acos(d)
    q = q0 if th < 1e-5 else (math.sin((1 - k) * th) * q0 + math.sin(k * th) * q1) / math.sin(th)
    q /= np.linalg.norm(q)
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def stage_anim():
    import anim as A
    import listener_anim as LA
    bpy.ops.wm.open_mainfile(filepath=os.path.join(WORK, "arms_rigged.blend"))
    arm = bpy.data.objects["Armature"]
    gj = json.load(open(os.path.join(WORK, "grips.json")))
    G = {k: np.array(gj[k]) for k in ("HX7", "Torch")}
    J = {k: np.asarray(v) for k, v in json.load(open(os.path.join(WORK, "arms_joints.json"))).items()}
    add_prop_bones(arm, G)
    attach_props(arm, G)
    rig = A.Rig(arm)
    rest = {n: rig.rest[i][:3, :3].copy() for n, i in rig.index.items()}
    fit = {"l": fit_grip(rig, "HX7", G["HX7"], "l"), "r": fit_grip(rig, "Torch", G["Torch"], "r")}
    log("grip fit (curl per digit): %s" % json.dumps(fit))
    S = fp_setup(rig, J, rest, G)
    with open(os.path.join(WORK, "grip_fit.json"), "w") as fp_:
        json.dump(fit, fp_, indent=1)
    arm.animation_data_create()
    for clip, (nf, loop) in FP_CLIPS.items():
        poses = [fp_pose(rig, J, rest, f / A.FPS, clip, f, nf, fit, S) for f in range(nf)]
        LA.write_action(arm, "A_FP_" + clip, nf, poses, loop)
        log("FP %s: %d frames" % (clip, nf))
    arm.animation_data.action = bpy.data.actions["A_FP_Idle"]
    log("skeleton: %d bones (%d prop bones)" % (len(arm.data.bones), sum(b.name.startswith("prop_") for b in arm.data.bones)))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK, "fp_anim.blend"), compress=True)


# ------------------------------------------------------------------------------------------------ export, validation


def export_skeletal(path, arm, objs, anim=False):
    bpy.ops.object.select_all(action="DESELECT")
    for o in [arm] + objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE"} if anim else {"ARMATURE", "MESH"},
                             bake_anim=anim, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False,
                             bake_anim_force_startend_keying=True, bake_anim_step=1.0, bake_anim_simplify_factor=0.0,
                             **L.FBX_COMMON)
    log("exported", os.path.basename(path), "%.1f MB" % (os.path.getsize(path) / 1e6))


def stage_export():
    import kit as K
    from mathutils import Matrix
    out = os.path.join(ART, "Export")
    os.makedirs(out, exist_ok=True)
    # world versions (static meshes with simple collision) of both props
    bpy.ops.wm.open_mainfile(filepath=os.path.join(WORK, "props.blend"))
    hx, fl = bpy.data.objects["SK_HX7"], bpy.data.objects["SM_Flashlight"]
    sm = hx.copy()
    sm.data = hx.data.copy()
    sm.name = "SM_HX7"
    bpy.context.scene.collection.objects.link(sm)
    sm.parent = None
    sm.matrix_world = Matrix.Identity(4)
    for m in list(sm.modifiers):
        sm.modifiers.remove(m)
    sm.vertex_groups.clear()
    ucx_h = K.ucx("SM_HX7", [((8.4, 4.4, 17.5), (0, 0, 8.75)), ((3.2, 1.1, 8.0), (0, 2.75, 9.0))])
    fl.location = (0, 0, 0)
    ucx_f = [o for o in bpy.data.objects if o.name.startswith("UCX_SM_Flashlight")]
    for u in ucx_f:
        mw = u.matrix_world.copy()
        u.parent = None
        u.matrix_world = mw
    bpy.context.view_layer.update()
    K.export_fbx(os.path.join(out, "SM_HX7.fbx"), [sm] + ucx_h)
    K.export_fbx(os.path.join(out, "SM_Flashlight.fbx"), [fl] + ucx_f)
    log("exported SM_HX7.fbx, SM_Flashlight.fbx")
    for o in (hx, bpy.data.objects.get("Armature_HX7")):
        if o:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ART, "FP_Props.blend"), compress=True, relative_remap=True)
    # first-person rig: arms and the two hand-held props share one skeleton
    bpy.ops.wm.open_mainfile(filepath=os.path.join(WORK, "fp_anim.blend"))
    arm = bpy.data.objects["Armature"]
    arms, hxs, fls = (bpy.data.objects[n] for n in ("SK_FP_Arms", "SK_FP_HX7", "SK_FP_Flashlight"))
    arms.data.materials[0].name = "M_FP_Arms"
    arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
    export_skeletal(os.path.join(out, "SK_FP_Arms.fbx"), arm, [arms])
    export_skeletal(os.path.join(out, "SK_FP_HX7.fbx"), arm, [hxs])
    export_skeletal(os.path.join(out, "SK_FP_Flashlight.fbx"), arm, [fls])
    sc = bpy.context.scene
    for act in bpy.data.actions:
        if act.name.startswith("A_FP_"):
            arm.animation_data.action = act
            sc.frame_start, sc.frame_end = 0, int(act.frame_range[1])
            export_skeletal(os.path.join(out, act.name + ".fbx"), arm, [], anim=True)
    arm.animation_data.action = bpy.data.actions["A_FP_Idle"]
    for o in list(sc.objects):
        if o.name == "FP_Arms_hi":
            o.hide_render = True
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ART, "FP_Arms.blend"), compress=True, relative_remap=True)


def stage_validate():
    """Re-import every FBX into an empty scene and record what Unreal will receive."""
    out = os.path.join(ART, "Export")
    report = []
    for f in sorted(os.listdir(out)):
        if not f.endswith(".fbx"):
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.fbx(filepath=os.path.join(out, f), automatic_bone_orientation=False)
        arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
        meshes = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("UCX_")]
        ucx = [o.name for o in bpy.context.scene.objects if o.name.startswith("UCX_")]
        line = {"file": f, "bones": len(arms[0].data.bones) if arms else 0}
        if meshes:
            bpy.context.view_layer.update()
            pts = []
            infl_max, unweighted = 0, 0
            for o in meshes:
                co = np.empty(len(o.data.vertices) * 3, np.float32)
                o.data.vertices.foreach_get("co", co)
                co = co.reshape(-1, 3)
                M = np.array(o.matrix_world)
                pts.append(co @ M[:3, :3].T + M[:3, 3])
                if arms:
                    for v in o.data.vertices:
                        ws = [g.weight for g in v.groups if g.weight > 1e-4]
                        infl_max = max(infl_max, len(ws))
                        unweighted += abs(sum(ws) - 1.0) > 0.02
            pts = np.concatenate(pts)
            size = (pts.max(0) - pts.min(0)) * 100.0
            line.update(tris=sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in meshes),
                        verts=sum(len(o.data.vertices) for o in meshes),
                        uv_maps=sorted({u.name for o in meshes for u in o.data.uv_layers}),
                        materials=sorted({m.name for o in meshes for m in o.data.materials if m}),
                        size_cm=[round(float(x), 1) for x in size], collision=ucx)
            if arms:
                line.update(max_influences=infl_max, badly_weighted_verts=int(unweighted),
                            root=[b.name for b in arms[0].data.bones if b.parent is None])
        if arms and arms[0].animation_data and arms[0].animation_data.action:
            a = arms[0].animation_data.action
            line.update(action=a.name, frames=int(a.frame_range[1] - a.frame_range[0] + 1), curves=len(a.fcurves))
        report.append(line)
        log(json.dumps(line))
    with open(os.path.join(out, "validation.json"), "w") as fp_:
        json.dump(report, fp_, indent=1)


FP_CAM = np.array([[-1.0, 0, 0, 0], [0, 0, 1.0, 0], [0, 1.0, 0, 0], [0, 0, 0, 1.0]])   # FP space -> camera local


def fp_scene_objects():
    """In fp_anim.blend / FP_Arms.blend: textured preview materials on the arms and the hand-held props."""
    arms = bpy.data.objects["SK_FP_Arms"]
    arms.data.materials.clear()
    arms.data.materials.append(prop_preview_mat("LD_FP_Arms", "FP_Arms", emissive=False, sss=True))
    for o in bpy.data.objects:
        if o.name in ("FP_Arms_hi",) or o.name.endswith("_wire"):
            o.hide_render = True
    return arms, bpy.data.objects["SK_FP_HX7"], bpy.data.objects["SK_FP_Flashlight"], bpy.data.objects["Armature"]


def torch_light(arm, power=1.6e5, spot=52.0):
    import math as m_
    li = bpy.data.lights.new("Torch", "SPOT")
    li.energy = power
    li.spot_size = m_.radians(spot)
    li.spot_blend = 0.65
    li.shadow_soft_size = 0.6
    li.color = (1.0, 0.93, 0.82)
    ob = bpy.data.objects.new("Torch", li)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = arm
    ob.parent_type = "BONE"
    ob.parent_bone = "prop_r_beam"
    ob.location = (0, -3.6, 0)
    ob.rotation_euler = (m_.radians(90), 0, 0)
    return ob


def set_frame(arm, action, frame):
    arm.animation_data.action = bpy.data.actions[action]
    bpy.context.scene.frame_set(int(frame))
    bpy.context.view_layer.update()


def turntable_shots(ob, center, dist, views, prefix, wire=None, lens=60.0):
    outs, labels = [], []
    for label, az, el in views:
        a, e = math.radians(az), math.radians(el)
        c = np.asarray(center, float)
        loc = c + np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)]) * dist
        cam = U.camera("cam_tt", tuple(loc), tuple(c), lens=lens)
        cam.data.clip_start = 0.5
        p_ = os.path.join(WORK, "%s_%s.png" % (prefix, label.replace(" ", "_")))
        U.render(p_, cam)
        bpy.data.objects.remove(cam, do_unlink=True)
        outs.append(p_)
        labels.append(label)
    return outs, labels


def stage_sheets(which="props,arms,anims"):
    """QC renders: textured props from four sides + topology, the arms holding them, every clip from the eye."""
    which = which.split(",")
    if "props" in which:
        bpy.ops.wm.open_mainfile(filepath=os.path.join(WORK, "props.blend"))
        sc = bpy.context.scene
        hx, fl = bpy.data.objects["SK_HX7"], bpy.data.objects["SM_Flashlight"]
        fl.location = (0, 0, 0)
        U.eevee((1000, 1000), samples=64, bloom=True)
        sc.eevee.bloom_intensity = 0.02
        sc.view_settings.exposure = -0.2
        outs, labels = [], []
        for ob, center, dist in ((hx, (0, 0, 11.0), 40.0), (fl, (0, 14.0, 0), 40.0)):
            for o in sc.objects:
                o.hide_render = o is not ob
            U.studio(tuple(center), radius=70.0, key=0.5)
            o_, l_ = turntable_shots(ob, center, dist, [("front 3-4", -35, 18), ("back 3-4", 145, 22), ("side", 90, 8),
                                                        ("top", -20, 62)], "prop_" + ob.name)
            outs += o_
            labels += [ob.name + " " + x for x in l_]
            w = L.wire_overlay(ob, thickness=0.035)
            keep = list(ob.data.materials)
            ob.data.materials.clear()
            ob.data.materials.append(U.principled("Clay", (0.62, 0.6, 0.58), rough=0.6))
            o_, l_ = turntable_shots(ob, center, dist, [("wire", -35, 18)], "prop_" + ob.name)
            outs += o_
            labels += [ob.name + " wireframe"]
            bpy.data.objects.remove(w, do_unlink=True)
            ob.data.materials.clear()
            for m in keep:
                ob.data.materials.append(m)
            for o in list(sc.objects):
                if o.type == "LIGHT":
                    bpy.data.objects.remove(o, do_unlink=True)
        U.contact_sheet(outs, os.path.join(WORK, "sheet_fp_props.jpg"), 5, thumb=(640, 640), labels=labels)
    if "arms" in which or "anims" in which:
        bpy.ops.wm.open_mainfile(filepath=os.path.join(WORK, "fp_anim.blend"))
        sc = bpy.context.scene
        arms, hx, fl, arm = fp_scene_objects()
        U.eevee((1280, 720), samples=48, bloom=True)
        sc.eevee.bloom_intensity = 0.02
        sc.view_settings.exposure = 0.0
        sc.world = sc.world or bpy.data.worlds.new("W")
        sc.world.use_nodes = True
        sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.035, 0.037, 0.042, 1)
        U.area_light("key", (55, 25, 55), (0, -40, -20), 3.2e5, size=90.0, color=(0.92, 0.95, 1.0))
        U.area_light("fill", (-60, 30, 20), (0, -40, -20), 1.1e5, size=120.0, color=(0.8, 0.85, 1.0))
        U.area_light("rim", (-70, -110, 10), (0, -40, -20), 2.0e5, size=70.0, color=(1.0, 0.8, 0.65))
        U.floor(-150.0, color=(0.05, 0.05, 0.052))
        torch_light(arm, power=6.0e4)
        sc.view_settings.exposure = 0.4
        eye = U.camera("cam_eye", (0, 0, 0), (0, -100, 0), lens=18.0)
        eye.data.clip_start = 1.0
        if "arms" in which:
            outs, labels = [], []
            shots = [("A_FP_Idle", 0, "eye", "player view, idle"), ("A_FP_Radio_Tune", 0, "eye", "player view, radio raised"),
                     ("A_FP_Idle", 0, ((62, -20, 2), (4, -46, -24), 32.0), "outside, left"),
                     ("A_FP_Idle", 0, ((-62, -25, 0), (-8, -50, -22), 32.0), "outside, right"),
                     ("A_FP_Radio_Tune", 0, ((34, -78, 2), (6, -38, -10), 42.0), "radio hand, front"),
                     ("A_FP_Idle", 0, ((-38, -88, -8), (-10, -54, -21), 42.0), "torch hand, front")]
            for act, fr, cam_, label in shots:
                set_frame(arm, act, fr)
                if cam_ == "eye":
                    cam = eye
                else:
                    cam = U.camera("cam_out", cam_[0], cam_[1], lens=cam_[2])
                    cam.data.clip_start = 0.5
                p_ = os.path.join(WORK, "fp_%s.png" % label.replace(", ", "_").replace(" ", "_"))
                U.render(p_, cam)
                if cam is not eye:
                    bpy.data.objects.remove(cam, do_unlink=True)
                outs.append(p_)
                labels.append(label)
            U.contact_sheet(outs, os.path.join(WORK, "sheet_fp_arms.jpg"), 3, thumb=(800, 450), labels=labels)
        if "anims" in which:
            U.eevee((640, 360), samples=24, bloom=True)
            outs, labels = [], []
            for clip, (nf, loop) in FP_CLIPS.items():
                for k in range(4):
                    fr = round(k * (nf - 1) / 3)
                    set_frame(arm, "A_FP_" + clip, fr)
                    p_ = os.path.join(WORK, "anim_%s_%02d.png" % (clip, fr))
                    U.render(p_, eye)
                    outs.append(p_)
                    labels.append("%s  f%d" % (clip, fr))
            U.contact_sheet(outs, os.path.join(WORK, "sheet_fp_anims.jpg"), 4, thumb=(480, 270), labels=labels)
            # one video of the whole set, from the eye
            sc.render.image_settings.file_format = "FFMPEG"
            sc.render.ffmpeg.format = "MPEG4"
            sc.render.ffmpeg.codec = "H264"
            sc.render.ffmpeg.constant_rate_factor = "HIGH"
            sc.render.fps = 30
            nla_clips = list(FP_CLIPS.items())
            frames = []
            for clip, (nf, loop) in nla_clips:
                reps = 2 if loop and nf <= 30 else 1
                frames += [(clip, f % nf) for f in range(nf * reps)]
            tmp = os.path.join(WORK, "anim_frames")
            os.makedirs(tmp, exist_ok=True)
            sc.render.image_settings.file_format = "PNG"
            paths = []
            for i, (clip, fr) in enumerate(frames):
                set_frame(arm, "A_FP_" + clip, fr)
                p_ = os.path.join(tmp, "f%04d.png" % i)
                U.render(p_, eye)
                paths.append((p_, clip))
            _video(paths, os.path.join(WORK, "fp_anims.mp4"))


def _video(paths, out):
    """Label the frames and encode them (ffmpeg if present, else Blender's sequencer)."""
    from PIL import Image, ImageDraw
    import shutil
    import subprocess
    for p_, clip in paths:
        im = Image.open(p_).convert("RGB")
        ImageDraw.Draw(im).text((12, 10), "A_FP_" + clip, fill=(230, 230, 230))
        im.save(p_)
    if shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i",
                        os.path.join(os.path.dirname(paths[0][0]), "f%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-crf", "20", out], check=True)
    else:
        sc = bpy.context.scene
        se = sc.sequence_editor_create()
        st = se.sequences.new_image("frames", paths[0][0], 1, 1)
        for p_, _ in paths[1:]:
            st.elements.append(os.path.basename(p_))
        sc.frame_start, sc.frame_end = 1, len(paths)
        sc.render.image_settings.file_format = "FFMPEG"
        sc.render.ffmpeg.format = "MPEG4"
        sc.render.ffmpeg.codec = "H264"
        sc.render.filepath = out
        bpy.ops.render.render(animation=True)
    log("video", out)


def stage_fpview(views="corridor,room"):
    """The first-person rig in the assembled kit scene, seen from the player's eye with the torch lit."""
    kit_blend = os.path.join(ROOT, "unreal", "DeadFrequency", "SourceArt", "Environment", "Kit", "Kit_Assembly.blend")
    bpy.ops.wm.open_mainfile(filepath=kit_blend)
    sc = bpy.context.scene
    with bpy.data.libraries.load(os.path.join(WORK, "fp_anim.blend"), link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n in ("Armature", "SK_FP_Arms", "SK_FP_HX7", "SK_FP_Flashlight")]
        dst.actions = [n for n in src.actions if n.startswith("A_FP_")]
    for o in dst.objects:
        sc.collection.objects.link(o)
    arms, hx, fl, arm = fp_scene_objects()
    for o in (arms, hx, fl):
        o.modifiers["Armature"].object = arm
    torch_light(arm)
    shots = {"corridor": ((1180.0, -20.0, 162.0), (700.0, -10.0, 150.0), "A_FP_Idle", 0),
             "room": ((600.0, 240.0, 162.0), (700.0, 700.0, 128.0), "A_FP_Radio_Tune", 0)}
    outs = []
    for name in views.split(","):
        loc, tgt, act, fr = shots[name]
        cam = U.camera("cam_fp_" + name, loc, tgt, lens=18.0, clip_end=20000.0)
        cam.data.clip_start = 1.0
        from mathutils import Matrix
        arm.parent = cam
        arm.matrix_parent_inverse = Matrix.Identity(4)
        arm.matrix_basis = Matrix(FP_CAM.tolist())
        set_frame(arm, act, fr)
        p_ = os.path.join(WORK, "fpview_%s.png" % name)
        t = time.time()
        U.render(p_, cam)
        outs.append(p_)
        log("fpview %s (%.0fs)" % (name, time.time() - t))
    U.contact_sheet(outs, os.path.join(WORK, "sheet_fpview.jpg"), 1, thumb=(1920, 1080), labels=views.split(","))


def stage_preview(src="hi"):
    """Clay views of the arms: the player's own view and two outside views."""
    U.reset_scene()
    if src == "hi":
        d = np.load(os.path.join(WORK, "arms_hi.npz"))
        ob = U.mesh_from_numpy("arms", d["verts"], d["faces"])
        U.shade_smooth(ob)
    else:
        bpy.ops.wm.open_mainfile(filepath=os.path.join(WORK, "arms_uv.blend"))
        ob = bpy.data.objects["SK_FP_Arms"]
        bpy.data.objects["FP_Arms_hi"].hide_render = True
    ob.data.materials.clear()
    ob.data.materials.append(U.principled("Clay", (0.6, 0.58, 0.56), rough=0.6))
    if src != "hi":
        L.wire_overlay(ob, thickness=0.02)
    U.studio((0, -40, -30), radius=150.0, key=0.25)
    U.eevee((1280, 720), samples=32)
    outs = []
    J = {k: np.asarray(v) for k, v in json.load(open(os.path.join(WORK, "arms_joints.json"))).items()}
    hl = J["hand_l"] + J["hand_axes_l"][0] * 8.0
    hr = J["hand_r"] + J["hand_axes_r"][0] * 8.0
    for name, loc, tgt, lens in (("player_view", (0, 0, 0), (0, -60, -22), 18.0),
                                 ("left_side", (75, -30, -10), (2, -38, -30), 35.0),
                                 ("above", (0, -20, 60), (0, -40, -30), 30.0),
                                 ("hand_l_back", tuple(hl + np.array([14.0, 18.0, 16.0])), tuple(hl), 50.0),
                                 ("hand_l_palm", tuple(hl + np.array([-20.0, -10.0, -10.0])), tuple(hl), 50.0),
                                 ("hand_r_back", tuple(hr + np.array([-14.0, 18.0, 16.0])), tuple(hr), 50.0)):
        cam = U.camera("cam_" + name, loc, tgt, lens=lens)
        cam.data.clip_start = 0.5
        p = os.path.join(WORK, "prev_%s_%s.png" % (src, name))
        U.render(p, cam)
        outs.append(p)
    U.contact_sheet(outs, os.path.join(WORK, "sheet_arms_%s.jpg" % src), 3, thumb=(800, 450),
                    labels=["player view", "left side", "above", "left hand, back", "left hand, palm", "right hand, back"])


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    globals()["stage_" + (argv[0] if argv else "arms")](*argv[1:])
