"""Hard-surface toolkit for the modular environment kit (Blender, centimetres, Z up).

Pieces are built from bevelled primitives in bmesh, get world-scale box/cylinder UVs in channel 0 (tiling CC0
materials), a unique non-overlapping channel 1 (masks; usable as a lightmap channel), a vertex-colour wear mask
(R convex edges, G cavities/AO, B height from the floor) for Unreal material blending, simple convex UCX_
collision, and weighted normals so bevels read cleanly. Conventions: pivots on the 100 cm grid (walls: bottom-left
corner, inner face on Y=0, wall body toward +Y; props: base centre), +X is a piece's length.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

# ------------------------------------------------------------------------------------------------ geometry


def bm_box(bm, size, center=(0, 0, 0), bevel=0.0, seg=2, mat=0, rot=None):
    """Bevelled box into bmesh `bm`. size = (x, y, z) cm. Returns the box's live vertices."""
    before = set(bm.verts)
    r = bmesh.ops.create_cube(bm, size=1.0)
    vs = r["verts"]
    bmesh.ops.scale(bm, vec=Vector(size), verts=vs)
    if rot is not None:
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=rot, verts=vs)
    bmesh.ops.translate(bm, vec=Vector(center), verts=vs)
    faces = {f for v in vs for f in v.link_faces}
    for f in faces:
        f.material_index = mat
    if bevel > 0:
        edges = list({e for v in vs for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=seg, profile=0.5, affect="EDGES", clamp_overlap=True)
        vs = [v for v in bm.verts if v not in before]
    return vs


def bm_cyl(bm, r, h, center=(0, 0, 0), axis=(0, 0, 1), seg=24, bevel=0.0, mat=0, r2=None, caps=True):
    """Cylinder (or cone with r2) along `axis`, centred at `center`. Returns the live vertices."""
    before = set(bm.verts)
    res = bmesh.ops.create_cone(bm, cap_ends=caps, cap_tris=False, segments=seg, radius1=r,
                                radius2=r if r2 is None else r2, depth=h)
    vs = res["verts"]
    q = Vector((0, 0, 1)).rotation_difference(Vector(axis).normalized())
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=q.to_matrix(), verts=vs)
    bmesh.ops.translate(bm, vec=Vector(center), verts=vs)
    for f in {f for v in vs for f in v.link_faces}:
        f.material_index = mat
    if bevel > 0 and caps:
        rim = [e for e in {e for v in vs for e in v.link_edges} if len(e.link_faces) == 2 and
               abs(e.link_faces[0].normal.dot(e.link_faces[1].normal)) < 0.5]
        if rim:
            bmesh.ops.bevel(bm, geom=rim, offset=bevel, segments=2, profile=0.5, affect="EDGES", clamp_overlap=True)
            vs = [v for v in bm.verts if v not in before]
    return vs


def ring_sweep(bm, path, radius, seg=16, mat=0, caps=True):
    """Tube along a polyline (parallel-transport frames), optional flat caps. radius: float or per-point list."""
    path = [Vector(p) for p in path]
    n = len(path)
    rad = radius if isinstance(radius, (list, tuple, np.ndarray)) else [radius] * n
    rings = []
    prev = None
    for i, p in enumerate(path):
        t = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
        if prev is None:
            a = t.cross(Vector((0, 0, 1)))
            if a.length < 1e-3:
                a = t.cross(Vector((1, 0, 0)))
        else:
            a = prev - t * prev.dot(t)
        a.normalize()
        b = t.cross(a)
        prev = a
        ring = []
        for k in range(seg):
            ang = 2 * math.pi * k / seg
            ring.append(bm.verts.new(p + (a * math.cos(ang) + b * math.sin(ang)) * rad[i]))
        rings.append(ring)
    faces = []
    for i in range(n - 1):
        for k in range(seg):
            f = bm.faces.new((rings[i][k], rings[i][(k + 1) % seg], rings[i + 1][(k + 1) % seg], rings[i + 1][k]))
            f.material_index = mat
            faces.append(f)
    if caps:
        for ring, rev in ((rings[0], True), (rings[-1], False)):
            f = bm.faces.new(list(reversed(ring)) if rev else ring)
            f.material_index = mat
    return rings


