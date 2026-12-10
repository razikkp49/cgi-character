# build_future.py — FUTURISTIC cast builder v1.
# Rebuilds a character from specs.py as a smooth organic animated-movie
# character (the Aisha v5 proof method): metaball body, smooth head/face,
# lathe garments, glowing trim — with the 39-bone rig, 16 morph targets
# and 14 animation clips carried over from the procedural GLB pipeline.
#
# Usage: blender -b --python build_future.py -- <Name> [samples] [resolution]
# Outputs: Characters/<Name>/<Name>_Future.glb
#          Characters/<Name>/<Name>_Future.blend
#          Character_Previews/<Name>_future_front.png, <Name>_future_face.png
#
# Blender coords: X right, Y = -forward (front is -Y), Z up.
# The original GLB builder used (x, y-up, z-forward); morph/animation
# formulas are ported with that mapping: (x, y, z)_orig -> (x, -z, y)_blend.
import bpy, sys, math, os
import numpy as np
from mathutils import Vector

BASE = "/home/hatch/workspace/CGI_CHARACTER_ASSETS"
sys.path.insert(0, f"{BASE}/build")  # specs.py lives in build/, not Future_Proof/
from specs import CHARACTERS

EXPRESSIONS = ["Happy", "Sad", "Angry", "Fear", "Surprise", "Shock", "Confused",
               "Disgust", "Crying", "Blink", "JawOpen", "MouthEE", "MouthOH",
               "MouthAH", "MouthTH", "MouthW"]
FPS = 24

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
NAME = argv[0]
SAMPLES = int(argv[1]) if len(argv) > 1 else 32
RES = int(argv[2]) if len(argv) > 2 else 512
SPEC = CHARACTERS[NAME]
H = SPEC["height"]
B = SPEC["build"]          # width factor (shoulders/hips)
OUT_PREV = f"{BASE}/Character_Previews"

def log(s):
    print(f"[FUTURE] {s}", flush=True)

# ---------------------------------------------------------------- materials
def mat(name, color, rough=0.5, sss=False, emit=None, sheen=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = rough
    if sss:
        b.inputs["Subsurface Weight"].default_value = 0.6
        b.inputs["Subsurface Radius"].default_value = (0.03, 0.012, 0.008)
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1.0)
        b.inputs["Emission Strength"].default_value = 3.0
    if sheen:
        b.inputs["Sheen Weight"].default_value = sheen
    return m

def mats():
    s = SPEC
    return {
        "skin":  mat("Skin", s["skin"], 0.5, sss=True),
        "hair":  mat("Hair", s["hair_color"], 0.35),
        "eye_w": mat("EyeWhite", (0.95, 0.95, 0.95), 0.3),
        "iris":  mat("Iris", s["eye"], 0.25),
        "black": mat("Black", (0.01, 0.01, 0.01), 0.3),
        "rose":  mat("Rose", (0.55, 0.22, 0.25), 0.45),
        "top":   mat("Top", s["top_color"], 0.55, sheen=0.4),
        "shirt": mat("Shirt", s["shirt"], 0.6),
        "bottom":mat("Bottom", s["bottom_color"], 0.55),
        "shoes": mat("Shoes", s["shoes"], 0.4),
        "sole":  mat("Sole", (0.88, 0.88, 0.86), 0.8),
        "teal":  mat("Teal", (0.05, 0.55, 0.60), 0.4),
        "glow":  mat("Glow", (0.02, 0.10, 0.12), 0.3, emit=(0.10, 0.85, 1.0)),
        "white": mat("White", (0.95, 0.95, 0.95), 0.4),
        "metal": mat("Metal", (0.75, 0.75, 0.78), 1.0, 0.3),
        "gold":  mat("Gold", (0.85, 0.62, 0.20), 1.0, 0.35),
        "glass": mat("Glass", (0.6, 0.8, 0.9), 0.1),
        "dark":  mat("Dark", (0.10, 0.11, 0.14), 0.5),
    }

# ---------------------------------------------------------------- primitives
def smooth(o):
    for p in o.data.polygons:
        p.use_smooth = True
    return o

def sphere(name, loc, r, material, scale=(1, 1, 1), seg=24, ring=16):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=ring, radius=r, location=loc)
    o = bpy.context.active_object; o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    smooth(o)
    o.data.materials.append(material)
    return o

def tube(name, pts, radius, material, bevel_res=3):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'
    cu.bevel_depth = radius; cu.bevel_resolution = bevel_res
    sp = cu.splines.new('BEZIER')
    sp.bezier_points.add(len(pts) - 1)
    for bp, co in zip(sp.bezier_points, pts):
        bp.co = co; bp.handle_left_type = 'AUTO'; bp.handle_right_type = 'AUTO'
    ob = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(ob)
    ob.data.materials.append(material)
    return ob

def lathe(name, profile, material, steps=48):
    """Surface of revolution around Z from (radius, z) profile points."""
    cu = bpy.data.curves.new(name + "Profile", 'CURVE'); cu.dimensions = '3D'
    sp = cu.splines.new('POLY')
    sp.points.add(len(profile) - 1)
    for p, (r, z) in zip(sp.points, profile):
        p.co = (r, 0, z, 1)
    ob = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(ob)
    sc = ob.modifiers.new("Screw", 'SCREW')
    sc.axis = 'Z'; sc.steps = steps; sc.render_steps = steps
    sc.use_smooth_shade = True; sc.use_merge_vertices = True
    ob.data.materials.append(material)
    return ob

def metaball(name, balls, material, res=0.03):
    # res MUST be well below the smallest ball radius: 0.12 produced EMPTY
    # meshes (the v1/v2 proof bug — boots floated, no legs).
    mb = bpy.data.metaballs.new(name)
    mb.resolution = res; mb.render_resolution = res
    ob = bpy.data.objects.new(name, mb)
    bpy.context.collection.objects.link(ob)
    for co, r in balls:
        el = mb.elements.new()
        el.co = co; el.radius = r; el.stiffness = 1.0
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.convert(target='MESH')
    ob = bpy.context.view_layer.objects.active
    mod = ob.modifiers.new("Smooth", 'SUBSURF'); mod.levels = 2; mod.render_levels = 2
    smooth(ob)
    ob.data.materials.append(material)
    return ob

def rounded_box(name, loc, scale, material, bevel=0.02):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.active_object; o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mod = o.modifiers.new("Bevel", 'BEVEL'); mod.width = bevel; mod.segments = 4
    mod2 = o.modifiers.new("Smooth", 'SUBSURF'); mod2.levels = 1
    smooth(o)
    o.data.materials.append(material)
    return o

def convert_curves():
    """Curves (tubes, lathe coat) -> meshes, so rigging + glTF export work."""
    bpy.ops.object.select_all(action='DESELECT')
    for o in list(bpy.data.objects):
        if o.type == 'CURVE':
            o.select_set(True)
    if bpy.context.selected_objects:
        bpy.context.view_layer.objects.active = bpy.context.selected_objects[0]
        bpy.ops.object.convert(target='MESH')
    bpy.ops.object.select_all(action='DESELECT')

