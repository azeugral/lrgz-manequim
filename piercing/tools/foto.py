"""LRGZ Piercing · foto da orelha (Cycles) para o provador de vista fixa.

A orelha não gira no provador: ela é uma imagem renderizada aqui, com pele de verdade (subsuperfície em random walk,
luz atravessando a hélix e o lóbulo, poros em relevo). O three.js desenha só as joias por cima, com a mesma câmera,
e usa a malha leve (modelos/orelha.glb) invisível, para esconder a haste dentro da orelha e receber a sombra da joia.

Uso (Blender 5.x):
  ORELHA_REDUZ=1 blender -b --factory-startup -P piercing/tools/orelha.py -- Ear_obj.obj orelha-alta.glb
  blender -b --factory-startup -P piercing/tools/foto.py -- orelha-alta.glb piercing/hdri/studio_small_09_1k.hdr \
      piercing/modelos/ancoras.json <pasta de saída> [tamanho=2800] [amostras=384] [tons=0,1,2,3]

Saída: pele-<n>.png (RGBA, a cabeça some em transparência) e foto.json (câmera, caixa da orelha e furos em pixels).
"""
import bpy, sys, json, math, os
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index("--") + 1:]
GLB, HDR, ANC, OUT = argv[:4]
TAM = int(argv[4]) if len(argv) > 4 else 2800
AMOSTRAS = int(argv[5]) if len(argv) > 5 else 384
TONS_SEL = [int(x) for x in argv[6].split(",")] if len(argv) > 6 else [0, 1, 2, 3]
os.makedirs(OUT, exist_ok=True)

# tons de pele (sRGB), na mesma ordem do provador
TONS = ["#eec3a6", "#d49c7c", "#a26c50", "#5f4135"]
SSS = [(1.0, .0016), (1.0, .0014), (.8, .0011), (.6, .0008)]   # peso e raio (m) da subsuperfície por tom
# câmera, em coordenadas do three.js (Y cima, +Z frente); a mesma vai para foto.json
CAM_POS, CAM_ALVO, FOV = (0.010, 0.004, 0.172), (0.0, -0.002, 0.004), 29.0


def b(v): return Vector((v[0], -v[2], v[1]))          # three -> Blender
def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
orelha, cabeca = bpy.data.objects["orelha"], bpy.data.objects["cabeca"]
sc = bpy.context.scene

# ---------- limpeza do escaneamento para a foto ----------
# a malha inteira mostra o que a reduzida escondia: degrau na emenda com a cabeça, fiapos de cabelo no alto da hélix,
# ruído na concha. Suaviza (Laplace, preserva volume) com peso por zona: forte na margem, médio nas zonas de ruído
# (marcadas em pixels da foto de 1000 px), leve no resto da orelha.
# zonas = trechos (polilinha em px, raio, força)
ZONAS = [
    ([(590, 60), (660, 85), (705, 120), (735, 170)], 55, 1.0),          # fiapos no alto da hélix
    ([(735, 200), (740, 320), (715, 450), (705, 600), (690, 760), (650, 860)], 45, 1.0),   # faixa junto à bochecha
    ([(430, 535), (500, 545), (560, 550), (600, 575)], 45, 1.0),        # dobra na concha
    ([(400, 600), (480, 630), (560, 690), (600, 760)], 80, .9),         # ruído na concha de baixo e antítrago
    ([(300, 300), (295, 450), (320, 600)], 30, .5),                     # degrau na borda interna da hélix
]
def _dist_seg(x, y, pts):
    best = 1e9
    for (ax, ay), (bx, by) in zip(pts, pts[1:] or pts):
        dx, dy = bx - ax, by - ay; L2 = dx * dx + dy * dy or 1
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / L2))
        best = min(best, math.hypot(x - ax - t * dx, y - ay - t * dy))
    return best
_cam_tmp = None
def _zonas_px(cam):
    bpy.context.view_layer.update(); r = sc.render; r.resolution_x = r.resolution_y = 1000
    mw = orelha.matrix_world; out = []
    for v in orelha.data.vertices:
        q = world_to_camera_view(sc, cam, mw @ v.co); out.append((q.x * 1000, (1 - q.y) * 1000))
    return out

