# FUTURE PROOF v1 — Aisha rebuilt as a futuristic animated-movie character.
# Smooth organic forms (metaballs + subdivision), NOT boxes. Same identity:
# dark skin, long braids with beads, doctor — now a sleek futuristic
# medical officer: white coat, glowing teal trim, collar, boots.
import bpy, math
from mathutils import Vector

H = 1.67
OUT = "/home/hatch/workspace/CGI_CHARACTER_ASSETS/Future_Proof"
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
for m in list(bpy.data.materials): bpy.data.materials.remove(m)

def mat(name, color, rough=0.5, sss=0.0, emit=None, sheen=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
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

SKIN  = mat("Skin",  (0.45, 0.28, 0.18), 0.5, sss=1)
COAT  = mat("Coat",  (0.92, 0.93, 0.95), 0.55, sheen=0.4)
TEAL  = mat("Teal",  (0.05, 0.55, 0.60), 0.4)
GLOW  = mat("Glow",  (0.02, 0.10, 0.12), 0.3, emit=(0.10, 0.85, 1.0))
HAIR  = mat("Hair",  (0.05, 0.03, 0.02), 0.35)
DARK  = mat("Dark",  (0.10, 0.11, 0.14), 0.5)
WHITE = mat("White", (0.95, 0.95, 0.95), 0.4)
ROSE  = mat("Rose",  (0.55, 0.22, 0.25), 0.45)
IRIS  = mat("Iris",  (0.25, 0.16, 0.08), 0.25)
BLACK = mat("Black", (0.01, 0.01, 0.01), 0.3)

def metaball(name, balls, material, res=0.03):
    # NOTE: resolution MUST be well below the smallest ball radius (0.013):
    # v1 used 0.12 and the conversion produced EMPTY meshes (Body/Legs had
    # a 0-size bounding box — the boots floated because there were no legs).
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
    for p in ob.data.polygons: p.use_smooth = True
    ob.data.materials.append(material)
    return ob

# ---- body (skin): neck, torso, arms, hands ----
body_balls = [
    ((0, 0, 1.38), 0.045),                       # neck
    ((0, 0, 0.95), 0.11), ((0, 0, 1.10), 0.10), # pelvis, waist
    ((0, 0, 1.25), 0.12), ((0, 0, 1.33), 0.10), # chest, shoulders
    ((-0.09, 0, 1.33), 0.07), ((0.09, 0, 1.33), 0.07),
]
for sgn in (-1, 1):
    body_balls += [
        ((sgn*0.13, 0, 1.32), 0.05), ((sgn*0.17, 0, 1.20), 0.045),
        ((sgn*0.20, 0, 1.10), 0.04), ((sgn*0.23, 0, 0.98), 0.038),
        ((sgn*0.25, 0, 0.86), 0.035),
        # simplified stylised hand: one flattened palm (fingers as separate
        # metaball balls kept vanishing — too small for the field)
        ((sgn*0.25, -0.01, 0.78), 0.05),
    ]
metaball("Body", body_balls, SKIN)

# ---- legs: smooth tapered cylinders (the metaball legs kept pinching
# into disconnected blobs — thin limbs are fiddly as metaballs; a tapered
# cone with subdivision is reliable and just as smooth) ----
for sgn in (-1, 1):
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=0.05, radius2=0.075, depth=0.85, location=(sgn*0.065, 0, 0.50))
    leg = bpy.context.active_object; leg.name = f"Leg{sgn}"
    mod = leg.modifiers.new("Smooth", 'SUBSURF'); mod.levels = 1; mod.render_levels = 1
    for p in leg.data.polygons: p.use_smooth = True
    leg.data.materials.append(mat("Trousers", (0.08, 0.16, 0.20), 0.55))

# ---- head (smooth sphere) ----
bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=0.105, location=(0, 0, 1.50))
head = bpy.context.active_object; head.name = "Head"
head.scale = (1.0, 0.92, 1.08)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
for p in head.data.polygons: p.use_smooth = True
head.data.materials.append(SKIN)

def sphere(name, loc, r, material, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=r, location=loc)
    o = bpy.context.active_object; o.name = name
    o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for p in o.data.polygons: p.use_smooth = True
    o.data.materials.append(material)
    return o