# ---------------------------------------------------------------- morph math
# Ported from build_character.py face_morphs/brow_morphs/lid_morphs/
# jaw_morphs. Input: vertex coords in BLENDER space; the formulas work in
# ORIGINAL space (x, y-up, z-forward), so convert, apply, convert back.
def _gauss(P, c, s):
    d = P - np.array(c, dtype=float)
    return np.exp(-np.sum(d * d, axis=1) / (2 * s * s))

def morph_deltas(orig_pos, kind, sgn=1):
    """orig_pos: (N,3) in ORIGINAL coords. Returns list of 16 (N,3) deltas."""
    Hh = H
    P = np.array(orig_pos, dtype=np.float64)
    mcL = np.array([-0.028 * Hh, 0.885 * Hh, 0.055 * Hh]); mcR = np.array([0.028 * Hh, 0.885 * Hh, 0.055 * Hh])
    mc = np.array([0, 0.885 * Hh, 0.058 * Hh])
    brL = np.array([-0.029 * Hh, 0.958 * Hh, 0.056 * Hh]); brR = np.array([0.029 * Hh, 0.958 * Hh, 0.056 * Hh])
    el = np.array([-0.026 * Hh, 0.93 * Hh, 0.055 * Hh]); er = np.array([0.026 * Hh, 0.93 * Hh, 0.055 * Hh])
    nose = np.array([0, 0.91 * Hh, 0.068 * Hh]); chin = np.array([0, 0.862 * Hh, 0.05 * Hh])
    chL = np.array([-0.04 * Hh, 0.90 * Hh, 0.04 * Hh]); chR = np.array([0.04 * Hh, 0.90 * Hh, 0.04 * Hh])
    out = []
    for name in EXPRESSIONS:
        d = np.zeros_like(P)
        if kind == "face":
            gL = _gauss(P, mcL, 0.012 * Hh); gR = _gauss(P, mcR, 0.012 * Hh); gm = _gauss(P, mc, 0.014 * Hh)
            gbL = _gauss(P, brL, 0.012 * Hh); gbR = _gauss(P, brR, 0.012 * Hh)
            ge = _gauss(P, el, 0.010 * Hh) + _gauss(P, er, 0.010 * Hh)
            gn = _gauss(P, nose, 0.010 * Hh); gc = _gauss(P, chin, 0.014 * Hh)
            gch = _gauss(P, chL, 0.012 * Hh) + _gauss(P, chR, 0.012 * Hh)
            if name == "Happy":
                d[:, 1] += (gL + gR) * 0.024 * Hh + gch * 0.008 * Hh - gc * 0.004 * Hh
                d[:, 0] += np.sign(P[:, 0]) * (gL + gR) * 0.0045 * Hh
                d[:, 2] += gch * 0.006 * Hh + gm * 0.003 * Hh
                d[:, 1] += (gbL + gbR) * 0.004 * Hh
            elif name == "Sad":
                d[:, 1] += -(gL + gR) * 0.008 * Hh + (gbL * 0.8 + gbR * 0.8) * 0.005 * Hh - ge * 0.001 * Hh
            elif name == "Angry":
                d[:, 1] += -(gbL + gbR) * 0.007 * Hh; d[:, 0] += np.sign(P[:, 0]) * (gbL + gbR) * 0.003 * Hh
                d[:, 1] += -(gL + gR) * 0.005 * Hh - ge * 0.002 * Hh
            elif name == "Fear":
                d[:, 1] += (gbL + gbR) * 0.006 * Hh + ge * 0.0025 * Hh - gc * 0.006 * Hh
            elif name == "Surprise":
                d[:, 1] += (gbL + gbR) * 0.008 * Hh + ge * 0.003 * Hh - gc * 0.012 * Hh + gm * 0.001 * Hh * 0
                d[:, 2] += gm * 0.001 * Hh
            elif name == "Shock":
                d[:, 1] += (gbL + gbR) * 0.009 * Hh + ge * 0.0025 * Hh - gc * 0.016 * Hh
            elif name == "Confused":
                d[:, 1] += gbL * 0.004 * Hh - gbR * 0.003 * Hh + gR * 0.002 * Hh
            elif name == "Disgust":
                d[:, 1] += gn * 0.005 * Hh + gm * 0.002 * Hh - (gbL + gbR) * 0.002 * Hh
            elif name == "Crying":
                d[:, 1] += (gbL + gbR) * 0.005 * Hh - (gL + gR) * 0.009 * Hh - ge * 0.003 * Hh - gc * 0.003 * Hh
            elif name == "Blink":
                d[:, 1] += -ge * 0.004 * Hh
            elif name == "JawOpen":
                d[:, 1] += -gc * 0.010 * Hh - gm * 0.004 * Hh
            elif name == "MouthEE":
                d[:, 0] += np.sign(P[:, 0]) * gm * 0.004 * Hh; d[:, 2] += -gm * 0.001 * Hh
            elif name == "MouthOH":
                d[:, 1] += -gc * 0.005 * Hh; d[:, 0] += -np.sign(P[:, 0]) * gm * 0.003 * Hh; d[:, 2] += gm * 0.002 * Hh
            elif name == "MouthAH":
                d[:, 1] += -gc * 0.012 * Hh; d[:, 0] += np.sign(P[:, 0]) * gm * 0.002 * Hh
            elif name == "MouthTH":
                d[:, 2] += gm * 0.004 * Hh; d[:, 1] += -gc * 0.002 * Hh
            elif name == "MouthW":
                d[:, 2] += gm * 0.005 * Hh; d[:, 0] += -np.sign(P[:, 0]) * gm * 0.004 * Hh
        elif kind == "brow":
            if name in ("Happy", "Surprise", "Shock", "Fear"):
                d[:, 1] += 0.009 * Hh if name == "Happy" else 0.007 * Hh
            elif name == "Sad":
                d[:, 1] += 0.004 * Hh
            elif name in ("Angry", "Disgust"):
                d[:, 1] += -0.006 * Hh
            elif name == "Confused":
                d[:, 1] += 0.004 * Hh if sgn < 0 else -0.003 * Hh
            elif name == "Crying":
                d[:, 1] += 0.004 * Hh
        elif kind == "lid":
            if name == "Blink":
                d[:, 1] += -0.006 * Hh
            elif name in ("Happy", "Angry", "Crying"):
                d[:, 1] += -0.006 * Hh if name == "Happy" else -0.0035 * Hh
            elif name in ("Surprise", "Shock", "Fear"):
                d[:, 1] += 0.003 * Hh
        elif kind == "jaw":
            if name in ("JawOpen", "MouthAH"):
                d[:, 1] += -0.010 * Hh
            elif name in ("Surprise", "Shock"):
                d[:, 1] += -0.009 * Hh
            elif name == "Happy":
                d[:, 1] += -0.006 * Hh
            elif name in ("Fear", "MouthOH"):
                d[:, 1] += -0.004 * Hh
        out.append(d.astype(np.float32))
    return out

