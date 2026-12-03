"""LRGZ Piercing · pontos de furo na orelha (posição + normal + rumo), por raio na malha final.

Uso: blender -b --factory-startup -P piercing/tools/ancoras.py -- <orelha.glb> <ancoras.json> [<conferencia.png>]

Cada furo é marcado em pixels na vista frontal ortográfica que orelha.py grava (1200 px, 80 mm, centro na origem):
  p = o furo; r = um segundo ponto que dá o "rumo" no plano da pele:
    - joia de topo (labret): para onde aponta o "cima" da joia (cluster segue a curva da hélix por ele);
    - argola: para qual borda da orelha ela dá a volta (o centro do aro fica para esse lado).
O raio sai de frente (-Y do Blender) e pega o primeiro ponto da orelha. Saída em coordenadas do three.js (Y cima, +Z frente).
"""
import bpy, sys, json, math
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
GLB, OUT = argv[0], argv[1]
PNG = argv[2] if len(argv) > 2 else None
ESC, RES = .08, 1200

FUROS = [
    # id, nome, p (px), r (px), tipo de joia que cabe
    ("lobulo-1", "Lóbulo 1", (668, 1035), (668, 1135), "lobulo"),
    ("lobulo-2", "Lóbulo 2", (592, 985), (560, 1090), "lobulo"),
    ("lobulo-3", "Lóbulo 3", (530, 918), (480, 1010), "lobulo"),
    ("helix", "Hélix", (368, 262), (330, 252), "cartilagem"),
    ("mid-helix", "Mid-hélix", (350, 520), (310, 525), "cartilagem"),
    ("forward-helix", "Forward hélix", (818, 318), (850, 280), "cartilagem"),
    ("flat", "Flat", (478, 318), (430, 230), "cartilagem"),
    ("rook", "Rook", (600, 418), (560, 330), "cartilagem"),
    ("daith", "Daith", (700, 572), (650, 520), "cartilagem"),
    ("conch", "Conch", (598, 662), (430, 640), "cartilagem", (512, 640), (380, 600)),   # + ponto da argola (conch externo)
    ("tragus", "Trágus", (772, 688), (772, 600), "cartilagem"),
]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
orelha = bpy.data.objects["orelha"]
dg = bpy.context.evaluated_depsgraph_get()
bvh = BVHTree.FromObject(orelha, dg)
mw = orelha.matrix_world


def mundo(px):
    return Vector(((px[0] - RES / 2) * ESC / RES, -.1, (RES / 2 - px[1]) * ESC / RES))


def raio(px):
    o = mw.inverted() @ mundo(px)
    d = (mw.inverted().to_3x3() @ Vector((0, 1, 0))).normalized()
    hit = bvh.ray_cast(o, d, 1)
    if hit[0] is None: return None, None
    return mw @ hit[0], (mw.to_3x3() @ hit[1]).normalized()


def three(v): return [round(v.x, 6), round(v.z, 6), round(-v.y, 6)]


saida = []
def ponto(p, r):
    pos, n = raio(p)
    if pos is None: return None
    alvo, _ = raio(r)
    if alvo is None: alvo = mundo(r); alvo.y = pos.y
    if n.y > 0: n = -n   # normal para fora (para a câmera)
    rumo = alvo - pos; rumo -= n * rumo.dot(n); rumo.normalize()
    return pos, n, rumo


for fid, nome, p, r, tipo, *arg in FUROS:
    pt = ponto(p, r)
    if pt is None: print("SEM ACERTO", fid); continue
    pos, n, rumo = pt
    item = {"id": fid, "nome": nome, "tipo": tipo, "p": three(pos), "n": three(n), "rumo": three(rumo)}
    if arg:   # argola usa outro ponto do mesmo furo (onde ela abraça a borda)
        pa, na, ra = ponto(*arg)
        item["argola"] = {"p": three(pa), "n": three(na), "rumo": three(ra)}
    saida.append(item)
    print(fid, three(pos), three(n))

json.dump({"unidade": "m", "orelha": "direita", "furos": saida}, open(OUT, "w", encoding="utf8"), ensure_ascii=False, indent=1)

if PNG:
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.show_cavity = True
    sc.render.resolution_x = sc.render.resolution_y = RES
    for f in saida:
        x, y, z = f["p"]; p = Vector((x, -z, y))
        nx, ny, nz = f["n"]; n = Vector((nx, -nz, ny))
        rx, ry, rz = f["rumo"]; rv = Vector((rx, -rz, ry))
        bpy.ops.mesh.primitive_uv_sphere_add(radius=.0007, location=p)
        bpy.ops.mesh.primitive_cylinder_add(radius=.00025, depth=.004, location=p + n * .002)
        bpy.context.object.rotation_euler = n.to_track_quat('Z', 'Y').to_euler()
        bpy.ops.mesh.primitive_cylinder_add(radius=.0002, depth=.003, location=p + rv * .0015 + n * .0004)
        bpy.context.object.rotation_euler = rv.to_track_quat('Z', 'Y').to_euler()
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    for i, (loc, rot) in enumerate([((0, -.3, 0), (math.pi / 2, 0, 0)), ((.17, -.25, .03), None)]):
        cam.location = loc
        if rot: cam.rotation_euler = rot; cam.data.type = 'ORTHO'; cam.data.ortho_scale = ESC
        else:
            cam.data.type = 'PERSP'; cam.data.lens = 120
            cam.rotation_euler = (Vector((0, 0, 0)) - Vector(loc)).to_track_quat('-Z', 'Z').to_euler()
        sc.render.filepath = PNG.replace(".png", f"_{i}.png"); bpy.ops.render.render(write_still=True)