# ---- face (front = -Y) ----
for sgn in (-1, 1):
    sphere(f"Eye{sgn}", (sgn*0.028, -0.085, 1.525), 0.024, WHITE)
    sphere(f"Iris{sgn}", (sgn*0.028, -0.103, 1.525), 0.012, IRIS, scale=(1, 0.5, 1))
    sphere(f"Pupil{sgn}", (sgn*0.028, -0.110, 1.525), 0.006, BLACK, scale=(1, 0.5, 1))
    sphere(f"Hi{sgn}", (sgn*0.023, -0.112, 1.535), 0.0035, WHITE)
    sphere(f"Brow{sgn}", (sgn*0.028, -0.088, 1.568), 0.016, HAIR, scale=(1.4, 0.35, 0.5))
    sphere(f"Ear{sgn}", (sgn*0.103, 0, 1.50), 0.022, SKIN, scale=(0.4, 0.8, 1.0))
sphere("Nose", (0, -0.092, 1.482), 0.014, SKIN, scale=(1.0, 0.9, 1.3))
sphere("Lips", (0, -0.086, 1.438), 0.016, ROSE, scale=(1.7, 0.5, 0.6))
sphere("Chin", (0, -0.085, 1.415), 0.012, SKIN, scale=(1.2, 0.8, 0.8))

# ---- hair: cap + 4 long braids with beads ----
bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=0.112, location=(0, 0.03, 1.51))
cap = bpy.context.active_object; cap.name = "HairCap"
cap.scale = (1.02, 0.85, 1.05)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
for p in cap.data.polygons: p.use_smooth = True
cap.data.materials.append(HAIR)

def tube(name, pts, radius, material):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'
    cu.bevel_depth = radius; cu.bevel_resolution = 3
    sp = cu.splines.new('BEZIER')
    sp.bezier_points.add(len(pts) - 1)
    for bp, co in zip(sp.bezier_points, pts):
        bp.co = co; bp.handle_left_type = 'AUTO'; bp.handle_right_type = 'AUTO'
    ob = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(ob)
    ob.data.materials.append(material)
    return ob

# front braids (over the shoulders) + back braids — S-curved, angled out
tube("BraidFL", [(0.07, -0.03, 1.56), (0.11, -0.08, 1.40), (0.13, -0.10, 1.20), (0.14, -0.11, 1.02)], 0.010, HAIR)
tube("BraidFR", [(-0.07, -0.03, 1.56), (-0.11, -0.08, 1.40), (-0.13, -0.10, 1.20), (-0.14, -0.11, 1.02)], 0.010, HAIR)
tube("BraidBL", [(0.05, 0.06, 1.56), (0.06, 0.12, 1.25), (0.07, 0.13, 0.95)], 0.010, HAIR)
tube("BraidBR", [(-0.05, 0.06, 1.56), (-0.06, 0.12, 1.25), (-0.07, 0.13, 0.95)], 0.010, HAIR)
for i, (x, y, z) in enumerate([(0.14, -0.11, 1.00), (-0.14, -0.11, 1.00), (0.07, 0.13, 0.93), (-0.07, 0.13, 0.93)]):
    sphere(f"Bead{i}", (x, y, z), 0.013, TEAL if i % 2 == 0 else WHITE)

# ---- futuristic coat: lathe (screw) profile — waisted, flared hem,
# open top/bottom so it reads as a garment, not a balloon. (v1 used a
# subsurfed cone: it domed into a giant white egg.)
profile = [(0.14, 1.35), (0.165, 1.22), (0.15, 1.05), (0.16, 0.85), (0.20, 0.62), (0.21, 0.55)]
cu = bpy.data.curves.new("CoatProfile", 'CURVE'); cu.dimensions = '3D'
sp = cu.splines.new('POLY')
sp.points.add(len(profile) - 1)
for p, (r, z) in zip(sp.points, profile):
    p.co = (r, 0, z, 1)
coat = bpy.data.objects.new("Coat", cu)
bpy.context.collection.objects.link(coat)
screw = coat.modifiers.new("Screw", 'SCREW')
screw.axis = 'Z'; screw.steps = 48; screw.render_steps = 48
screw.use_smooth_shade = True; screw.use_merge_vertices = True
coat.data.materials.append(COAT)

# sleeves (smooth tubes over the arms)
tube("SleeveL", [(0.14, 0, 1.31), (0.18, 0, 1.18), (0.21, 0, 1.08), (0.24, 0, 0.92)], 0.055, COAT)
tube("SleeveR", [(-0.14, 0, 1.31), (-0.18, 0, 1.18), (-0.21, 0, 1.08), (-0.24, 0, 0.92)], 0.055, COAT)