# ---------- pele ----------
mat = bpy.data.materials.new("pele_foto"); mat.use_nodes = True
nt = mat.node_tree; N, L = nt.nodes, nt.links
N.clear()
def no(t, x, y, **kw):
    n = N.new(t); n.location = (x, y)
    for k, v in kw.items(): setattr(n, k, v)
    return n

saida = no("ShaderNodeOutputMaterial", 1400, 0)
bsdf = no("ShaderNodeBsdfPrincipled", 900, 100)
bsdf.subsurface_method = 'RANDOM_WALK_SKIN'
bsdf.inputs["Subsurface Weight"].default_value = 1.0
bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.36, 0.18)
bsdf.inputs["Subsurface Scale"].default_value = 0.0016      # metros: ~1,6 mm no vermelho
bsdf.inputs["Subsurface IOR"].default_value = 1.4
bsdf.inputs["Subsurface Anisotropy"].default_value = 0.8
bsdf.inputs["Specular IOR Level"].default_value = 0.45
bsdf.inputs["Coat Weight"].default_value = 0.03
bsdf.inputs["Coat Roughness"].default_value = 0.35
bsdf.inputs["Sheen Weight"].default_value = 0.15

coord = no("ShaderNodeTexCoord", -1200, 0)
attr = no("ShaderNodeAttribute", -1200, -300, attribute_name="Color")
sep = no("ShaderNodeSeparateColor", -1000, -300); L.new(attr.outputs["Color"], sep.inputs[0])

def ruido(escala, det, x, y, rug=.55):
    t = no("ShaderNodeTexNoise", x, y)
    t.inputs["Scale"].default_value = escala; t.inputs["Detail"].default_value = det
    t.inputs["Roughness"].default_value = rug
    L.new(coord.outputs["Object"], t.inputs["Vector"]); return t

# cor: tom + manchas suaves (milímetros) + vermelho onde a cartilagem é fina e nas dobras
base = no("ShaderNodeRGB", -700, 300); base.label = "tom"
mancha = ruido(260, 4, -900, 150)
ver = no("ShaderNodeMix", -500, 250, data_type='RGBA', blend_type='MULTIPLY')
ver.inputs["Factor"].default_value = 1
L.new(base.outputs[0], ver.inputs["A"])
rampa = no("ShaderNodeValToRGB", -700, 120); L.new(mancha.outputs["Fac"], rampa.inputs[0])
rampa.color_ramp.elements[0].position = .35; rampa.color_ramp.elements[0].color = (1.0, .86, .84, 1)
rampa.color_ramp.elements[1].position = .7; rampa.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1)
L.new(rampa.outputs[0], ver.inputs["B"])
# fino = (1 - espessura) * máscara
um = no("ShaderNodeMath", -800, -250, operation='SUBTRACT'); um.inputs[0].default_value = 1
L.new(sep.outputs["Green"], um.inputs[1])
fino = no("ShaderNodeMath", -650, -250, operation='MULTIPLY'); L.new(um.outputs[0], fino.inputs[0]); L.new(sep.outputs["Blue"], fino.inputs[1])
fino2 = no("ShaderNodeMath", -500, -250, operation='MULTIPLY'); fino2.inputs[1].default_value = float(os.environ.get('FOTO_FINO', '.35')); L.new(fino.outputs[0], fino2.inputs[0])
rosa = no("ShaderNodeMix", -300, 200, data_type='RGBA', blend_type='MULTIPLY')
L.new(fino2.outputs[0], rosa.inputs["Factor"]); L.new(ver.outputs["Result"], rosa.inputs["A"])
rosa.inputs["B"].default_value = (1.0, .74, .70, 1)
L.new(rosa.outputs["Result"], bsdf.inputs["Base Color"])