def add_morphs(obj, kind, sgn=1):
    """Create Basis + 16 shape keys on a mesh object."""
    me = obj.data
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    # Blender (x, y=-fwd, z=up) -> original (x, y-up, z-fwd)
    orig = np.stack([co[:, 0], co[:, 2], -co[:, 1]], axis=1)
    deltas = morph_deltas(orig, kind, sgn)
    obj.shape_key_add(name="Basis")
    for name, d in zip(EXPRESSIONS, deltas):
        sk = obj.shape_key_add(name=name)
        # original delta (dx, dy-up, dz-fwd) -> Blender (dx, -dz-fwd, dy-up)
        bd = np.stack([d[:, 0], -d[:, 2], d[:, 1]], axis=1)
        new = co + bd
        sk.data.foreach_set("co", new.reshape(-1))
    log(f"Morphs: {obj.name} ({kind}) 16 keys")

# ---------------------------------------------------------------- body / head
def build_body(M):
    balls = [
        ((0, 0, 0.826 * H), 0.027 * H),                          # neck
        ((0, 0, 0.569 * H), 0.066 * H), ((0, 0, 0.659 * H), 0.060 * H),
        ((0, 0, 0.749 * H), 0.072 * H), ((0, 0, 0.796 * H), 0.060 * H),
        ((-0.054 * H * B, 0, 0.796 * H), 0.042 * H), ((0.054 * H * B, 0, 0.796 * H), 0.042 * H),
    ]
    for sgn in (-1, 1):
        balls += [
            ((sgn * 0.078 * H * B, 0, 0.790 * H), 0.030 * H),
            ((sgn * 0.102 * H * B, 0, 0.719 * H), 0.027 * H),
            ((sgn * 0.120 * H * B, 0, 0.659 * H), 0.024 * H),
            ((sgn * 0.138 * H * B, 0, 0.587 * H), 0.023 * H),
            ((sgn * 0.150 * H * B, 0, 0.515 * H), 0.021 * H),
            ((sgn * 0.150 * H * B, -0.006 * H, 0.467 * H), 0.030 * H),  # palm
        ]
    return metaball("Body", balls, M["skin"])

def build_head_face(M):
    objs = {}
    objs["Head"] = sphere("Head", (0, 0, 0.90 * H), 0.063 * H, M["skin"],
                          scale=(1.0, 0.92, 1.08), seg=48, ring=32)
    iris_mat = M["iris"]
    if "glow_eyes" in SPEC["accessories"]:
        iris_mat = mat("IrisGlow", SPEC["eye"], 0.3, emit=(0.6, 0.9, 1.0))
    for sgn, side in ((-1, "L"), (1, "R")):
        objs[f"Eye{side}"] = sphere(f"Eye{side}", (sgn * 0.017 * H, -0.051 * H, 0.913 * H),
                                    0.014 * H, M["eye_w"])
        objs[f"Iris{side}"] = sphere(f"Iris{side}", (sgn * 0.017 * H, -0.062 * H, 0.913 * H),
                                     0.007 * H, iris_mat, scale=(1, 0.5, 1))
        objs[f"Pupil{side}"] = sphere(f"Pupil{side}", (sgn * 0.017 * H, -0.066 * H, 0.913 * H),
                                      0.0036 * H, M["black"], scale=(1, 0.5, 1))
        objs[f"Hi{side}"] = sphere(f"Hi{side}", (sgn * 0.014 * H, -0.067 * H, 0.919 * H),
                                   0.002 * H, M["white"])
        objs[f"Brow{side}"] = sphere(f"Brow{side}", (sgn * 0.017 * H, -0.053 * H, 0.939 * H),
                                     0.0096 * H, M["hair"], scale=(1.4, 0.35, 0.5))
        objs[f"Ear{side}"] = sphere(f"Ear{side}", (sgn * 0.062 * H, 0, 0.90 * H),
                                    0.013 * H, M["skin"], scale=(0.4, 0.8, 1.0))
    objs["Nose"] = sphere("Nose", (0, -0.055 * H, 0.887 * H), 0.0084 * H, M["skin"],
                          scale=(1.0, 0.9, 1.3))
    objs["Lips"] = sphere("Lips", (0, -0.052 * H, 0.861 * H), 0.0096 * H, M["rose"],
                          scale=(1.7, 0.5, 0.6))
    objs["Chin"] = sphere("Chin", (0, -0.051 * H, 0.847 * H), 0.007 * H, M["skin"],
                          scale=(1.2, 0.8, 0.8))
    # beard
    if "beard_dark" in SPEC["accessories"] or "beard_grey" in SPEC["accessories"]:
        col = (0.10, 0.08, 0.07) if "beard_dark" in SPEC["accessories"] else (0.60, 0.60, 0.60)
        bm = mat("Beard", col, 0.6)
        objs["Beard"] = sphere("Beard", (0, -0.045 * H, 0.845 * H), 0.035 * H, bm,
                               scale=(1.3, 0.9, 0.9))
    # freckles (Aria — the procedural builder had no freckle system)
    if NAME == "Aria":
        fm = mat("Freckle", (0.45, 0.25, 0.12), 0.6)
        import random
        random.seed(7)
        for i in range(24):
            sgn = -1 if i % 2 == 0 else 1
            x = sgn * random.uniform(0.015, 0.045) * H
            z = random.uniform(0.875, 0.905) * H
            y = -math.sqrt(max(0.0, (0.058 * H) ** 2 - x * x)) - 0.002 * H
            objs[f"Freckle{i}"] = sphere(f"Freckle{i}", (x, y, z), 0.0018 * H, fm, seg=8, ring=6)
    return objs

# ---------------------------------------------------------------- hair
def hair_cap(M, scale=(1.02, 0.85, 1.05), loc=(0, 0.018 * H, 0.904 * H)):
    return sphere("HairCap", loc, 0.067 * H, M["hair"], scale=scale, seg=48, ring=32)

