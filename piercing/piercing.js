/* LRGZ Piercing · provador 3D de joias (protótipo de validação).
   Orelha escaneada (Artec 3D, CC BY) com pele em shader próprio; joias modeladas em milímetros (piercing/tools/joias.py);
   zircônias com refração e reflexão interna por BVH (three-mesh-bvh, mesmo método do exemplo "diamond"), metal PBR
   no HDRI de estúdio da Poly Haven (CC0) e sombra de contato na pele.
   Catálogo no formato do LRGZ Hub: products[].local / tags "furo:<local>" e "3d:<modelo>". */
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { DRACOLoader } from "three/addons/loaders/DRACOLoader.js";
import { RGBELoader } from "three/addons/loaders/RGBELoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { MeshBVH, MeshBVHUniformStruct, BVHShaderGLSL, SAH, acceleratedRaycast, computeBoundsTree } from "three-mesh-bvh";

THREE.Mesh.prototype.raycast = acceleratedRaycast;
THREE.BufferGeometry.prototype.computeBoundsTree = computeBoundsTree;

const $ = (s, r = document) => r.querySelector(s);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const Q = new URLSearchParams(location.search);
const CELULAR = matchMedia("(max-width: 820px)").matches;
const CATALOGO = Q.get("catalogo") || "fixture/mila.json";
const DEMO = !Q.has("real");
const reais = (v) => Number(v).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

/* ---------- metais (cor = F0 linear medido de cada liga; rugosidade de peça polida) ---------- */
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
const TONS = [["#f1c7ae", "Clara"], ["#d9a283", "Média"], ["#a9714f", "Morena"], ["#6e4632", "Escura"]];

/* ---------- cena ---------- */
const tela = $("#tela"), palco = $("#palco");
const renderer = new THREE.WebGLRenderer({ canvas: tela, antialias: true, powerPreference: "high-performance" });
renderer.setPixelRatio(Math.min(devicePixelRatio, CELULAR ? 2 : 2));
renderer.toneMapping = THREE.NeutralToneMapping;
renderer.toneMappingExposure = 0.85;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
const FUNDO = new THREE.Color("#1d1b1a");
const scene = new THREE.Scene();
scene.background = FUNDO;
const camera = new THREE.PerspectiveCamera(30, 1, 0.004, 1);
const VISTA = { pos: new THREE.Vector3(0.012, 0.004, 0.17), alvo: new THREE.Vector3(0, -0.002, 0.004) };
camera.position.copy(VISTA.pos);
const controls = new OrbitControls(camera, tela);
controls.target.copy(VISTA.alvo);
controls.enableDamping = true; controls.dampingFactor = 0.09;
controls.enablePan = false;
controls.minDistance = 0.028; controls.maxDistance = 0.21;
controls.minAzimuthAngle = -1.05; controls.maxAzimuthAngle = 1.05;
controls.minPolarAngle = 0.85; controls.maxPolarAngle = 2.25;
controls.rotateSpeed = 0.6; controls.zoomSpeed = 0.8;

// luz principal (sombra de contato das joias na pele) + preenchimento; o resto vem do HDRI
const luz = new THREE.DirectionalLight("#fff4ea", 1.5);
luz.position.set(0.035, 0.07, 0.15);
luz.castShadow = true;
luz.shadow.mapSize.set(CELULAR ? 1024 : 2048, CELULAR ? 1024 : 2048);
Object.assign(luz.shadow.camera, { left: -0.045, right: 0.045, top: 0.05, bottom: -0.05, near: 0.05, far: 0.3 });
luz.shadow.bias = -0.00004; luz.shadow.normalBias = 0.00012; luz.shadow.radius = 6; luz.shadow.blurSamples = 12;
scene.add(luz);
const contra = new THREE.DirectionalLight("#ffd9c4", 0.9);   // contraluz: acende a borda fina da hélix e do lóbulo
contra.position.set(-0.08, 0.05, -0.06);
scene.add(contra);

/* ---------- carga ---------- */
const carga = $("#carga");
const mgr = new THREE.LoadingManager();
mgr.onProgress = (_u, a, t) => carga.style.setProperty("--p", (a / t).toFixed(2));
const draco = new DRACOLoader(mgr).setDecoderPath("https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/libs/draco/gltf/");
const gltfL = new GLTFLoader(mgr).setDRACOLoader(draco);
const pmrem = new THREE.PMREMGenerator(renderer);

