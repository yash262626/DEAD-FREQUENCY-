"""Builds the DEAD FREQUENCY vertical slice inside the Unreal Editor (Python Editor Script Plugin).

Run by BUILD_SLICE.bat (UnrealEditor.exe DeadFrequency.uproject -ExecutePythonScript=<this file>), or from the
editor: Tools > Execute Python Script. Safe to run again: every asset is re-imported or re-created.

1. Imports SourceArt into /Game/DeadFrequency: the Listener (mesh, LOD1-3, eight clips), the first-person arms,
   HX-7 and flashlight (one shared skeleton, eight clips), the 36 kit meshes with their UCX collision, and every
   texture with the right compression and colour space.
2. Creates master materials (PBR, skin with subsurface, flat, glass) and one instance per material slot.
3. Assembles /Game/DeadFrequency/Maps/L_slice from Content/Data/Slice/slice_layout.json: pieces, lights, fog,
   post process, player start, the Listener, its patrol points, the two slice transmitters, navigation bounds.
4. Saves everything and writes Saved/DF_BuildSlice.log. With DF_QUIT=1 in the environment it closes the editor.

Coordinates: the layout is in Blender space (cm); Unreal space after the FBX axis conversion is (x, -y, z) and
yaws are negated.
"""
import json
import os
import struct
import traceback
import zlib

import unreal

PROJ = os.path.abspath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
SA = os.path.join(PROJ, "SourceArt")
GAME = "/Game/DeadFrequency"
LOG_PATH = os.path.join(PROJ, "Saved", "DF_BuildSlice.log")
LINES = []
PROBLEMS = []

asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary


def log(msg):
    unreal.log("[DF] " + msg)
    LINES.append(msg)


def problem(msg):
    unreal.log_warning("[DF] " + msg)
    LINES.append("PROBLEM: " + msg)
    PROBLEMS.append(msg)


def write_log():
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(LINES) + "\n")
        f.write("\n%d problem(s)\n" % len(PROBLEMS))


def step(name):
    """Decorator: run a build step, log its outcome, keep going on failure."""
    def wrap(fn):
        def run(*a, **k):
            log("== " + name)
            try:
                return fn(*a, **k)
            except Exception:
                problem("%s failed:\n%s" % (name, traceback.format_exc()))
                return None
        return run
    return wrap


# ------------------------------------------------------------------------------------------------ import helpers


def use_legacy_fbx():
    """The importer options below are FBX-importer options; make sure FBX goes through it, not Interchange."""
    for cmd in ("Interchange.FeatureFlags.Import.FBX 0", "Interchange.FeatureFlags.Import.FBX.ToLevel 0"):
        unreal.SystemLibrary.execute_console_command(None, cmd)


def run_task(filename, dest, options=None, name=None):
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", filename)
    task.set_editor_property("destination_path", dest)
    if name:
        task.set_editor_property("destination_name", name)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", False)
    if options is not None:
        task.set_editor_property("options", options)
    asset_tools.import_asset_tasks([task])
    paths = list(task.get_editor_property("imported_object_paths") or [])
    if not paths:
        problem("nothing imported from " + filename)
    return paths


def first_of(paths, cls):
    for p in paths:
        a = eal.load_asset(p)
        if a and isinstance(a, cls):
            return a
    return None


def png_bytes(w, h, rgb):
    """Tiny solid-colour PNG (default textures for material parameters)."""
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


TEX_KIND = {}          # texture asset path -> kind, for the material builder


def import_texture(path, dest, kind):
    """kind: color (sRGB), normal (DirectX normal map), mask (linear RGB, ORM/ARM), gray (linear single channel)."""
    paths = run_task(path, dest)
    tex = first_of(paths, unreal.Texture2D)
    if not tex:
        return None
    if kind == "normal":
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("flip_green_channel", False)          # maps are DirectX already
    elif kind == "mask":
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        tex.set_editor_property("srgb", False)
    elif kind == "gray":
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_GRAYSCALE)
        tex.set_editor_property("srgb", False)
    else:
        tex.set_editor_property("srgb", True)
    eal.save_loaded_asset(tex)
    return tex


