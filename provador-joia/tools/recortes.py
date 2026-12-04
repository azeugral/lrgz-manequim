"""LRGZ Provador na joia · recortes das joias (Cycles), em tamanho real, fundo transparente.

Cada joia modelada (piercing/modelos/<id>.glb: origem na boca do furo, +Z para fora da pele, +Y para a borda) vira um
PNG visto de frente, a PXMM pixels por milímetro, em cada metal. O provador cola o PNG na foto da orelha: a âncora
(o furo) vai no ponto do furo, o PNG gira para o "rumo" do furo e escala pelos px/mm da foto.

Argola: vista quase de frente, um pouco inclinada; sai em duas camadas no mesmo quadro: "frente" (z > 0, por cima da
pele) e "tras" (z < 0). O provador mostra a de trás só fora do contorno da orelha (máscara fora.png): a argola abraça a borda.

Uso: blender -b --factory-startup -P provador-joia/tools/recortes.py -- <piercing/modelos> <hdri.hdr> <saída> [amostras]
Saída: <id>-<metal>.png (+ <id>-<metal>-tras.png) + recortes.json {id: {metais, tras?, ancora: [x, y], pxmm, tipo}}
"""
import bpy, sys, os, json, math
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
MOD, HDR, OUT = argv[:3]
AMOSTRAS = int(argv[3]) if len(argv) > 3 else 256
os.makedirs(OUT, exist_ok=True)
PXMM = 40

# metal: F0 linear (mesmo do provador 3D) e rugosidade
METAIS = {"titanio": ((0.60, 0.58, 0.56), .16), "dourado": ((0.98, 0.72, 0.30), .14),
          "ouro14": ((0.94, 0.70, 0.36), .12)}
# quais metais cada peça tem na loja (variantes) e como senta
PECAS = {
    "cluster-5-navetes": {"tipo": "topo", "metais": ["dourado", "titanio"]},
    "ponto-luz-3-garras-14k": {"tipo": "topo", "metais": ["ouro14", "titanio"]},
    "argola-conch-gold": {"tipo": "argola", "metais": ["dourado", "titanio"], "incl": 22},
}

