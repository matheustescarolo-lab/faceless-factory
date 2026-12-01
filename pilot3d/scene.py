"""Piloto 3D (Blender/Cycles): historia de las ventanas de avion. Uso:
python scene.py <toma 1|2|3> <frame_inicio> <frame_fin> <salida_dir> [muestras]
"""
import math, sys
from pathlib import Path
import bpy
from mathutils import Vector

SHOT, F0, F1, OUT = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
SAMPLES = int(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5].isdigit() else 24
FPS, W, H = 24, 540, 960


# ---------------- utilidades ----------------
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.fps = FPS
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.film_transparent = False
    return sc


def mat(name, color, rough=0.55, emit=None, strength=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


def put(obj, m=None, parent=None, smooth=True):
    if m:
        obj.data.materials.append(m)
    if parent:
        obj.parent = parent
    if smooth and obj.type == "MESH":
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj


def sphere(r, loc, m=None, parent=None, scale=(1, 1, 1), seg=24):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=seg, ring_count=seg // 2)
    o = bpy.context.object
    o.scale = scale
    return put(o, m, parent)


def capsule(r, depth, loc, m=None, parent=None, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=depth, location=loc, rotation=rot, vertices=24)
    o = bpy.context.object
    bev = o.modifiers.new("b", "BEVEL"); bev.width = r * 0.9; bev.segments = 4; bev.limit_method = "ANGLE"
    return put(o, m, parent)


def box(size, loc, m=None, parent=None, rot=(0, 0, 0), bevel=0.0, smooth=False):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.object
    o.scale = size
    if bevel:
        bev = o.modifiers.new("b", "BEVEL"); bev.width = bevel; bev.segments = 3
    return put(o, m, parent, smooth=smooth)


def empty(name, loc, parent=None):
    o = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(o)
    o.location = loc
    if parent:
        o.parent = parent
    return o


def key(obj, frame, **props):
    for k, v in props.items():
        setattr(obj, k, v)
        obj.keyframe_insert(k, frame=frame)


def smooth_keys():
    for a in bpy.data.actions:
        for fc in getattr(a, "fcurves", []):
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.easing = "AUTO"


def area(loc, rot, energy, size, color=(1, 1, 1)):
    bpy.ops.object.light_add(type="AREA", location=loc, rotation=rot)
    l = bpy.context.object
    l.data.energy, l.data.size, l.data.color = energy, size, color
    return l


def world(color, strength=1.0):
    w = bpy.data.worlds.new("w"); bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (*color, 1); bg.inputs[1].default_value = strength


def camera(loc, look, lens=32):
    bpy.ops.object.camera_add(location=loc)
    cam = bpy.context.object
    cam.data.lens = lens
    tgt = empty("cam_target", look)
    c = cam.constraints.new("TRACK_TO"); c.target = tgt; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
    bpy.context.scene.camera = cam
    return cam, tgt


# ---------------- personaje del canal (muneco tipo juguete) ----------------
def kid(loc, shirt=(0.10, 0.45, 0.30), hair=(0.12, 0.07, 0.04), skin=(0.93, 0.74, 0.58), pants=(0.12, 0.14, 0.25)):
    S, Hm, Sk, P = mat("shirt", shirt, 0.7), mat("hair", hair, 0.6), mat("skin", skin, 0.5), mat("pants", pants, 0.7)
    shoe, eye = mat("shoe", (0.95, 0.95, 0.95), 0.4), mat("eye", (0.02, 0.02, 0.02), 0.2)
    root = empty("kid", loc)
    capsule(0.22, 0.55, (0, 0, 0.78), S, root)                         # torso
    head = empty("head", (0, 0, 1.08), root)
    sphere(0.27, (0, 0, 0.22), Sk, head, scale=(1, 0.95, 1.0))        # cabeza
    sphere(0.285, (0, 0.03, 0.29), Hm, head, scale=(1.0, 1.0, 0.72))  # pelo (casco)
    for x in (-0.09, 0.09):
        sphere(0.035, (x, -0.255, 0.2), eye, head, seg=12)            # ojos de punto
    parts = {}
    for side, x in (("L", -0.27), ("R", 0.27)):
        sh = empty("sh" + side, (x, 0, 1.0), root)                     # hombro
        capsule(0.075, 0.42, (0, 0, -0.2), S, sh)
        sphere(0.075, (0, 0, -0.44), Sk, sh, seg=12)                   # mano
        hip = empty("hip" + side, (x * 0.42, 0, 0.52), root)           # cadera
        capsule(0.09, 0.42, (0, 0, -0.2), P, hip)
        box((0.17, 0.27, 0.1), (0, -0.04, -0.45), shoe, hip, bevel=0.04, smooth=True)
        parts[side] = (sh, hip)
    return root, head, parts


# ---------------- tomas ----------------
def shot_cabin(sc):
    """Toma 1: el muneco mira por la ventana ovalada; nubes pasan afuera."""
    world((0.55, 0.72, 0.95), 0.6)
    wall_m, seat_m, frame_m = mat("wall", (0.86, 0.84, 0.8), 0.7), mat("seat", (0.12, 0.2, 0.42), 0.8), mat("fr", (0.7, 0.7, 0.72), 0.4)
    # pared lateral del avion (curva simple) con hueco ovalado
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 1.2, 1.4)); wall = bpy.context.object
    wall.scale = (6, 0.12, 3)
    bpy.ops.mesh.primitive_cylinder_add(radius=1, depth=1, location=(0.95, 1.2, 1.5), rotation=(math.pi / 2, 0, 0), vertices=48)
    hole = bpy.context.object; hole.scale = (0.42, 0.6, 1); hole.display_type = "WIRE"; hole.hide_render = True
    bm = wall.modifiers.new("hole", "BOOLEAN"); bm.object = hole; bm.operation = "DIFFERENCE"
    put(wall, wall_m, smooth=False)
    bpy.ops.mesh.primitive_torus_add(location=(0.95, 1.12, 1.5), rotation=(math.pi / 2, 0, 0), major_radius=1, minor_radius=0.07)
    tor = bpy.context.object; tor.scale = (0.43, 0.61, 0.6); put(tor, frame_m)
    box((6, 6, 0.1), (0, -1.5, -0.05), mat("floor", (0.35, 0.33, 0.36), 0.8))   # piso
    box((6, 6, 0.1), (0, -1.5, 2.9), wall_m)                                      # techo
    # asientos
    for x in (0.0, -1.0):
        box((0.85, 0.7, 0.2), (x, 0.55, 0.42), seat_m, bevel=0.07, smooth=True)
        box((0.85, 0.18, 1.0), (x, 0.95, 1.0), seat_m, bevel=0.08, smooth=True)
        box((0.1, 0.6, 0.12), (x + 0.45, 0.5, 0.72), seat_m, bevel=0.03, smooth=True)
    # cielo y nubes afuera
    box((14, 0.1, 8), (0, 5, 1.5), mat("sky", (0.4, 0.62, 0.95), emit=(0.45, 0.68, 1.0), strength=2.2))
    cloud_m = mat("cloud", (1, 1, 1), 0.9, emit=(1, 1, 1), strength=0.6)
    clouds = empty("clouds", (0, 0, 0))
    for i, (x, z, r) in enumerate([(-2, 1.4, 0.5), (-1.4, 1.6, 0.4), (0.2, 1.2, 0.55), (1.1, 1.8, 0.35), (2.4, 1.3, 0.5), (3.4, 1.7, 0.4)]):
        bpy.ops.mesh.primitive_ico_sphere_add(radius=r, subdivisions=2, location=(x, 3.5, z))
        c = bpy.context.object; c.scale = (1.6, 1, 0.8); put(c, cloud_m, clouds, smooth=False)
    key(clouds, F0, location=(1.5, 0, 0)); key(clouds, F0 + 96, location=(-2.5, 0, 0))
    # muneco sentado mirando la ventana
    root, head, parts = kid((0.0, 0.62, 0.0))
    for side in "LR":
        parts[side][1].rotation_euler = (math.radians(-88), 0, 0)    # piernas sentadas
    key(head, F0, rotation_euler=(0, 0, math.radians(-10)))
    key(head, F0 + 30, rotation_euler=(0, 0, math.radians(-10)))
    key(head, F0 + 50, rotation_euler=(math.radians(10), 0, math.radians(70)))   # voltea a la ventana
    shR = parts["R"][0]
    key(shR, F0 + 48, rotation_euler=(0, 0, 0))
    key(shR, F0 + 66, rotation_euler=(math.radians(-70), math.radians(-20), math.radians(10)))   # senala la ventana
    area((-1.8, -2.2, 2.7), (math.radians(55), 0, math.radians(-40)), 260, 3, (1.0, 0.88, 0.75))
    area((0.95, 2.0, 1.5), (math.radians(-90), 0, 0), 180, 1.2, (0.7, 0.85, 1.0))
    cam, tgt = camera((-0.3, -2.8, 1.3), (0.35, 0.7, 1.15), lens=30)
    key(cam, F0, location=(-0.5, -3.1, 1.25)); key(cam, F0 + 96, location=(-0.1, -2.3, 1.4))
    key(tgt, F0, location=(0.3, 0.7, 1.1)); key(tgt, F0 + 96, location=(0.55, 0.8, 1.3))