let orelha, cabeca, bvhOrelha, envEquirect;
const PELE = { cor: new THREE.Color(TONS[1][0]) };
const furos = [];          // {id, nome, tipo, p, n, rumo, el, chip}
const produtos = [];       // do catálogo, só os que têm modelo 3D
const escolha = {};        // furoId -> { prod, vari, giro, grupo }
let furoAtivo = null;
const cacheModelo = {};

/* ---------- pele: AO, cavidade, translucidez nas bordas finas, esmaecer longe da orelha ---------- */
function materialPele() {
  const m = new THREE.MeshPhysicalMaterial({
    color: PELE.cor, roughness: 0.52, metalness: 0, specularIntensity: 0.45,
    sheen: 0.35, sheenRoughness: 0.55, sheenColor: new THREE.Color("#ffb89c"),
    clearcoat: 0.06, clearcoatRoughness: 0.5,
  });
  m.userData.u = { uFundo: { value: FUNDO.clone() }, uFino: { value: 0.55 } };
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, m.userData.u);
    sh.vertexShader = sh.vertexShader
      .replace("#include <common>", "#include <common>\nattribute vec4 color;\nvarying vec4 vPele;\nvarying vec3 vMundo;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvPele = color;\nvMundo = (modelMatrix * vec4(position, 1.0)).xyz;");
    sh.fragmentShader = sh.fragmentShader
      .replace("#include <common>", "#include <common>\nvarying vec4 vPele;\nvarying vec3 vMundo;\nuniform vec3 uFundo;\nuniform float uFino;\n"
        + "float ruido(vec3 p){ return fract(sin(dot(floor(p), vec3(12.9898,78.233,37.719))) * 43758.5453); }\n"
        + "float poros(vec3 p){ vec3 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);\n"
        + "  return mix(mix(mix(ruido(i),ruido(i+vec3(1,0,0)),f.x),mix(ruido(i+vec3(0,1,0)),ruido(i+vec3(1,1,0)),f.x),f.y),\n"
        + "             mix(mix(ruido(i+vec3(0,0,1)),ruido(i+vec3(1,0,1)),f.x),mix(ruido(i+vec3(0,1,1)),ruido(i+vec3(1,1,1)),f.x),f.y),f.z); }")
      .replace("#include <color_fragment>", `#include <color_fragment>
        float ao = clamp(vPele.r, 0.0, 1.0), esp = clamp(vPele.g, 0.0, 1.0), noOrelha = vPele.b;
        // cavidades da orelha ficam mais quentes e escuras (sangue sob a pele fina), não cinzas
        diffuseColor.rgb *= mix(vec3(0.62, 0.36, 0.30), vec3(1.0), smoothstep(0.25, 0.92, ao));
        // variação leve de cor (manchas e vasos), em milímetros
        float mancha = poros(vMundo * 900.0) * 0.6 + poros(vMundo * 2600.0) * 0.4;
        diffuseColor.rgb *= 0.96 + 0.07 * mancha;
        diffuseColor.rgb = mix(diffuseColor.rgb, diffuseColor.rgb * vec3(1.06, 0.93, 0.9), (1.0 - esp) * noOrelha * 0.6);`)
      .replace("#include <roughnessmap_fragment>", `#include <roughnessmap_fragment>
        roughnessFactor = clamp(roughnessFactor + (poros(vMundo * 5200.0) - 0.5) * 0.18, 0.3, 0.8);`)
      .replace("#include <lights_fragment_end>", `#include <lights_fragment_end>
        reflectedLight.indirectDiffuse *= mix(0.32, 1.0, ao);
        reflectedLight.indirectSpecular *= mix(0.15, 1.0, ao * ao);
        // translucidez: onde a cartilagem é fina, a luz atravessa e sai avermelhada
        float fino = pow(1.0 - esp, 2.2) * noOrelha;
        reflectedLight.directDiffuse += fino * uFino * vec3(0.95, 0.28, 0.16) * diffuseColor.rgb * 0.6;
        reflectedLight.indirectDiffuse += fino * uFino * vec3(0.9, 0.25, 0.15) * diffuseColor.rgb * 0.25;`)
      .replace("#include <dithering_fragment>", `#include <dithering_fragment>
        float r = length(vec2(vMundo.x * 0.85, vMundo.y * 0.72));
        gl_FragColor.rgb = mix(gl_FragColor.rgb, uFundo, smoothstep(0.034, 0.058, r));`);
  };
  return m;
}

