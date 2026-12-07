"""LRGZ Piercing · orelha 3D a partir do escaneamento da Artec 3D (CC BY, "Ear by Artec 3D").

Uso (Blender 5.x, sem interface):
  blender -b --factory-startup -P piercing/tools/orelha.py -- <Ear_obj.obj> <saida.glb> [<frente.png>]

O que faz:
  1. Lê o OBJ (milímetros). Frente da orelha = -Y do Blender, cima = +Z.
  2. Fora do contorno da orelha, o escaneamento tem cabelo (ruído de 2-3 mm): alisa só essa região
     (Laplace com peso que cresce a partir do contorno), sem tocar na orelha.
  3. Ajusta uma superfície suave (quadrática) à pele em volta e cria uma "cabeça" contínua com ela,
     maior que o escaneamento; a borda do escaneamento é puxada até essa superfície para não haver degrau.
  4. Reduz a malha da orelha (colapso) para caber no celular.
  5. Grava em COLOR_0: R = oclusão (AO por raios), G = espessura (raio para dentro, 0 = fino, 1 = >= 8 mm),
     B = máscara da orelha (1 na orelha, 0 na cabeça), A = 1. O shader de pele usa isso (cavidade, luz passando
     pela borda da hélix e do lóbulo).
  6. Centro na orelha, metros, exporta GLB com Draco.
"""
import bpy, bmesh, sys, math, random
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = argv[0], argv[1]
FRENTE = argv[2] if len(argv) > 2 else None

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=SRC)
ob = bpy.context.selected_objects[0]
bpy.context.view_layer.objects.active = ob
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)   # o importador guarda o giro no objeto
me = ob.data
V = np.array([v.co[:] for v in me.vertices], dtype=np.float64)
E = np.array([e.vertices[:] for e in me.edges], dtype=np.int64)

# contorno da orelha (pixels da vista frontal ortográfica 1000 px, escala 95 mm, centro (-7.72, -3.95))
PX = [(300, 250), (330, 140), (410, 60), (515, 42), (605, 70), (672, 120), (700, 190), (705, 260), (680, 330), (660, 400),
      (670, 470), (662, 560), (652, 650), (642, 740), (600, 792), (510, 797), (440, 722), (380, 622), (320, 522), (290, 400)]
POLY = np.array([(-7.7196 + (x - 500) * .095, -3.9457 - (y - 500) * .095) for x, y in PX])
CX, CZ = -7.72, 3.65   # centro da orelha (x, z)


def dentro(P, poly):
    x, y = P[:, 0], P[:, 1]; r = np.zeros(len(P), bool); j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]; xj, yj = poly[j]
        c = ((yi > y) != (yj > y)) & (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi)
        r ^= c; j = i
    return r


def dist_seg(P, poly):
    d = np.full(len(P), 1e9)
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]; ab = b - a
        t = np.clip(((P - a) @ ab) / (ab @ ab), 0, 1)
        d = np.minimum(d, np.linalg.norm(P - (a + t[:, None] * ab), axis=1))
    return d


P2 = V[:, [0, 2]]
ins = dentro(P2, POLY)
dpoly = dist_seg(P2, POLY)
w = np.where(ins, 0.0, np.clip(dpoly / 3.0, 0, 1))   # 0 na orelha -> 1 a 3 mm do contorno

# vizinhança
deg = np.zeros(len(V)); np.add.at(deg, E[:, 0], 1); np.add.at(deg, E[:, 1], 1)


def laplace(V, wts, it, lam):
    V = V.copy()
    for _ in range(it):
        acc = np.zeros_like(V)
        np.add.at(acc, E[:, 0], V[E[:, 1]]); np.add.at(acc, E[:, 1], V[E[:, 0]])
        avg = acc / np.maximum(deg, 1)[:, None]
        V += (wts * lam)[:, None] * (avg - V)
    return V


V0 = V.copy()
# alisa só a profundidade (Y) para não encolher a borda em X/Z
Vs = laplace(V, w, 400, .7)
V[:, 1] = Vs[:, 1]
# longe da orelha alisa também X/Z (os fios de cabelo do escaneamento deixam pontas)
w2 = np.clip((dpoly - 4) / 4, 0, 1) * (~ins)
V = laplace(V, w2, 60, .5)