def jet(loc, body=(0.92, 0.93, 0.95), stripe=(0.1, 0.25, 0.55), square=True):
    B, St, Wn = mat("jetb", body, 0.35), mat("jets", stripe, 0.4), mat("win", (0.05, 0.08, 0.12), 0.1)
    root = empty("jet", loc)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.45, depth=5, location=(0, 0, 0), rotation=(0, math.pi / 2, 0), vertices=24)
    put(bpy.context.object, B, root)
    sphere(0.45, (2.5, 0, 0), B, root, scale=(1.6, 1, 1))                             # nariz
    bpy.ops.mesh.primitive_cone_add(radius1=0.45, radius2=0.12, depth=1.6, location=(-3.3, 0, 0.12), rotation=(0, -math.pi / 2, 0), vertices=24)
    put(bpy.context.object, B, root)
    box((1.4, 5.2, 0.08), (0.1, 0, -0.15), B, root, rot=(0, 0, math.radians(0)), bevel=0.03)  # alas
    box((0.9, 0.08, 1.0), (-3.6, 0, 0.6), St, root, bevel=0.03)                         # cola
    box((0.6, 1.8, 0.06), (-3.6, 0, 0.2), B, root, bevel=0.02)
    box((5.2, 0.92, 0.08), (0, 0, -0.08), St, root)                                    # franja
    for i in range(9):                                                                 # ventanas cuadradas (1952)
        x = 1.8 - i * 0.42
        if square:
            box((0.17, 0.05, 0.17), (x, -0.44, 0.17), Wn, root)
        else:
            sphere(0.09, (x, -0.44, 0.17), Wn, root, scale=(0.8, 0.3, 1.1))
    return root


