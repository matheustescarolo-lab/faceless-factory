"""Kit 3D del canal: utilidades Blender + personaje con cara (ojos, cejas, pelo, boca) y animaciones simples."""
import math
import random
import bpy

W, H, FPS = 540, 960, 24


def reset(samples=10):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 3
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.fps = FPS
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    return sc


def mat(name, color, rough=0.55, emit=None, strength=1.0, alpha=1.0, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    return m


def put(o, m=None, parent=None, smooth=True):
    if m:
        o.data.materials.append(m)
    if parent:
        o.parent = parent
    if smooth and o.type == "MESH":
        for p in o.data.polygons:
            p.use_smooth = True
    return o


def sphere(r, loc, m=None, parent=None, scale=(1, 1, 1), seg=20, smooth=True):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=seg, ring_count=max(6, seg // 2))
    o = bpy.context.object; o.scale = scale
    return put(o, m, parent, smooth)


def ico(r, loc, m=None, parent=None, scale=(1, 1, 1), sub=1):
    bpy.ops.mesh.primitive_ico_sphere_add(radius=r, location=loc, subdivisions=sub)
    o = bpy.context.object; o.scale = scale
    return put(o, m, parent, smooth=False)


def cyl(r, depth, loc, m=None, parent=None, rot=(0, 0, 0), verts=20, bevel=0.0, smooth=True):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=depth, location=loc, rotation=rot, vertices=verts)
    o = bpy.context.object
    if bevel:
        b = o.modifiers.new("b", "BEVEL"); b.width = bevel; b.segments = 3; b.limit_method = "ANGLE"
    return put(o, m, parent, smooth)


def cone(r1, r2, depth, loc, m=None, parent=None, rot=(0, 0, 0), verts=16):
    bpy.ops.mesh.primitive_cone_add(radius1=r1, radius2=r2, depth=depth, location=loc, rotation=rot, vertices=verts)
    return put(bpy.context.object, m, parent, smooth=False)


def box(size, loc, m=None, parent=None, rot=(0, 0, 0), bevel=0.0, smooth=False):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.object; o.scale = size
    if bevel:
        b = o.modifiers.new("b", "BEVEL"); b.width = bevel; b.segments = 3
    return put(o, m, parent, smooth)


def torus(R, r, loc, m=None, parent=None, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_torus_add(location=loc, rotation=rot, major_radius=R, minor_radius=r, major_segments=48, minor_segments=8)
    return put(bpy.context.object, m, parent)


def empty(name, loc=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(o)
    o.location = loc
    if parent:
        o.parent = parent
    return o


def key(o, frame, **props):
    for k, v in props.items():
        setattr(o, k, v)
        o.keyframe_insert(k, frame=frame)


def area(loc, rot, energy, size, color=(1, 1, 1)):
    bpy.ops.object.light_add(type="AREA", location=loc, rotation=rot)
    l = bpy.context.object
    l.data.energy, l.data.size, l.data.color = energy, size, color
    return l


def point(loc, energy, color=(1, 1, 1), radius=0.2):
    bpy.ops.object.light_add(type="POINT", location=loc)
    l = bpy.context.object
    l.data.energy, l.data.color, l.data.shadow_soft_size = energy, color, radius
    return l


def world(color, strength=1.0):
    w = bpy.data.worlds.new("w"); bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (*color, 1); bg.inputs[1].default_value = strength


def camera(loc, look, lens=32):
    bpy.ops.object.camera_add(location=loc)
    cam = bpy.context.object; cam.data.lens = lens
    tgt = empty("cam_target", look)
    c = cam.constraints.new("TRACK_TO"); c.target = tgt; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
    bpy.context.scene.camera = cam
    return cam, tgt


def stars(n=220, radius=40, seed=1, zmin=-5):
    random.seed(seed)
    m = mat("star", (1, 1, 1), emit=(1, 0.97, 0.9), strength=6)
    root = empty("stars")
    for _ in range(n):
        th, ph = random.uniform(0, 2 * math.pi), random.uniform(0.05, math.pi / 2)
        x, y, z = radius * math.cos(th) * math.sin(ph), radius * math.sin(th) * math.sin(ph), radius * math.cos(ph)
        if z < zmin:
            continue
        ico(random.uniform(0.03, 0.09), (x, y, z), m, root, sub=0)
    return root


def studio(key_energy=300, rim_color=(0.5, 0.65, 1.0)):
    """Luz de maqueta: principal calida + contraluz frio, fondo oscuro."""
    area((-4, -5, 6), (math.radians(50), 0, math.radians(-35)), key_energy, 5, (1.0, 0.9, 0.8))
    area((4, 5, 4), (math.radians(-120), 0, math.radians(140)), key_energy * 0.6, 4, rim_color)


def slab(size=(6, 6, 0.6), loc=(0, 0, -0.3), color=(0.16, 0.12, 0.1)):
    """Base flotante de maqueta (corte de tierra)."""
    return box(size, loc, mat("slab", color, 0.9), bevel=0.05)


def ocean(size=6, loc=(0, 0, 0), seed=2, color=(0.05, 0.22, 0.45), segs=18, amp=0.06):
    """Oceano facetado (low poly) sobre una base."""
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=segs, y_subdivisions=segs, size=size, location=loc)
    o = bpy.context.object
    random.seed(seed)
    for v in o.data.vertices:
        v.co.z += random.uniform(-amp, amp)
    put(o, mat("sea", color, 0.25, metal=0.1), smooth=False)
    return o


def pulse_ring(loc, color=(1, 0.75, 0.2), start=0, period=36, n=40, rmax=1.6):
    """Anillos que se expanden desde un punto (marcador)."""
    m = mat("ring", color, emit=color, strength=6)
    for k in range(3):
        r = torus(1, 0.02, loc, m)
        f0 = start + k * period // 3
        while f0 < start + n * 10:
            key(r, f0, scale=(0.05, 0.05, 1)); key(r, f0 + period, scale=(rmax, rmax, 1))
            f0 += period
    return m


def beacon(loc, color=(1, 0.75, 0.2), h=1.2):
    m = mat("beacon", color, emit=color, strength=8)
    cyl(0.03, h, (loc[0], loc[1], loc[2] + h / 2), m, verts=8)
    sphere(0.09, (loc[0], loc[1], loc[2] + h), m, seg=10)
    point((loc[0], loc[1], loc[2] + h), 40, color)


# ---------------- personaje del canal ----------------
SKINS = [(0.93, 0.74, 0.58), (0.78, 0.56, 0.4), (0.55, 0.37, 0.25)]


def character(loc, shirt=(0.10, 0.45, 0.30), hair=(0.12, 0.07, 0.04), skin=SKINS[0], pants=(0.12, 0.14, 0.25),
              helmet=False, suit=None):
    """Muneco tipo juguete con ojos, cejas, pelo y boca. Devuelve dict de partes animables."""
    S = mat("shirt", suit or shirt, 0.7)
    P = mat("pants", suit or pants, 0.7)
    Hm, Sk = mat("hair", hair, 0.6), mat("skin", skin, 0.5)
    dark, white, lip = mat("eye", (0.02, 0.02, 0.02), 0.2), mat("eyew", (1, 1, 1), 0.3), mat("mouth", (0.35, 0.05, 0.06), 0.5)
    root = empty("char", loc)
    body = empty("body", (0, 0, 0), root)
    cyl(0.22, 0.55, (0, 0, 0.78), S, body, bevel=0.18)
    head = empty("head", (0, 0, 1.08), body)
    sphere(0.28, (0, 0, 0.22), Sk, head, scale=(1, 0.95, 1.0))
    sphere(0.295, (0, 0.035, 0.3), Hm, head, scale=(1.0, 1.0, 0.7))                 # pelo (casco)
    sphere(0.12, (0.1, -0.2, 0.42), Hm, head, scale=(1.3, 0.7, 0.5))                # fleco
    eyes, brows = [], []
    for x in (-0.095, 0.095):
        e = empty("eye", (x, -0.258, 0.22), head)
        sphere(0.042, (0, 0, 0), dark, e, seg=12)
        sphere(0.012, (0.012, -0.03, 0.014), white, e, seg=8)                           # brillo
        eyes.append(e)
        b = empty("brow", (x, -0.262, 0.31), head)
        box((0.085, 0.02, 0.022), (0, 0, 0), dark, b, rot=(0, math.radians(8 if x < 0 else -8), 0), bevel=0.008)
        brows.append(b)
    mouth = empty("mouth", (0, -0.262, 0.1), head)
    sphere(0.05, (0, 0, 0), lip, mouth, scale=(1.1, 0.4, 0.45), seg=12)
    if helmet:
        sphere(0.42, (0, 0, 0.22), mat("glass", (0.7, 0.85, 1), 0.05, alpha=0.25), head, seg=24)
    arms, legs = {}, {}
    for side, x in (("L", -0.28), ("R", 0.28)):
        sh = empty("sh" + side, (x, 0, 1.0), body)
        cyl(0.075, 0.42, (0, 0, -0.2), S, sh, bevel=0.06)
        sphere(0.075, (0, 0, -0.44), Sk if not suit else S, sh, seg=12)
        hip = empty("hip" + side, (x * 0.42, 0, 0.52), body)
        cyl(0.09, 0.42, (0, 0, -0.2), P, hip, bevel=0.07)
        box((0.17, 0.27, 0.1), (0, -0.04, -0.45), mat("shoe", (0.95, 0.95, 0.95), 0.4), hip, bevel=0.04, smooth=True)
        arms[side], legs[side] = sh, hip
    return dict(root=root, body=body, head=head, eyes=eyes, brows=brows, mouth=mouth, arms=arms, legs=legs)


def anim_alive(c, T, seed=0, talk=False):
    """Respirar, parpadear y (opcional) mover la boca."""
    random.seed(seed)
    for f in range(0, T + 1, 12):
        key(c["body"], f, location=(0, 0, 0.015 * math.sin(f / 12 * math.pi)))
    f = random.randint(10, 30)
    while f < T:
        for e in c["eyes"]:
            key(e, f - 1, scale=(1, 1, 1)); key(e, f + 1, scale=(1, 1, 0.1)); key(e, f + 3, scale=(1, 1, 1))
        f += random.randint(45, 80)
    if talk:
        for f in range(0, T, 4):
            key(c["mouth"], f, scale=(1, 1, random.choice([0.4, 1.6, 2.4, 1.0])))


def sit(c):
    for s in "LR":
        c["legs"][s].rotation_euler = (math.radians(-85), 0, 0)


def look_up(c, f0, f1, deg=35):
    key(c["head"], f0, rotation_euler=(0, 0, 0)); key(c["head"], f1, rotation_euler=(math.radians(-deg), 0, 0))
    for b in c["brows"]:
        key(b, f0, location=(b.location.x, b.location.y, 0.31)); key(b, f1, location=(b.location.x, b.location.y, 0.35))


def surprised(c, f0):
    for b in c["brows"]:
        key(b, f0, location=(b.location.x, b.location.y, 0.31)); key(b, f0 + 6, location=(b.location.x, b.location.y, 0.36))
    key(c["mouth"], f0, scale=(1, 1, 1)); key(c["mouth"], f0 + 6, scale=(0.8, 1, 3.0))


def wave(c, f0, f1, side="R"):
    a = c["arms"][side]
    key(a, f0, rotation_euler=(0, 0, 0))
    key(a, f0 + 8, rotation_euler=(0, math.radians(-160 if side == "R" else 160), 0))
    f = f0 + 8
    while f < f1:
        key(a, f + 5, rotation_euler=(0, math.radians(-135 if side == "R" else 135), 0))
        key(a, f + 10, rotation_euler=(0, math.radians(-165 if side == "R" else 165), 0))
        f += 10


def point_up(c, f0, side="R"):
    a = c["arms"][side]
    key(a, f0, rotation_euler=(0, 0, 0)); key(a, f0 + 10, rotation_euler=(0, math.radians(-170 if side == "R" else 170), 0))


def turn(c, f0, f1, deg):
    key(c["head"], f0, rotation_euler=c["head"].rotation_euler.copy())
    key(c["head"], f1, rotation_euler=(c["head"].rotation_euler.x, 0, math.radians(deg)))


def render_range(sc, out, name, f0, f1):
    import time
    from pathlib import Path
    Path(out).mkdir(parents=True, exist_ok=True)
    for f in range(f0, f1 + 1):
        t = time.time()
        sc.frame_set(f)
        sc.render.filepath = f"{out}/{name}_{f:04d}.png"
        bpy.ops.render.render(write_still=True)
        print(f"frame {name} {f} {time.time() - t:.1f}s", flush=True)