# rugosidade com variação; relevo: poros (0,3 mm) + textura fina
r1 = ruido(1800, 3, -700, -500)
rug = no("ShaderNodeMapRange", -450, -500); rug.inputs["To Min"].default_value = .46; rug.inputs["To Max"].default_value = .7
L.new(r1.outputs["Fac"], rug.inputs[0]); L.new(rug.outputs[0], bsdf.inputs["Roughness"])
poro = no("ShaderNodeTexVoronoi", -700, -750); poro.feature = 'F1'; poro.inputs["Scale"].default_value = 3200
poro.inputs["Randomness"].default_value = 1
L.new(coord.outputs["Object"], poro.inputs["Vector"])
fina = ruido(5200, 6, -700, -950, .6)
bump1 = no("ShaderNodeBump", -250, -750); bump1.inputs["Strength"].default_value = .22; bump1.inputs["Distance"].default_value = .00004
L.new(poro.outputs["Distance"], bump1.inputs["Height"])
bump2 = no("ShaderNodeBump", 0, -850); bump2.inputs["Strength"].default_value = .15; bump2.inputs["Distance"].default_value = .00002
L.new(fina.outputs["Fac"], bump2.inputs["Height"]); L.new(bump1.outputs["Normal"], bump2.inputs["Normal"])
L.new(bump2.outputs["Normal"], bsdf.inputs["Normal"])

# a cabeça some em transparência longe da orelha (mesmo raio do provador antigo)
geo = no("ShaderNodeNewGeometry", -700, 700)
sxyz = no("ShaderNodeSeparateXYZ", -500, 700); L.new(geo.outputs["Position"], sxyz.inputs[0])
mx = no("ShaderNodeMath", -300, 760, operation='MULTIPLY'); mx.inputs[1].default_value = .85; L.new(sxyz.outputs["X"], mx.inputs[0])
mz = no("ShaderNodeMath", -300, 640, operation='MULTIPLY'); mz.inputs[1].default_value = .72; L.new(sxyz.outputs["Z"], mz.inputs[0])
cv = no("ShaderNodeCombineXYZ", -150, 700); L.new(mx.outputs[0], cv.inputs[0]); L.new(mz.outputs[0], cv.inputs[1])
ln = no("ShaderNodeVectorMath", 0, 700, operation='LENGTH'); L.new(cv.outputs[0], ln.inputs[0])
some = no("ShaderNodeMapRange", 200, 700, interpolation_type='SMOOTHSTEP')
some.inputs["From Min"].default_value = .029; some.inputs["From Max"].default_value = .047
L.new(ln.outputs["Value"], some.inputs[0])
transp = no("ShaderNodeBsdfTransparent", 900, 400)
mix = no("ShaderNodeMixShader", 1200, 100)
L.new(some.outputs[0], mix.inputs[0]); L.new(bsdf.outputs[0], mix.inputs[1]); L.new(transp.outputs[0], mix.inputs[2])
L.new(mix.outputs[0], saida.inputs["Surface"])
for o in (orelha, cabeca):
    o.data.materials.clear(); o.data.materials.append(mat)

# ---------- luz: HDRI de estúdio fraco + caixa de luz principal (mesma direção da luz do three.js) + contraluz ----------
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
wn = w.node_tree.nodes; env = wn.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(HDR)
mp = wn.new("ShaderNodeMapping"); tc = wn.new("ShaderNodeTexCoord")
mp.inputs["Rotation"].default_value = (0, 0, -0.6)
w.node_tree.links.new(tc.outputs["Generated"], mp.inputs[0]); w.node_tree.links.new(mp.outputs[0], env.inputs[0])
w.node_tree.links.new(env.outputs[0], wn["Background"].inputs[0]); wn["Background"].inputs[1].default_value = .2
ALVO = b(CAM_ALVO)


def luz(nome, dir3, dist, tam, watts, cor):
    l = bpy.data.lights.new(nome, 'AREA'); l.shape = 'DISK'; l.size = tam; l.energy = watts; l.color = cor
    o = bpy.data.objects.new(nome, l); sc.collection.objects.link(o)
    o.location = ALVO + b(dir3).normalized() * dist
    o.rotation_euler = (ALVO - o.location).to_track_quat('-Z', 'Y').to_euler()