def shot_jet(sc):
    """Toma 2: el primer jet comercial cruzando el atardecer."""
    world((0.35, 0.25, 0.45), 0.5)
    sky = box((120, 0.1, 80), (0, 30, 0), None)
    m = bpy.data.materials.new("skygrad"); m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    tc, sep, ramp = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeSeparateXYZ"), nt.nodes.new("ShaderNodeValToRGB")
    em, out = nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0]); nt.links.new(sep.outputs["Z"], ramp.inputs[0])
    ramp.color_ramp.elements[0].position = 0.42; ramp.color_ramp.elements[0].color = (1.0, 0.45, 0.2, 1)
    ramp.color_ramp.elements[1].position = 0.62; ramp.color_ramp.elements[1].color = (0.25, 0.25, 0.6, 1)
    nt.links.new(ramp.outputs[0], em.inputs[0]); em.inputs[1].default_value = 1.4
    nt.links.new(em.outputs[0], out.inputs[0]); sky.data.materials.append(m)
    cloud_m = mat("cloud2", (1, 0.85, 0.78), 0.95)
    import random
    random.seed(3)
    for i in range(26):
        bpy.ops.mesh.primitive_ico_sphere_add(radius=random.uniform(0.8, 2.2), subdivisions=1,
                                              location=(random.uniform(-25, 25), random.uniform(4, 22), random.uniform(-6, 1)))
        c = bpy.context.object; c.scale = (2.2, 1.2, 0.7); put(c, cloud_m, smooth=False)
        for k in range(3):
            bpy.ops.mesh.primitive_ico_sphere_add(radius=c.dimensions.z * 0.45, subdivisions=1,
                location=(c.location.x + random.uniform(-1.5, 1.5), c.location.y, c.location.z + random.uniform(0.2, 0.9)))
            put(bpy.context.object, cloud_m, smooth=False)
    j = jet((0, 0, 0), stripe=(0.05, 0.15, 0.45))
    key(j, F0, location=(-6, 0, 0.2), rotation_euler=(math.radians(-4), 0, math.radians(0)))
    key(j, F0 + 96, location=(6, 0, 0.8), rotation_euler=(math.radians(4), math.radians(-3), 0))
    area((3, -6, 8), (math.radians(40), 0, math.radians(20)), 900, 6, (1, 0.8, 0.6))
    area((-4, -5, -2), (math.radians(110), 0, math.radians(-30)), 250, 6, (0.5, 0.55, 1.0))
    cam, tgt = camera((-3, -11, 1.2), (0, 0, 0.3), lens=40)
    key(cam, F0, location=(-4, -11, 1.0)); key(cam, F0 + 96, location=(4, -10, 1.6))
    key(tgt, F0, location=(-5.5, 0, 0.3)); key(tgt, F0 + 96, location=(5.5, 0, 0.8))


