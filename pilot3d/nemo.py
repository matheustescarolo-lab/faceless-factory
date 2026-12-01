"""Video 3D: Punto Nemo (guion cr13). Uso: python nemo.py <escena 0-11> <frames> <salida> [muestras] [--only N]"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from kit import *  # noqa

SC, T, OUT = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
SAMPLES = int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4].isdigit() else 10
ONLY = int(sys.argv[sys.argv.index("--only") + 1]) if "--only" in sys.argv else None

NIGHT = (0.015, 0.02, 0.04)
GOLD = (1.0, 0.72, 0.2)
CYAN = (0.3, 0.85, 1.0)


def boat(loc, parent=None):
    root = empty("boat", loc, parent)
    hull = mat("hull", (0.75, 0.32, 0.18), 0.6)
    box((1.6, 0.7, 0.28), (0, 0, 0.1), hull, root, bevel=0.12, smooth=True)
    box((1.4, 0.5, 0.05), (0, 0, 0.25), mat("deck", (0.55, 0.38, 0.22), 0.7), root)
    cyl(0.03, 1.6, (0.35, 0.1, 1.0), mat("mast", (0.4, 0.3, 0.2)), root, verts=8)
    me = bpy.data.meshes.new("sail"); me.from_pydata([(0.35, 0.12, 1.75), (0.35, 0.12, 0.35), (-0.45, 0.12, 0.4)], [], [(0, 1, 2)])
    so = bpy.data.objects.new("sail", me); bpy.context.collection.objects.link(so); put(so, mat("sail", (0.95, 0.93, 0.88), 0.8), root, smooth=False)
    return root


def bob(o, T, amp=0.05, rot=4):
    z0 = o.location.z
    for f in range(0, T + 1, 12):
        key(o, f, location=(o.location.x, o.location.y, z0 + amp * math.sin(f / 12 * math.pi / 1.5)),
            rotation_euler=(math.radians(rot * math.sin(f / 18)), math.radians(rot * 0.6 * math.cos(f / 15)), o.rotation_euler.z))


def sailor(loc, parent=None):
    c = character(loc, shirt=(0.95, 0.55, 0.12), hair=(0.1, 0.06, 0.03))
    c["root"].parent = parent
    c["root"].scale = (0.55, 0.55, 0.55)
    return c


def globe(r=2.2, loc=(0, 0, 0)):
    root = empty("globe", loc)
    ico(r, (0, 0, 0), mat("oceanG", (0.04, 0.2, 0.45), 0.35), root, sub=3)
    land = mat("land", (0.25, 0.45, 0.2), 0.8)
    random.seed(4)
    for (th, ph, s) in [(0.3, 0.9, 0.9), (0.9, 1.2, 0.7), (2.2, 0.8, 1.0), (2.7, 1.3, 0.6), (4.4, 1.0, 0.8), (5.4, 2.2, 0.5), (1.5, 2.1, 0.45)]:
        p = (r * math.sin(ph) * math.cos(th), r * math.sin(ph) * math.sin(th), r * math.cos(ph))
        o = ico(s, p, land, root, scale=(1, 1, 0.35), sub=1)
        o.rotation_euler = Vector((0, 0, 1)).rotation_difference(Vector(p).normalized()).to_euler()
    return root


def iss(loc, scale=1.0):
    root = empty("iss", loc)
    metal, panel = mat("issm", (0.85, 0.85, 0.88), 0.35, metal=0.4), mat("panel", (0.06, 0.12, 0.35), 0.25, emit=(0.05, 0.1, 0.3), strength=0.6)
    box((4.2, 0.12, 0.12), (0, 0, 0), metal, root)                                   # viga
    for x in (-1.7, -1.15, 1.15, 1.7):
        for y in (-0.75, 0.75):
            box((0.45, 1.2, 0.02), (x, y, 0), panel, root)
    for i, x in enumerate((-0.5, 0, 0.5)):
        cyl(0.17, 0.6, (x, 0, -0.25), metal, root, rot=(math.radians(90), 0, 0), verts=14)
    root.scale = (scale, scale, scale)
    return root


def satellite(loc, rot=(0, 0, 0), parent=None):
    root = empty("sat", loc, parent)
    box((0.35, 0.35, 0.45), (0, 0, 0), mat("gold", (0.8, 0.6, 0.2), 0.3, metal=0.8), root, bevel=0.02)
    for x in (-0.55, 0.55):
        box((0.6, 0.02, 0.3), (x, 0, 0), mat("pan2", (0.08, 0.15, 0.4), 0.3), root)
    cone(0.12, 0.0, 0.2, (0, 0, 0.33), mat("dish", (0.9, 0.9, 0.9)), root)
    root.rotation_euler = rot
    return root


def fire_trail(parent, length=2.5):
    m = mat("fire", (1, 0.3, 0.05), emit=(1, 0.32, 0.04), strength=4)
    cone(0.25, 0.0, length, (0, 0, length / 2 + 0.2), m, parent, verts=12)
    point((0, 0, 0.3), 60, (1, 0.5, 0.2)).parent = parent


def dashed(p0, p1, m, n=14, parent=None, grow=None):
    """Linea punteada de p0 a p1; grow=(f0,f1) la hace aparecer progresivamente."""
    p0, p1 = Vector(p0), Vector(p1)
    for i in range(n):
        a, b = p0.lerp(p1, i / n), p0.lerp(p1, (i + 0.55) / n)
        o = cyl(0.025, (b - a).length, (a + b) / 2, m, parent, verts=6)
        o.rotation_euler = Vector((0, 0, 1)).rotation_difference((b - a).normalized()).to_euler()
        if grow:
            f = int(grow[0] + (grow[1] - grow[0]) * i / n)
            key(o, max(0, f - 1), scale=(0, 0, 0)); key(o, f, scale=(1, 1, 1))


def island(loc, s=1.0):
    root = empty("isl", loc)
    rock, sand = mat("rock", (0.35, 0.3, 0.27), 0.9), mat("sand", (0.85, 0.75, 0.5), 0.9)
    ico(0.9 * s, (0, 0, -0.35 * s), sand, root, scale=(1.4, 1.1, 0.5))
    ico(0.5 * s, (0.2 * s, 0.1 * s, 0.05), rock, root, scale=(1, 0.9, 0.9))
    cyl(0.04 * s, 0.8 * s, (-0.35 * s, -0.1 * s, 0.35 * s), mat("trunk", (0.45, 0.3, 0.18)), root, rot=(0, math.radians(12), 0), verts=6)
    for k in range(5):
        lf = cone(0.25 * s, 0.0, 0.6 * s, (-0.27 * s, -0.1 * s, 0.75 * s), mat("leaf", (0.2, 0.55, 0.2), 0.8), root,
                  rot=(math.radians(70), 0, math.radians(k * 72)), verts=4)
    return root


def orbit_cam(T, center, r0, r1, z0, z1, a0, a1, lens=32, look_z=0):
    cam, tgt = camera((0, -r0, z0), (center[0], center[1], center[2] + look_z), lens)
    for f in (0, T):
        p = f / T
        r, z, a = r0 + (r1 - r0) * p, z0 + (z1 - z0) * p, math.radians(a0 + (a1 - a0) * p)
        key(cam, f, location=(center[0] + r * math.sin(a), center[1] - r * math.cos(a), z))
    return cam, tgt


def sea_scene(T, size=8):
    world(NIGHT, 1.0)
    stars(260, 45, seed=SC)
    ocean(size, (0, 0, 0), seed=SC + 3)
    studio(220)


# ---------------- escenas ----------------
def s0():  # gancho: el marinero solo en medio del oceano, mira al cielo
    sea_scene(T)
    b = boat((0, 0, 0)); bob(b, T)
    c = sailor((-0.2, -0.05, -0.02), b); sit(c); anim_alive(c, T, 1)
    look_up(c, int(T * 0.45), int(T * 0.65), 40); surprised(c, int(T * 0.7))
    beacon((2.6, 2.2, 0), GOLD, 0.0)
    orbit_cam(T, (0, 0, 0.6), 4.5, 3.2, 1.6, 1.2, -25, 10, lens=35)


def s1():  # globo: marcador en el Pacifico Sur
    world(NIGHT, 1.0); stars(260, 45, seed=11); studio(260)
    g = globe(2.2)
    key(g, 0, rotation_euler=(0, 0, math.radians(-30))); key(g, T, rotation_euler=(0, 0, math.radians(15)))
    m = empty("mark", (0, -2.2, -0.9), g)
    beacon((0, -2.2, -0.9), GOLD, 0.6)
    bpy.context.object.parent = g
    orbit_cam(T, (0, 0, 0), 12.0, 10.5, -2.5, -1.8, -10, 0, lens=38, look_z=-0.3)


def s2():  # polo de inaccesibilidad: disco de oceano, marcador al centro, anillos
    world(NIGHT, 1.0); stars(200, 45, seed=12); studio(240)
    cyl(3.0, 0.5, (0, 0, -0.25), mat("slab2", (0.12, 0.1, 0.09), 0.9), verts=48)
    bpy.ops.mesh.primitive_circle_add(vertices=48, radius=3.0, fill_type="NGON", location=(0, 0, 0.01))
    put(bpy.context.object, mat("sea2", (0.04, 0.22, 0.45), 0.3), smooth=False)
    beacon((0, 0, 0), GOLD, 0.9); pulse_ring((0, 0, 0.03), GOLD, 0, 40, n=T // 10 + 2, rmax=2.6)
    orbit_cam(T, (0, 0, 0), 6.5, 5.2, 5.0, 4.2, -20, 15, lens=32)


def s3():  # 2,688 km: lineas a las tres islas
    world(NIGHT, 1.0); stars(200, 45, seed=13); studio(240)
    cyl(3.6, 0.5, (0, 0, -0.25), mat("slab3", (0.12, 0.1, 0.09), 0.9), verts=48)
    bpy.ops.mesh.primitive_circle_add(vertices=48, radius=3.6, fill_type="NGON", location=(0, 0, 0.01))
    put(bpy.context.object, mat("sea3", (0.04, 0.22, 0.45), 0.3), smooth=False)
    beacon((0, 0, 0), GOLD, 0.8)
    lm = mat("line", CYAN, emit=CYAN, strength=6)
    for k, a in enumerate((90, 210, 330)):
        p = (3.0 * math.cos(math.radians(a)), 3.0 * math.sin(math.radians(a)), 0.05)
        island(p, 0.45)
        dashed((0, 0, 0.08), (p[0] * 0.85, p[1] * 0.85, 0.08), lm, 12, grow=(8 + k * 8, int(T * 0.6) + k * 6))
    orbit_cam(T, (0, 0, 0), 9.5, 8.5, 7.0, 6.2, 10, 35, lens=28)


def s4():  # islas desiertas, sin habitantes
    sea_scene(T, 10)
    island((0, 0, 0), 1.3); island((3.5, 3.0, 0), 0.7); island((-3.2, 2.5, 0), 0.6)
    gull = mat("gull", (0.95, 0.95, 0.95))
    for k in range(3):
        g = cone(0.18, 0, 0.05, (0, 0, 2.2 + k * 0.3), gull, rot=(0, 0, 0), verts=3)
        key(g, 0, location=(-2 + k, -1 + k * 0.5, 2.2 + k * 0.3)); key(g, T, location=(2.5 + k, 1 + k * 0.5, 2.4 + k * 0.3))
    orbit_cam(T, (0, 0, 0.5), 7.0, 5.5, 2.8, 2.0, -35, -5, lens=35)


def s5():  # mira hacia arriba: punto brillante cruzando el cielo
    sea_scene(T)
    b = boat((0, 0, 0)); bob(b, T)
    c = sailor((-0.2, -0.05, -0.02), b); sit(c); anim_alive(c, T, 5)
    look_up(c, 4, int(T * 0.3), 45); point_up(c, int(T * 0.4))
    dot = sphere(0.12, (0, 0, 0), mat("dot", (1, 1, 1), emit=(1, 1, 0.9), strength=20), seg=10)
    key(dot, 0, location=(-6, 6, 7)); key(dot, T, location=(6, 4, 8))
    orbit_cam(T, (0, 0.3, 1.2), 3.4, 3.0, 0.45, 0.4, -6, 2, lens=24, look_z=1.4)


def s6():  # astronautas a 400 km
    world(NIGHT, 1.0); stars(260, 45, seed=16); studio(280)
    ocean(8, (0, 0, -6), seed=7)
    b = boat((0, 0, -6)); bob(b, T)
    st = iss((0, 0, 2.5), 0.9)
    key(st, 0, location=(-4, 0, 2.5)); key(st, T, location=(3, 0, 2.6))
    a = character((0, 0.9, 2.2), suit=(0.95, 0.95, 0.95), helmet=True, skin=SKINS[1])
    a["root"].parent = st; a["root"].scale = (0.45,) * 3; a["root"].location = (0.6, 0.9, -0.7)
    anim_alive(a, T, 6); wave(a, int(T * 0.3), T)
    key(a["root"], 0, rotation_euler=(math.radians(-15), 0, math.radians(20))); key(a["root"], T, rotation_euler=(math.radians(10), 0, math.radians(-10)))
    dashed((0, 0, -5.6), (0, 0, 1.9), mat("vline", GOLD, emit=GOLD, strength=6), 16, grow=(6, int(T * 0.55)))
    cam, tgt = camera((5.5, -9.5, -1.2), (0, 0, -1.4), 30)
    key(cam, 0, location=(6.0, -10.5, -1.6)); key(cam, T, location=(4.5, -9.0, -0.8))


def s7():  # comparacion: 400 arriba vs 2,688 a lo lejos (escala real 1 : 6.7)
    world(NIGHT, 1.0); stars(200, 45, seed=17); studio(260)
    box((7.6, 2.4, 0.4), (0.4, 0, -0.2), mat("slab7", (0.12, 0.1, 0.09), 0.9), bevel=0.05)
    box((7.6, 2.4, 0.02), (0.4, 0, 0.01), mat("sea7", (0.04, 0.22, 0.45), 0.3))
    b = boat((-2.6, 0, 0.02)); b.scale = (0.45,) * 3
    up = box((0.18, 0.18, 1), (-2.6, -0.4, 0.5), mat("upb", CYAN, emit=CYAN, strength=2.2))
    side = box((1, 0.18, 0.18), (-2.4, 0.5, 0.2), mat("sdb", GOLD, emit=GOLD, strength=2.2))
    H_up = 0.7
    L_side = H_up * 2688 / 400          # misma escala: 400 km arriba vs 2,688 km a tierra
    key(up, 0, scale=(0.18, 0.18, 0.001), location=(-2.6, -0.4, 0.3)); key(up, int(T * 0.35), scale=(0.18, 0.18, H_up), location=(-2.6, -0.4, 0.3 + H_up / 2))
    key(side, int(T * 0.3), scale=(0.001, 0.18, 0.18), location=(-2.4, 0.5, 0.2)); key(side, int(T * 0.85), scale=(L_side, 0.18, 0.18), location=(-2.4 + L_side / 2, 0.5, 0.2))
    island((-2.4 + L_side + 0.35, 0.5, 0), 0.35)
    cam, tgt = camera((0, -6.6, 3.6), (0.0, 0, 0.35), 26)
    key(cam, 0, location=(-0.4, -6.4, 3.4)); key(cam, T, location=(0.4, -6.9, 3.8))


def s8():  # cementerio espacial: satelites cayendo con fuego
    sea_scene(T, 10)
    random.seed(8)
    for k in range(5):
        s = satellite((0, 0, 0), rot=(random.uniform(0, 1), random.uniform(0, 1), 0))
        fire_trail(s, 2.0)
        x, y = random.uniform(-3, 3), random.uniform(-1, 3)
        f0 = int(k * T / 7)
        key(s, f0, location=(x - 3, y, 9)); key(s, f0 + int(T * 0.55), location=(x, y, 0.1))
        key(s, f0 + int(T * 0.55) + 2, scale=(0, 0, 0))
        key(s, f0, scale=(1, 1, 1)); key(s, f0 + int(T * 0.55) + 1, scale=(1, 1, 1))
    orbit_cam(T, (0, 1, 2.5), 10, 9, 2.5, 2.0, -15, 5, lens=28, look_z=0.5)


def s9():  # naves en el fondo: corte del oceano
    world(NIGHT, 1.0); stars(150, 45, seed=19); studio(240, (0.3, 0.6, 1.0))
    box((7, 4, 3.2), (0, 0, -1.6), mat("water", (0.03, 0.18, 0.4), 0.1, alpha=0.55))
    box((7, 4, 0.6), (0, 0, -3.5), mat("seabed", (0.25, 0.2, 0.15), 0.95), bevel=0.05)
    random.seed(9)
    for k in range(6):
        satellite((random.uniform(-2.8, 2.8), random.uniform(-1.2, 1.2), -3.0), rot=(random.uniform(0, 1.2), random.uniform(0, 1), random.uniform(0, 3)))
    st = iss((0.5, 0.3, -3.0), 0.45); st.rotation_euler = (0.3, 0.2, 0.6)
    fish = mat("fish", (1, 0.6, 0.2))
    for k in range(4):
        f = sphere(0.1, (0, 0, 0), fish, scale=(1.8, 0.6, 0.8), seg=10)
        key(f, 0, location=(-3, -1 + k * 0.6, -1.0 - k * 0.4)); key(f, T, location=(3, -0.8 + k * 0.6, -1.2 - k * 0.4))
    point((0, -1, -2.0), 120, (0.3, 0.7, 1.0), 1.0)
    orbit_cam(T, (0, 0, -2.2), 7.0, 6.0, 0.5, -0.5, -30, -5, lens=30)
    area((0, -3, 2), (math.radians(30), 0, 0), 300, 5, (0.6, 0.8, 1.0))


def s10():  # la estacion bajara ahi
    sea_scene(T, 10)
    st = iss((0, 0, 0), 0.8)
    key(st, 0, location=(-5, 0, 9), rotation_euler=(0.2, 0.3, 0.2)); key(st, T, location=(1.5, 0, 2.5), rotation_euler=(0.6, 0.5, 0.4))
    tr = empty("tr", (0, 0, 0), st); fire_trail(tr, 3.5); tr.rotation_euler = (0, math.radians(-35), 0)
    beacon((2, 0, 0), GOLD, 0.0)
    orbit_cam(T, (0, 0, 3), 11, 9, 1.5, 1.8, -10, 10, lens=28, look_z=0.5)


def s11():  # cierre: el marinero saluda, la estacion pasa arriba
    sea_scene(T)
    b = boat((0, 0, 0)); bob(b, T)
    c = sailor((-0.2, -0.05, -0.02), b); sit(c); anim_alive(c, T, 11, talk=False)
    wave(c, int(T * 0.15), T)
    st = iss((0, 3, 6), 0.4); key(st, 0, location=(-6, 4, 6)); key(st, T, location=(6, 4, 6.4))
    orbit_cam(T, (0, 0, 0.8), 3.6, 3.0, 1.3, 1.1, 0, 8, lens=35)


from mathutils import Vector  # noqa: E402
sc = reset(SAMPLES)
[s0, s1, s2, s3, s4, s5, s6, s7, s8, s9, s10, s11][SC]()
for a in bpy.data.actions:
    for fc in getattr(a, "fcurves", []):
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
if ONLY is not None:
    render_range(sc, OUT, f"n{SC:02d}", ONLY, ONLY)
else:
    render_range(sc, OUT, f"n{SC:02d}", 0, T)