saida = {}
SO = os.environ.get("RECORTE_SO")   # renderiza só uma peça (o recortes.json dessa rodada só tem ela)
for pid, P in PECAS.items():
    if SO and pid != SO: continue
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=os.path.join(MOD, pid + ".glb"))
    # o glTF foi exportado sem Y-up (Z = para fora da pele); o importador gira como se fosse Y-up: desfaz
    volta = Matrix.Rotation(-math.pi / 2, 4, 'X')
    for o in [o for o in sc.objects if o.parent is None]: o.matrix_world = volta @ o.matrix_world
    bpy.context.view_layer.update()
    obs = [o for o in sc.objects if o.type == 'MESH']
    metal = bpy.data.materials.new("metal"); metal.use_nodes = True
    bm = metal.node_tree.nodes["Principled BSDF"]; bm.inputs["Metallic"].default_value = 1
    pedra = bpy.data.materials.new("pedra"); pedra.use_nodes = True
    bp = pedra.node_tree.nodes["Principled BSDF"]
    bp.inputs["Transmission Weight"].default_value = 1; bp.inputs["Roughness"].default_value = 0
    bp.inputs["IOR"].default_value = 2.16; bp.inputs["Base Color"].default_value = (1, 1, 1, 1)
    try: bp.inputs["Dispersion"].default_value = .35
    except Exception: pass
    for o in obs:
        nome = (o.active_material.name if o.active_material else "").lower()
        o.data.materials.clear(); o.data.materials.append(pedra if "pedra" in nome else metal)
        for p in o.data.polygons: p.use_smooth = True

    # a pele é o plano z = 0: corta o que fica atrás dela (haste, fundo); na argola guarda as duas metades
    import bmesh
    for o in obs:
        o.data = o.data.copy()   # malhas repetidas (garras) dividem os dados: cada uma ganha a sua
        o.data.transform(o.matrix_world); o.matrix_world = Matrix()
    inteiro = {o.name: o.data.copy() for o in obs}
    def corta(atras):
        for o in obs:
            o.data = inteiro[o.name].copy()
            bmm = bmesh.new(); bmm.from_mesh(o.data)
            bmesh.ops.bisect_plane(bmm, geom=bmm.verts[:] + bmm.edges[:] + bmm.faces[:], plane_co=(0, 0, 0), plane_no=(0, 0, 1),
                                   clear_inner=not atras, clear_outer=atras)
            if duas: bmesh.ops.holes_fill(bmm, edges=bmm.edges[:], sides=0)   # fecha o corte (senão aparece o oco)
            bmm.to_mesh(o.data); bmm.free(); o.data.update()
            o.hide_render = not len(o.data.vertices)
    duas = P["tipo"] == "argola"
    pts_todos = [v.co.copy() for o in obs for v in inteiro[o.name].vertices]
    corta(False)

    # pele invisível para a câmera, logo atrás da joia: as pedras refratam pele (não o vazio) e o metal reflete cor de pele
    bpy.ops.mesh.primitive_plane_add(size=.2, location=(0, 0, -.0003))
    fundo = bpy.context.object; mp = bpy.data.materials.new("pele"); mp.use_nodes = True
    mp.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.10, .065, .05, 1)
    mp.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = .55
    fundo.data.materials.append(mp); fundo.visible_camera = False; fundo.visible_shadow = False; fundo.visible_glossy = False; fundo.visible_diffuse = False

    # luz: HDRI de estúdio + duas caixas (brilho nas pedras)
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    env = w.node_tree.nodes.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(HDR)
    w.node_tree.links.new(env.outputs[0], w.node_tree.nodes["Background"].inputs[0])
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.4
    for nome, loc, en in (("k1", (.08, .1, .25), 30), ("k2", (-.12, -.05, .2), 12)):
        l = bpy.data.lights.new(nome, 'AREA'); l.size = .12; l.energy = en
        o = bpy.data.objects.new(nome, l); sc.collection.objects.link(o); o.location = loc
        o.rotation_euler = (-Vector(loc)).to_track_quat('-Z', 'Y').to_euler()

    # câmera ortográfica: de frente (+Z) para "topo"; inclinada em volta de Y para "argola"
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = 'ORTHO'; cam.data.clip_start = .001; cam.data.clip_end = 1
    incl = math.radians(P.get("incl", 0))
    d = Vector((math.sin(incl), 0, math.cos(incl)))          # de onde a câmera olha
    from mathutils import Quaternion
    rot = Quaternion((0, 1, 0), incl)                      # câmera olha -Z, cima = +Y (o "rumo" da peça)
    # enquadra a peça
    R = rot.to_matrix().inverted()
    pts = [R @ p for p in pts_todos if duas or p.z > -.0001]
    x0, x1 = min(p.x for p in pts), max(p.x for p in pts); y0, y1 = min(p.y for p in pts), max(p.y for p in pts)
    if P["tipo"] == "argola":   # só a parte da frente aparece; mas o quadro cobre tudo
        pass
    m = .0006
    x0, x1, y0, y1 = x0 - m, x1 + m, y0 - m, y1 + m
    largura, altura = x1 - x0, y1 - y0
    rx, ry = round(largura * 1000 * PXMM), round(altura * 1000 * PXMM)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    cam.rotation_euler = rot.to_euler()
    cam.location = rot.to_matrix() @ Vector((cx, cy, 0)) + d * .1
    cam.data.ortho_scale = max(largura, altura)
    sc.render.resolution_x, sc.render.resolution_y = rx, ry
    # âncora: onde o furo (origem) cai no PNG
    ax = (0 - x0) / largura * rx; ay = (y1 - 0) / altura * ry

    if os.environ.get("RECORTE_DEBUG"):
        for o in obs[:6]:
            zs = [v.co.z for v in o.data.vertices]
            print("DBG", o.name, len(zs), "%.4f..%.4f" % (min(zs), max(zs)) if zs else "-", o.matrix_world.translation[:])
        print("DBG cam", cam.location[:], cam.rotation_euler[:], cam.data.ortho_scale, rx, ry, (x0, x1, y0, y1))
    sc.render.engine = 'CYCLES'
    pref = bpy.context.preferences.addons["cycles"].preferences
    for dev in ("OPTIX", "CUDA"):
        try:
            pref.compute_device_type = dev; pref.get_devices()
            if any(x.type == dev for x in pref.devices):
                for x in pref.devices: x.use = x.type == dev
                sc.cycles.device = 'GPU'; break
        except Exception: pass
    sc.cycles.samples = AMOSTRAS; sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 24; sc.cycles.transmission_bounces = 16; sc.cycles.glossy_bounces = 12
    sc.cycles.caustics_reflective = sc.cycles.caustics_refractive = True
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
    try: sc.view_settings.view_transform = 'Khronos PBR Neutral'
    except Exception: sc.view_settings.view_transform = 'Standard'

    saida[pid] = {"tipo": P["tipo"], "pxmm": PXMM, "ancora": [round(ax, 1), round(ay, 1)], "tamanho": [rx, ry], "metais": {}}
    if duas: saida[pid]["tras"] = {}
    for camada in (("frente", "tras") if duas else ("frente",)):
        if camada == "tras":
            corta(True); fundo.hide_render = True   # atrás não tem pele na frente da câmera
        for mk in P["metais"]:
            cor, rug = METAIS[mk]
            bm.inputs["Base Color"].default_value = (*cor, 1); bm.inputs["Roughness"].default_value = rug
            arq = f"{pid}-{mk}{'-tras' if camada == 'tras' else ''}.png"
            sc.render.filepath = os.path.join(OUT, arq)
            bpy.ops.render.render(write_still=True)
            saida[pid]["tras" if camada == "tras" else "metais"][mk] = arq
            print("recorte", arq, rx, ry)

json.dump(saida, open(os.path.join(OUT, "recortes.json"), "w", encoding="utf8"), indent=1)