/* ---------- zircônia: refração + reflexão interna por BVH, dispersão por canal ---------- */
function materialPedra(geo) {
  const bvh = new MeshBVH(geo, { strategy: SAH, maxLeafTris: 1 });
  const u = new MeshBVHUniformStruct(); u.updateFrom(bvh);
  return new THREE.ShaderMaterial({
    uniforms: {
      envMap: { value: envEquirect }, bvh: { value: u }, bounces: { value: CELULAR ? 3 : 5 }, ior: { value: 2.16 },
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
      // traça o raio dentro da pedra (espaço local) até ele escapar; devolve a direção de saída no mundo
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
          fn = normalize(fn); if (dot(fn, d) < 0.0) fn = -fn;   // normal para fora da pedra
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

function materialMetal(chave) {
  const M = METAIS[chave];
  return new THREE.MeshPhysicalMaterial({
    color: new THREE.Color().setRGB(...M.cor, THREE.LinearSRGBColorSpace), metalness: 1, roughness: M.rug,
    envMapIntensity: 2.1,
  });
}
const metais = Object.fromEntries(Object.keys(METAIS).map((k) => [k, materialMetal(k)]));

/* ---------- início ---------- */
async function inicio() {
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

  const pele = materialPele();
  gOrelha.scene.traverse((o) => {
    if (!o.isMesh) return;
    o.material = pele; o.receiveShadow = true;
    if (o.name.startsWith("orelha")) { orelha = o; o.castShadow = true; }
    else cabeca = o;
  });
  scene.add(gOrelha.scene);
  gOrelha.scene.updateMatrixWorld(true);
  orelha.geometry.computeBoundsTree();
  bvhOrelha = orelha.geometry.boundsTree;
  PELE.mat = pele;

  for (const f of anc.furos) {
    const v = (o) => ({ p: new THREE.Vector3(...o.p), n: new THREE.Vector3(...o.n).normalize(), rumo: new THREE.Vector3(...o.rumo).normalize() });
    furos.push({ ...f, ...v(f), argola: f.argola ? v(f.argola) : null });
  }
  lerCatalogo(cat);
  montarUI();
  carga.classList.add("pronto");
  redimensionar();
  pedirQuadro();
  if (Q.get("furo")) escolherFuro(Q.get("furo"));
  window.__pc = { furos, produtos, escolha, escolherFuro, porJoia, camera, controls, renderer, fps: 0, quadro: pedirQuadro };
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

/* ---------- modelos das joias ---------- */
async function modelo(id) {
  if (!cacheModelo[id]) cacheModelo[id] = gltfL.loadAsync(`modelos/${id}.glb`).then((g) => {
    g.scene.traverse((o) => {
      if (!o.isMesh) return;
      o.castShadow = true;
      o.userData.parte = /pedra/i.test(o.material?.name || "") ? "pedra" : "metal";
    });
    return g.scene;
  });
  return cacheModelo[id];
}
let haste, fundo;
async function pecasDeHaste() {
  if (!haste) [haste, fundo] = await Promise.all([modelo("haste-labret"), modelo("fundo-reto")]);
}

const _m = new THREE.Matrix4(), _x = new THREE.Vector3(), _y = new THREE.Vector3(), _q = new THREE.Quaternion();
function baseDoFuro(f, giroGraus) {
  _y.copy(f.rumo).applyAxisAngle(f.n, THREE.MathUtils.degToRad(giroGraus || 0));
  _x.crossVectors(_y, f.n).normalize();
  _y.crossVectors(f.n, _x).normalize();
  _m.makeBasis(_x, _y, f.n).setPosition(f.p);
  return _m.clone();
}
// distância da pele de baixo (espessura no furo), pelo BVH da orelha nos dois lados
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

async function porJoia(furoId, prod, vari, giro) {
  const f = furos.find((x) => x.id === furoId); if (!f) return;
  tirarJoia(furoId, false);
  const P = PECAS[prod.modelo];
  if (giro == null) giro = P.giroPorFuro?.[furoId] ?? P.giro;
  const v = vari || prod.variantes[0];
  const chave = metalDaVariante(v.nome);
  const reg = { prod, vari: v, giro, grupo: new THREE.Group() };
  escolha[furoId] = reg;
  const base = await modelo(prod.modelo);
  if (escolha[furoId] !== reg) return;
  const peca = base.clone(true);
  peca.traverse((o) => {
    if (!o.isMesh) return;
    if (o.userData.parte === "pedra") { o.material = materialPedra(o.geometry); o.castShadow = true; }
    else o.material = metais[chave];
  });
  const ponto = P.tipo === "argola" && f.argola ? f.argola : f;
  const M = baseDoFuro(ponto, giro);
  reg.grupo.matrixAutoUpdate = false;
  if (P.tipo === "topo") {
    await pecasDeHaste();
    const caixa = new THREE.Box3().setFromObject(peca);
    const sobe = folga(f, M, caixa);
    peca.position.z = sobe;
    reg.grupo.add(peca);
    const esp = espessura(f) ?? 0.0065;
    const corHaste = chave === "ouro14" || chave === "ouro18" ? metais.titanio : metais[chave];
    const h = haste.clone(true); h.scale.set(1, 1, (esp + sobe) * 1000); h.position.z = sobe;
    h.traverse((o) => { if (o.isMesh) { o.material = corHaste; o.castShadow = true; } });
    const fd = fundo.clone(true); fd.position.z = -esp;
    fd.traverse((o) => { if (o.isMesh) o.material = corHaste; });
    reg.grupo.add(h, fd);
  } else reg.grupo.add(peca);
  reg.grupo.matrix.copy(M);
  scene.add(reg.grupo);
  if (P.tipo === "argola" && furoAtivo === furoId) focar(f);
  atualizarUI(); pedirQuadro();
}
function tirarJoia(furoId, ui = true) {
  const r = escolha[furoId]; if (!r) return;
  scene.remove(r.grupo);
  r.grupo.traverse((o) => { if (o.isMesh && o.material?.isShaderMaterial) o.material.dispose(); });
  delete escolha[furoId];
  if (ui) { atualizarUI(); pedirQuadro(); }
}

/* ---------- câmera: aproximar do furo ---------- */
let anim = null;
function voar(pos, alvo, ms = 650) {
  const p0 = camera.position.clone(), a0 = controls.target.clone(), t0 = performance.now();
  anim = (t) => {
    const k = Math.min((t - t0) / ms, 1), e = k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
    camera.position.lerpVectors(p0, pos, e); controls.target.lerpVectors(a0, alvo, e);
    if (k >= 1) anim = null;
  };
  pedirQuadro();
}
function focar(f) {
  const r = escolha[f.id];
  if (r && PECAS[r.prod.modelo].tipo === "argola" && f.argola) f = { ...f.argola, p: f.argola.p.clone().addScaledVector(f.argola.rumo, 0.004) };
  const dir = f.n.clone().multiplyScalar(0.75).add(new THREE.Vector3(0.12, 0.05, 1)).normalize();
  const dist = CELULAR ? 0.062 : 0.05;
  voar(f.p.clone().addScaledVector(dir, dist), f.p.clone());
}
function visaoGeral() { voar(VISTA.pos.clone(), VISTA.alvo.clone()); }

/* ---------- interface ---------- */
function montarUI() {
  $("#tons").innerHTML = TONS.map(([c, n], i) => `<button type="button" data-tom="${c}" aria-pressed="${i === 1}" title="${n}" aria-label="Pele ${n.toLowerCase()}"><i style="background:${c}"></i></button>`).join("");
  $("#tons").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    $("#tons").querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    PELE.mat.color.set(b.dataset.tom); pedirQuadro();
  });
  const comJoia = (id) => produtos.some((p) => p.furos.has(id));
  $("#chips").innerHTML = furos.map((f) => `<button type="button" data-furo="${f.id}" aria-pressed="false">${esc(f.nome)}</button>`).join("");
  $("#chips").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) escolherFuro(b.dataset.furo); });
  const camada = $("#furos");
  for (const f of furos) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "furo"; b.dataset.furo = f.id;
    b.setAttribute("aria-label", f.nome + (comJoia(f.id) ? "" : " (sem joia 3D ainda)"));
    b.innerHTML = `<i></i><span>${esc(f.nome)}</span>`;
    b.addEventListener("click", () => escolherFuro(f.id));
    camada.appendChild(b); f.el = b;
  }
  $("#b-geral").addEventListener("click", () => { furoAtivo = null; palco.classList.remove("detalhe"); $("#b-geral").hidden = true; visaoGeral(); atualizarUI(); });
  $("#b-enviar").addEventListener("click", enviar);
  atualizarUI();
}