luz("principal", (0.08, 0.10, 0.12), .45, .2, 13, (1, .96, .92))
luz("preench", (-0.12, -0.04, 0.10), .5, .6, 1.6, (1, .97, .95))
luz("contra", (-0.08, 0.05, -0.06), .3, .15, 14, (1, .86, .76))

# ---------- câmera ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.location = b(CAM_POS)
cam.rotation_euler = (ALVO - cam.location).to_track_quat('-Z', 'Y').to_euler()
cam.data.sensor_fit = 'VERTICAL'; cam.data.angle_y = math.radians(FOV)
cam.data.clip_start = .004; cam.data.clip_end = 1

# refaz a superfície em voxels (funde as camadas sobrepostas do escaneamento: dobras na concha, fiapos na hélix);
# a cor (AO, espessura, máscara) volta por vizinho mais próximo
VOXEL = float(os.environ.get("FOTO_VOXEL", "0"))
if VOXEL > 0:
    from mathutils.kdtree import KDTree
    me0 = orelha.data
    cor0 = [(1, 1, 1, 1)] * len(me0.vertices)
    if len(me0.color_attributes):
        ca = me0.color_attributes[0]
        if ca.domain == 'CORNER':
            for lp in me0.loops: cor0[lp.vertex_index] = tuple(ca.data[lp.index].color)
        else: cor0 = [tuple(d.color) for d in ca.data]
    kd = KDTree(len(me0.vertices))
    for v in me0.vertices: kd.insert(v.co, v.index)
    kd.balance()
    bpy.context.view_layer.objects.active = orelha
    so = orelha.modifiers.new("so", 'SOLIDIFY'); so.thickness = .0012; so.offset = 1 if os.environ.get("FOTO_SO_POS") else -1
    rm = orelha.modifiers.new("rm", 'REMESH'); rm.mode = 'VOXEL'; rm.voxel_size = VOXEL; rm.adaptivity = 0
    with bpy.context.temp_override(object=orelha, active_object=orelha):
        bpy.ops.object.modifier_apply(modifier="so"); bpy.ops.object.modifier_apply(modifier="rm")
    me = orelha.data
    # o sólido tem frente e costas; as costas (viradas para a cabeça) ficam, escondidas pela própria orelha
    ca = me.color_attributes.new("Color", 'FLOAT_COLOR', 'POINT')
    for v in me.vertices:
        _, i, _ = kd.find(v.co); ca.data[v.index].color = cor0[i]
    me.color_attributes.active_color = ca
    print("remesh: vertices", len(me.vertices))

pxs = _zonas_px(cam)
# máscara da orelha por vértice (o importador do glTF grava a cor por canto)
me = orelha.data; mask_v = [1.0] * len(me.vertices)
if len(me.color_attributes):
    ca = me.color_attributes[0]
    if ca.domain == 'CORNER':
        for lp in me.loops: mask_v[lp.vertex_index] = ca.data[lp.index].color[2]
    else: mask_v = [d.color[2] for d in ca.data]
vg = orelha.vertex_groups.new(name="suave")
for i, (x, y) in enumerate(pxs):
    m = mask_v[i]
    wt = max(.12, (1 - m) * .8)
    for pts, r, k in ZONAS:
        d = _dist_seg(x, y, pts)
        if d < r: wt = max(wt, k * (1 - (d / r) ** 2))
    vg.add([i], wt, 'REPLACE')
# dobras (a pele do escaneamento dobra sobre si mesma e deixa um "lábio" rasgado): nessas zonas a profundidade vista
# da câmera vira um mapa, que é alisado; os vértices vão para a superfície alisada (todas as camadas juntas)
from mathutils.bvhtree import BVHTree
import numpy as np
DOBRAS = [([(430, 535), (500, 545), (560, 552), (600, 580)], 45, 11.0, .009),
          ([(580, 55), (650, 75), (700, 110), (735, 170)], 60, 9.0, .006)]
bvh0 = BVHTree.FromObject(orelha, bpy.context.evaluated_depsgraph_get())
mwi = orelha.matrix_world.inverted(); cpos = mwi @ cam.location
fr = cam.data.view_frame(scene=sc); cmat = cam.matrix_world
def raio_px(x, y):   # direção (objeto) do raio pelo pixel (x, y) da imagem de 1000 px
    tl, tr, br, bl = [cmat @ c for c in (fr[3], fr[0], fr[1], fr[2])]
    p = tl + (tr - tl) * (x / 1000) + (bl - tl) * (y / 1000)
    return (mwi @ p - cpos).normalized()
