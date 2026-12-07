/* LRGZ Piercing · provador de joias numa orelha fixa (protótipo de validação).
   A orelha é uma foto renderizada no Cycles (piercing/tools/foto.py: escaneamento da Artec 3D, CC BY, com pele em
   subsuperfície). Por cima, o three.js desenha só as joias, com a mesma câmera da foto; a malha leve da orelha fica
   invisível e serve para esconder a haste dentro da orelha e receber a sombra da joia.
   Zircônias com refração e reflexão interna por BVH (three-mesh-bvh, método do exemplo "diamond"), metal PBR no HDRI
   de estúdio da Poly Haven (CC0). Aproximar o furo = recortar a foto e a câmera juntas (setViewOffset), sem girar.
   Catálogo no formato do LRGZ Hub: products[].local / tags "furo:<local>" e "3d:<modelo>". */
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { DRACOLoader } from "three/addons/loaders/DRACOLoader.js";
import { RGBELoader } from "three/addons/loaders/RGBELoader.js";
import { MeshBVH, MeshBVHUniformStruct, BVHShaderGLSL, SAH, acceleratedRaycast, computeBoundsTree } from "three-mesh-bvh";

THREE.Mesh.prototype.raycast = acceleratedRaycast;
THREE.BufferGeometry.prototype.computeBoundsTree = computeBoundsTree;

const $ = (s, r = document) => r.querySelector(s);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const Q = new URLSearchParams(location.search);
const celular = () => matchMedia("(max-width: 820px)").matches;
const CATALOGO = Q.get("catalogo") || "fixture/mila.json";
const DEMO = !Q.has("real");
const reais = (v) => Number(v).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const POUCO_MOVIMENTO = matchMedia("(prefers-reduced-motion: reduce)").matches;

/* ---------- metais (cor = F0 linear de cada liga; rugosidade de peça polida) ---------- */
const METAIS = {
  titanio: { nome: "titânio", cor: [0.60, 0.58, 0.56], rug: 0.13 },
  dourado: { nome: "dourado", cor: [0.98, 0.72, 0.30], rug: 0.12 },   // titânio com banho PVD dourado
  ouro14: { nome: "ouro 14K", cor: [0.94, 0.70, 0.36], rug: 0.10 },
  ouro18: { nome: "ouro 18K", cor: [1.00, 0.74, 0.30], rug: 0.10 },
};
function metalDaVariante(nome) {
  const n = (nome || "").toLowerCase();
  if (/18k/.test(n)) return "ouro18";
  if (/14k/.test(n)) return "ouro14";
  if (/dourad|gold|ouro/.test(n)) return "dourado";
  return "titanio";
}
// tags "furo:<local>" -> furos da orelha
const FURO_TAG = {
  "lóbulo": ["lobulo-1", "lobulo-2", "lobulo-3"], "lobulo": ["lobulo-1", "lobulo-2", "lobulo-3"],
  "hélix": ["helix", "mid-helix"], "helix": ["helix", "mid-helix"], "mid-hélix": ["mid-helix"],
  "forward hélix": ["forward-helix"], "forward helix": ["forward-helix"],
  "flat": ["flat"], "rook": ["rook"], "daith": ["daith"], "conch": ["conch"], "trágus": ["tragus"], "tragus": ["tragus"],
};
// como cada modelo senta no furo
const PECAS = {
  "cluster-5-navetes": { tipo: "topo", giro: 0, giroPorFuro: { helix: 160, "mid-helix": 175, flat: 130, conch: 150 } },
  "ponto-luz-3-garras-14k": { tipo: "topo", giro: 0 },
  "argola-conch-gold": { tipo: "argola", giro: 0 },
};
const TONS = ["Clara", "Média", "Morena", "Escura"];
const TOM_INICIAL = 1;

/* ---------- palco: foto embaixo, joias por cima ---------- */
const tela = $("#tela"), palco = $("#palco"), fotos = [$("#foto-a"), $("#foto-b")];
const renderer = new THREE.WebGLRenderer({ canvas: tela, antialias: true, alpha: true, powerPreference: "high-performance" });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setClearColor(0x000000, 0);
renderer.toneMapping = THREE.NeutralToneMapping;
renderer.toneMappingExposure = 0.85;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(29, 1, 0.004, 1);