def build_hair(M):
    style = SPEC["hair"]
    objs = {}
    if style == "hood":
        # hood draped over the head: sphere shifted back so the face stays clear
        objs["Hood"] = sphere("Hood", (0, 0.04 * H, 0.918 * H), 0.078 * H, M["top"],
                              scale=(1.05, 0.95, 1.1), seg=32, ring=24)
        # shoulder cloak
        objs["Cloak"] = lathe("Cloak", [(0.10 * H, 0.82 * H), (0.14 * H, 0.70 * H),
                                        (0.18 * H, 0.55 * H)], M["top"])
        return objs
    objs["HairCap"] = hair_cap(M)
    if style in ("braids_long", "braids_beaded", "long_braid"):
        n = 4 if style != "long_braid" else 2
        # v5 braid points were ABSOLUTE metres (H=1.67); here they are
        # fractions of H (absolute / 1.67) — multiplying absolute values by H
        # hung the braids from z 2.6 in the first parametric run.
        front = [(0.042, -0.018, 0.934), (0.066, -0.048, 0.838),
                 (0.078, -0.060, 0.719), (0.084, -0.066, 0.611)]
        back = [(0.030, 0.036, 0.934), (0.036, 0.072, 0.749), (0.042, 0.078, 0.569)]
        for sgn, side in ((-1, "L"), (1, "R")):
            pts = [(sgn * x * H, y * H, z * H) for x, y, z in front]
            objs[f"BraidF{side}"] = tube(f"BraidF{side}", pts, 0.006 * H, M["hair"])
            if n == 4:
                pts = [(sgn * x * H, y * H, z * H) for x, y, z in back]
                objs[f"BraidB{side}"] = tube(f"BraidB{side}", pts, 0.006 * H, M["hair"])
        if style == "braids_beaded":
            for i, (x, y, z) in enumerate([(0.084, -0.066, 0.599), (-0.084, -0.066, 0.599),
                                           (0.042, 0.078, 0.557), (-0.042, 0.078, 0.557)]):
                objs[f"Bead{i}"] = sphere(f"Bead{i}", (x * H, y * H, z * H),
                                          0.008 * H, M["teal"] if i % 2 == 0 else M["white"])
    elif style.startswith("ponytail"):
        # one thick ponytail down the back + tie
        pts = [(0, 0.03 * H, 0.95 * H), (0, 0.10 * H, 0.82 * H),
               (0, 0.13 * H, 0.65 * H), (0, 0.12 * H, 0.50 * H)]
        objs["Ponytail"] = tube("Ponytail", pts, 0.011 * H, M["hair"])
        bpy.ops.mesh.primitive_torus_add(major_radius=0.018 * H, minor_radius=0.005 * H,
                                         major_segments=16, minor_segments=8,
                                         location=(0, 0.045 * H, 0.93 * H))
        tie = bpy.context.active_object; tie.name = "HairTie"
        tie.rotation_euler = (math.radians(90), 0, 0)
        tie.data.materials.append(M["teal"])
        objs["HairTie"] = tie
    elif style == "spiky":
        import random
        random.seed(3)
        for i in range(10):
            a = random.uniform(0, 2 * math.pi); r = random.uniform(0, 0.035) * H
            x = math.cos(a) * r; y = math.sin(a) * r * 0.8 + 0.01 * H
            bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.006 * H, radius2=0.0,
                                            depth=0.028 * H, location=(x, y, 0.955 * H))
            sp = bpy.context.active_object; sp.name = f"Spike{i}"
            sp.rotation_euler = (math.radians(15) * math.sin(a), math.radians(15) * math.cos(a), 0)
            smooth(sp)
            sp.data.materials.append(M["hair"])
            objs[f"Spike{i}"] = sp
    elif style == "curly_short":
        import random
        random.seed(5)
        for i in range(14):
            a = random.uniform(0, 2 * math.pi); r = random.uniform(0, 0.045) * H
            x = math.cos(a) * r; y = math.sin(a) * r * 0.8 + 0.01 * H
            z = 0.94 * H + random.uniform(0, 0.02) * H
            objs[f"Curl{i}"] = sphere(f"Curl{i}", (x, y, z), 0.013 * H, M["hair"], seg=12, ring=8)
    elif style == "braids_cap":
        import random
        random.seed(9)
        for i in range(8):
            a = 2 * math.pi * i / 8
            x = math.cos(a) * 0.055 * H; y = math.sin(a) * 0.05 * H + 0.01 * H
            objs[f"CapBead{i}"] = sphere(f"CapBead{i}", (x, y, 0.92 * H), 0.008 * H,
                                        M["teal"] if i % 2 == 0 else M["white"])
    # short / short_grey / slicked / slicked_grey: cap only
    return objs

# ---------------------------------------------------------------- outfit
TOP_PROFILES = {
    "long":   [(0.084, 0.808), (0.099, 0.731), (0.090, 0.629), (0.096, 0.509), (0.120, 0.371), (0.126, 0.329)],
    "jacket": [(0.084, 0.808), (0.099, 0.731), (0.092, 0.629), (0.098, 0.520)],
    "puffer": [(0.096, 0.808), (0.111, 0.731), (0.104, 0.629), (0.110, 0.550)],
    "vest":   [(0.084, 0.808), (0.099, 0.731), (0.092, 0.640)],
}

def top_profile():
    t = SPEC["top"]
    if t in ("coat_long", "coat", "coat_uniform", "coat_hooded", "coat_hooded_armour"):
        return "long"
    if t == "puffer":
        return "puffer"
    if t in ("vest", "hoodie_vest"):
        return "vest"
    return "jacket"

def build_outfit(M):
    objs = {}
    prof_key = top_profile()
    prof = [(r * H, z * H) for r, z in TOP_PROFILES[prof_key]]
    objs["Coat"] = lathe("Coat", prof, M["top"])
    sleeveless = prof_key == "vest"
    if not sleeveless:
        for sgn, side in ((-1, "L"), (1, "R")):
            pts = [(sgn * 0.084 * H * B, 0, 0.786 * H), (sgn * 0.108 * H * B, 0, 0.708 * H),
                   (sgn * 0.126 * H * B, 0, 0.648 * H), (sgn * 0.144 * H * B, 0, 0.551 * H)]
            objs[f"Sleeve{side}"] = tube(f"Sleeve{side}", pts, 0.033 * H, M["top"])
    if SPEC["top"] in ("coat_hooded", "coat_hooded_armour", "hoodie_vest"):
        objs["Hood"] = sphere("Hood", (0, 0.04 * H, 0.918 * H), 0.078 * H, M["top"],
                              scale=(1.05, 0.95, 1.1), seg=32, ring=24)
    else:
        # flared collar hugging the neck — TEAL accent like the v5 proof
        # (top-colour collar vanished into the coat and left the neck bare)
        bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=0.045 * H, radius2=0.031 * H,
                                        depth=0.036 * H, location=(0, 0, 0.808 * H))
        collar = bpy.context.active_object; collar.name = "Collar"
        smooth(collar)
        collar.data.materials.append(M["teal"])
        objs["Collar"] = collar
    # glowing waist belt + centre glow line (the futuristic signature)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.095 * H, minor_radius=0.005 * H,
                                     major_segments=48, minor_segments=8, location=(0, 0, 0.617 * H))
    belt = bpy.context.active_object; belt.name = "Belt"
    belt.data.materials.append(M["glow"])
    objs["Belt"] = belt
    if SPEC["top"] != "suit":
        hem_z = prof[-1][1]
        objs["GlowLine"] = tube("GlowLine", [(0, -0.105 * H, hem_z + 0.06 * H),
                                             (0, -0.098 * H, 0.57 * H),
                                             (0, -0.105 * H, 0.75 * H)], 0.0015 * H, M["glow"])
    if SPEC["top"] == "suit":
        # tie
        objs["Tie"] = tube("Tie", [(0, -0.105 * H, 0.79 * H), (0, -0.108 * H, 0.68 * H),
                                   (0, -0.104 * H, 0.60 * H)], 0.006 * H, M["dark"])
    if "gold_trim" in SPEC["accessories"]:
        for i, z in enumerate([0.72, 0.66]):
            objs[f"GoldBtn{i}"] = sphere(f"GoldBtn{i}", (0, -0.10 * H, z * H), 0.006 * H, M["gold"])
    # legs
    bot = SPEC["bottom"]
    r_top, r_bot = (0.045 * H, 0.030 * H) if bot != "leggings" else (0.036 * H, 0.024 * H)
    for sgn, side in ((-1, "L"), (1, "R")):
        bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=r_bot, radius2=r_top,
                                        depth=0.51 * H, location=(sgn * 0.039 * H, 0, 0.30 * H))
        leg = bpy.context.active_object; leg.name = f"Leg{side}"
        mod = leg.modifiers.new("Smooth", 'SUBSURF'); mod.levels = 1; mod.render_levels = 1
        smooth(leg)
        leg.data.materials.append(M["bottom"])
        objs[f"Leg{side}"] = leg
    # shoes
    st = SPEC["shoe_type"]
    sz = {"boots": (0.048, 0.084, 0.036), "trainers": (0.05, 0.09, 0.025), "shoes": (0.048, 0.085, 0.02)}[st]
    for sgn, side in ((-1, "L"), (1, "R")):
        objs[f"Shoe{side}"] = rounded_box(f"Shoe{side}", (sgn * 0.042 * H, -0.018 * H, 0.036 * H),
                                          (sz[0] * H, sz[1] * H, sz[2] * H), M["shoes"], bevel=0.012 * H)
        objs[f"BootGlow{side}"] = tube(f"BootGlow{side}",
                                       [(sgn * 0.042 * H - 0.036 * H, -0.10 * H, 0.018 * H),
                                        (sgn * 0.042 * H + 0.036 * H, -0.10 * H, 0.018 * H)],
                                       0.0018 * H, M["glow"])
    return objs

