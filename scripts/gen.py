# Generador procedural de prendas 3D (sudadera con capucha y cortavientos) para el diseñador de Aborigen.
# Uso: blender -b -P gen.py -- <sudadera|cortavientos> <carpeta_salida>
# Unidades: cm. Coordenadas Blender (Z arriba, el frente mira a -Y); el OBJ sale con Y arriba y frente +Z, como la polo.
import bpy, bmesh, math, sys, os
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
KIND, OUT = argv[0], argv[1]
os.makedirs(OUT, exist_ok=True)

# ---------------------------------------------------------------- parámetros
COMMON = dict(
    thickness=0.8, voxel=0.5,
    alpha=35,                     # ángulo de los brazos respecto a la vertical
    shoulder=(22.0, 63.0),        # punto de hombro (x, z)
    armpit=(24.5, 36.0),          # sisa, para separar manga y cuerpo en las UV
    face=dict(c=(0, -13.0, 80.5), r=(8.4, 8.0, 12.4)),
)
GARMENTS = {
    "sudadera": dict(COMMON,
        # z, a (semiancho), delante, detrás
        torso=[(0, 22.3, 11.0, 10.6), (5.6, 22.5, 11.1, 10.7), (6.4, 23.6, 11.7, 11.3), (8.0, 24.4, 12.1, 11.6),
               (12, 24.2, 12.0, 11.5), (30, 24.0, 12.0, 11.5), (45, 24.0, 12.4, 11.6), (52, 23.9, 12.2, 11.5),
               (57, 23.4, 11.4, 11.0), (60, 22.4, 10.4, 10.2), (62.5, 20.0, 9.2, 9.2), (64.5, 16.5, 8.4, 8.4), (66, 12.5, 7.6, 7.6),
               (67.6, 8.0, 5.6, 5.6), (68.6, 3.5, 3.0, 3.0)],
        # t (a lo largo del brazo desde el hombro), radio
        sleeve=[(-9, 8.0), (0, 7.8), (10, 7.4), (25, 6.7), (40, 6.1), (50, 5.9), (54.0, 5.7), (55.2, 4.6),
                (55.8, 3.7), (61.5, 3.5), (62, 3.45)],
        hood=[(55, 11.5, 9.5, 10.0, 0), (61, 12.4, 10.0, 10.8, 0.4), (66, 13.0, 10.6, 12.0, 1.2),
              (72, 12.8, 12.0, 13.0, 2.0), (80, 12.2, 12.0, 14.0, 2.0), (88, 11.5, 11.0, 13.5, 2.0),
              (94, 9.8, 8.5, 11.5, 2.0), (98, 6.6, 5.0, 8.0, 2.0), (100.3, 2.6, 2.0, 3.0, 2.0),
              (101, 0.8, 0.6, 0.9, 2.0)],
        hem_rib=6.0, cuff_rib=55.6, pocket=True, zipper=False, rim=0.55, drawcord="hood",
    ),
    "cortavientos": dict(COMMON,
        torso=[(-6, 24.6, 12.2, 11.8), (-4.6, 25.6, 12.8, 12.3), (-2.5, 26.2, 13.2, 12.6), (10, 26.0, 13.1, 12.6),
               (30, 25.8, 13.0, 12.5), (45, 25.6, 13.2, 12.5), (52, 25.3, 12.9, 12.3), (57, 24.4, 12.0, 11.6),
               (60, 23.0, 10.8, 10.6), (62.5, 20.6, 9.5, 9.5), (64.5, 17.0, 8.6, 8.6), (66, 12.8, 7.8, 7.8), (67.6, 8.2, 5.8, 5.8),
               (68.6, 3.6, 3.1, 3.1)],
        sleeve=[(-9, 8.8), (0, 8.6), (12, 8.1), (28, 7.5), (44, 7.0), (52, 6.7), (55.6, 6.2), (56.4, 4.6),
                (57.0, 4.15), (60.5, 4.05), (61, 4.0)],
        hood=[(55, 12.5, 10.5, 11.0, 0), (61, 13.4, 11.0, 11.8, 0.4), (66, 13.9, 11.6, 12.8, 1.2),
              (72, 13.6, 12.8, 13.8, 2.0), (80, 13.0, 12.8, 15.0, 2.0), (88, 12.3, 11.8, 14.6, 2.0),
              (94, 10.6, 9.2, 12.6, 2.0), (98.5, 7.2, 5.6, 8.8, 2.0), (101, 2.8, 2.2, 3.2, 2.0),
              (101.7, 0.8, 0.6, 0.9, 2.0)],
        shoulder=(23.0, 63.2), armpit=(26.0, 35.0), face=dict(c=(0, -14.0, 80.5), r=(8.8, 8.0, 12.8)),
        hem_rib=None, cuff_rib=56.6, pocket=False, zipper=True, rim=1.0, drawcord="hem",
    ),
}
G = GARMENTS[KIND]
T = G["thickness"]
AL = math.radians(G["alpha"])
D = Vector((math.sin(AL), 0, -math.cos(AL)))   # dirección del brazo (lado derecho, +x)
V = Vector((math.cos(AL), 0, math.sin(AL)))    # perpendicular al brazo en el plano frontal
R0 = G["sleeve"][1][1]
C0 = Vector((G["shoulder"][0], 0, G["shoulder"][1])) - V * R0   # eje de la manga en el hombro