// luz principal: mesma direção da caixa de luz da foto (sombra da joia na pele) + contraluz
const DIR_LUZ = new THREE.Vector3(0.08, 0.10, 0.12).normalize();
const luz = new THREE.DirectionalLight("#fff4ea", 1.6);
luz.castShadow = true;
luz.shadow.mapSize.set(2048, 2048);
Object.assign(luz.shadow.camera, { left: -0.045, right: 0.045, top: 0.05, bottom: -0.05, near: 0.05, far: 0.4 });
luz.shadow.bias = -0.00004; luz.shadow.normalBias = 0.00012; luz.shadow.radius = 7; luz.shadow.blurSamples = 14;
scene.add(luz, luz.target);
const contra = new THREE.DirectionalLight("#ffd9c4", 0.8);
contra.position.set(-0.08, 0.05, -0.06);
scene.add(contra);

/* ---------- carga ---------- */
const carga = $("#carga");
const mgr = new THREE.LoadingManager();
const draco = new DRACOLoader(mgr).setDecoderPath("https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/libs/draco/gltf/");
const gltfL = new GLTFLoader(mgr).setDRACOLoader(draco);
const pmrem = new THREE.PMREMGenerator(renderer);

let FOTO, orelha, bvhOrelha, envEquirect, PX_MM;
const furos = [];          // {id, nome, tipo, p, n, rumo, argola, el, chip}
const produtos = [];       // do catálogo, só os que têm modelo 3D
const escolha = {};        // furoId -> { prod, vari, chave, giro, grupo, peca }
let furoAtivo = null, tomAtual = TOM_INICIAL;
const modelos = {};        // id -> Promise<Object3D> (pedras já com material)