def static_options(nanite=True):
    ui = unreal.FbxImportUI()
    ui.set_editor_property("import_mesh", True)
    ui.set_editor_property("import_as_skeletal", False)
    ui.set_editor_property("import_materials", False)
    ui.set_editor_property("import_textures", False)
    ui.set_editor_property("import_animations", False)
    ui.set_editor_property("automated_import_should_detect_type", False)
    ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_STATIC_MESH)
    d = ui.get_editor_property("static_mesh_import_data")
    d.set_editor_property("combine_meshes", True)
    d.set_editor_property("auto_generate_collision", False)
    d.set_editor_property("normal_import_method", unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)
    d.set_editor_property("generate_lightmap_u_vs", False)
    d.set_editor_property("vertex_color_import_option", unreal.VertexColorImportOption.REPLACE)
    d.set_editor_property("convert_scene", True)
    try:
        d.set_editor_property("build_nanite", nanite)
    except Exception:
        pass
    return ui


def skeletal_options(skeleton=None, physics=True):
    ui = unreal.FbxImportUI()
    ui.set_editor_property("import_mesh", True)
    ui.set_editor_property("import_as_skeletal", True)
    ui.set_editor_property("import_materials", False)
    ui.set_editor_property("import_textures", False)
    ui.set_editor_property("import_animations", False)
    ui.set_editor_property("automated_import_should_detect_type", False)
    ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_SKELETAL_MESH)
    ui.set_editor_property("create_physics_asset", physics)
    if skeleton:
        ui.set_editor_property("skeleton", skeleton)
    d = ui.get_editor_property("skeletal_mesh_import_data")
    d.set_editor_property("normal_import_method", unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS_AND_TANGENTS)
    d.set_editor_property("import_morph_targets", False)
    d.set_editor_property("convert_scene", True)
    return ui


def anim_options(skeleton):
    ui = unreal.FbxImportUI()
    ui.set_editor_property("import_mesh", False)
    ui.set_editor_property("import_as_skeletal", True)
    ui.set_editor_property("import_animations", True)
    ui.set_editor_property("import_materials", False)
    ui.set_editor_property("import_textures", False)
    ui.set_editor_property("automated_import_should_detect_type", False)
    ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_ANIMATION)
    ui.set_editor_property("skeleton", skeleton)
    a = ui.get_editor_property("anim_sequence_import_data")
    a.set_editor_property("animation_length", unreal.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
    a.set_editor_property("import_bone_tracks", True)
    a.set_editor_property("convert_scene", True)
    return ui


def import_anim(fbx, dest, skeleton, name):
    paths = run_task(fbx, dest, anim_options(skeleton))
    anim = first_of(paths, unreal.AnimSequence)
    if not anim:
        problem("no animation in " + fbx)
        return None
    want = dest + "/" + name
    have = anim.get_path_name().split(".")[0]
    if have != want:
        if eal.does_asset_exist(want):
            eal.delete_asset(want)
        eal.rename_asset(have, want)
        anim = eal.load_asset(want)
    eal.save_loaded_asset(anim)
    return anim


# ------------------------------------------------------------------------------------------------ materials

DEFAULTS = {}


@step("default textures")
def make_defaults():
    tmp = os.path.join(PROJ, "Saved", "DFDefaults")
    os.makedirs(tmp, exist_ok=True)
    for name, rgb, kind in (("T_DF_Black", (0, 0, 0), "color"), ("T_DF_White", (255, 255, 255), "color"),
                            ("T_DF_FlatNormal", (128, 128, 255), "normal"), ("T_DF_MaskDefault", (255, 128, 0), "mask"),
                            ("T_DF_GrayZero", (0, 0, 0), "gray")):
        p = os.path.join(tmp, name + ".png")
        with open(p, "wb") as f:
            f.write(png_bytes(4, 4, rgb))
        DEFAULTS[name] = import_texture(p, GAME + "/Textures/Defaults", kind)


def expr(mat, cls, x, y):
    return mel.create_material_expression(mat, cls, x, y)


def tex_param(mat, name, sampler, default, x, y):
    e = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
    e.set_editor_property("parameter_name", name)
    e.set_editor_property("sampler_type", sampler)
    e.set_editor_property("texture", default)
    return e


def scalar_param(mat, name, value, x, y):
    e = expr(mat, unreal.MaterialExpressionScalarParameter, x, y)
    e.set_editor_property("parameter_name", name)
    e.set_editor_property("default_value", value)
    return e


def vector_param(mat, name, rgba, x, y):
    e = expr(mat, unreal.MaterialExpressionVectorParameter, x, y)
    e.set_editor_property("parameter_name", name)
    e.set_editor_property("default_value", unreal.LinearColor(*rgba))
    return e


def new_material(name, folder):
    path = folder + "/" + name
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    return asset_tools.create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())


