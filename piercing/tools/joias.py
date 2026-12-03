"""LRGZ Piercing · biblioteca paramétrica de joias (Blender, milímetros reais) e as peças do catálogo.

Uso: blender -b --factory-startup -P piercing/tools/joias.py -- <pasta de saída> [<pasta de prévias png>]

Convenção de cada peça (o provador encaixa por ela):
  origem = boca do furo na pele; +Z = para fora da pele (normal); +Y = "rumo" do furo (para a borda da orelha).
  Topos (labret): a face de baixo do assento encosta em z = 0; o pino entra em -Z.
  Argolas: o aro fica no plano YZ e passa pela origem com a tangente em Z; o centro do aro fica em +Y.
Materiais: "metal" e "pedra" (o provador troca pelos materiais PBR da variante escolhida: titânio, dourado, 14K, 18K).

Peças:
  pedra_*      lapidações por contorno (redonda brilhante, navete/marquise, gota/pera, trilliant, baguete)
  garra_*      garras de fio com ponta em bola; galeria (fio no contorno, por baixo); bezel (aro em volta)
  aro_*        argola sem emenda (seamless), segmento (segment) e clicker com faixa cravejada (pavê)
  haste/fundo  haste de labret em titânio e fundo reto
"""
import bpy, bmesh, sys, math, os, time
from mathutils import Vector, Matrix, Quaternion

argv = sys.argv[sys.argv.index("--") + 1:]
OUT = argv[0]
PREV = argv[1] if len(argv) > 1 else None
os.makedirs(OUT, exist_ok=True)
MM = .001
TEMPOS = {}


def limpa():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for n in ("metal", "pedra"):
        if n not in bpy.data.materials:
            m = bpy.data.materials.new(n); m.use_nodes = True
            b = m.node_tree.nodes["Principled BSDF"]
            if n == "metal":
                b.inputs["Base Color"].default_value = (1, .78, .35, 1); b.inputs["Metallic"].default_value = 1; b.inputs["Roughness"].default_value = .18
            else:
                b.inputs["Base Color"].default_value = (1, 1, 1, 1); b.inputs["Roughness"].default_value = 0
                b.inputs["Transmission Weight"].default_value = 1; b.inputs["IOR"].default_value = 2.15


def objeto(nome, bm, mat, liso=True):
    me = bpy.data.meshes.new(nome); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = liso
    me.materials.append(bpy.data.materials[mat])
    ob = bpy.data.objects.new(nome, me); bpy.context.scene.collection.objects.link(ob)
    return ob


# ---------------------------------------------------------------- pedras
def contorno_redondo(d, n=16):
    return [(d / 2 * math.cos(2 * math.pi * i / n), d / 2 * math.sin(2 * math.pi * i / n)) for i in range(n)]


def contorno_navete(c, l, n=24):
    """marquise: interseção de dois círculos (vesica), comprimento c no eixo X, largura l."""
    r = (c * c / 4 + l * l / 4) / l; h = r - l / 2
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x = c / 2 * math.cos(t)
        y = math.copysign(max(math.sqrt(max(r * r - x * x, 0)) - h, 0), math.sin(t))
        pts.append((x, y))
    return pts


def contorno_gota(c, l, n=24):
    """pera: metade redonda (raio l/2) + ponta; ponta em +X."""
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x, y = math.cos(t), math.sin(t)
        if x > 0:   # metade da ponta: afina até a ponta
            xx = x * (c - l / 2); yy = y * l / 2 * (1 - x) ** .65 * (1 + .35 * x)
        else:
            xx = x * l / 2; yy = y * l / 2
        pts.append((xx + (l / 2 - c / 2) + (c - l) / 2 * 0, yy))
    cx = (max(p[0] for p in pts) + min(p[0] for p in pts)) / 2
    return [(x - cx, y) for x, y in pts]


def contorno_trilliant(d, n=24):
    """triângulo de lados levemente curvos (d = largura)."""
    pts = []
    R = d / math.sqrt(3)
    for i in range(n):
        t = 2 * math.pi * i / n + math.pi / 2
        k = math.cos(math.pi / 3) / math.cos(((t - math.pi / 2) % (2 * math.pi / 3)) - math.pi / 3)
        r = R * (k * .82 + .18)
        pts.append((r * math.cos(t), r * math.sin(t)))
    return pts