/* ---------- zircônia: refração + reflexão interna por BVH, dispersão por canal ---------- */
function materialPedra(geo) {
  const bvh = new MeshBVH(geo, { strategy: SAH, maxLeafTris: 1 });
  const u = new MeshBVHUniformStruct(); u.updateFrom(bvh);
  return new THREE.ShaderMaterial({
    uniforms: {
      envMap: { value: envEquirect }, bvh: { value: u }, bounces: { value: celular() ? 3 : 5 }, ior: { value: 2.16 },
      disp: { value: 0.018 }, brilho: { value: 1.15 }, piso: { value: 0.42 }, cor: { value: new THREE.Color(1, 1, 1) },
    },
    vertexShader: /* glsl */`
      varying vec3 vMundo; varying vec3 vNormal;
      void main() {
        vMundo = (modelMatrix * vec4(position, 1.0)).xyz;
        vNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * vec4(vMundo, 1.0);
      }`,
    fragmentShader: /* glsl */`
      #include <common>
      precision highp isampler2D; precision highp usampler2D;
      ${BVHShaderGLSL.common_functions}
      ${BVHShaderGLSL.bvh_struct_definitions}
      ${BVHShaderGLSL.bvh_ray_functions}
      varying vec3 vMundo; varying vec3 vNormal;
      uniform sampler2D envMap; uniform BVH bvh; uniform float bounces, ior, disp, brilho, piso; uniform vec3 cor;
      uniform mat4 modelMatrix;
      // o estúdio do HDRI é quase todo escuro; a pedra real reflete também a pele, o metal e o ambiente claro
      // em volta. "piso" é essa luz difusa (mais quente de baixo, onde está a pele).
      vec3 env(vec3 d) { vec3 e = texture(envMap, equirectUv(d)).rgb;
        return e + piso * mix(vec3(1.0, 0.86, 0.78), vec3(1.0), smoothstep(-0.4, 0.6, d.y)); }
      vec3 dentro(vec3 dirMundo, vec3 nMundo, float n, mat4 inv) {
        vec3 d = refract(dirMundo, nMundo, 1.0 / n);
        float s = length(inv[0].xyz);
        vec3 o = (inv * vec4(vMundo, 1.0)).xyz;
        d = normalize((inv * vec4(d, 0.0)).xyz);
        o += d * 1e-6 * s;
        for (float i = 0.0; i < 8.0; i++) {
          if (i >= bounces) break;
          uvec4 fi = uvec4(0u); vec3 fn = vec3(0, 0, 1); vec3 bc = vec3(0); float lado = 1.0, dist = 0.0;
          bool hit = bvhIntersectFirstHit(bvh, o, d, fi, fn, bc, lado, dist);
          if (!hit) break;
          vec3 hp = o + d * dist;
          fn = normalize(fn); if (dot(fn, d) < 0.0) fn = -fn;
          vec3 r = refract(d, -fn, n);
          if (dot(r, r) > 0.0) { d = r; break; }
          d = reflect(d, -fn); o = hp + d * 1e-6 * s;
        }
        return normalize((modelMatrix * vec4(d, 0.0)).xyz);
      }
      void main() {
        mat4 inv = inverse(modelMatrix);
        vec3 v = normalize(vMundo - cameraPosition);
        vec3 n = normalize(vNormal); if (dot(n, v) > 0.0) n = -n;
        float f0 = pow((ior - 1.0) / (ior + 1.0), 2.0);
        float F = f0 + (1.0 - f0) * pow(1.0 - max(dot(-v, n), 0.0), 5.0);
        vec3 refl = env(reflect(v, n));
        vec3 g = dentro(v, n, ior, inv);
        vec3 rr = dentro(v, n, ior * (1.0 - disp), inv);
        vec3 bb = dentro(v, n, ior * (1.0 + disp), inv);
        vec3 refr = vec3(env(rr).r, env(g).g, env(bb).b) * cor;
        gl_FragColor = vec4((refr * (1.0 - F) + refl * F) * brilho, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
}
const metais = Object.fromEntries(Object.entries(METAIS).map(([k, M]) => [k, new THREE.MeshPhysicalMaterial({
  color: new THREE.Color().setRGB(...M.cor, THREE.LinearSRGBColorSpace), metalness: 1, roughness: M.rug, envMapIntensity: 2.1,
})]));

/* ---------- foto da orelha ---------- */
const urlFoto = (i, pequena) => `foto/pele-${i}${pequena ? "-p" : ""}.webp`;
const imagens = {};
function carregarImg(src) {
  if (!imagens[src]) imagens[src] = new Promise((ok, erro) => { const im = new Image(); im.decoding = "async"; im.onload = () => ok(im); im.onerror = erro; im.src = src; });
  return imagens[src];
}
let fotoVisivel = 0;
// troca o tom: a nova foto entra por cima e a antiga some (sem piscar); a pequena vem primeiro, a grande depois
async function mostrarTom(i) {
  tomAtual = i;
  const pequena = await carregarImg(urlFoto(i, true)).catch(() => null);
  if (tomAtual !== i) return;
  if (pequena) trocarFoto(pequena.src);
  carregarImg(urlFoto(i, false)).then((g) => { if (tomAtual === i) trocarFoto(g.src, true); }).catch(() => {});
}
function trocarFoto(src, mesma) {
  const atual = fotos[fotoVisivel];
  if (mesma && atual.dataset.tom === String(tomAtual)) { atual.src = src; return; }   // só ganha resolução
  const nova = fotos[1 - fotoVisivel];
  nova.src = src; nova.dataset.tom = String(tomAtual);
  nova.classList.add("vista"); atual.classList.remove("vista");
  fotoVisivel = 1 - fotoVisivel;
}

/* ---------- vista: um retângulo da foto (centro + altura, em pixels da foto) ---------- */
const vista = { cx: 0, cy: 0, h: 1 };
let W = 1, H = 1, anim = null;
function retanguloGeral() {
  const [x0, y0, x1, y1] = FOTO.caixa, pad = (y1 - y0) * (celular() ? 0.05 : 0.08);
  const bw = x1 - x0 + pad * 2, bh = y1 - y0 + pad * 2, a = W / H;
  return { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, h: bw / bh > a ? bw / a : bh };
}
function retanguloFuro(f) {
  const r = escolha[f.id];
  let p = f.p;
  if (r && PECAS[r.prod.modelo].tipo === "argola" && f.argola) p = f.argola.p.clone().addScaledVector(f.argola.rumo, 0.004);
  const [x, y] = pixelDaFoto(p);
  const lado = (celular() ? 30 : 32) * PX_MM;          // ~3 cm de orelha no menor lado da tela
  return { cx: x, cy: y, h: W / H < 1 ? lado / (W / H) : lado };
}
function pixelDaFoto(p) {
  camera.clearViewOffset();
  const v = p.clone().project(camera);
  aplicarVista();
  return [(v.x + 1) / 2 * FOTO.tamanho, (1 - v.y) / 2 * FOTO.tamanho];
}
function aplicarVista() {
  const T = FOTO.tamanho, h = vista.h, w = h * W / H;
  const x = vista.cx - w / 2, y = vista.cy - h / 2;
  camera.setViewOffset(T, T, x, y, w, h);
  const s = W / w;
  const tf = `translate3d(${(-x * s).toFixed(2)}px, ${(-y * s).toFixed(2)}px, 0) scale(${s.toFixed(5)})`;
  for (const im of fotos) im.style.transform = tf;
}
function irPara(alvo, ms = 620) {
  if (POUCO_MOVIMENTO) ms = 0;
  const de = { ...vista }, t0 = performance.now();
  anim = (t) => {
    const k = ms ? Math.min((t - t0) / ms, 1) : 1;
    const e = k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
    vista.cx = de.cx + (alvo.cx - de.cx) * e;
    vista.cy = de.cy + (alvo.cy - de.cy) * e;
    vista.h = de.h * Math.pow(alvo.h / de.h, e);       // zoom em escala log: velocidade constante aos olhos
    if (k >= 1) anim = null;
  };
  pedirQuadro();
}

/* ---------- início ---------- */
async function inicio() {
  FOTO = await fetch("foto/foto.json").then((r) => r.json());
  camera.fov = FOTO.fov; camera.aspect = 1;
  camera.position.fromArray(FOTO.pos); camera.lookAt(new THREE.Vector3().fromArray(FOTO.alvo));
  camera.updateProjectionMatrix(); camera.updateMatrixWorld();
  for (const im of fotos) { im.style.width = im.style.height = FOTO.tamanho + "px"; }   // 1 px CSS = 1 px da foto grande
  const dist = camera.position.distanceTo(new THREE.Vector3().fromArray(FOTO.alvo));
  PX_MM = FOTO.tamanho / (2 * dist * Math.tan(THREE.MathUtils.degToRad(FOTO.fov / 2)) * 1000);
  luz.position.fromArray(FOTO.alvo).addScaledVector(DIR_LUZ, 0.25); luz.target.position.fromArray(FOTO.alvo);
  mostrarTom(TOM_INICIAL);
  redimensionar(); Object.assign(vista, retanguloGeral()); aplicarVista();

  const [gOrelha, hdr, anc, cat] = await Promise.all([
    gltfL.loadAsync("modelos/orelha.glb"),
    new RGBELoader(mgr).loadAsync("hdri/studio_small_09_1k.hdr"),
    fetch("modelos/ancoras.json").then((r) => r.json()),
    fetch(CATALOGO).then((r) => r.json()),
  ]);
  hdr.mapping = THREE.EquirectangularReflectionMapping;
  envEquirect = hdr;
  scene.environment = pmrem.fromEquirectangular(hdr).texture;
  scene.environmentIntensity = 0.9;
  scene.environmentRotation.set(0, 0.6, 0);

  // a orelha leve: só profundidade (esconde a haste) e sombra das joias
  const sombra = new THREE.ShadowMaterial({ opacity: 0.32 });
  gOrelha.scene.traverse((o) => {
    if (!o.isMesh) return;
    o.material = sombra; o.receiveShadow = true; o.castShadow = false; o.renderOrder = -1;
    if (o.name.startsWith("orelha")) orelha = o;
  });
  scene.add(gOrelha.scene);
  gOrelha.scene.updateMatrixWorld(true);
  orelha.geometry.computeBoundsTree();
  bvhOrelha = orelha.geometry.boundsTree;

  for (const f of anc.furos) {
    const v = (o) => ({ p: new THREE.Vector3(...o.p), n: new THREE.Vector3(...o.n).normalize(), rumo: new THREE.Vector3(...o.rumo).normalize() });
    furos.push({ ...f, ...v(f), argola: f.argola ? v(f.argola) : null });
  }
  lerCatalogo(cat);
  montarUI();
  carga.classList.add("pronto");
  pedirQuadro();
  if (Q.get("furo")) escolherFuro(Q.get("furo"));
  window.__pc = { furos, produtos, escolha, escolherFuro, porJoia, camera, renderer, vista, quadro: pedirQuadro, pronto: false };
  // baixa e compila todas as joias do catálogo agora: tocar numa joia depois é instantâneo
  await Promise.all([...new Set(produtos.map((p) => p.modelo)), "haste-labret", "fundo-reto"].map(modelo));
  const prova = new THREE.Group();
  for (const id of Object.keys(modelos)) prova.add((await modelos[id]).clone(true));
  for (const k of Object.keys(metais)) { const m = new THREE.Mesh(new THREE.SphereGeometry(0.0001), metais[k]); m.castShadow = true; prova.add(m); }
  prova.position.set(0, 0, -0.5);
  scene.add(prova);
  await renderer.compileAsync(scene, camera);
  renderer.render(scene, camera);
  scene.remove(prova);
  pedirQuadro();
  window.__pc.pronto = true;
}

/* ---------- catálogo no formato do Hub ---------- */
function lerCatalogo(cat) {
  for (const p of cat.products || []) {
    const tags = String(p.tags || "").split(",").map((t) => t.trim()).filter(Boolean);
    const modelo = (tags.find((t) => /^3d:/i.test(t)) || "").slice(3).trim() || p.modelo3d;
    let locais = tags.filter((t) => /^furo:/i.test(t)).map((t) => t.slice(5).trim());
    if (!locais.length && p.local) locais = p.local.split(/,| ou /).map((s) => s.trim()).filter(Boolean);
    const ids = new Set(locais.flatMap((l) => FURO_TAG[l.toLowerCase()] || []));
    if (!modelo || !PECAS[modelo] || !ids.size) continue;
    produtos.push({
      id: p.id, nome: p.name?.pt || p.name, modelo, furos: ids, img: p.images?.[0]?.src, desc: p.description?.pt,
      variantes: (p.variants || []).map((v) => ({ id: v.id, nome: v.values?.map((x) => x.pt).join(" / ") || "Única", preco: v.price, estoque: v.stock })),
    });
  }
}

/* ---------- modelos das joias (pedras com material pronto, compartilhado entre cópias) ---------- */
function modelo(id) {
  if (!modelos[id]) modelos[id] = gltfL.loadAsync(`modelos/${id}.glb`).then((g) => {
    g.scene.traverse((o) => {
      if (!o.isMesh) return;
      o.castShadow = true;
      o.userData.parte = /pedra/i.test(o.material?.name || "") ? "pedra" : "metal";
      if (o.userData.parte === "pedra") o.material = materialPedra(o.geometry);
      else o.material = metais.titanio;
    });
    return g.scene;
  });
  return modelos[id];
}

const _x = new THREE.Vector3(), _y = new THREE.Vector3();
function baseDoFuro(f, giroGraus) {
  _y.copy(f.rumo).applyAxisAngle(f.n, THREE.MathUtils.degToRad(giroGraus || 0));
  _x.crossVectors(_y, f.n).normalize();
  _y.crossVectors(f.n, _x).normalize();
  return new THREE.Matrix4().makeBasis(_x, _y, f.n).setPosition(f.p);
}
// espessura da orelha no furo (raio para dentro, pelo BVH)
function espessura(f) {
  const inv = orelha.matrixWorld.clone().invert();
  const o = f.p.clone().addScaledVector(f.n, -0.0002).applyMatrix4(inv);
  const d = f.n.clone().negate().transformDirection(inv);
  const hit = bvhOrelha.raycastFirst(new THREE.Ray(o, d), THREE.DoubleSide);
  return hit && hit.distance < 0.012 ? hit.distance + 0.0002 : null;
}
// quanto o topo precisa subir para não entrar na pele (cartilagem curva sob joias compridas)
function folga(f, M, caixa) {
  const inv = orelha.matrixWorld.clone().invert(); let sobe = 0;
  for (let i = 0; i <= 6; i++) for (let j = 0; j <= 6; j++) {
    const loc = new THREE.Vector3(THREE.MathUtils.lerp(caixa.min.x, caixa.max.x, i / 6), THREE.MathUtils.lerp(caixa.min.y, caixa.max.y, j / 6), 0);
    const w = loc.applyMatrix4(M);
    const o = w.clone().addScaledVector(f.n, 0.006).applyMatrix4(inv);
    const hit = bvhOrelha.raycastFirst(new THREE.Ray(o, f.n.clone().negate().transformDirection(inv)), THREE.DoubleSide);
    if (hit && hit.distance < 0.009) sobe = Math.max(sobe, 0.006 - hit.distance);
  }
  return Math.min(sobe + (sobe > 0 ? 0.00015 : 0), 0.003);
}

// põe (ou troca) a joia no furo. Variante e giro mudam no lugar, sem recarregar nada.
async function porJoia(furoId, prod, vari, giro) {
  const f = furos.find((x) => x.id === furoId); if (!f) return;
  const P = PECAS[prod.modelo];
  const v = vari || prod.variantes[0];
  let r = escolha[furoId];
  if (r && r.prod.id !== prod.id) { tirarJoia(furoId, false); r = null; }
  if (!r) {
    r = escolha[furoId] = { prod, vari: v, giro: giro ?? P.giroPorFuro?.[furoId] ?? P.giro, grupo: new THREE.Group() };
    r.grupo.matrixAutoUpdate = false;
    const [base, haste, fundo] = await Promise.all([modelo(prod.modelo), modelo("haste-labret"), modelo("fundo-reto")]);
    if (escolha[furoId] !== r) return;
    r.peca = base.clone(true);
    r.grupo.add(r.peca);
    if (P.tipo === "topo") {
      r.esp = espessura(f) ?? 0.0065;
      r.caixa = new THREE.Box3().setFromObject(r.peca);
      r.haste = haste.clone(true); r.fundo = fundo.clone(true);
      r.grupo.add(r.haste, r.fundo);
    }
    scene.add(r.grupo);
  }
  r.vari = v; if (giro != null) r.giro = giro;
  // metal: a peça na cor da variante; haste e fundo em titânio quando a peça é de ouro
  const chave = metalDaVariante(v.nome);
  r.peca.traverse((o) => { if (o.isMesh && o.userData.parte === "metal") o.material = metais[chave]; });
  const corHaste = chave === "ouro14" || chave === "ouro18" ? metais.titanio : metais[chave];
  // posição
  const ponto = P.tipo === "argola" && f.argola ? f.argola : f;
  const M = baseDoFuro(ponto, r.giro);
  if (P.tipo === "topo") {
    const sobe = folga(f, M, r.caixa);
    r.peca.position.z = sobe; r.peca.updateMatrix();
    r.haste.scale.set(1, 1, (r.esp + sobe) * 1000); r.haste.position.z = sobe;
    r.fundo.position.z = -r.esp;
    for (const o of [r.haste, r.fundo]) o.traverse((m) => { if (m.isMesh) { m.material = corHaste; m.castShadow = true; } });
  }
  r.grupo.matrix.copy(M); r.grupo.matrixWorldNeedsUpdate = true;
  r.grupo.updateMatrixWorld(true);
  if (P.tipo === "argola" && furoAtivo === furoId) irPara(retanguloFuro(f));
  atualizarUI(); pedirQuadro();
}
function tirarJoia(furoId, ui = true) {
  const r = escolha[furoId]; if (!r) return;
  scene.remove(r.grupo);
  delete escolha[furoId];
  if (ui) { atualizarUI(); pedirQuadro(); }
}

/* ---------- interface ---------- */
function montarUI() {
  $("#tons").innerHTML = TONS.map((n, i) => `<button type="button" data-tom="${i}" aria-pressed="${i === TOM_INICIAL}" title="Pele ${n.toLowerCase()}" aria-label="Pele ${n.toLowerCase()}"><i style="background:${FOTO.tons[i]}"></i></button>`).join("");
  $("#tons").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    $("#tons").querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    mostrarTom(Number(b.dataset.tom));
  });
  // depois que a primeira foto chega, as outras vêm em segundo plano
  setTimeout(() => TONS.forEach((_, i) => carregarImg(urlFoto(i, true)).catch(() => {})), 1500);

  const comJoia = (id) => produtos.some((p) => p.furos.has(id));
  $("#chips").innerHTML = furos.map((f) => `<button type="button" data-furo="${f.id}" aria-pressed="false"${comJoia(f.id) ? "" : ' class="sem"'}>${esc(f.nome)}</button>`).join("");
  $("#chips").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) escolherFuro(b.dataset.furo); });
  const camada = $("#furos");
  for (const f of furos) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "furo" + (comJoia(f.id) ? "" : " sem"); b.dataset.furo = f.id;
    b.setAttribute("aria-label", f.nome + (comJoia(f.id) ? "" : " (sem joia 3D ainda)"));
    b.innerHTML = `<i></i><span>${esc(f.nome)}</span>`;
    b.addEventListener("click", (e) => { e.stopPropagation(); escolherFuro(f.id); });
    camada.appendChild(b); f.el = b;
  }
  $("#b-geral").addEventListener("click", visaoGeral);
  addEventListener("keydown", (e) => { if (e.key === "Escape" && furoAtivo && !$("#msg").open) visaoGeral(); });
  $("#b-enviar").addEventListener("click", enviar);
  $("#cards").addEventListener("click", cliqueCard);
  atualizarUI();
}

function visaoGeral() {
  furoAtivo = null; palco.classList.remove("detalhe"); $("#b-geral").hidden = true;
  irPara(retanguloGeral()); montarCards(); atualizarUI();
}

function escolherFuro(id) {
  const f = furos.find((x) => x.id === id); if (!f) return;
  const mudou = furoAtivo !== id;
  furoAtivo = id;
  palco.classList.add("detalhe"); $("#b-geral").hidden = false;
  irPara(retanguloFuro(f));
  if (mudou) montarCards();
  atualizarUI();
  if (celular()) $("#painel").scrollTo({ top: $("#joias").offsetTop - $("#painel").offsetTop - 8, behavior: POUCO_MOVIMENTO ? "auto" : "smooth" });
}

// os cards são montados uma vez por furo; escolher joia, cor ou giro só muda atributos (nada pisca)
function montarCards() {
  const f = furos.find((x) => x.id === furoAtivo);
  const cards = $("#cards");
  cards.classList.remove("entra"); void cards.offsetWidth; cards.classList.add("entra");
  if (!f) { $("#joias-rot").textContent = "Joias"; cards.innerHTML = `<p class="vazio">Toque num ponto da orelha para ver as joias que servem nele.</p>`; return; }
  $("#joias-rot").textContent = `Joias para ${f.nome.toLowerCase()}`;
  const lista = produtos.filter((p) => p.furos.has(f.id));
  if (!lista.length) { cards.innerHTML = `<p class="vazio">A loja ainda não tem joia em 3D para ${esc(f.nome.toLowerCase())}.</p>`; return; }
  cards.innerHTML = lista.map((p) => `<article class="card" data-prod="${p.id}">
      <button type="button" class="escolher" aria-pressed="false">
        <img src="${esc(p.img)}" alt="" width="84" height="105">
        <span class="nome">${esc(p.nome)}</span>
        <span class="preco"></span>
        <span class="estado"></span>
      </button>
      <div class="ajustes">
        <div class="vars" role="group" aria-label="Cor">${p.variantes.map((x) => `<button type="button" data-var="${x.id}" aria-pressed="false">${esc(x.nome)}</button>`).join("")}</div>
        <div class="acao">
          <button type="button" class="giro" data-g="-15" aria-label="Girar para a esquerda" title="Girar para a esquerda">↺</button>
          <button type="button" class="giro" data-g="15" aria-label="Girar para a direita" title="Girar para a direita">↻</button>
          <button type="button" class="tirar">Tirar</button>
        </div>
      </div>
    </article>`).join("");
}

function cliqueCard(e) {
  const card = e.target.closest(".card"); if (!card || !furoAtivo) return;
  const p = produtos.find((x) => String(x.id) === card.dataset.prod);
  const r = escolha[furoAtivo], aqui = r && r.prod.id === p.id;
  const bVar = e.target.closest("[data-var]"), bGiro = e.target.closest(".giro");
  if (e.target.closest(".escolher")) { if (!aqui) porJoia(furoAtivo, p, p.variantes.find((v) => String(v.id) === card.dataset.var) || p.variantes[0]); }
  else if (bVar) {
    const v = p.variantes.find((x) => String(x.id) === bVar.dataset.var);
    card.dataset.var = v.id;
    porJoia(furoAtivo, p, v, aqui ? r.giro : undefined);
  }
  else if (bGiro && aqui) porJoia(furoAtivo, p, r.vari, r.giro + Number(bGiro.dataset.g));
  else if (e.target.closest(".tirar") && aqui) tirarJoia(furoAtivo);
}

function atualizarUI() {
  for (const f of furos) {
    f.el.classList.toggle("ativo", f.id === furoAtivo);
    f.el.classList.toggle("tem", !!escolha[f.id]);
  }
  $("#chips").querySelectorAll("button").forEach((b) => { b.setAttribute("aria-pressed", b.dataset.furo === furoAtivo); b.classList.toggle("tem", !!escolha[b.dataset.furo]); });
  // cards do furo ativo
  const r = furoAtivo && escolha[furoAtivo];
  $("#cards").querySelectorAll(".card").forEach((c) => {
    const p = produtos.find((x) => String(x.id) === c.dataset.prod);
    const aqui = !!r && r.prod.id === p.id;
    const v = aqui ? r.vari : p.variantes.find((x) => String(x.id) === c.dataset.var) || p.variantes[0];
    c.classList.toggle("posta", aqui);
    c.querySelector(".escolher").setAttribute("aria-pressed", aqui);
    c.querySelector(".preco").textContent = reais(v.preco);
    c.querySelector(".estado").textContent = aqui ? "Na orelha" : "Experimentar";
    c.querySelectorAll("[data-var]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.var) === String(v.id)));
  });
  // projeto
  const itens = furos.filter((x) => escolha[x.id]);
  $("#itens").innerHTML = itens.length ? itens.map((x) => {
    const e = escolha[x.id];
    return `<li><button type="button" class="ir" data-ir="${x.id}"><b>${esc(x.nome)}</b><small>${esc(e.prod.nome)} · ${esc(e.vari.nome)}</small></button><span>${reais(e.vari.preco)}</span><button type="button" class="x" data-tira="${x.id}" aria-label="Tirar ${esc(x.nome)}">×</button></li>`;
  }).join("") : `<li class="vazio">Nenhuma joia ainda.</li>`;
  $("#itens").querySelectorAll("[data-tira]").forEach((b) => b.onclick = () => tirarJoia(b.dataset.tira));
  $("#itens").querySelectorAll("[data-ir]").forEach((b) => b.onclick = () => escolherFuro(b.dataset.ir));
  const total = itens.reduce((s, x) => s + Number(escolha[x.id].vari.preco), 0);
  $("#total").hidden = !itens.length;
  $("#total").innerHTML = `<span>${itens.length} ${itens.length === 1 ? "joia" : "joias"}</span><b>${reais(total)}</b>`;
  $("#b-enviar").disabled = !itens.length;
}

function mensagem() {
  const itens = furos.filter((x) => escolha[x.id]);
  const total = itens.reduce((s, x) => s + Number(escolha[x.id].vari.preco), 0);
  return ["Oi, Mila! Montei uma combinação no provador do site:", "",
    ...itens.map((x) => { const r = escolha[x.id]; return `• ${x.nome}: ${r.prod.nome} (${r.vari.nome}) · ${reais(r.vari.preco)}`; }),
    "", `Joias: ${reais(total)} (o valor da perfuração é à parte).`,
    "Dá para fazer na minha orelha? Quando tem horário?"].join("\n");
}
// imagem da orelha inteira com as joias (foto + joias desenhadas na mesma vista), 1080 × 1350
function imagemDaMontagem() {
  const LW = 1080, LH = 1350, T = FOTO.tamanho;
  const [x0, y0, x1, y1] = FOTO.caixa, pad = (y1 - y0) * 0.08;
  let h = y1 - y0 + pad * 2, w = h * LW / LH;
  if (w < x1 - x0 + pad * 2) { w = x1 - x0 + pad * 2; h = w * LH / LW; }
  const x = (x0 + x1) / 2 - w / 2, y = (y0 + y1) / 2 - h / 2;
  const c = document.createElement("canvas"); c.width = LW; c.height = LH;
  const g = c.getContext("2d");
  g.fillStyle = getComputedStyle(palco).backgroundColor; g.fillRect(0, 0, LW, LH);
  const im = fotos[fotoVisivel], k = im.naturalWidth / T;
  g.drawImage(im, x * k, y * k, w * k, h * k, 0, 0, LW, LH);
  const pr = renderer.getPixelRatio();
  renderer.setPixelRatio(1); renderer.setSize(LW, LH, false);
  camera.setViewOffset(T, T, x, y, w, h);
  renderer.render(scene, camera);
  g.drawImage(tela, 0, 0);
  renderer.setPixelRatio(pr); redimensionar(); aplicarVista(); renderer.render(scene, camera);
  return c.toDataURL("image/jpeg", 0.88);
}
function enviar() {
  const img = imagemDaMontagem();
  if (DEMO) {
    $("#msg-texto").textContent = mensagem(); $("#msg-img").src = img; $("#msg").showModal();
  } else {
    open(`https://wa.me/${(window.PC_WHATSAPP || "").replace(/\D/g, "")}?text=${encodeURIComponent(mensagem())}`, "_blank");
  }
}

/* ---------- laço: desenha só quando algo muda ---------- */
let precisa = true;
const SEMPRE = Q.has("fps");
function pedirQuadro() { precisa = true; }
function redimensionar() {
  const r = palco.getBoundingClientRect();
  W = Math.max(1, r.width); H = Math.max(1, r.height);
  renderer.setSize(W, H, false);
  if (FOTO) {
    // mantém o que estava na tela ao mudar o tamanho
    if (!anim) Object.assign(vista, furoAtivo ? retanguloFuro(furos.find((x) => x.id === furoAtivo)) : retanguloGeral());
    aplicarVista();
  }
  pedirQuadro();
}
new ResizeObserver(redimensionar).observe(palco);

const _p = new THREE.Vector3();
function posicionarFuros() {
  for (const f of furos) {
    if (!f.el) continue;
    _p.copy(f.p).project(camera);
    f.el.style.transform = `translate3d(${((_p.x + 1) / 2 * W).toFixed(1)}px, ${((1 - _p.y) / 2 * H).toFixed(1)}px, 0)`;
  }
}

function laco(t) {
  requestAnimationFrame(laco);
  if (!FOTO) return;
  if (anim) { anim(t); aplicarVista(); }
  if (!(precisa || anim || SEMPRE)) return;
  precisa = false;
  renderer.render(scene, camera);
  posicionarFuros();
}
requestAnimationFrame(laco);
inicio().catch((e) => { console.error(e); carga.querySelector("span").textContent = "Não foi possível carregar a orelha."; });