def build_pbr(name, skin=False):
    """Textured PBR: BC * Tint (with optional desaturation), N, ORM (AO, roughness * RoughnessMult, metal),
    emissive E * EmissiveStrength; skin variant: Subsurface Profile shading, SSS map as subsurface strength."""
    folder = GAME + "/Materials"
    m = new_material(name, folder)
    S = unreal.MaterialSamplerType
    bc = tex_param(m, "BaseColor", S.SAMPLERTYPE_COLOR, DEFAULTS["T_DF_White"], -1200, -400)
    desat = expr(m, unreal.MaterialExpressionDesaturation, -900, -400)
    mel.connect_material_expressions(bc, "RGB", desat, "")
    mel.connect_material_expressions(scalar_param(m, "Desaturate", 0.0, -1100, -250), "", desat, "Fraction")
    tint = vector_param(m, "Tint", (1, 1, 1, 1), -900, -250)
    mul = expr(m, unreal.MaterialExpressionMultiply, -650, -350)
    mel.connect_material_expressions(desat, "", mul, "A")
    mel.connect_material_expressions(tint, "", mul, "B")
    mel.connect_material_property(mul, "", unreal.MaterialProperty.MP_BASE_COLOR)
    n = tex_param(m, "Normal", S.SAMPLERTYPE_NORMAL, DEFAULTS["T_DF_FlatNormal"], -1200, -50)
    mel.connect_material_property(n, "RGB", unreal.MaterialProperty.MP_NORMAL)
    orm = tex_param(m, "ORM", S.SAMPLERTYPE_MASKS, DEFAULTS["T_DF_MaskDefault"], -1200, 250)
    mel.connect_material_property(orm, "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    rmul = expr(m, unreal.MaterialExpressionMultiply, -650, 250)
    mel.connect_material_expressions(orm, "G", rmul, "A")
    mel.connect_material_expressions(scalar_param(m, "RoughnessMult", 1.0, -900, 350), "", rmul, "B")
    mel.connect_material_property(rmul, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(orm, "B", unreal.MaterialProperty.MP_METALLIC)
    em = tex_param(m, "Emissive", S.SAMPLERTYPE_COLOR, DEFAULTS["T_DF_Black"], -1200, 600)
    emul = expr(m, unreal.MaterialExpressionMultiply, -650, 600)
    mel.connect_material_expressions(em, "RGB", emul, "A")
    mel.connect_material_expressions(scalar_param(m, "EmissiveStrength", 0.0, -900, 700), "", emul, "B")
    mel.connect_material_property(emul, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    if skin:
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SUBSURFACE_PROFILE)
        sss = tex_param(m, "SSS", S.SAMPLERTYPE_GRAYSCALE, DEFAULTS["T_DF_GrayZero"], -1200, 950)
        mel.connect_material_property(sss, "R", unreal.MaterialProperty.MP_OPACITY)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


def build_flat():
    m = new_material("M_DF_Flat", GAME + "/Materials")
    mel.connect_material_property(vector_param(m, "Color", (0.5, 0.5, 0.5, 1), -600, -200), "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(scalar_param(m, "Roughness", 0.5, -600, 0), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(scalar_param(m, "Metallic", 0.0, -600, 100), "", unreal.MaterialProperty.MP_METALLIC)
    e = expr(m, unreal.MaterialExpressionMultiply, -300, 300)
    mel.connect_material_expressions(vector_param(m, "EmissiveColor", (0, 0, 0, 1), -600, 250), "", e, "A")
    mel.connect_material_expressions(scalar_param(m, "EmissiveStrength", 0.0, -600, 400), "", e, "B")
    mel.connect_material_property(e, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


def build_glass():
    m = new_material("M_DF_Glass", GAME + "/Materials")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    try:
        m.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE_FORWARD_SHADING)
    except Exception:
        pass
    mel.connect_material_property(vector_param(m, "Color", (0.03, 0.035, 0.035, 1), -600, -200), "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(scalar_param(m, "Opacity", 0.22, -600, 0), "", unreal.MaterialProperty.MP_OPACITY)
    mel.connect_material_property(scalar_param(m, "Roughness", 0.05, -600, 100), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.connect_material_property(scalar_param(m, "Specular", 0.6, -600, 200), "", unreal.MaterialProperty.MP_SPECULAR)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


def make_mi(name, parent, folder, tex=None, vec=None, sca=None):
    path = folder + "/" + name
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    mi = asset_tools.create_asset(name, folder, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, parent)
    for k, v in (tex or {}).items():
        if v:
            mel.set_material_instance_texture_parameter_value(mi, k, v)
    for k, v in (vec or {}).items():
        mel.set_material_instance_vector_parameter_value(mi, k, unreal.LinearColor(*(list(v) + [1.0])[:4]))
    for k, v in (sca or {}).items():
        mel.set_material_instance_scalar_parameter_value(mi, k, float(v))
    mel.update_material_instance(mi)
    eal.save_loaded_asset(mi)
    return mi


MASTER = {}


@step("master materials")
def make_masters():
    MASTER["pbr"] = build_pbr("M_DF_PBR")
    MASTER["skin"] = build_pbr("M_DF_Skin", skin=True)
    MASTER["flat"] = build_flat()
    MASTER["glass"] = build_glass()
    log("masters: " + ", ".join(sorted(MASTER)))


# ------------------------------------------------------------------------------------------------ kit

KIT_MI = {}


@step("kit textures and materials")
def kit_materials(layout):
    cc0 = os.path.join(SA, "Environment", "CC0", "Textures")
    folder = GAME + "/Environment/Materials"
    for name, spec in layout["materials"].items():
        kind = spec["kind"]
        if kind == "tex":
            sid, res = spec["set"], spec["res"]
            d = os.path.join(cc0, sid)
            dest = GAME + "/Environment/Textures/" + sid
            bc = import_texture(os.path.join(d, "%s_diff_%s.jpg" % (sid, res)), dest, "color")
            nm = import_texture(os.path.join(d, "%s_nor_dx_%s.png" % (sid, res)), dest, "normal")
            arm = import_texture(os.path.join(d, "%s_arm_%s.jpg" % (sid, res)), dest, "mask")
            sca = {"RoughnessMult": spec.get("rough_mult", 1.0), "Desaturate": spec.get("desaturate", 0.0)}
            vec = {"Tint": spec["tint"]} if spec.get("tint") else {}
            KIT_MI[name] = make_mi("MI" + name[1:], MASTER["pbr"], folder, {"BaseColor": bc, "Normal": nm, "ORM": arm}, vec, sca)
        elif kind == "flat" and spec.get("translucent"):
            KIT_MI[name] = make_mi("MI" + name[1:], MASTER["glass"], folder, vec={"Color": spec["color"]},
                                   sca={"Roughness": spec["rough"]})
        elif kind == "flat":
            KIT_MI[name] = make_mi("MI" + name[1:], MASTER["flat"], folder, vec={"Color": spec["color"]},
                                   sca={"Roughness": spec["rough"], "Metallic": spec["metal"]})
        elif kind == "emit":
            KIT_MI[name] = make_mi("MI" + name[1:], MASTER["flat"], folder,
                                   vec={"Color": spec["color"], "EmissiveColor": spec["emit"]},
                                   sca={"Roughness": 0.3, "EmissiveStrength": spec["strength"]})
        elif kind == "crt":
            KIT_MI[name] = make_mi("MI" + name[1:], MASTER["flat"], folder,
                                   vec={"Color": (0.01, 0.014, 0.012), "EmissiveColor": (0.09, 0.32, 0.16)},
                                   sca={"Roughness": 0.08, "EmissiveStrength": 1.5})
    log("kit material instances: %d" % len(KIT_MI))


def assign_static(mesh, mapping):
    mats = mesh.get_editor_property("static_materials")
    for i, sm in enumerate(mats):
        slot = str(sm.get_editor_property("material_slot_name"))
        for key, mi in mapping.items():
            if slot == key or slot.startswith(key + "_"):
                mesh.set_material(i, mi)
                break
        else:
            problem("%s: no material for slot %s" % (mesh.get_name(), slot))


KIT_MESH = {}


@step("kit meshes")
def kit_meshes():
    exp = os.path.join(SA, "Environment", "Kit", "Export")
    report = json.load(open(os.path.join(SA, "Environment", "Kit", "kit_report.json")))
    dest = GAME + "/Environment/Kit"
    for name, info in report.items():
        nanite = "M_Glass" not in info.get("materials", [])
        paths = run_task(os.path.join(exp, name + ".fbx"), dest, static_options(nanite))
        mesh = first_of(paths, unreal.StaticMesh)
        if not mesh:
            continue
        assign_static(mesh, KIT_MI)
        eal.save_loaded_asset(mesh)
        KIT_MESH[name] = mesh
    log("kit meshes: %d of %d" % (len(KIT_MESH), len(report)))


# ------------------------------------------------------------------------------------------------ characters


def set_skeletal_materials(sk, mapping):
    mats = sk.get_editor_property("materials")
    for m in mats:
        slot = str(m.get_editor_property("material_slot_name"))
        for key, mi in mapping.items():
            if slot == key or slot.startswith(key + "_"):
                m.set_editor_property("material_interface", mi)
                break
        else:
            problem("%s: no material for slot %s" % (sk.get_name(), slot))
    sk.set_editor_property("materials", mats)


@step("Listener")
def listener():
    root = os.path.join(SA, "Characters", "Listener")
    dest = GAME + "/Characters/Listener"
    tdest = dest + "/Textures"
    T = {}
    for part in ("Body", "Membrane"):
        for sfx, kind in (("BC", "color"), ("N", "normal"), ("ORM", "mask"), ("SSS", "gray")):
            T[part + sfx] = import_texture(os.path.join(root, "Textures", "T_Listener_%s_%s.png" % (part, sfx)), tdest, kind)
    mfolder = dest + "/Materials"
    skin = make_mi("MI_Listener_Skin", MASTER["skin"], mfolder,
                   {"BaseColor": T["BodyBC"], "Normal": T["BodyN"], "ORM": T["BodyORM"], "SSS": T["BodySSS"]})
    claws = make_mi("MI_Listener_Claws", MASTER["pbr"], mfolder,
                    {"BaseColor": T["BodyBC"], "Normal": T["BodyN"], "ORM": T["BodyORM"]})
    memb = make_mi("MI_Listener_Membrane", MASTER["skin"], mfolder,
                   {"BaseColor": T["MembraneBC"], "Normal": T["MembraneN"], "ORM": T["MembraneORM"], "SSS": T["MembraneSSS"]})
    paths = run_task(os.path.join(root, "Export", "SK_Listener.fbx"), dest, skeletal_options())
    sk = first_of(paths, unreal.SkeletalMesh)
    if not sk:
        return
    skel = sk.get_editor_property("skeleton")
    set_skeletal_materials(sk, {"M_Listener_Skin": skin, "M_Listener_Claws": claws, "M_Listener_Membrane": memb})
    subsys = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)
    for lod in (1, 2, 3):
        try:
            r = subsys.import_lod(sk, lod, os.path.join(root, "Export", "SK_Listener_LOD%d.fbx" % lod))
            if r < 0:
                problem("Listener LOD%d import returned %s" % (lod, r))
        except Exception as e:
            problem("Listener LOD%d: %s" % (lod, e))
    eal.save_loaded_asset(sk)
    n = 0
    for clip in ("Idle", "Walk", "Stalk", "Run", "Crawl", "Listen", "Attack", "Drag"):
        if import_anim(os.path.join(root, "Export", "A_Listener_%s.fbx" % clip), dest + "/Animations", skel, "A_Listener_" + clip):
            n += 1
    log("Listener: mesh + LOD1-3, %d clips" % n)


@step("first-person arms and props")
def first_person():
    root = os.path.join(SA, "FirstPerson")
    dest = GAME + "/FirstPerson"
    tdest = dest + "/Textures"
    T = {}
    for prefix, sfxs in (("FP_Arms", (("BC", "color"), ("N", "normal"), ("ORM", "mask"), ("SSS", "gray"))),
                         ("HX7", (("BC", "color"), ("N", "normal"), ("ORM", "mask"), ("E", "color"))),
                         ("Flashlight", (("BC", "color"), ("N", "normal"), ("ORM", "mask"), ("E", "color")))):
        for sfx, kind in sfxs:
            T[prefix + sfx] = import_texture(os.path.join(root, "Textures", "T_%s_%s.png" % (prefix, sfx)), tdest, kind)
    mfolder = dest + "/Materials"
    arms_mi = make_mi("MI_FP_Arms", MASTER["skin"], mfolder,
                      {"BaseColor": T["FP_ArmsBC"], "Normal": T["FP_ArmsN"], "ORM": T["FP_ArmsORM"], "SSS": T["FP_ArmsSSS"]})
    hx_mi = make_mi("MI_HX7", MASTER["pbr"], mfolder,
                    {"BaseColor": T["HX7BC"], "Normal": T["HX7N"], "ORM": T["HX7ORM"], "Emissive": T["HX7E"]},
                    sca={"EmissiveStrength": 4.0})
    fl_mi = make_mi("MI_Flashlight", MASTER["pbr"], mfolder,
                    {"BaseColor": T["FlashlightBC"], "Normal": T["FlashlightN"], "ORM": T["FlashlightORM"],
                     "Emissive": T["FlashlightE"]}, sca={"EmissiveStrength": 30.0})
    lens_mi = make_mi("MI_Flashlight_Lens", MASTER["glass"], mfolder, vec={"Color": (0.9, 0.9, 0.9)},
                      sca={"Opacity": 0.12, "Roughness": 0.02})
    exp = os.path.join(root, "Export")
    paths = run_task(os.path.join(exp, "SK_FP_Arms.fbx"), dest, skeletal_options(physics=False))
    arms = first_of(paths, unreal.SkeletalMesh)
    if not arms:
        return
    skel = arms.get_editor_property("skeleton")
    set_skeletal_materials(arms, {"M_FP_Arms": arms_mi})
    eal.save_loaded_asset(arms)
    for fbx, mapping in (("SK_FP_HX7", {"M_HX7": hx_mi}),
                         ("SK_FP_Flashlight", {"M_Flashlight_Lens": lens_mi, "M_Flashlight": fl_mi})):
        p = run_task(os.path.join(exp, fbx + ".fbx"), dest, skeletal_options(skeleton=skel, physics=False))
        sk = first_of(p, unreal.SkeletalMesh)
        if sk:
            set_skeletal_materials(sk, mapping)
            eal.save_loaded_asset(sk)
    n = 0
    for clip in ("Idle", "Walk", "Sprint", "Radio_Raise", "Radio_Tune", "Radio_Lower", "Torch_Toggle", "Interact"):
        if import_anim(os.path.join(exp, "A_FP_%s.fbx" % clip), dest + "/Animations", skel, "A_FP_" + clip):
            n += 1
    # world versions of the props (pickups), static
    for fbx, mapping in (("SM_HX7", {"M_HX7": hx_mi}), ("SM_Flashlight", {"M_Flashlight_Lens": lens_mi, "M_Flashlight": fl_mi})):
        p = run_task(os.path.join(exp, fbx + ".fbx"), dest + "/Props", static_options(nanite=False))
        sm = first_of(p, unreal.StaticMesh)
        if sm:
            assign_static(sm, mapping)
            eal.save_loaded_asset(sm)
    log("first person: arms, HX-7, flashlight, %d clips" % n)


# ------------------------------------------------------------------------------------------------ level


def ue_loc(p, dz=0.0):
    return unreal.Vector(float(p[0]), -float(p[1]), float(p[2]) + dz)


def ue_rot(yaw_blender, pitch=0.0, roll=0.0):
    return unreal.Rotator(roll=roll, pitch=pitch, yaw=-float(yaw_blender))


@step("level L_slice")
def build_level(layout):
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    path = GAME + "/Maps/L_slice"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    if not les.new_level(path):
        problem("could not create " + path)
        return
    placed = 0
    for p in layout["pieces"]:
        mesh = KIT_MESH.get(p["piece"]) or eal.load_asset(GAME + "/Environment/Kit/" + p["piece"])
        if not mesh:
            problem("missing kit mesh " + p["piece"])
            continue
        a = eas.spawn_actor_from_object(mesh, ue_loc(p["loc"]), ue_rot(p["yaw"]))
        if not a:
            continue
        a.set_actor_label(p["piece"])
        smc = a.get_editor_property("static_mesh_component")
        for src, dst in p.get("materials", {}).items():
            mats = mesh.get_editor_property("static_materials")
            for i, sm in enumerate(mats):
                if str(sm.get_editor_property("material_slot_name")).startswith(src) and dst in KIT_MI:
                    smc.set_material(i, KIT_MI[dst])
        placed += 1
    log("placed %d pieces" % placed)
    lights(layout, eas)
    atmosphere(layout, eas)
    gameplay(layout, eas)
    les.save_current_level()
    log("saved " + path)


LUMENS_PER_BLENDER_WATT = 33.0


def lights(layout, eas):
    n = 0
    for L in layout["lights"]:
        col = unreal.LinearColor(*(L["color"] + [1.0])[:4])
        lm = L["blender_watts"] * LUMENS_PER_BLENDER_WATT
        if L["type"] == "AREA":
            a = eas.spawn_actor_from_class(unreal.RectLight, ue_loc(L["loc"]), unreal.Rotator(roll=0.0, pitch=-90.0, yaw=0.0))
            c = a.get_editor_property("rect_light_component")
            c.set_editor_property("source_width", float(L["size"][1]))      # across the tube
            c.set_editor_property("source_height", float(L["size"][0]))     # along the tube (world X)
            c.set_editor_property("barn_door_angle", 70.0)
            c.set_editor_property("barn_door_length", 12.0)
            c.set_editor_property("attenuation_radius", 1600.0)
        else:
            a = eas.spawn_actor_from_class(unreal.PointLight, ue_loc(L["loc"]), unreal.Rotator())
            c = a.get_editor_property("point_light_component")
            c.set_editor_property("source_radius", float(L.get("radius", 5.0)))
            c.set_editor_property("attenuation_radius", 900.0)
        c.set_editor_property("intensity_units", unreal.LightUnits.LUMENS)
        c.set_intensity(float(lm))
        c.set_light_color(col)
        c.set_editor_property("volumetric_scattering_intensity", 1.0)
        a.set_actor_label("L_" + L["name"])
        n += 1
    log("lights: %d" % n)


def atmosphere(layout, eas):
    f = layout["markers"]["fog"]
    fog = eas.spawn_actor_from_class(unreal.ExponentialHeightFog, unreal.Vector(600.0, -300.0, 0.0), unreal.Rotator())
    fc = fog.get_editor_property("component")
    fc.set_editor_property("fog_density", float(f["density"]))
    fc.set_editor_property("fog_height_falloff", float(f["height_falloff"]))
    fc.set_editor_property("fog_inscattering_luminance", unreal.LinearColor(0.004, 0.0045, 0.005, 1.0))
    fc.set_editor_property("volumetric_fog", True)
    fc.set_editor_property("volumetric_fog_scattering_distribution", float(f["scattering"]))
    fc.set_editor_property("volumetric_fog_albedo", unreal.Color(r=204, g=209, b=217, a=255))
    fc.set_editor_property("volumetric_fog_extinction_scale", 1.0)
    fog.set_actor_label("Fog")
    ppv = eas.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(600.0, -300.0, 150.0), unreal.Rotator())
    ppv.set_editor_property("unbound", True)
    s = ppv.get_editor_property("settings")
    for prop, value in (("auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM),
                        ("auto_exposure_min_brightness", 0.0), ("auto_exposure_max_brightness", 5.0),
                        ("auto_exposure_bias", -0.5), ("auto_exposure_speed_up", 2.0), ("auto_exposure_speed_down", 1.0),
                        ("bloom_intensity", 0.45), ("vignette_intensity", 0.45), ("film_grain_intensity", 0.12)):
        try:
            s.set_editor_property("override_" + prop, True)
            s.set_editor_property(prop, value)
        except Exception as e:
            problem("post process %s: %s" % (prop, e))
    ppv.set_editor_property("settings", s)
    ppv.set_actor_label("PostProcess")


def gameplay(layout, eas):
    mk = layout["markers"]
    ps = mk["player_start"]
    a = eas.spawn_actor_from_class(unreal.PlayerStart, ue_loc(ps["loc"], 92.0), ue_rot(ps["yaw"]))
    a.set_actor_label("PlayerStart")
    a.set_editor_property("player_start_tag", "S")              # ADFGameMode starts the chapter at the "S" start
    lst = mk["listener_spawn"]
    cls = unreal.load_class(None, "/Script/DeadFrequency.DFListenerCharacter")
    if cls:
        a = eas.spawn_actor_from_class(cls, ue_loc(lst["loc"], 117.0), ue_rot(lst["yaw"]))
        if a:
            a.set_actor_label("Listener")
    else:
        problem("class DFListenerCharacter not found (C++ module not built?)")
    for i, p in enumerate(mk["patrol"]):
        t = eas.spawn_actor_from_class(unreal.TargetPoint, ue_loc(p, 10.0), unreal.Rotator())
        t.set_actor_label("ListenerPatrol_%d" % i)
        t.set_editor_property("tags", [unreal.Name("ListenerPatrol")])
    tcls = unreal.load_class(None, "/Script/DeadFrequency.DFTransmitter")
    if tcls:
        for sym, loc in (("e", (860.0, 60.0, 120.0)), ("f", (430.0, 640.0, 120.0))):
            t = eas.spawn_actor_from_class(tcls, ue_loc(loc), unreal.Rotator())
            t.set_editor_property("chapter", "slice")
            t.set_editor_property("symbol", sym)
            t.set_actor_label("Transmitter_" + sym)
    nb = mk["nav_bounds"]
    lo, hi = nb["min"], nb["max"]
    centre = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2]
    nav = eas.spawn_actor_from_class(unreal.NavMeshBoundsVolume, ue_loc(centre), unreal.Rotator())
    nav.set_actor_scale3d(unreal.Vector((hi[0] - lo[0]) / 200.0, (hi[1] - lo[1]) / 200.0, (hi[2] - lo[2]) / 200.0))
    nav.set_actor_label("NavBounds")
    origin, extent = nav.get_actor_bounds(False)
    if extent.x < 10.0:
        problem("NavBounds has no box (spawned volumes may lack a brush): in L_slice, select NavBounds and set its "
                "Brush Settings to a box, or replace it with a placed Nav Mesh Bounds Volume")
    unreal.SystemLibrary.execute_console_command(None, "RebuildNavigation")
    log("gameplay: player start, Listener, %d patrol points, 2 transmitters, nav bounds" % len(mk["patrol"]))


# ------------------------------------------------------------------------------------------------ main


def main():
    try:
        log("DEAD FREQUENCY slice builder, project " + PROJ)
        layout = json.load(open(os.path.join(PROJ, "Content", "Data", "Slice", "slice_layout.json")))
        use_legacy_fbx()
        make_defaults()
        make_masters()
        kit_materials(layout)
        kit_meshes()
        listener()
        first_person()
        build_level(layout)
        eal.save_directory(GAME, only_if_is_dirty=False, recursive=True)
        log("done")
    except Exception:
        problem("builder stopped:\n" + traceback.format_exc())
    finally:
        write_log()
        if os.environ.get("DF_QUIT") == "1":
            unreal.SystemLibrary.quit_editor()


main()