# collar: a short flared cone hugging the neck (the torus read as a
# floating life-buoy ring) + glowing belt + centre seam
bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=0.075, radius2=0.052, depth=0.06, location=(0, 0, 1.35))
collar = bpy.context.active_object; collar.name = "Collar"
for p in collar.data.polygons: p.use_smooth = True
collar.data.materials.append(TEAL)
bpy.ops.mesh.primitive_torus_add(major_radius=0.158, minor_radius=0.008, major_segments=48, minor_segments=8, location=(0, 0, 1.03))
belt = bpy.context.active_object; belt.name = "Belt"
belt.data.materials.append(GLOW)
tube("Seam", [(0, -0.205, 0.62), (0, -0.158, 0.95), (0, -0.168, 1.28)], 0.003, DARK)
tube("GlowLine", [(0, -0.208, 0.65), (0, -0.161, 0.95), (0, -0.171, 1.25)], 0.0025, GLOW)

# futuristic stethoscope: glowing chest disc + tube (no neck ring — the
# collar already sits there)
tube("StethTube", [(0.05, -0.07, 1.32), (0.04, -0.15, 1.22), (0.03, -0.16, 1.16)], 0.005, DARK)
bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.02, depth=0.006, location=(0.03, -0.158, 1.15))
disc = bpy.context.active_object; disc.name = "StethDisc"
disc.rotation_euler = (math.radians(90), 0, 0)
disc.data.materials.append(GLOW)

# badge (rounded box)
bpy.ops.mesh.primitive_cube_add(size=1, location=(-0.08, -0.148, 1.22))
badge = bpy.context.active_object; badge.name = "Badge"
badge.scale = (0.05, 0.008, 0.07)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
mod = badge.modifiers.new("Bevel", 'BEVEL'); mod.width = 0.004; mod.segments = 3
badge.data.materials.append(WHITE)

# boots (rounded boxes, bigger, right under the hem)
for sgn in (-1, 1):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(sgn*0.07, -0.03, 0.06))
    boot = bpy.context.active_object; boot.name = f"Boot{sgn}"
    boot.scale = (0.08, 0.14, 0.06)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mod = boot.modifiers.new("Bevel", 'BEVEL'); mod.width = 0.02; mod.segments = 4
    mod2 = boot.modifiers.new("Smooth", 'SUBSURF'); mod2.levels = 1
    for p in boot.data.polygons: p.use_smooth = True
    boot.data.materials.append(WHITE)
    tube(f"BootGlow{sgn}", [(sgn*0.07 - 0.06, -0.145, 0.03), (sgn*0.07 + 0.06, -0.145, 0.03)], 0.003, GLOW)

# ---- lights / world / cameras ----
sc = bpy.context.scene
sc.render.engine = 'CYCLES'
sc.cycles.samples = 64
sc.cycles.use_denoising = False
sc.render.resolution_x = 512; sc.render.resolution_y = 512
sc.world = bpy.data.worlds.new("World"); sc.world.color = (0.85, 0.85, 0.87)
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", 'SUN'))
sun.data.energy = 2.0; sun.rotation_euler = (math.radians(50), 0, math.radians(30))
bpy.context.collection.objects.link(sun)
for name, loc, en in (("Key", (2.5, -2.5, 3.0), 250), ("Fill", (-2.5, -2.0, 2.0), 120), ("Rim", (0, 3.0, 2.5), 150)):
    l = bpy.data.objects.new(name, bpy.data.lights.new(name, 'AREA'))
    l.data.energy = en; l.data.shape = 'DISK'; l.data.size = 1.5
    l.location = loc
    d = Vector((0, 0, 1.0)) - Vector(loc)
    l.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    bpy.context.collection.objects.link(l)

def render(name, loc, target):
    bpy.ops.object.camera_add(location=loc)
    cam = bpy.context.active_object
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    sc.camera = cam
    sc.render.filepath = f"{OUT}/Aisha_future_{name}.png"
    bpy.ops.render.render(write_still=True)
    print(f"[FUTURE] rendered {name}")

render("front", (0, -2.6, 1.05), (0, 0, 0.9))
render("face", (0, -0.95, 1.52), (0, 0, 1.5))
bpy.ops.wm.save_as_mainfile(filepath=f"{OUT}/Aisha_future.blend")
print("[FUTURE] DONE")