function escolherFuro(id) {
  const f = furos.find((x) => x.id === id); if (!f) return;
  furoAtivo = id;
  palco.classList.add("detalhe"); $("#b-geral").hidden = false;
  focar(f);
  atualizarUI();
  if (CELULAR) $("#joias").scrollIntoView({ behavior: "smooth", block: "start" });
}

function atualizarUI() {
  for (const f of furos) {
    f.el.classList.toggle("ativo", f.id === furoAtivo);
    f.el.classList.toggle("tem", !!escolha[f.id]);
  }
  $("#chips").querySelectorAll("button").forEach((b) => { b.setAttribute("aria-pressed", b.dataset.furo === furoAtivo); b.classList.toggle("tem", !!escolha[b.dataset.furo]); });
  const f = furos.find((x) => x.id === furoAtivo);
  const cards = $("#cards");
  if (!f) { $("#joias-rot").textContent = "Joias"; cards.innerHTML = `<p class="vazio">Escolha um furo para ver as joias que servem nele.</p>`; }
  else {
    $("#joias-rot").textContent = `Joias para ${f.nome.toLowerCase()}`;
    const lista = produtos.filter((p) => p.furos.has(f.id));
    if (!lista.length) cards.innerHTML = `<p class="vazio">A loja ainda não tem joia com modelo 3D para ${esc(f.nome.toLowerCase())}.</p>`;
    else cards.innerHTML = lista.map((p) => {
      const r = escolha[f.id], aqui = r && r.prod.id === p.id, v = aqui ? r.vari : p.variantes[0];
      return `<article class="card" data-prod="${p.id}">
        <img src="${esc(p.img)}" alt="" loading="lazy" width="84" height="105">
        <div>
          <h3>${esc(p.nome)}</h3>
          <p class="preco">${reais(v.preco)}</p>
          <div class="vars" role="group" aria-label="Variante">${p.variantes.map((x) => `<button type="button" data-var="${x.id}" aria-pressed="${x.id === v.id}">${esc(x.nome)}</button>`).join("")}</div>
          <div class="acao">
            <button type="button" class="por" aria-pressed="${!!aqui}">${aqui ? "Tirar da orelha" : "Pôr na orelha"}</button>
            <button type="button" class="giro" data-g="-15" title="Girar para a esquerda" aria-label="Girar para a esquerda" ${aqui ? "" : "disabled"}>↺</button>
            <button type="button" class="giro" data-g="15" title="Girar para a direita" aria-label="Girar para a direita" ${aqui ? "" : "disabled"}>↻</button>
          </div>
        </div></article>`;
    }).join("");
    cards.querySelectorAll(".card").forEach((c) => {
      const p = produtos.find((x) => String(x.id) === c.dataset.prod);
      c.querySelector(".por").onclick = () => {
        const r = escolha[f.id];
        if (r && r.prod.id === p.id) tirarJoia(f.id);
        else { const sel = c.querySelector(".vars [aria-pressed=true]"); porJoia(f.id, p, p.variantes.find((x) => String(x.id) === sel?.dataset.var)); }
      };
      c.querySelectorAll(".vars button").forEach((b) => b.onclick = () => {
        const v = p.variantes.find((x) => String(x.id) === b.dataset.var);
        const r = escolha[f.id];
        if (r && r.prod.id === p.id) porJoia(f.id, p, v, r.giro);
        else { c.querySelectorAll(".vars button").forEach((x) => x.setAttribute("aria-pressed", x === b)); c.querySelector(".preco").textContent = reais(v.preco); }
      });
      c.querySelectorAll(".giro").forEach((b) => b.onclick = () => { const r = escolha[f.id]; if (r) porJoia(f.id, p, r.vari, r.giro + Number(b.dataset.g)); });
    });
  }
  // projeto
  const itens = furos.filter((x) => escolha[x.id]);
  $("#itens").innerHTML = itens.length ? itens.map((x) => {
    const r = escolha[x.id];
    return `<li><b>${esc(x.nome)}</b><span>${reais(r.vari.preco)}</span><small>${esc(r.prod.nome)} · ${esc(r.vari.nome)}</small><button type="button" data-tira="${x.id}">tirar</button></li>`;
  }).join("") : `<li class="vazio">Nenhuma joia ainda.</li>`;
  $("#itens").querySelectorAll("[data-tira]").forEach((b) => b.onclick = () => tirarJoia(b.dataset.tira));
  const total = itens.reduce((s, x) => s + Number(escolha[x.id].vari.preco), 0);
  $("#total").hidden = !itens.length;
  $("#total").innerHTML = `<span>Joias (${itens.length})</span><b>${reais(total)}</b>`;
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
function enviar() {
  // a imagem vai com a orelha inteira (não o zoom do momento)
  const pos = camera.position.clone(), alvo = controls.target.clone();
  camera.position.copy(VISTA.pos); camera.lookAt(VISTA.alvo);
  renderer.render(scene, camera);
  const img = tela.toDataURL("image/jpeg", 0.85);
  camera.position.copy(pos); camera.lookAt(alvo); pedirQuadro();
  if (DEMO) {
    $("#msg-texto").textContent = mensagem(); $("#msg-img").src = img; $("#msg").showModal();
  } else {
    open(`https://wa.me/${(window.PC_WHATSAPP || "").replace(/\D/g, "")}?text=${encodeURIComponent(mensagem())}`, "_blank");
  }
}

/* ---------- laço ---------- */
let precisa = true, ultimo = 0, quadros = 0, t0fps = performance.now();
const SEMPRE = Q.has("fps");
function pedirQuadro() { precisa = true; }
controls.addEventListener("change", pedirQuadro);
function redimensionar() {
  const r = palco.getBoundingClientRect();
  renderer.setSize(r.width, r.height, false);
  camera.aspect = r.width / r.height; camera.updateProjectionMatrix(); pedirQuadro();
}
new ResizeObserver(redimensionar).observe(palco);

const _p = new THREE.Vector3(), _c = new THREE.Vector3();
function posicionarFuros() {
  if (!orelha) return;
  const r = tela.getBoundingClientRect();
  const inv = orelha.matrixWorld.clone().invert();
  for (const f of furos) {
    _c.subVectors(camera.position, f.p); const dist = _c.length(); _c.normalize();
    let ve = f.n.dot(_c) > 0.12;
    if (ve) {   // escondido atrás de outra parte da orelha?
      const o = camera.position.clone().applyMatrix4(inv), d = f.p.clone().sub(camera.position).normalize().transformDirection(inv);
      const hit = bvhOrelha.raycastFirst(new THREE.Ray(o, d), THREE.FrontSide);
      if (hit && hit.distance < dist - 0.0012) ve = false;
    }
    _p.copy(f.p).project(camera);
    f.el.style.transform = `translate(${((_p.x + 1) / 2 * r.width).toFixed(1)}px, ${((1 - _p.y) / 2 * r.height).toFixed(1)}px)`;
    f.el.classList.toggle("oculto", !ve);
  }
}

function laco(t) {
  requestAnimationFrame(laco);
  if (anim) anim(t);
  const mudou = controls.update();
  if (!(precisa || mudou || anim || SEMPRE)) return;
  precisa = false;
  renderer.render(scene, camera);
  posicionarFuros();
  quadros++;
  if (t - t0fps > 1000) { if (window.__pc) window.__pc.fps = Math.round(quadros * 1000 / (t - t0fps)); quadros = 0; t0fps = t; }
}
requestAnimationFrame(laco);
inicio().catch((e) => { console.error(e); carga.querySelector("span").textContent = "Não foi possível carregar a orelha."; });