for pts, r, SIG, LIM in DOBRAS:
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    x0, x1, y0, y1 = int(min(xs) - r - 3 * SIG), int(max(xs) + r + 3 * SIG), int(min(ys) - r - 3 * SIG), int(max(ys) + r + 3 * SIG)
    D = np.full((y1 - y0, x1 - x0), np.nan)
    for j in range(y1 - y0):
        for i in range(x1 - x0):
            d = raio_px(x0 + i + .5, y0 + j + .5); h = bvh0.ray_cast(cpos, d, 1)
            if h[0] is not None: D[j, i] = h[3]
    ok = ~np.isnan(D); Dz = np.where(ok, D, 0)
    k = np.exp(-0.5 * (np.arange(-int(3 * SIG), int(3 * SIG) + 1) / SIG) ** 2); k /= k.sum()
    def blur(A):
        A = np.apply_along_axis(lambda m: np.convolve(m, k, 'same'), 0, A)
        return np.apply_along_axis(lambda m: np.convolve(m, k, 'same'), 1, A)
    Ds = blur(Dz) / np.maximum(blur(ok.astype(float)), 1e-6)
    n = 0
    for idx, (x, y) in enumerate(pxs):
        dd = _dist_seg(x, y, pts)
        if dd >= r: continue
        i, j = int(x - x0), int(y - y0)
        if not (0 <= i < D.shape[1] and 0 <= j < D.shape[0]): continue
        v = orelha.data.vertices[idx]; dv = v.co - cpos; t = dv.length
        if abs(t - Ds[j, i]) > LIM: continue          # outra parte da orelha, longe na profundidade
        w = 1 - (dd / r) ** 2
        v.co = cpos + dv.normalized() * (t * (1 - w) + Ds[j, i] * w); n += 1
    print("dobra", pts[0], "vértices", n)
orelha.data.update()

# Taubin (lambda/mu: alisa sem encolher), com peso por vértice; na borda aberta só entre vizinhos de borda
import numpy as np
me = orelha.data
P = np.array([v.co[:] for v in me.vertices]); W = np.array([vg.weight(i) for i in range(len(me.vertices))])
E = np.array([e.vertices[:] for e in me.edges])
cont = {}
for poly in me.polygons:
    for k in poly.edge_keys: cont[k] = cont.get(k, 0) + 1
borda = np.array([cont.get(tuple(sorted(e)), 0) == 1 for e in E])
vb = np.zeros(len(P), bool); vb[E[borda].ravel()] = True
usa = np.where(vb[E[:, 0]] == vb[E[:, 1]], True, ~vb[E[:, 0]] & ~vb[E[:, 1]])   # vértice de borda só olha borda
usa &= ~(vb[E[:, 0]] ^ vb[E[:, 1]])
Eu = E[usa]
deg = np.zeros(len(P)); np.add.at(deg, Eu[:, 0], 1); np.add.at(deg, Eu[:, 1], 1)
def passo(P, f):
    acc = np.zeros_like(P); np.add.at(acc, Eu[:, 0], P[Eu[:, 1]]); np.add.at(acc, Eu[:, 1], P[Eu[:, 0]])
    return P + (W * f)[:, None] * (acc / np.maximum(deg, 1)[:, None] - P) * (deg > 0)[:, None]