def contorno_baguete(c, l):
    return [(c / 2, -l / 2), (c / 2, l / 2), (-c / 2, l / 2), (-c / 2, -l / 2)]


def pedra(nome, contorno, coroa, pav, mesa=.56, cintura=.03, degraus=False):
    """Lapidação por contorno. Brilhante: mesa, estrelas/kites e meia-lua na coroa; pavilhão em kites até a culaça.
    degraus=True: lapidação em degraus (baguete). Facetas planas (normais por face). Cintura na altura z = 0."""
    bm = bmesh.new()
    P = [Vector((x, y, 0)) for x, y in contorno]
    n = len(P)
    D = max((a - b).length for a in P for b in P)
    gc = cintura * D / 2
    if degraus:
        ring = lambda s, z: [bm.verts.new((p.x * s, p.y * s, z)) for p in P]
        T = ring(mesa, coroa); C1 = ring((1 + mesa) / 2 + .08, coroa * .55)
        G1 = ring(1, gc); G0 = ring(1, -gc)
        P1 = ring(.62, -pav * .45); P2 = ring(.28, -pav * .8)
        anel = [T, C1, G1, G0, P1, P2]
        bm.faces.new(T)
        for a, b in zip(anel[:-1], anel[1:]):
            for i in range(n):
                bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
        bm.faces.new(list(reversed(P2)))
    else:
        mid = lambda i: (P[i] + P[(i + 1) % n]) / 2
        T = [bm.verts.new((P[i].x * mesa, P[i].y * mesa, coroa)) for i in range(n)]
        # estrela/kite: anel intermediário entre os vértices da mesa
        M = [bm.verts.new((mid(i).x * (mesa + 1) / 2 * 1.04, mid(i).y * (mesa + 1) / 2 * 1.04, coroa * .55)) for i in range(n)]
        G1 = [bm.verts.new((p.x, p.y, gc)) for p in P]
        G0 = [bm.verts.new((p.x, p.y, -gc)) for p in P]
        Pm = [bm.verts.new((mid(i).x * .5, mid(i).y * .5, -pav * .5)) for i in range(n)]
        cul = bm.verts.new((0, 0, -pav))
        bm.faces.new(T)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((T[i], M[i], T[j]))                  # estrela (aponta para fora)
            bm.faces.new((M[i], G1[j], M[j], T[j]))           # kite (bezel)
            bm.faces.new((G1[i], G1[j], M[i]))                # meia-lua de cima
            bm.faces.new((G1[i], G0[i], G0[j], G1[j]))        # cintura
            bm.faces.new((G0[j], G0[i], Pm[i]))               # meia-lua de baixo
            bm.faces.new((Pm[j], cul, Pm[i], G0[j]))          # pavilhão
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return objeto(nome, bm, "pedra", liso=False)


def redonda(nome, d):
    return pedra(nome, contorno_redondo(d, 16), coroa=.16 * d, pav=.43 * d)


# ---------------------------------------------------------------- metal: fios, bolas, aros
def tubo(nome, pts, r, fechado=False, mat="metal", res=10, pontas=True):
    cu = bpy.data.curves.new(nome, 'CURVE'); cu.dimensions = '3D'
    cu.bevel_depth = r; cu.bevel_resolution = max(2, res // 4); cu.use_fill_caps = True
    sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts): p.co = (q[0], q[1], q[2], 1)
    sp.use_cyclic_u = fechado
    ob = bpy.data.objects.new(nome, cu); bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.selected_objects: o.select_set(False)
    ob.select_set(True); bpy.ops.object.convert(target='MESH')
    ob = bpy.context.view_layer.objects.active
    ob.data.materials.clear(); ob.data.materials.append(bpy.data.materials[mat])
    for p in ob.data.polygons: p.use_smooth = True
    out = [ob]
    if pontas and not fechado:
        out += [bola(nome + "_a", pts[0], r * 1.02), bola(nome + "_b", pts[-1], r * 1.02)]
    return out