# superfície da cabeça: as bordas do escaneamento estão empenadas (o scanner dobra a pele longe do foco), então
# a cabeça é ajustada só no anel de pele logo em volta da orelha (1,5 a 8 mm do contorno): plano robusto
# + curvatura de cilindro vertical (raio 70 mm, como o lado da cabeça)
MARG = 2.5
# mediana por célula de 4 mm (robusta ao cabelo), na pele original entre 3 e 15 mm do contorno
m = (~ins) & (dpoly > 3) & (dpoly < 15)
cel = {}
for x, y, z in V0[m]: cel.setdefault((int((x - CX) // 4), int((z - CZ) // 4)), []).append(y)
pts = np.array([(a * 4 + 2, b * 4 + 2, np.median(v)) for (a, b), v in cel.items() if len(v) > 5])
A = np.c_[np.ones(len(pts)), pts[:, 0], pts[:, 1], pts[:, 0] ** 2]
coef, *_ = np.linalg.lstsq(A, pts[:, 2], rcond=None)
print("cabeca", coef, "res mediana", np.median(np.abs(pts[:, 2] - A @ coef)))
f = lambda x, z: coef[0] + coef[1] * (x - CX) + coef[2] * (z - CZ) + coef[3] * (x - CX) ** 2

# a margem de pele do escaneamento encosta na superfície até a borda do corte
wb = np.where(ins, 0, np.clip((dpoly - .3) / (MARG * .75), 0, 1)) ** .7
V[:, 1] = V[:, 1] * (1 - wb) + f(V[:, 0], V[:, 2]) * wb
for i, v in enumerate(me.vertices): v.co = V[i]
me.update()

# corta o escaneamento a MARG mm do contorno (o resto vira a cabeça lisa)
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
longe = set(np.nonzero((~ins) & (dpoly > MARG))[0].tolist())
fora = [fc for fc in bm.faces if any(v.index in longe for v in fc.verts)]
bmesh.ops.delete(bm, geom=fora, context='FACES')
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
# pedaços soltos (ilhas pequenas que sobraram do corte)
bm.verts.ensure_lookup_table()
vistos, ilhas = set(), []
for v0 in bm.verts:
    if v0 in vistos: continue
    pilha, ilha = [v0], []
    vistos.add(v0)
    while pilha:
        v = pilha.pop(); ilha.append(v)
        for e in v.link_edges:
            u = e.other_vert(v)
            if u not in vistos: vistos.add(u); pilha.append(u)
    ilhas.append(ilha)
ilhas.sort(key=len, reverse=True)
for ilha in ilhas[1:]: bmesh.ops.delete(bm, geom=ilha, context='VERTS')
print("ilhas removidas", len(ilhas) - 1)
bm.to_mesh(me); bm.free()

# reduz a orelha
# ORELHA_REDUZ=1 mantém a malha inteira (usada só no render da foto, tools/foto.py)
import os
RED = float(os.environ.get("ORELHA_REDUZ", ".42"))
if RED < 1:
    mod = ob.modifiers.new("dec", 'DECIMATE'); mod.ratio = RED; mod.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier="dec")
print("orelha tris", len(me.polygons))

# cabeça: grade 2 mm na superfície, 0,12 mm atrás do escaneamento
NX, NZ, PASSO = 70, 80, 2.0
xs = CX + (np.arange(NX) - (NX - 1) / 2) * PASSO
zs = CZ + (np.arange(NZ) - (NZ - 1) / 2) * PASSO
GX, GZ = np.meshgrid(xs, zs)
GY = f(GX.ravel(), GZ.ravel()) + .05
gv = np.c_[GX.ravel(), GY, GZ.ravel()]
gf = []
for j in range(NZ - 1):
    for i in range(NX - 1):
        a = j * NX + i; gf.append((a, a + 1, a + NX + 1, a + NX))
# onde o escaneamento está na frente da grade (concha, trágus, atrás da hélix), a grade afunda para trás dele
bvh_or = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get())
for k in range(len(gv)):
    x, y, z = gv[k]
    hit = bvh_or.ray_cast(Vector((x, y - 40, z)), Vector((0, 1, 0)), 80)
    if hit[0] is not None and hit[0].y > y - 2.0 and dentro(np.array([[x, z]]), POLY)[0]:
        gv[k, 1] = max(y, hit[0].y + 1.5)
# um passo de suavização nas profundidades da grade para não ficar degrau
G = gv[:, 1].reshape(NZ, NX)
for _ in range(3):
    G[1:-1, 1:-1] = np.maximum(G[1:-1, 1:-1], (G[:-2, 1:-1] + G[2:, 1:-1] + G[1:-1, :-2] + G[1:-1, 2:]) / 4)
gv[:, 1] = G.ravel()
cm = bpy.data.meshes.new("cabeca"); cm.from_pydata(gv.tolist(), [], gf); cm.update()
# normais para fora (-Y)
cm.flip_normals() if (np.array([p.normal[1] for p in cm.polygons[:1]])[0] > 0) else None
cab = bpy.data.objects.new("cabeca", cm); bpy.context.scene.collection.objects.link(cab)
ob.name = "orelha"; me.name = "orelha"

for o in (ob, cab):
    for p in o.data.polygons: p.use_smooth = True

# AO e espessura por raios contra as duas malhas juntas
dg = bpy.context.evaluated_depsgraph_get()
allv, allf = [], []
for o in (ob, cab):
    off = len(allv); allv += [v.co.copy() for v in o.data.vertices]
    allf += [[off + i for i in p.vertices] for p in o.data.polygons]
bvh = BVHTree.FromPolygons(allv, allf)
# oclusão na cabeça: só a orelha de verdade faz sombra (a margem do escaneamento, rente à grade, não)
_vs = [v.co.copy() for v in ob.data.vertices]
_fs = [list(p.vertices) for p in ob.data.polygons if dentro(np.array([[p.center.x, p.center.z]]), POLY)[0]]
bvh_cab = BVHTree.FromPolygons(_vs, _fs)
bvh_so = BVHTree.FromPolygons([v.co.copy() for v in ob.data.vertices], [list(p.vertices) for p in ob.data.polygons])   # espessura: só a orelha
random.seed(7)
DIRS = []
for k in range(24):   # hemisfério cosseno
    u, v = (k + .5) / 24, (k * .618034) % 1
    r, t = math.sqrt(u), 2 * math.pi * v
    DIRS.append((r * math.cos(t), r * math.sin(t), math.sqrt(1 - u)))


def atributos(o, eh_orelha):
    m = o.data; m.calc_loop_triangles() if hasattr(m, "calc_loop_triangles") else None
    vals = np.zeros((len(m.vertices), 4), np.float32)
    for i, v in enumerate(m.vertices):
        n = v.normal.normalized(); t = n.orthogonal().normalized(); b = n.cross(t)
        p = v.co + n * .06
        oc = 0
        arv = bvh if eh_orelha else bvh_cab
        for dx, dy, dz in DIRS:
            d = (t * dx + b * dy + n * dz)
            hit = arv.ray_cast(p, d, 9.0)
            if hit[0] is not None: oc += 1 - hit[3] / 9.0
        ao = 1 - oc / len(DIRS)
        esp = 8.0
        mask = 1.0 if eh_orelha and dentro(np.array([[v.co.x, v.co.z]]), POLY)[0] else 0.0
        if eh_orelha and mask > 0:
            hit = bvh_so.ray_cast(v.co - n * .06, -n, 8.0)
            # só conta como fino se do outro lado ainda é orelha (e não a pele da cabeça logo atrás)
            if hit[0] is not None and (v.co.y - f(np.array([v.co.x]), np.array([v.co.z]))[0]) < -1.5: esp = hit[3]
        vals[i] = (ao, min(esp / 8.0, 1), mask, 1)
    at = m.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
    at.data.foreach_set("color", vals.ravel())
    m.color_attributes.active_color = at
    try: m.attributes.render_color_index = m.color_attributes.active_color_index
    except Exception: pass


atributos(ob, True); atributos(cab, False)

# na margem de pele do escaneamento a normal vira a da cabeça: a costura some na luz
Vo = np.array([v.co[:] for v in me.vertices])
P2o = Vo[:, [0, 2]]
wbo = np.where(dentro(P2o, POLY), 0, np.clip(dist_seg(P2o, POLY) / 1.5, 0, 1))
eps = .01
fx = (f(Vo[:, 0] + eps, Vo[:, 2]) - f(Vo[:, 0] - eps, Vo[:, 2])) / (2 * eps)
fz = (f(Vo[:, 0], Vo[:, 2] + eps) - f(Vo[:, 0], Vo[:, 2] - eps)) / (2 * eps)
nh = np.c_[fx, -np.ones_like(fx), fz]; nh /= np.linalg.norm(nh, axis=1)[:, None]
ns = np.array([v.normal[:] for v in me.vertices])
nn = ns * (1 - wbo[:, None]) + nh * wbo[:, None]; nn /= np.linalg.norm(nn, axis=1)[:, None]
me.normals_split_custom_set_from_vertices([tuple(x) for x in nn])
nc = np.array([(0, 0, 0)] * 0)
cmv = np.array([v.co[:] for v in cm.vertices])
fx = (f(cmv[:, 0] + eps, cmv[:, 2]) - f(cmv[:, 0] - eps, cmv[:, 2])) / (2 * eps)
fz = (f(cmv[:, 0], cmv[:, 2] + eps) - f(cmv[:, 0], cmv[:, 2] - eps)) / (2 * eps)
nh = np.c_[fx, -np.ones_like(fx), fz]; nh /= np.linalg.norm(nh, axis=1)[:, None]
cm.normals_split_custom_set_from_vertices([tuple(x) for x in nh])

# centro na orelha, metros; a origem fica na pele no centro da orelha
cy = float(f(np.array([CX]), np.array([CZ]))[0])
for o in (ob, cab):
    for v in o.data.vertices:
        v.co = (v.co - Vector((CX, cy, CZ))) * .001
    o.data.update()

mat = bpy.data.materials.new("pele")
for o in (ob, cab): o.data.materials.append(mat)
bpy.ops.object.select_all(action='DESELECT')
ob.select_set(True); cab.select_set(True)
bpy.ops.export_scene.gltf(filepath=OUT, use_selection=True, export_format='GLB',
                          export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
                          export_draco_position_quantization=14, export_draco_normal_quantization=10,
                          export_draco_color_quantization=8, export_vertex_color='ACTIVE', export_all_vertex_colors=False,
                          export_materials='EXPORT', export_texcoords=False, export_apply=True)
print("OK", OUT)

if FRENTE:
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.show_cavity = True
    sc.render.resolution_x = sc.render.resolution_y = 1200
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = .08
    cam.location = (0, -.3, 0); cam.rotation_euler = (math.pi / 2, 0, 0)
    sc.render.filepath = FRENTE; bpy.ops.render.render(write_still=True)