# ---------------------------------------------------------------- accessories
def build_accessories(M):
    objs = {}
    acc = SPEC["accessories"]
    scarf_cols = {"scarf_mustard": (0.85, 0.65, 0.15), "scarf_yellow": (0.95, 0.85, 0.20),
                  "scarf_orange": (0.95, 0.45, 0.10)}
    for a, col in scarf_cols.items():
        if a in acc:
            sm = mat("Scarf", col, 0.95)
            pts = [(0, -0.045 * H, 0.835 * H), (0.035 * H, -0.02 * H, 0.83 * H),
                   (0.03 * H, 0.03 * H, 0.80 * H), (-0.02 * H, 0.045 * H, 0.82 * H),
                   (-0.04 * H, 0, 0.835 * H)]
            objs["Scarf"] = tube("Scarf", pts, 0.013 * H, sm)
            objs["ScarfHang"] = tube("ScarfHang", [(0.02 * H, -0.05 * H, 0.82 * H),
                                                   (0.03 * H, -0.09 * H, 0.62 * H)], 0.010 * H, sm)
    if "glasses" in acc:
        for sgn, side in ((-1, "L"), (1, "R")):
            bpy.ops.mesh.primitive_torus_add(major_radius=0.013 * H, minor_radius=0.0015 * H,
                                             major_segments=20, minor_segments=8,
                                             location=(sgn * 0.026 * H, -0.062 * H, 0.93 * H))
            g = bpy.context.active_object; g.name = f"Glasses{side}"
            g.rotation_euler = (math.radians(90), 0, 0)
            g.data.materials.append(M["metal"])
            objs[f"Glasses{side}"] = g
        objs["GlassesBridge"] = tube("GlassesBridge",
                                     [(-0.013 * H, -0.062 * H, 0.93 * H), (0.013 * H, -0.062 * H, 0.93 * H)],
                                     0.0015 * H, M["metal"])
    if "mask_white" in acc:
        objs["Mask"] = sphere("Mask", (0, -0.058 * H, 0.90 * H), 0.026 * H, M["white"],
                              scale=(1.0, 0.55, 0.55))
    if "mask_pale" in acc:
        objs["Mask"] = sphere("Mask", (0, -0.045 * H, 0.915 * H), 0.045 * H, M["white"],
                              scale=(1.0, 0.78, 1.22))
    if "headphones" in acc or "headphones_orange" in acc:
        hm = M["hair"] if "headphones" in acc else mat("HeadOrange", (0.95, 0.45, 0.10), 0.5)
        objs["HeadBand"] = tube("HeadBand",
                                [(-0.06 * H, 0.02 * H, 0.925 * H), (-0.04 * H, 0.02 * H, 0.985 * H),
                                 (0, 0.02 * H, 0.995 * H), (0.04 * H, 0.02 * H, 0.985 * H),
                                 (0.06 * H, 0.02 * H, 0.925 * H)], 0.006 * H, hm)
        for sgn, side in ((-1, "L"), (1, "R")):
            objs[f"HeadCup{side}"] = sphere(f"HeadCup{side}", (sgn * 0.062 * H, 0, 0.925 * H),
                                            0.014 * H, hm, scale=(0.85, 1.0, 1.3))
    if "cap_orange" in acc or "cap_black" in acc:
        cm = mat("CapOrange", (0.95, 0.45, 0.10), 0.6) if "cap_orange" in acc else M["hair"]
        objs["Cap"] = sphere("Cap", (0, 0.02 * H, 0.945 * H), 0.065 * H, cm, scale=(1.0, 0.55, 1.0))
        objs["CapBrim"] = rounded_box("CapBrim", (0, -0.085 * H, 0.93 * H),
                                      (0.09 * H, 0.006 * H, 0.05 * H), cm, bevel=0.003 * H)
    if "stethoscope" in acc:
        objs["StethTube"] = tube("StethTube",
                                 [(0.05 * H, -0.07 * H, 0.79 * H), (0.04 * H, -0.15 * H, 0.73 * H),
                                  (0.03 * H, -0.16 * H, 0.69 * H)], 0.003 * H, M["shoes"])
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.012 * H, depth=0.004 * H,
                                            location=(0.03 * H, -0.163 * H, 0.69 * H))
        disc = bpy.context.active_object; disc.name = "StethDisc"
        disc.rotation_euler = (math.radians(90), 0, 0)
        disc.data.materials.append(M["glow"])
        objs["StethDisc"] = disc
    if "tablet" in acc:
        # in the left hand (palm at x -0.150H·B, z 0.467H) — NOT floating
        objs["Tablet"] = rounded_box("Tablet", (-0.16 * H * B, -0.03 * H, 0.45 * H),
                                     (0.008 * H, 0.11 * H, 0.075 * H), M["glass"], bevel=0.002 * H)
    if "tablet_holo" in acc:
        objs["HoloTablet"] = rounded_box("HoloTablet", (0.16 * H * B, -0.03 * H, 0.45 * H),
                                         (0.006 * H, 0.10 * H, 0.07 * H), M["glow"], bevel=0.002 * H)
    if "cards_holo" in acc:
        for i in range(3):
            objs[f"HoloCard{i}"] = rounded_box(f"HoloCard{i}",
                                              (0.16 * H * B + i * 0.004 * H, -0.04 * H, 0.46 * H),
                                              (0.002 * H, 0.05 * H, 0.03 * H), M["glow"], bevel=0.001 * H)
    if "watch" in acc:
        bpy.ops.mesh.primitive_torus_add(major_radius=0.022 * H, minor_radius=0.004 * H,
                                         major_segments=16, minor_segments=8,
                                         location=(-0.15 * H * B, 0, 0.46 * H))
        w = bpy.context.active_object; w.name = "Watch"
        w.rotation_euler = (0, math.radians(90), 0)
        w.data.materials.append(M["metal"])
        objs["Watch"] = w
    if "violin" in acc:
        objs["Violin"] = sphere("Violin", (-0.10 * H, -0.06 * H, 0.70 * H), 0.035 * H,
                                M["shoes"], scale=(1.0, 0.6, 1.4))
        objs["ViolinNeck"] = rounded_box("ViolinNeck", (-0.06 * H, -0.06 * H, 0.76 * H),
                                         (0.012 * H, 0.012 * H, 0.09 * H), M["shoes"], bevel=0.003 * H)
    if "backpack" in acc or "backpack_orange" in acc:
        bm = M["top"] if "backpack" in acc else mat("PackOrange", (0.95, 0.45, 0.10), 0.6)
        objs["Backpack"] = rounded_box("Backpack", (0, 0.105 * H, 0.68 * H),
                                       (0.16 * H, 0.07 * H, 0.20 * H), bm, bevel=0.015 * H)
    if "medallion" in acc:
        objs["Medallion"] = sphere("Medallion", (0, -0.10 * H, 0.72 * H), 0.012 * H, M["gold"],
                                   scale=(1.0, 0.35, 1.0))
    if "walkie" in acc:
        objs["Walkie"] = rounded_box("Walkie", (0.16 * H * B, -0.02 * H, 0.45 * H),
                                     (0.02 * H, 0.015 * H, 0.07 * H), M["shoes"], bevel=0.003 * H)
    if "bag" in acc:
        objs["Bag"] = rounded_box("Bag", (0.16 * H, -0.02 * H, 0.55 * H),
                                  (0.05 * H, 0.03 * H, 0.12 * H), M["shoes"], bevel=0.008 * H)
    if "box_wood" in acc:
        objs["WoodBox"] = rounded_box("WoodBox", (-0.16 * H * B, -0.03 * H, 0.44 * H),
                                      (0.05 * H, 0.04 * H, 0.06 * H), M["hair"], bevel=0.005 * H)
    if "lanyard_orange" in acc:
        lm = mat("Lanyard", (0.95, 0.45, 0.10), 0.6)
        objs["Lanyard"] = tube("Lanyard",
                               [(-0.025 * H, -0.085 * H, 0.835 * H), (-0.015 * H, -0.10 * H, 0.76 * H),
                                (0, -0.105 * H, 0.70 * H), (0.015 * H, -0.10 * H, 0.76 * H),
                                (0.025 * H, -0.085 * H, 0.835 * H)], 0.0035 * H, lm)
        objs["IDBadge"] = rounded_box("IDBadge", (0, -0.108 * H, 0.665 * H),
                                     (0.035 * H, 0.004 * H, 0.05 * H), M["white"], bevel=0.002 * H)
    if "pocket_square" in acc:
        objs["PocketSquare"] = rounded_box("PocketSquare", (0.06 * H, -0.10 * H, 0.74 * H),
                                          (0.03 * H, 0.004 * H, 0.02 * H), M["white"], bevel=0.001 * H)
    if "beads_green" in acc:
        for i in range(6):
            a = 2 * math.pi * i / 6
            objs[f"GreenBead{i}"] = sphere(f"GreenBead{i}",
                                          (math.cos(a) * 0.055 * H, math.sin(a) * 0.05 * H + 0.01 * H, 0.92 * H),
                                          0.007 * H, M["teal"])
    return objs