def shot_crack(sc):
    """Toma 3: ventana cuadrada; la grieta nace en la esquina de 90 grados."""
    world((0.08, 0.1, 0.18), 0.4)
    B = mat("skin_jet", (0.85, 0.86, 0.9), 0.35)
    box((6, 0.2, 6), (0, 0.2, 1.5), B, smooth=False)                                      # fuselaje (pared)
    box((1.1, 0.25, 1.1), (0, 0.15, 1.5), mat("glass", (0.05, 0.1, 0.18), 0.05))           # ventana cuadrada
    box((1.3, 0.22, 1.3), (0, 0.17, 1.5), mat("frame2", (0.55, 0.56, 0.6), 0.4), bevel=0.02)
    for x in (-0.25, 0.25):                                                                # remaches
        for z in range(-5, 6):
            sphere(0.03, (x * 4, 0.08, 1.5 + z * 0.25), mat("riv", (0.6, 0.6, 0.65), 0.3), seg=8)
    red = mat("crack", (0.5, 0.02, 0.01), 0.3, emit=(1, 0.06, 0.02), strength=3)
    # grieta continua que nace en la esquina de 90 grados (0.55, 2.05) y se ramifica
    P = {0: (0.55, 2.05), 1: (0.82, 2.28), 2: (1.08, 2.36), 3: (1.35, 2.72), 4: (0.98, 2.02), 5: (1.3, 2.2), 6: (0.7, 2.55)}
    for i, (u, v) in enumerate([(0, 1), (1, 2), (2, 3), (1, 4), (2, 5), (1, 6)]):
        (x0, z0), (x1, z1) = P[u], P[v]
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x0, 0.06, z0), rotation=(0, -math.atan2(z1 - z0, x1 - x0), 0))
        c = bpy.context.object
        for vt in c.data.vertices:
            vt.co.x += 0.5                                   # origen en el inicio del segmento
        put(c, red, smooth=False)
        ln = math.hypot(x1 - x0, z1 - z0)
        start = F0 + 10 + [0, 12, 24, 14, 28, 18][i]
        key(c, start, scale=(0.001, 0.035, 0.035)); key(c, start + 12, scale=(ln, 0.035, 0.035))
    glow = area((1.0, -0.8, 2.4), (math.radians(80), 0, 0), 0, 0.8, (1, 0.15, 0.05))
    glow.data.keyframe_insert("energy", frame=F0 + 10)
    for f, e in ((F0 + 30, 35), (F0 + 45, 12), (F0 + 60, 45), (F0 + 75, 18), (F0 + 95, 50)):
        glow.data.energy = e; glow.data.keyframe_insert("energy", frame=f)
    area((-2, -4, 3), (math.radians(55), 0, math.radians(-25)), 300, 4, (0.75, 0.8, 1.0))
    cam, tgt = camera((-0.6, -4.2, 1.2), (0.55, 0, 1.95), lens=42)
    key(cam, F0, location=(-1.0, -4.8, 1.2)); key(cam, F0 + 96, location=(0.1, -3.6, 1.7))


sc = reset()
{1: shot_cabin, 2: shot_jet, 3: shot_crack}[SHOT](sc)
smooth_keys()
Path(OUT).mkdir(parents=True, exist_ok=True)
import time
import os
ONLY = os.environ.get('ONLY')
RNG = [int(x) for x in sys.argv[sys.argv.index('--range') + 1:sys.argv.index('--range') + 3]] if '--range' in sys.argv else [F0, F1]
for f in ([int(ONLY)] if ONLY else range(RNG[0], RNG[1] + 1)):
    t = time.time()
    sc.frame_set(f)
    sc.render.filepath = f"{OUT}/s{SHOT}_{f:04d}.png"
    bpy.ops.render.render(write_still=True)
    print(f"frame {f} {time.time() - t:.1f}s", flush=True)