def bola(nome, c, r, mat="metal", seg=16):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2 + 2, radius=r)
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(c))
    return objeto(nome, bm, mat)


def cilindro(nome, a, b, r, mat="metal", seg=20):
    a, b = Vector(a), Vector(b)
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=(b - a).length)
    q = Vector((0, 0, 1)).rotation_difference((b - a).normalized())
    bmesh.ops.rotate(bm, verts=bm.verts, matrix=q.to_matrix()); bmesh.ops.translate(bm, verts=bm.verts, vec=(a + b) / 2)
    ob = objeto(nome, bm, mat)
    # chanfro leve nas bordas (metal real não tem quina viva)
    m = ob.modifiers.new("b", 'BEVEL'); m.width = min(r * .25, .08); m.segments = 2; m.limit_method = 'ANGLE'
    return ob


def bezier(pts, k=6):
    """Catmull-Rom: suaviza uma lista de pontos para o fio do caule."""
    P = [Vector(p) for p in pts]; out = []
    P = [P[0]] + P + [P[-1]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for s in range(k):
            t = s / k
            out.append(.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-2]); return out


def garras(nome, contorno, angulos_idx, z_cint, z_base, r=.22, r_bola=.27, para_dentro=.12, altura=.28, raio_base=None):
    """garras de fio: sobem de baixo da pedra até a cintura e dobram sobre a coroa, com bola na ponta."""
    obs = []
    for k, i in enumerate(angulos_idx):
        x, y = contorno[i]; v = Vector((x, y, 0)); d = v.normalized()
        base = d * (raio_base if raio_base is not None else v.length * .55) + Vector((0, 0, z_base))
        cint = v + d * (r * .55) + Vector((0, 0, z_cint))
        ponta = v - d * para_dentro + Vector((0, 0, z_cint + altura))
        obs += tubo(f"{nome}_{k}", [base, cint.lerp(base, .25) + d * .04, cint, ponta], r, pontas=False)
        obs.append(bola(f"{nome}_{k}_b", ponta, r_bola))
        obs.append(bola(f"{nome}_{k}_p", base, r * 1.05))
    return obs


def galeria(nome, contorno, escala, z, r=.16):
    pts = [Vector((x * escala, y * escala, z)) for x, y in contorno]
    return tubo(nome, pts, r, fechado=True)


def bezel(nome, contorno, z0, z1, esp=.25):
    """aro de bezel: parede em volta da cintura, do z0 ao z1, espessura esp."""
    bm = bmesh.new(); n = len(contorno)
    ext, inn = [], []
    for z in (z0, z1):
        ext.append([bm.verts.new((x * (1 + esp / max(math.hypot(x, y), 1e-6)), y * (1 + esp / max(math.hypot(x, y), 1e-6)), z)) for x, y in contorno])
        inn.append([bm.verts.new((x, y, z)) for x, y in contorno])
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((ext[0][i], ext[0][j], ext[1][j], ext[1][i]))
        bm.faces.new((inn[0][j], inn[0][i], inn[1][i], inn[1][j]))
        bm.faces.new((ext[1][i], ext[1][j], inn[1][j], inn[1][i]))
        bm.faces.new((ext[0][j], ext[0][i], inn[0][i], inn[0][j]))
    return objeto(nome, bm, "metal")


def assento(nome, d, h, z0=0.0):
    """disco do topo rosqueável/threadless que encosta na haste."""
    return cilindro(nome, (0, 0, z0), (0, 0, z0 + h), d / 2)


def pino(nome, comp, d=.6):
    return cilindro(nome, (0, 0, .05), (0, 0, -comp), d / 2, seg=14)