# ---------------------------------------------------------------- rig
def build_armature():
    # (name, parent_name, head_pos_blender) — ported from the GLB builder's
    # 39-bone skeleton; original (x, y-up, z-fwd) -> Blender (x, -z-fwd, y-up).
    F = [("thumb", 0.018, 0.012), ("index", 0.012, 0.028), ("middle", 0.0, 0.032),
         ("ring", -0.012, 0.028), ("pinky", -0.022, 0.022)]
    bones = [("root", None, (0, 0, 0)),
             ("pelvis", "root", (0, 0, 0.52 * H)),
             ("spine", "pelvis", (0, 0, 0.60 * H)),
             ("chest", "spine", (0, 0, 0.70 * H)),
             ("neck", "chest", (0, 0, 0.82 * H)),
             ("head", "neck", (0, 0, 0.90 * H)),
             ("jaw", "head", (0, -0.02 * H, 0.875 * H)),
             ("eyeL", "head", (-0.026 * H, -0.05 * H, 0.93 * H)),
             ("eyeR", "head", (0.026 * H, -0.05 * H, 0.93 * H)),
             ("browL", "head", (-0.029 * H, -0.056 * H, 0.958 * H)),
             ("browR", "head", (0.029 * H, -0.056 * H, 0.958 * H))]
    for sgn, side in ((-1, "L"), (1, "R")):
        bones += [
            (f"shoulder{side}", "chest", (sgn * 0.11 * H * B, 0, 0.80 * H)),
            (f"upperArm{side}", f"shoulder{side}", (sgn * 0.135 * H * B, 0, 0.78 * H)),
            (f"forearm{side}", f"upperArm{side}", (sgn * 0.15 * H * B, 0, 0.62 * H)),
            (f"wrist{side}", f"forearm{side}", (sgn * 0.155 * H * B, 0, 0.46 * H)),
            (f"hand{side}", f"wrist{side}", (sgn * 0.155 * H * B, 0, 0.43 * H)),
        ]
        for fname, fx, fz in F:
            bones.append((f"finger{side}_{fname}", f"hand{side}",
                          (sgn * (0.155 * H * B + fx * H), -fz * H, 0.40 * H)))
    for sgn, side in ((-1, "L"), (1, "R")):
        bones += [
            (f"thigh{side}", "pelvis", (sgn * 0.05 * H, 0, 0.50 * H)),
            (f"shin{side}", f"thigh{side}", (sgn * 0.055 * H, 0, 0.27 * H)),
            (f"foot{side}", f"shin{side}", (sgn * 0.06 * H, 0, 0.05 * H)),
            (f"toe{side}", f"foot{side}", (sgn * 0.06 * H, -0.05 * H, 0.02 * H)),
        ]
    arm_data = bpy.data.armatures.new("Armature")
    arm = bpy.data.objects.new("Armature", arm_data)
    bpy.context.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    heads = {n: p for n, _, p in bones}
    for name, parent, head in bones:
        b = arm_data.edit_bones.new(name)
        b.head = head
        # tail: toward first child, else a short stub
        kids = [h for n2, p2, h in bones if p2 == name]
        if kids:
            b.tail = kids[0]
        elif name.startswith("finger"):
            b.tail = (head[0], head[1] - 0.03 * H, head[2])
        else:
            b.tail = (head[0], head[1], head[2] + 0.04 * H)
        if parent:
            b.parent = arm_data.edit_bones[parent]
    bpy.ops.object.mode_set(mode='OBJECT')
    return arm

def parent_armature(arm):
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    for o in meshes:
        try:
            bpy.ops.object.select_all(action='DESELECT')
            o.select_set(True)
            bpy.context.view_layer.objects.active = arm
            bpy.ops.object.parent_set(type='ARMATURE_AUTO')
        except Exception as e:
            # rigid fallback: parent without weights (fine for small accessories)
            try:
                bpy.ops.object.select_all(action='DESELECT')
                o.select_set(True)
                bpy.context.view_layer.objects.active = arm
                bpy.ops.object.parent_set(type='ARMATURE')
                log(f"rig: {o.name} auto-weights failed ({e}), rigid parent")
            except Exception as e2:
                log(f"rig: {o.name} parenting FAILED: {e2}")
    bpy.ops.object.select_all(action='DESELECT')
    log(f"rig: parented {len(meshes)} meshes")