# ---------------------------------------------------------------- utilidades de malla
def superellipse(cx, cy, z, a, bf, bb, n=96, p=2.3):
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        c, s = math.cos(t), math.sin(t)
        x = a * math.copysign(abs(c) ** (2 / p), c)
        y = (bf if s < 0 else bb) * math.copysign(abs(s) ** (2 / p), s)
        pts.append(Vector((cx + x, cy + y, z)))
    return pts

def loft(name, rings):
    bm = bmesh.new()
    vs = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(rings[0])
    for a, b in zip(vs, vs[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    for ring, flip in ((vs[0], True), (vs[-1], False)):
        c = bm.verts.new(sum((v.co for v in ring), Vector()) / n)
        for i in range(n):
            f = (ring[i], ring[(i + 1) % n], c)
            bm.faces.new(f[::-1] if flip else f)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob

def ellipsoid(name, c, r):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, location=c)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = r
    bpy.ops.object.transform_apply(scale=True)
    return ob

def tube(name, path, radius, sides=12, profile=None):
    """Tubo a lo largo de una polilínea; profile=(ancho, grosor) lo hace rectangular."""
    bm = bmesh.new()
    rings = []
    for i, p in enumerate(path):
        tng = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        side = tng.cross(Vector((0, 1, 0)))
        if side.length < 1e-4:
            side = tng.cross(Vector((1, 0, 0)))
        side.normalize()
        up = side.cross(tng).normalized()
        if profile:
            w, h = profile
            corners = [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
            rings.append([bm.verts.new(p + side * u + up * v) for u, v in corners])
        else:
            rings.append([bm.verts.new(p + (side * math.cos(a) + up * math.sin(a)) * radius)
                          for a in (2 * math.pi * k / sides for k in range(sides))])
    n = len(rings[0])
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    for f in me.polygons:
        f.use_smooth = True
    return ob

def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    objs[0].name = name
    return objs[0]

def apply_mod(ob, kind, **kw):
    m = ob.modifiers.new(kind, kind)
    for k, v in kw.items():
        setattr(m, k, v)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=m.name)

def remesh(ob, voxel, smooth=0):
    apply_mod(ob, "REMESH", mode="VOXEL", voxel_size=voxel, adaptivity=0)
    if smooth:
        apply_mod(ob, "SMOOTH", factor=0.5, iterations=smooth)

def bvh(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.transform(ob.matrix_world)
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    return tree

# ---------------------------------------------------------------- volúmenes (offset<0 = hacia dentro, para el hueco)
def torso(off, extend=0):
    rows = [(z, a + off, bf + off, bb + off) for z, a, bf, bb in G["torso"]]
    if extend:
        z, a, bf, bb = rows[0]
        rows.insert(0, (z - extend, a, bf, bb))
    return loft("torso", [superellipse(0, 0, z, a, bf, bb) for z, a, bf, bb in rows])

def sleeve(side, off, extend=0):
    prof = list(G["sleeve"])
    if extend:
        prof.append((prof[-1][0] + extend, prof[-1][1]))
    d = Vector((side * D.x, 0, D.z))
    v = Vector((side * V.x, 0, V.z))
    c0 = Vector((side * C0.x, 0, C0.z))
    rings = []
    for t, r in prof:
        r += off
        c = c0 + d * t
        rings.append([c + (v * math.cos(a) + Vector((0, 1, 0)) * 0.95 * math.sin(a)) * r
                      for a in (2 * math.pi * k / 64 for k in range(64))])
    return loft(f"manga{side}", rings)

def hood(off):
    return loft("capucha", [superellipse(0, cy, z, a + off, bf + off, bb + off, p=2.1)
                            for z, a, bf, bb, cy in G["hood"]])

def sleeve_coords(p):
    """(lado, t a lo largo del brazo, ángulo alrededor) de un punto respecto al eje de su manga."""
    side = 1 if p.x >= 0 else -1
    q = Vector((abs(p.x), p.y, p.z)) - C0
    t = q.dot(D)
    r = q - D * t
    return side, t, math.atan2(r.y, r.dot(V))

def is_sleeve(p):
    (sx, sz), (ax, az) = G["shoulder"], G["armpit"]
    x = abs(p.x)
    # a la derecha de la línea hombro→sisa (prolongada)
    return (x - sx) * (az - sz) - (p.z - sz) * (ax - sx) < 0 and p.z < sz + 4 and x > 14

# ---------------------------------------------------------------- arrugas y costuras
def bump(x, w):
    return math.exp(-(x / w) ** 2)

def displacement(p, n):
    side, t, ang = sleeve_coords(p)
    sl = is_sleeve(p)
    nylon = KIND == "cortavientos"
    d = 0.18 * (noise.noise(p * 0.07) + 1)                     # volumen general, que no quede de plástico
    if sl:
        # pliegues anillados: en el codo y donde la manga se recoge sobre el puño
        ring = math.sin(t * (0.9 if nylon else 0.75) + 0.9 * ang + 2.6 * noise.noise(p * 0.08)) * 0.5 + 0.5
        patch = max(0.0, noise.noise(p * 0.11 + Vector((7, 3, 1))) * 0.8 + 0.45)
        w = 0.2 + 0.9 * bump(t - 30, 9) + 1.3 * bump(t - (G["cuff_rib"] - 4), 4)
        d += (0.6 if nylon else 0.42) * w * patch * ring ** 3
        d -= 0.38 * bump(t - G["cuff_rib"], 0.35)              # costura del puño
        if nylon:  # elástico: frunces verticales en el puño
            d += 0.28 * max(0.0, math.sin(ang * 13)) * bump(t - (G["cuff_rib"] + 1.8), 1.8)
    else:
        z0 = G["hem_rib"] if G["hem_rib"] is not None else G["torso"][0][0] + 1.5
        # tela que se ahueca sobre el bajo
        fold = math.sin(p.z * 1.05 + 2.5 * noise.noise(p * 0.06)) * 0.5 + 0.5
        d += (0.5 if nylon else 0.35) * bump(p.z - z0 - 4, 5) * fold ** 3
        # pliegues que bajan en diagonal desde la sisa
        diag = math.sin((abs(p.x) * 0.6 + p.z * 0.5) * 0.9 + 3 * noise.noise(p * 0.05)) * 0.5 + 0.5
        d += (0.45 if nylon else 0.25) * bump(p.z - 34, 9) * bump(abs(p.x) - 20, 5) * diag ** 4
        if G["hem_rib"] is not None:
            d -= 0.38 * bump(p.z - G["hem_rib"], 0.35)          # costura del bajo
        else:
            d -= 0.3 * bump(p.z - (G["torso"][0][0] + 2.6), 0.4)  # jareta del cordón
        if nylon:
            if p.y < 0 and p.z < 71:
                d -= 0.45 * bump(p.x, 0.55)                      # hueco de la cremallera
            if abs(p.z - 50) < 2:
                d -= 0.3 * bump(p.z - 50, 0.35)                  # canesú
            # bolsillos laterales con cremallera
            for sx in (1, -1):
                ax, az, bx, bz = 13 * sx, 8.0, 19.5 * sx, 22.0
                ab = Vector((bx - ax, bz - az))
                q = Vector((p.x - ax, p.z - az))
                u = max(0.0, min(1.0, q.dot(ab) / ab.length_squared))
                if p.y < 0:
                    d -= 0.35 * bump((q - ab * u).length, 0.4)
    if p.z > 64 and not sl:  # capucha: algo de caída
        d += 0.2 * (math.sin(p.z * 0.7 + 2 * noise.noise(p * 0.08)) * 0.5 + 0.5) ** 2
    return max(d, -0.5)

def displace(ob):
    me = ob.data
    for v in me.vertices:
        v.co = v.co + v.normal * displacement(v.co, v.normal)

# ---------------------------------------------------------------- bolsillo canguro
POCKET = [(-15, 7.6), (15, 7.6), (15, 12.5), (9.6, 26.0), (-9.6, 26.0), (-15, 12.5)]

def in_poly(x, z, poly):
    inside = False
    for (x1, z1), (x2, z2) in zip(poly, poly[1:] + poly[:1]):
        if (z1 > z) != (z2 > z) and x < x1 + (z - z1) * (x2 - x1) / (z2 - z1):
            inside = not inside
    return inside

def surface_front(tree, x, z):
    hit = tree.ray_cast(Vector((x, -60, z)), Vector((0, 1, 0)))
    return hit[0], hit[1]

def pocket_solid(tree):
    """Volumen del bolsillo: extruye el contorno desde dentro del cuerpo hasta 0,55 cm por fuera."""
    loops = []
    pts = []
    # contorno remuestreado
    for (x1, z1), (x2, z2) in zip(POCKET, POCKET[1:] + POCKET[:1]):
        L = math.hypot(x2 - x1, z2 - z1)
        k = max(2, int(L / 0.6))
        pts += [(x1 + (x2 - x1) * i / k, z1 + (z2 - z1) * i / k) for i in range(k)]
    cx = sum(p[0] for p in pts) / len(pts)
    cz = sum(p[1] for p in pts) / len(pts)
    rings = []
    for s in [i / 14 for i in range(15)]:  # anillos concéntricos hasta el centro
        ring = []
        for x, z in pts:
            px, pz = cx + (x - cx) * (1 - s), cz + (z - cz) * (1 - s)
            ring.append((px, pz))
        rings.append(ring)
    bm = bmesh.new()
    out, inn = [], []
    for ring in rings:
        o, i_ = [], []
        for x, z in ring:
            p, n = surface_front(tree, x, z)
            if p is None:
                p, n = Vector((x, -10, z)), Vector((0, -1, 0))
            o.append(bm.verts.new(p + n * 0.55))
            i_.append(bm.verts.new(p - n * 1.5))
        out.append(o)
        inn.append(i_)
    n = len(pts)
    for layer, flip in ((out, False), (inn, True)):
        for a, b in zip(layer, layer[1:]):
            for k in range(n):
                f = (a[k], a[(k + 1) % n], b[(k + 1) % n], b[k])
                bm.faces.new(f[::-1] if flip else f)
    for k in range(n):
        bm.faces.new((out[0][k], inn[0][k], inn[0][(k + 1) % n], out[0][(k + 1) % n]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.01)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("bolsillo")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("bolsillo", me)
    bpy.context.scene.collection.objects.link(ob)
    return ob

# ---------------------------------------------------------------- construcción
bpy.ops.wm.read_factory_settings(use_empty=True)

outer = join([torso(0), sleeve(1, 0), sleeve(-1, 0), hood(0)], "exterior")
remesh(outer, G["voxel"], smooth=12)
tree = bvh(outer)

extra = []
if G["pocket"]:
    extra.append(pocket_solid(tree))
# ribete alrededor de la cara: el borde de la capucha
fc, fr = Vector(G["face"]["c"]), G["face"]["r"]
rim = []
for k in range(97):
    a = 2 * math.pi * k / 96
    x, z = fc.x + fr[0] * 0.98 * math.cos(a), fc.z + fr[2] * 0.98 * math.sin(a)
    p, n = surface_front(tree, x, z)
    if p is not None:
        rim.append(p + Vector((0, 0.15, 0)))
extra.append(tube("ribete", rim, G["rim"], sides=10))
if extra:
    outer = join([outer] + extra, "exterior")
    remesh(outer, G["voxel"], smooth=2)

displace(outer)
apply_mod(outer, "SMOOTH", factor=0.4, iterations=2)
tree = bvh(outer)

# hueco interior: el mismo cuerpo hacia dentro, prolongado por el bajo, los puños y la cara
inner = join([torso(-T, extend=12), sleeve(1, -T, extend=12), sleeve(-1, -T, extend=12), hood(-T),
              ellipsoid("cara", G["face"]["c"], G["face"]["r"])], "interior")
remesh(inner, G["voxel"], smooth=6)
inner_tree = bvh(inner)

apply_mod(outer, "BOOLEAN", operation="DIFFERENCE", object=inner, solver="EXACT")
bpy.data.objects.remove(inner)
garment = outer
garment.name = "tela"
apply_mod(garment, "DECIMATE", decimate_type="COLLAPSE", ratio=0.45)  # que pese poco en la web

# ---------------------------------------------------------------- herrajes (cordones, cremallera...): objetos aparte
hardware = []
def add_hw(ob, name):
    ob.name = name
    hardware.append(ob)

if G["drawcord"] == "hood":
    for sx in (1, -1):
        top, _ = surface_front(tree, 3.4 * sx, 68.5)
        path = []
        for k in range(30):
            z = 68.5 - k * 0.75
            x = sx * (3.4 + 0.6 * math.sin(k * 0.12)) + 0.15 * sx * k * 0.1
            p, n = surface_front(tree, x, z)
            if p is None:
                break
            path.append(p + n * 0.42)
        add_hw(tube("c", path, 0.38), f"herraje_cordon_{sx}")
        end = path[-1]
        dirv = (path[-1] - path[-2]).normalized()
        add_hw(tube("p", [end, end + dirv * 2.8], 0.46), f"herraje_puntera_{sx}")
        p, n = surface_front(tree, 3.4 * sx, 69.2)
        if p is not None:
            bpy.ops.mesh.primitive_torus_add(major_radius=0.62, minor_radius=0.2, location=p + n * 0.1)
            ob = bpy.context.active_object
            ob.rotation_euler = n.to_track_quat("Z", "Y").to_euler()
            add_hw(ob, f"herraje_ojal_{sx}")

if G["zipper"]:
    path = []
    z = G["torso"][0][0] + 0.4
    while z < 71:
        p, n = surface_front(tree, 0, z)
        if p is not None:
            path.append(p + n * 0.1)
        z += 0.6
    add_hw(tube("z", path, 0, profile=(1.1, 0.45)), "herraje_cremallera")
    p, n = surface_front(tree, 0, 66)
    add_hw(tube("t", [p + n * 0.4, p + n * 0.4 + Vector((0, -0.25, -3.6))], 0, profile=(1.2, 0.35)), "herraje_tirador")
    for sx in (1, -1):  # tiradores de los bolsillos
        p, n = surface_front(tree, 13.4 * sx, 9.0)
        add_hw(tube("tb", [p + n * 0.3, p + n * 0.3 + Vector((0, -0.2, -2.4))], 0, profile=(0.9, 0.3)),
               f"herraje_tirador_bolsillo_{sx}")

if G["drawcord"] == "hem":
    for sx in (1, -1):
        z0 = G["torso"][0][0] + 2.0
        p, n = surface_front(tree, 21.5 * sx, z0)
        if p is None:
            continue
        cord = [p + n * 0.3 + Vector((0, 0, -k * 0.7)) + n * 0.08 * k for k in range(8)]
        add_hw(tube("hc", cord, 0.25), f"herraje_cordon_bajo_{sx}")
        add_hw(tube("tg", [cord[-1], cord[-1] + Vector((0, 0, -2.4))], 0.7, sides=14), f"herraje_tope_{sx}")
    # cordón de la capucha, saliendo por los lados de la cara
    for sx in (1, -1):
        x0, z0 = fr[0] * 0.62 * sx, fc.z - fr[2] * 0.93
        cord = []
        for k in range(16):
            p, n = surface_front(tree, x0 + 0.08 * sx * k, z0 - k * 0.75)
            if p is None:
                break
            cord.append(p + n * (0.45 + 0.05 * k))
        add_hw(tube("cc", cord, 0.25), f"herraje_cordon_capucha_{sx}")
        add_hw(tube("ct", [cord[-1], cord[-1] + Vector((0, 0, -2.2))], 0.65, sides=14), f"herraje_tope_capucha_{sx}")

# ---------------------------------------------------------------- piezas de tela (islas UV)
def region(c, n, inside):
    if inside:
        return "forro"
    x, y, z = c
    if G["pocket"] and n.y < -0.2 and in_poly(x, z, POCKET) and y < surface_y_body(x, z) - 0.25:
        return "bolsillo"
    if is_sleeve(c):
        return ("manga_d" if x > 0 else "manga_i") + ("_del" if y < 0 else "_det")
    hood_seam = 66 + 0.18 * y
    if z > hood_seam and ((x / 15.5) ** 2 + ((y - 1) / 12.5) ** 2 < 1.1 or z > 70):
        return "capucha_d" if x > 0 else "capucha_i"
    if y < 0:
        if G["zipper"]:
            return "delantero_d" if x > 0 else "delantero_i"
        return "delantero"
    return "espalda"

body_tree = None
def surface_y_body(x, z):
    hit = body_tree.ray_cast(Vector((x, -60, z)), Vector((0, 1, 0)))
    return hit[0].y if hit[0] else -1e9

if G["pocket"]:
    tb = torso(0)
    remesh(tb, G["voxel"], smooth=12)
    body_tree = bvh(tb)
    bpy.data.objects.remove(tb)

me = garment.data
bm = bmesh.new()
bm.from_mesh(me)
bm.faces.ensure_lookup_table()
labels = []
for f in bm.faces:
    c = f.calc_center_median()
    loc, _, _, dist = inner_tree.find_nearest(c)
    labels.append(region(c, f.normal, dist is not None and dist < 0.08))
names = sorted(set(labels))
for e in bm.edges:
    fs = e.link_faces
    e.seam = len(fs) == 2 and labels[fs[0].index] != labels[fs[1].index]
lab_layer = bm.faces.layers.int.new("pieza")
for f in bm.faces:
    f[lab_layer] = names.index(labels[f.index])
bm.to_mesh(me)
bm.free()
print("PIEZAS", {n: labels.count(n) for n in names})

bpy.ops.object.select_all(action="DESELECT")
garment.select_set(True)
bpy.context.view_layer.objects.active = garment
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.unwrap(method="CONFORMAL", margin=0.002)
bpy.ops.uv.average_islands_scale()
bpy.ops.object.mode_set(mode="OBJECT")

# enderezar cada pieza (arriba de la prenda = arriba en la textura) y encoger el forro, que no se ve
import collections
uv = me.uv_layers.active.data
piece = me.attributes["pieza"].data
groups = collections.defaultdict(list)
for poly in me.polygons:
    groups[piece[poly.index].value].append(poly)
for idx, polys in groups.items():
    # dirección "arriba" en UV: regresión de v frente a z
    loops = [li for p in polys for li in p.loop_indices]
    zs = [me.vertices[me.loops[li].vertex_index].co.z for li in loops]
    xs3 = [me.vertices[me.loops[li].vertex_index].co.x for li in loops]
    us = [uv[li].uv.x for li in loops]
    vs = [uv[li].uv.y for li in loops]
    mz = sum(zs) / len(zs); mu = sum(us) / len(us); mv = sum(vs) / len(vs)
    gu = sum((z - mz) * (u - mu) for z, u in zip(zs, us))
    gv = sum((z - mz) * (v - mv) for z, v in zip(zs, vs))
    ang = math.atan2(gu, gv)  # rotar para que +z apunte a +v
    ca, sa = math.cos(ang), math.sin(ang)
    s = 0.35 if names[idx] == "forro" else 1.0
    for li in loops:
        u, v = uv[li].uv.x - mu, uv[li].uv.y - mv
        uv[li].uv = (mu + s * (u * ca - v * sa), mv + s * (u * sa + v * ca))

bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.pack_islands(rotate=False, margin=0.006, shape_method="CONCAVE")
bpy.ops.object.mode_set(mode="OBJECT")
me.attributes.remove(me.attributes["pieza"])
for p in me.polygons:
    p.use_smooth = True

# materiales solo informativos (el diseñador pone el suyo)
for ob, mname in [(garment, "tela")] + [(h, "herraje") for h in hardware]:
    m = bpy.data.materials.get(mname) or bpy.data.materials.new(mname)
    ob.data.materials.clear()
    ob.data.materials.append(m)
    for p in ob.data.polygons:
        p.use_smooth = True

# ---------------------------------------------------------------- exportar
bpy.ops.object.select_all(action="DESELECT")
for ob in [garment] + hardware:
    ob.select_set(True)
path = os.path.join(OUT, f"{KIND}.obj")
bpy.ops.wm.obj_export(filepath=path, export_selected_objects=True, export_materials=True,
                      export_uv=True, export_normals=True, export_triangulated_mesh=True)
garment.select_set(True)
bpy.context.view_layer.objects.active = garment
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.export_layout(filepath=os.path.join(OUT, f"{KIND}_uv.svg"), size=(2048, 2048), opacity=0.25, mode="SVG")
bpy.ops.object.mode_set(mode="OBJECT")
print("CARAS", len(garment.data.polygons), "HERRAJES", [h.name for h in hardware])
print("OK", path)