def fillet_path(points, bend, steps=8):
    """Polyline with every inner corner replaced by an arc of radius `bend` (pipe bends)."""
    P = [np.asarray(p, float) for p in points]
    out = [P[0]]
    for i in range(1, len(P) - 1):
        a, b, c = P[i - 1], P[i], P[i + 1]
        d1 = (a - b) / np.linalg.norm(a - b)
        d2 = (c - b) / np.linalg.norm(c - b)
        ang = math.acos(np.clip(np.dot(d1, d2), -1, 1))
        if ang > math.pi - 1e-3:
            out.append(b)
            continue
        t = bend / math.tan(ang / 2)
        p1, p2 = b + d1 * t, b + d2 * t
        bis = (d1 + d2) / np.linalg.norm(d1 + d2)
        cen = b + bis * (bend / math.sin(ang / 2))
        v1, v2 = p1 - cen, p2 - cen
        for s in range(steps + 1):
            f = s / steps
            ang_t = math.acos(np.clip(np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2)), -1, 1))
            # slerp between v1 and v2 around the centre
            if ang_t < 1e-6:
                v = v1
            else:
                v = (math.sin((1 - f) * ang_t) * v1 + math.sin(f * ang_t) * v2) / math.sin(ang_t)
            out.append(cen + v)
    out.append(P[-1])
    # drop near-duplicates
    clean = [out[0]]
    for p in out[1:]:
        if np.linalg.norm(p - clean[-1]) > 0.05:
            clean.append(p)
    return clean


def bm_bolt(bm, center, axis, r=0.9, h=0.7, mat=0):
    """Hex bolt head."""
    return bm_cyl(bm, r, h, center, axis, seg=6, mat=mat)


def to_object(name, bm, mats, coll=None, smooth=True, weighted=True):
    me = bpy.data.meshes.new(name)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    for m in mats:
        me.materials.append(m)
    if smooth:
        me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
    if weighted:
        mod = ob.modifiers.new("wn", "WEIGHTED_NORMAL")
        mod.keep_sharp = True
        mod.weight = 50
        me.use_auto_smooth = True if hasattr(me, "use_auto_smooth") else None
        if hasattr(me, "auto_smooth_angle"):
            me.auto_smooth_angle = math.radians(35)
        bpy.context.view_layer.objects.active = ob
        ob.select_set(True)
        bpy.ops.object.modifier_apply(modifier="wn")
        ob.select_set(False)
    return ob


# ------------------------------------------------------------------------------------------------ UVs and masks


def uv_box(ob, cm_per_uv=200.0, layer="UVMap"):
    """World-scale box projection: each face takes the plane of its dominant normal axis (1 UV = cm_per_uv)."""
    me = ob.data
    if layer not in me.uv_layers:
        me.uv_layers.new(name=layer)
    uvl = me.uv_layers[layer]
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    nrm = np.empty(len(me.polygons) * 3, np.float32)
    me.polygons.foreach_get("normal", nrm)
    nrm = nrm.reshape(-1, 3)
    tot = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("loop_total", tot)
    lv = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", lv)
    lf = np.repeat(np.arange(len(me.polygons)), tot)
    n = nrm[lf]
    p = co[lv]
    ax = np.abs(n).argmax(axis=1)
    sgn = np.sign(n[np.arange(len(n)), ax])
    u = np.where(ax == 0, -sgn * p[:, 1], np.where(ax == 1, sgn * p[:, 0], p[:, 0]))
    v = np.where(ax == 2, sgn * p[:, 1], p[:, 2])
    uv = np.stack([u, v], axis=1) / cm_per_uv
    uvl.data.foreach_set("uv", uv.astype(np.float32).reshape(-1))
    me.uv_layers.active = me.uv_layers[0]


def uv_unique(ob, layer="UV1", margin=0.01):
    """Second UV channel: non-overlapping islands (masks; lightmap-safe)."""
    me = ob.data
    if layer not in me.uv_layers:
        me.uv_layers.new(name=layer)
    me.uv_layers.active = me.uv_layers[layer]
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=margin)
    bpy.ops.object.mode_set(mode="OBJECT")
    me.uv_layers.active = me.uv_layers[0]
    me.uv_layers[0].active_render = True