# ---------------------------------------------------------------- animations
def _euler_orig(e):
    # original euler (rx, ry, rz) with Y-up -> Blender (rx, -rz, ry)
    return (e[0], -e[2], e[1])

def make_clip(arm, morph_objs, name, bone_keys, morph_keys=None):
    """bone_keys: {bone: (times_sec, [euler_orig], [trans_orig or None])}
       morph_keys: (times_sec, [[weight-dict per time]])"""
    # --- armature action ---
    act = bpy.data.actions.new(name)
    if not arm.animation_data:
        arm.animation_data_create()
    arm.animation_data.action = act
    for bname, (times, eulers, trans) in bone_keys.items():
        pb = arm.pose.bones.get(bname)
        if pb is None:
            continue
        pb.rotation_mode = 'XYZ'
        for t, e in zip(times, eulers or []):
            pb.rotation_euler = _euler_orig(e)
            pb.keyframe_insert(data_path="rotation_euler", frame=round(t * FPS))
        if trans:
            for t, tr in zip(times, trans):
                pb.location = (tr[0], tr[2], tr[1])  # orig (x, dy-up, z) -> blend (x, z, dy)
                pb.keyframe_insert(data_path="location", frame=round(t * FPS))
    # --- morph actions (same name, one per morph mesh; exporter merges) ---
    # Shape-key curves live on the KEY data-block (obj.data.shape_keys),
    # NOT on the object: keyframing through obj.animation_data silently
    # creates orphan "KeyAction" clips and leaves the real clips
    # morph-less. Route everything through the Key's animation data.
    if morph_keys:
        times, wlist = morph_keys
        for obj in morph_objs:
            if not obj.data.shape_keys:
                continue
            mact = bpy.data.actions.new(name)
            skd = obj.data.shape_keys
            if not skd.animation_data:
                skd.animation_data_create()
            skd.animation_data.action = mact
            keys = skd.key_blocks
            for t, w in zip(times, wlist):
                for kn, val in w.items():
                    kb = keys.get(kn)
                    if kb:
                        kb.value = val
                        kb.keyframe_insert(data_path="value", frame=round(t * FPS))
            # The exporter merges tracks by NLA TRACK NAME (not action name):
            # the armature track and every shape-key track for one clip must
            # share the clip name, or the morphs export as "Idle.001" clones.
            tr = skd.animation_data.nla_tracks.new()
            tr.name = name
            tr.strips.new(name, 0, mact)
            skd.animation_data.action = None
    # push armature action to NLA (own track, named after the clip)
    tr = arm.animation_data.nla_tracks.new()
    tr.name = name
    tr.strips.new(name, 0, act)
    arm.animation_data.action = None

def build_animations(arm, morph_objs):
    def wv(**kw):
        return {k: kw.get(k, 0.0) for k in EXPRESSIONS}
    t = [0, 1, 2, 3, 4]
    make_clip(arm, morph_objs, "Idle", {
        "chest": (t, [(0, 0, 0), (0.02, 0, 0), (0, 0, 0), (-0.015, 0, 0), (0, 0, 0)], None),
        "head": (t, [(0, 0, 0), (0, 0, 0.02), (0, 0, 0), (0, 0, -0.02), (0, 0, 0)], None),
        "pelvis": (t, None, [[0, 0, 0], [0, 0.004, 0], [0, 0, 0], [0, 0.004, 0], [0, 0, 0]]),
    }, morph_keys=([0, 1.9, 2.0, 2.1, 4], [wv(), wv(), wv(Blink=1.0), wv(), wv()]))
    make_clip(arm, morph_objs, "IdleBreathing", {
        "chest": (t, [(0, 0, 0), (0.03, 0, 0), (0, 0, 0), (-0.02, 0, 0), (0, 0, 0)], None),
        "spine": (t, [(0, 0, 0), (0.015, 0, 0), (0, 0, 0), (-0.01, 0, 0), (0, 0, 0)], None),
    })
    wt = [i / 8 for i in range(9)]
    def swing(amp, phase):
        return [(-amp * math.sin(2 * math.pi * (x + phase)), 0, 0) for x in wt]
    make_clip(arm, morph_objs, "Walk", {
        "thighL": (wt, swing(0.6, 0), None), "thighR": (wt, swing(0.6, 0.5), None),
        "shinL": (wt, [(max(0, 0.7 * math.sin(2 * math.pi * (x + 0.25))), 0, 0) for x in wt], None),
        "shinR": (wt, [(max(0, 0.7 * math.sin(2 * math.pi * (x + 0.75))), 0, 0) for x in wt], None),
        "upperArmL": (wt, swing(0.45, 0.5), None), "upperArmR": (wt, swing(0.45, 0), None),
        "pelvis": (wt, None, [[0, 0.012 * abs(math.sin(2 * math.pi * x)), 0] for x in wt]),
        "spine": (wt, [(0, 0, 0.03 * math.sin(2 * math.pi * x)) for x in wt], None),
    })
    make_clip(arm, morph_objs, "Run", {
        "thighL": (wt, swing(0.9, 0), None), "thighR": (wt, swing(0.9, 0.5), None),
        "shinL": (wt, [(max(0, 1.1 * math.sin(2 * math.pi * (x + 0.25))), 0, 0) for x in wt], None),
        "shinR": (wt, [(max(0, 1.1 * math.sin(2 * math.pi * (x + 0.75))), 0, 0) for x in wt], None),
        "upperArmL": (wt, swing(0.8, 0.5), None), "upperArmR": (wt, swing(0.8, 0), None),
        "chest": (wt, [(0.15, 0, 0)] * 9, None),
        "pelvis": (wt, None, [[0, 0.03 * abs(math.sin(2 * math.pi * x)), 0] for x in wt]),
    })
    make_clip(arm, morph_objs, "TurnLeft", {"root": ([0, 1, 2], [(0, 0, 0), (0, 0.8, 0), (0, 1.57, 0)], None)})
    make_clip(arm, morph_objs, "TurnRight", {"root": ([0, 1, 2], [(0, 0, 0), (0, -0.8, 0), (0, -1.57, 0)], None)})
    st = [0, 1, 2]
    make_clip(arm, morph_objs, "Sit", {
        "thighL": (st, [(0, 0, 0), (-0.8, 0, 0), (-1.5, 0, 0)], None),
        "thighR": (st, [(0, 0, 0), (-0.8, 0, 0), (-1.5, 0, 0)], None),
        "shinL": (st, [(0, 0, 0), (0.7, 0, 0), (1.45, 0, 0)], None),
        "shinR": (st, [(0, 0, 0), (0.7, 0, 0), (1.45, 0, 0)], None),
        "pelvis": (st, None, [[0, 0, 0], [0, -0.15 * H, 0], [0, -0.28 * H, 0]]),
        "spine": (st, [(0, 0, 0), (0.05, 0, 0), (0.1, 0, 0)], None),
    })
    make_clip(arm, morph_objs, "StandUp", {
        "thighL": (st, [(-1.5, 0, 0), (-0.8, 0, 0), (0, 0, 0)], None),
        "thighR": (st, [(-1.5, 0, 0), (-0.8, 0, 0), (0, 0, 0)], None),
        "shinL": (st, [(1.45, 0, 0), (0.7, 0, 0), (0, 0, 0)], None),
        "shinR": (st, [(1.45, 0, 0), (0.7, 0, 0), (0, 0, 0)], None),
        "pelvis": (st, None, [[0, -0.28 * H, 0], [0, -0.15 * H, 0], [0, 0, 0]]),
    })
    lt = [0, 1, 2, 3, 4]
    make_clip(arm, morph_objs, "LookAround", {
        "head": (lt, [(0, 0, 0), (0, 0.5, 0), (0, 0, 0), (0, -0.5, 0), (0, 0, 0)], None),
        "neck": (lt, [(0, 0, 0), (0, 0.2, 0), (0, 0, 0), (0, -0.2, 0), (0, 0, 0)], None),
    })
    tt = [0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0]
    make_clip(arm, morph_objs, "Talk", {
        "head": (tt, [(0, 0, 0), (0.03, 0, 0), (0, 0, 0), (0.03, 0.05, 0), (0, 0, 0),
                      (0.02, 0, -0.05), (0, 0, 0), (0.03, 0, 0), (0, 0, 0)], None),
    }, morph_keys=(tt, [wv(JawOpen=v) for v in [0, 0.7, 0.2, 0.9, 0.3, 0.8, 0.1, 0.6, 0]]))
    for expr in ("Smile", "Sad", "Angry", "Surprise"):
        key = "Happy" if expr == "Smile" else expr
        et = [0, 1, 2]
        make_clip(arm, morph_objs, expr, {},
                  morph_keys=(et, [wv(), wv(**{key: 1.0}), wv()]))
    log("Animations: 14 clips built")