P0 = P.copy()
for _ in range(int(os.environ.get("FOTO_ITER", "200"))): P = passo(passo(P, .6), -.63)
for v, c in zip(me.vertices, P): v.co = c
me.update()
_d = np.sort(np.linalg.norm(P - P0, axis=1) * 1000)
print("suavizou mm: mediana %.3f  p95 %.3f  max %.3f" % (_d[len(_d) // 2], _d[int(len(_d) * .95)], _d[-1]))
try:
    with bpy.context.temp_override(object=orelha, active_object=orelha): bpy.ops.mesh.customdata_custom_splitnormals_clear()
except Exception as e: print("normais", e)
for o in (orelha, cabeca):
    for nome in ("sharp_edge", "sharp_face"):   # o glTF marca arestas duras: viram rasgos na luz do Cycles
        if nome in o.data.attributes: o.data.attributes.remove(o.data.attributes[nome])
    for p in o.data.polygons: p.use_smooth = True

sc.render.engine = 'CYCLES'
pref = bpy.context.preferences.addons["cycles"].preferences
for dev in ("OPTIX", "CUDA"):
    try:
        pref.compute_device_type = dev; pref.get_devices()
        if any(d.type == dev for d in pref.devices):
            for d in pref.devices: d.use = d.type == dev
            sc.cycles.device = 'GPU'; print("dispositivo", dev); break
    except Exception as e: print("sem", dev, e)
sc.cycles.samples = AMOSTRAS; sc.cycles.use_denoising = True
sc.cycles.max_bounces = 12; sc.cycles.transparent_max_bounces = 16
sc.render.film_transparent = True
sc.render.resolution_x = sc.render.resolution_y = TAM; sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
try: sc.view_settings.view_transform = 'Khronos PBR Neutral'
except Exception: sc.view_settings.view_transform = 'Standard'
sc.view_settings.exposure = -0.45

# ---------- foto.json: câmera, caixa da orelha e furos em pixels ----------
bpy.context.view_layer.update()
def px(p):
    v = world_to_camera_view(sc, cam, p); return [round(v.x * TAM, 1), round((1 - v.y) * TAM, 1)]
mw = orelha.matrix_world
pts = [px(mw @ v.co) for v in list(orelha.data.vertices)[::7]]
caixa = [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]
sel = [px(mw @ orelha.data.vertices[i].co) for i in range(0, len(orelha.data.vertices), 5) if mask_v[i] > .5]
if sel:   # só a orelha (máscara), sem a margem de pele
    caixa = [min(p[0] for p in sel), min(p[1] for p in sel), max(p[0] for p in sel), max(p[1] for p in sel)]
anc = json.load(open(ANC, encoding="utf8"))
furos = {f["id"]: px(b(f["p"])) for f in anc["furos"]}
json.dump({"tamanho": TAM, "fov": FOV, "pos": CAM_POS, "alvo": CAM_ALVO, "caixa": [round(x) for x in caixa], "furos": furos,
           "tons": TONS}, open(os.path.join(OUT, "foto.json"), "w", encoding="utf8"), indent=1)
print("caixa", caixa)

# malha leve da orelha já limpa (a mesma forma da foto): o provador usa invisível, para esconder a haste e receber a
# sombra da joia; ancoras.py marca os furos nela
leve = orelha.copy(); leve.data = orelha.data.copy(); sc.collection.objects.link(leve)
dec = leve.modifiers.new("dec", 'DECIMATE'); dec.ratio = min(1, 24000 / max(len(leve.data.polygons), 1)); dec.use_collapse_triangulate = True
with bpy.context.temp_override(object=leve, active_object=leve): bpy.ops.object.modifier_apply(modifier="dec")
orelha.name = "orelha_foto"; leve.name = "orelha"; leve.data.name = "orelha"
for o in list(leve.data.color_attributes): leve.data.color_attributes.remove(o)
bpy.ops.object.select_all(action='DESELECT'); leve.select_set(True); cabeca.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "orelha.glb"), use_selection=True, export_format='GLB',
                          export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
                          export_draco_position_quantization=14, export_draco_normal_quantization=8,
                          export_materials='NONE', export_texcoords=False, export_vertex_color='NONE', export_apply=True)
leve.hide_render = True
print("orelha leve", len(leve.data.polygons))

for i in TONS_SEL:
    base.outputs[0].default_value = (*lin(TONS[i]), 1)
    bsdf.inputs["Subsurface Weight"].default_value, bsdf.inputs["Subsurface Scale"].default_value = SSS[i]
    sc.render.filepath = os.path.join(OUT, f"pele-{i}.png")
    bpy.ops.render.render(write_still=True)
    print("foto", i)