def wear_mask(ob, floor_z=0.0, height=320.0):
    """Vertex colour (corner domain): R convex-edge wear, G cavity (concave edges), B height from the floor."""
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    conv = np.zeros(len(bm.verts))
    cav = np.zeros(len(bm.verts))
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        a = e.calc_face_angle_signed(0.0)
        for v in e.verts:
            if a > 0:
                conv[v.index] = max(conv[v.index], a)
            else:
                cav[v.index] = max(cav[v.index], -a)
    zs = np.array([v.co.z for v in bm.verts])
    bm.free()
    R = np.clip((conv - 0.25) / 0.9, 0, 1)
    G = np.clip((cav - 0.25) / 0.9, 0, 1)
    B = np.clip(1.0 - (zs - floor_z) / max(height, 1.0), 0, 1)
    col = me.color_attributes.get("Wear") or me.color_attributes.new("Wear", "BYTE_COLOR", "CORNER")
    lv = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", lv)
    rgba = np.stack([R[lv], G[lv], B[lv], np.ones(len(lv))], axis=1).astype(np.float32)
    col.data.foreach_set("color", rgba.reshape(-1))


def ucx(name, boxes, coll=None):
    """Convex collision boxes for Unreal: UCX_<mesh>_NN. boxes: list of (size, center[, rot matrix])."""
    out = []
    for i, b in enumerate(boxes):
        bm = bmesh.new()
        bm_box(bm, b[0], b[1], rot=b[2] if len(b) > 2 else None)
        me = bpy.data.meshes.new("UCX_%s_%02d" % (name, i))
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new(me.name, me)
        (coll or bpy.context.scene.collection).objects.link(o)
        o.display_type = "WIRE"
        o.hide_render = True
        out.append(o)
    return out


# ------------------------------------------------------------------------------------------------ materials


def tex_mat(name, folder, aid, res, tint=None, rough_mult=1.0, cm_per_uv=None):
    """Blender preview material from a Poly Haven set (diff / nor_dx / arm). The UV scale lives in the mesh."""
    import os
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    L = nt.links.new
    base = os.path.join(folder, aid, "%s_%%s_%s" % (aid, res))

    def img(kind, ext, noncolor):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(base % kind + "." + ext, check_existing=True)
        if noncolor:
            n.image.colorspace_settings.name = "Non-Color"
        return n
    d = img("diff", "jpg", False)
    if tint is not None:
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        mix.inputs[7].default_value = (*tint, 1.0)
        L(d.outputs["Color"], mix.inputs[6])
        L(mix.outputs[2], b.inputs["Base Color"])
    else:
        L(d.outputs["Color"], b.inputs["Base Color"])
    arm = img("arm", "jpg", True)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    L(arm.outputs["Color"], sep.inputs["Color"])
    rm = nt.nodes.new("ShaderNodeMath")
    rm.operation = "MULTIPLY"
    rm.inputs[1].default_value = rough_mult
    L(sep.outputs["Green"], rm.inputs[0])
    L(rm.outputs[0], b.inputs["Roughness"])
    L(sep.outputs["Blue"], b.inputs["Metallic"])
    n = img("nor_dx", "png", True)
    # DirectX -> OpenGL for Blender: flip green
    sn = nt.nodes.new("ShaderNodeSeparateColor")
    L(n.outputs["Color"], sn.inputs["Color"])
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    L(sn.outputs["Green"], inv.inputs[1])
    cc = nt.nodes.new("ShaderNodeCombineColor")
    L(sn.outputs["Red"], cc.inputs["Red"])
    L(inv.outputs[0], cc.inputs["Green"])
    L(sn.outputs["Blue"], cc.inputs["Blue"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    L(cc.outputs["Color"], nm.inputs["Color"])
    L(nm.outputs["Normal"], b.inputs["Normal"])
    m["df_source"] = aid
    return m


def flat_mat(name, color, rough=0.5, metal=0.0, emit=None, emit_strength=0.0, alpha=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_strength
    if alpha is not None:
        b.inputs["Alpha"].default_value = alpha
        m.blend_method = "BLEND"
    return m


# ------------------------------------------------------------------------------------------------ export


def export_fbx(path, objs):
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in objs:
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"MESH"}, apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_NONE", global_scale=1.0, axis_forward="-Z", axis_up="Y",
                             use_mesh_modifiers=True, mesh_smooth_type="FACE", use_tspace=True, use_custom_props=False,
                             path_mode="STRIP", embed_textures=False, bake_anim=False)