# ---------------------------------------------------------------- render/export
def setup_lights_world(sc):
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = False
    sc.render.resolution_x = RES; sc.render.resolution_y = RES
    sc.world = bpy.data.worlds.new("World"); sc.world.color = (0.85, 0.85, 0.87)
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", 'SUN'))
    sun.data.energy = 2.0; sun.rotation_euler = (math.radians(50), 0, math.radians(30))
    bpy.context.collection.objects.link(sun)
    for name, loc, en in (("Key", (2.5, -2.5, 3.0), 250), ("Fill", (-2.5, -2.0, 2.0), 120),
                          ("Rim", (0, 3.0, 2.5), 150)):
        l = bpy.data.objects.new(name, bpy.data.lights.new(name, 'AREA'))
        l.data.energy = en; l.data.shape = 'DISK'; l.data.size = 1.5
        l.location = loc
        d = Vector((0, 0, 1.0)) - Vector(loc)
        l.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        bpy.context.collection.objects.link(l)

def render_view(sc, name, loc, target, path):
    bpy.ops.object.camera_add(location=loc)
    cam = bpy.context.active_object
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    sc.camera = cam
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    log(f"Rendered {name}")

def main():
    bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)
    M = mats()
    build_body(M)
    face = build_head_face(M)
    build_hair(M)
    build_outfit(M)
    build_accessories(M)
    convert_curves()
    arm = build_armature()
    parent_armature(arm)
    # morphs on Head / Lips / Brows / Eyes
    morph_objs = []
    for obj_name, kind, sgn in (("Head", "face", 1), ("Lips", "face", 1),
                                ("BrowL", "brow", -1), ("BrowR", "brow", 1),
                                ("EyeL", "lid", 1), ("EyeR", "lid", 1)):
        obj = bpy.data.objects.get(obj_name)
        if obj:
            add_morphs(obj, kind, sgn)
            morph_objs.append(obj)
    build_animations(arm, morph_objs)
    # REST POSE for renders and the saved .blend: all 14 NLA tracks start at
    # frame 0 and play SIMULTANEOUSLY, so the pose at any frame is a mangled
    # blend of Idle + Walk + Sit + ... (the first parametric run rendered
    # that blend). Mute NLA everywhere for the renders; the glTF exporter
    # re-enables tracks itself per clip during export.
    for ad in [arm.animation_data] + [o.data.shape_keys.animation_data for o in morph_objs
                                       if o.data.shape_keys and o.data.shape_keys.animation_data]:
        if ad:
            ad.use_nla = False
            ad.action = None
    # Disabling NLA does NOT reset the pose bones / shape keys — they keep
    # the last evaluated (mangled, all-clips-blended) values. Reset both
    # explicitly, then force a depsgraph update at frame 0.
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0)
        pb.rotation_euler = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.scale = (1, 1, 1)
    for o in morph_objs:
        if o.data.shape_keys:
            for kb in o.data.shape_keys.key_blocks:
                kb.value = 0.0
    sc = bpy.context.scene
    sc.frame_set(0)
    bpy.context.view_layer.update()
    setup_lights_world(sc)
    render_view(sc, "front", (0, -1.56 * H, 0.63 * H), (0, 0, 0.54 * H),
                f"{OUT_PREV}/{NAME}_future_front.png")
    render_view(sc, "face", (0, -0.57 * H, 0.91 * H), (0, 0, 0.90 * H),
                f"{OUT_PREV}/{NAME}_future_face.png")
    blend_path = f"{BASE}/Characters/{NAME}/{NAME}_Future.blend"
    os.makedirs(f"{BASE}/Characters/{NAME}", exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    log(f"Saved {blend_path}")
    # strip heavy Subsurf modifiers before export (renders already done)
    for o in bpy.data.objects:
        if o.type == 'MESH':
            for mod in list(o.modifiers):
                if mod.type == 'SUBSURF' and mod.levels > 1:
                    o.modifiers.remove(mod)
    # re-enable NLA tracks for export (the exporter unmutes one track at a
    # time per clip; rest pose is restored in the saved .blend above)
    for ad in [arm.animation_data] + [o.data.shape_keys.animation_data for o in morph_objs
                                       if o.data.shape_keys and o.data.shape_keys.animation_data]:
        if ad:
            ad.use_nla = True
    glb_path = f"{BASE}/Characters/{NAME}/{NAME}_Future.glb"
    # clear the armature parenting (keep the Armature modifiers) so the
    # skinned meshes export as scene roots — otherwise the validator emits
    # NODE_SKINNED_MESH_NON_ROOT for every mesh (39 warnings on Aisha).
    # The .blend above keeps the parenting; only the export is affected.
    for o in list(bpy.data.objects):
        if o.type == 'MESH' and o.parent is not None:
            bpy.ops.object.select_all(action='DESELECT')
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
    bpy.ops.object.select_all(action='DESELECT')
    bpy.ops.export_scene.gltf(filepath=glb_path, export_format='GLB',
                              export_apply=True, export_animations=True,
                              export_morph=True, export_skins=True, export_yup=True)
    log(f"Exported {glb_path} ({os.path.getsize(glb_path) / 1024:.0f} KB)")
    log("FUTURE DONE")

main()