def aro(nome, d_int, bitola, segmento=False, abertura_graus=0):
    """argola sem emenda (seamless) ou segmento: toro no plano YZ passando pela origem; centro em +Y."""
    R = d_int / 2 + bitola / 2
    pts = []
    a0 = math.radians(abertura_graus / 2)
    N = 96
    for k in range(N + 1 if abertura_graus else N):
        t = a0 + (2 * math.pi - 2 * a0) * k / N if abertura_graus else 2 * math.pi * k / N
        pts.append(Vector((0, R - R * math.cos(t), R * math.sin(t))))
    if not segmento:
        obs = tubo(nome, pts, bitola / 2, fechado=not abertura_graus, pontas=False)
    else:   # segmento removível de 40 graus no topo do aro; frestas de 0,05 mm dos dois lados
        arco = lambda g0, g1: [Vector((0, R - R * math.cos(t), R * math.sin(t)))
                               for t in [math.radians(g0 + (g1 - g0) * k / 80) for k in range(81)]]
        fr = math.degrees(.05 / R)
        obs = tubo(nome, arco(200 + fr, 520 - fr), bitola / 2, pontas=False) +               tubo(nome + "_seg", arco(160 + fr, 200 - fr), bitola / 2, pontas=False)
    return obs, R


def clicker_pave(nome, d_int, largura, espessura, d_pedra, fileiras, de_graus, ate_graus, bitola_pino=1.2):
    """clicker com faixa cravejada: perfil quadrado arredondado na parte da frente (de..até graus a partir do furo),
    afinando para o pino redondo de bitola_pino na parte que atravessa a orelha. Pedras redondas no lado de fora."""
    Ri = d_int / 2
    Rm_pino = Ri + bitola_pino / 2
    N, M = 220, 20
    bm = bmesh.new(); aneis = []

    def perfil(t):   # 0 = pino redondo, 1 = faixa
        g = math.degrees(t) % 360
        def s(x): return min(max(x, 0), 1)
        k = min(s((g - de_graus + 14) / 14), s((ate_graus + 14 - g) / 14))
        return k * k * (3 - 2 * k)
    for k in range(N):
        t = 2 * math.pi * k / N
        f = perfil(t)
        a = (bitola_pino / 2) * (1 - f) + (largura / 2) * f        # meia largura no eixo X
        b = (bitola_pino / 2) * (1 - f) + (espessura / 2) * f      # meia espessura radial
        p = 2 + 2.6 * f                                            # superelipse: 2 = círculo, 6 = quadrado arredondado
        Rc = Ri + b                                                # a face de dentro fica sempre no diâmetro interno
        cen = Vector((0, Rm_pino - Rc * math.cos(t), Rc * math.sin(t)))
        rad = Vector((0, -math.cos(t), math.sin(t)))
        anel = []
        for j in range(M):
            u = 2 * math.pi * j / M
            cu, su = math.cos(u), math.sin(u)
            x = a * math.copysign(abs(cu) ** (2 / p), cu)
            y = b * math.copysign(abs(su) ** (2 / p), su)
            anel.append(bm.verts.new(cen + Vector((x, 0, 0)) + rad * y))
        aneis.append(anel)
    for k in range(N):
        A, B = aneis[k], aneis[(k + 1) % N]
        for j in range(M):
            bm.faces.new((A[j], A[(j + 1) % M], B[(j + 1) % M], B[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obs = [objeto(nome, bm, "metal")]
    # pedras e grifas (bolinhas) na face de fora
    Ro = Ri + espessura
    passo = (d_pedra * 1.03) / Ro
    t = math.radians(de_graus) + passo / 2
    n = 0
    offs = [(-(fileiras - 1) / 2 + i) * (largura / fileiras) for i in range(fileiras)]
    while t < math.radians(ate_graus) - passo / 2:
        rad = Vector((0, -math.cos(t), math.sin(t)))
        cen = Vector((0, Rm_pino, 0)) + rad * Ro
        for ox in offs:
            st = redonda(f"{nome}_p{n}", d_pedra)
            q = Vector((0, 0, 1)).rotation_difference(rad)
            st.matrix_world = Matrix.Translation(cen + Vector((ox, 0, 0)) - rad * (d_pedra * .16 - .02)) @ q.to_matrix().to_4x4()
            obs.append(st); n += 1
        # grifas entre uma pedra e a próxima, nas bordas e entre as fileiras
        t2 = t + passo / 2
        if t2 < math.radians(ate_graus) - passo / 2:
            rad2 = Vector((0, -math.cos(t2), math.sin(t2)))
            c2 = Vector((0, Rm_pino, 0)) + rad2 * (Ro + .02)
            xs = [offs[0] - largura / fileiras / 2 + .18] + [(offs[i] + offs[i + 1]) / 2 for i in range(fileiras - 1)] + [offs[-1] + largura / fileiras / 2 - .18]
            for x in xs:
                obs.append(bola(f"{nome}_g{n}_{x:.2f}", c2 + Vector((x, 0, 0)) - rad2 * .04, .13, seg=10))
        t += passo
    print(nome, "pedras", n)
    return obs, Rm_pino


# ---------------------------------------------------------------- exportação
def exporta(arquivo, obs):
    for o in bpy.context.scene.objects: o.select_set(False)
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    # mm -> m (aplica nos dados)
    for o in obs:
        o.matrix_world = Matrix.Scale(MM, 4) @ o.matrix_world
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, arquivo), use_selection=True, export_format='GLB',
                              export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=7,
                              export_draco_position_quantization=16, export_draco_normal_quantization=12,
                              export_apply=True, export_materials='EXPORT', export_texcoords=False,
                              export_yup=False)   # mantém +Z = para fora da pele (convenção do provador)
    for o in obs:
        o.matrix_world = Matrix.Scale(1 / MM, 4) @ o.matrix_world
    print("GLB", arquivo, os.path.getsize(os.path.join(OUT, arquivo)))


def previa(arquivo, dist=30, alvo=(0, 0, 1), elev=55, azim=-35, lente=100):
    if not PREV: return
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE' if 'BLENDER_EEVEE' in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'BLENDER_EEVEE_NEXT'
    sc.render.resolution_x = sc.render.resolution_y = 800
    sc.render.film_transparent = False
    w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (.7, .7, .7, 1)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens = lente; cam.data.clip_start = .1
    e, a = math.radians(elev), math.radians(azim)
    cam.location = Vector(alvo) + Vector((math.cos(e) * math.sin(a), -math.cos(e) * math.cos(a), math.sin(e))) * dist
    cam.rotation_euler = (Vector(alvo) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    for loc, en in [((20, -20, 30), 3000), ((-25, -10, 10), 1500), ((0, 30, 20), 1500)]:
        l = bpy.data.objects.new("l", bpy.data.lights.new("l", 'POINT')); l.data.energy = en; l.location = loc
        sc.collection.objects.link(l)
    sc.render.filepath = os.path.join(PREV, arquivo); bpy.ops.render.render(write_still=True)


# ================================================================= PEÇAS DO CATÁLOGO

# 1) Ponto de luz 3 garras, ouro 14K (Mila #207). Zircônia redonda 3 mm em cesto de 3 garras.
t0 = time.time(); limpa()
D = 3.0
z_c = .45 + .43 * D           # cintura: assento .45 mm + pavilhão
st = redonda("pedra", D); st.location = (0, 0, z_c)
cont = contorno_redondo(D, 15)
obs = [st, assento("assento", 1.4, .45)]
obs += garras("garra", cont, [0, 5, 10], z_cint=z_c, z_base=.3, r=.21, r_bola=.26, para_dentro=.05, altura=.24, raio_base=.62)
obs += galeria("galeria", contorno_redondo(D, 30), .62, z_c - .55, r=.15)
obs.append(pino("pino", 6.0, .6))
exporta("ponto-luz-3-garras-14k.glb", obs); TEMPOS["ponto-luz-3-garras-14k"] = time.time() - t0
previa("ponto-luz.png", dist=14, alvo=(0, 0, 1.2), elev=25)

# 2) Topo cluster 5 navetes (Mila #105). Navetes 4 x 2 mm, cada uma com 2 garras de bola nas pontas e galeria;
#    caule de fio por baixo ligando as cinco, assento do pino perto da 4a pedra (como na foto).
t0 = time.time(); limpa()
C, L = 4.0, 2.0
z_c = .55 + .43 * L
# (centro x, y em mm a partir do pino, ângulo do eixo longo em graus) medidos na foto e corrigidos da perspectiva
NAV = [(-7.6, -5.0, 60), (-6.2, -1.2, 18), (-3.0, -1.1, 50), (-0.5, 2.1, 6), (2.6, 0.8, 36)]
obs = []
cont = contorno_navete(C, L, 24)
caule = []
for k, (x, y, ang) in enumerate(NAV):
    R = Matrix.Rotation(math.radians(ang), 4, 'Z'); T = Matrix.Translation((x, y, 0))
    st = pedra(f"navete{k}", cont, coroa=.16 * L, pav=.43 * L, mesa=.5); st.matrix_world = T @ R @ Matrix.Translation((0, 0, z_c))
    obs.append(st)
    parte = garras(f"garra{k}", cont, [0, 12], z_cint=z_c, z_base=.25, r=.19, r_bola=.25, para_dentro=.0, altura=.2, raio_base=1.2)
    parte += galeria(f"galeria{k}", cont, .78, z_c - .5, r=.14)
    for o in parte: o.matrix_world = T @ R @ o.matrix_world
    obs += parte
    caule.append(Vector((x, y, .32)))
obs += tubo("caule", bezier(caule, 8), .32, pontas=True)
obs.append(assento("assento", 2.2, .4))
obs.append(pino("pino", 6.0, .6))
exporta("cluster-5-navetes.glb", obs); TEMPOS["cluster-5-navetes"] = time.time() - t0
previa("cluster.png", dist=40, alvo=(-2.5, -1, 1), elev=40, azim=-20)

# 3) Argola cravejada para conch (Mila #301): clicker 10 mm interno, faixa 3 mm x 1,3 mm com fileira dupla de
#    zircônias de 1,3 mm na parte da frente; a parte que atravessa a orelha é pino 1,2 mm.
t0 = time.time(); limpa()
obs, Rm = clicker_pave("argola", d_int=10.0, largura=3.0, espessura=1.3, d_pedra=1.3, fileiras=2, de_graus=12, ate_graus=205)
exporta("argola-conch-gold.glb", obs); TEMPOS["argola-conch-gold"] = time.time() - t0
previa("argola.png", dist=45, alvo=(0, 5.6, 3), elev=15, azim=-70)

# haste de labret (titânio) e fundo reto: 1 mm de comprimento em -Z (o provador estica até a espessura do furo)
limpa()
exporta("haste-labret.glb", [cilindro("haste", (0, 0, 0), (0, 0, -1), .6, seg=24)])
limpa()
fd = cilindro("fundo", (0, 0, 0), (0, 0, -.8), 2.0, seg=40)
exporta("fundo-reto.glb", [fd])

# ================================================================= BIBLIOTECA (vitrine de componentes)
limpa()
obs = []
x = 0
for nome, cont, kw in [("redonda", contorno_redondo(3, 16), {}), ("navete", contorno_navete(4, 2), {"mesa": .5}),
                        ("gota", contorno_gota(4, 2.6), {}), ("trilliant", contorno_trilliant(3), {"mesa": .5}),
                        ("baguete", contorno_baguete(3.6, 1.6), {"degraus": True})]:
    D = max(math.dist(a, b) for a in cont for b in cont)
    st = pedra(nome, cont, coroa=.15 * D, pav=.42 * D, **kw); st.location = (x, 0, 1.6)
    obs.append(st); x += D + 2.2
bz = bezel("bezel", contorno_redondo(3.1, 32), 1.0, 1.9); bz.location = (0, -6, 0)
sr = redonda("bz_pedra", 3.0); sr.location = (0, -6, 1.75)
obs += [bz, sr]
a1, _ = aro("seamless", 8, 1.0); [o.matrix_world.__imatmul__(Matrix.Translation((8, -8, 0))) for o in a1]
a2, _ = aro("segmento", 8, 1.2, segmento=True); [o.matrix_world.__imatmul__(Matrix.Translation((14, -8, 0))) for o in a2]
obs += a1 + a2
exporta("biblioteca.glb", obs)
previa("biblioteca.png", dist=60, alvo=(9, -4, 1), elev=50, azim=-10)

import json
json.dump({k: round(v, 1) for k, v in TEMPOS.items()}, open(os.path.join(OUT, "_tempos.json"), "w"))
print("TEMPOS", TEMPOS)
