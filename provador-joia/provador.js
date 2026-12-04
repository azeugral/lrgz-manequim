/* LRGZ Provador na joia (protótipo).
   A orelha é uma foto fixa; cada joia é um recorte renderizado dos modelos em milímetros (tools/recortes.py), colado
   no ponto do furo, girado para o rumo do furo e na escala da foto (px/mm). Sem 3D no navegador: abre na hora.
   Catálogo no formato do LRGZ Hub (tags "furo:<local>" e "3d:<modelo>"). */
const $ = (s, r = document) => r.querySelector(s);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const reais = (v) => Number(v).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const Q = new URLSearchParams(location.search);
const CATALOGO = Q.get("catalogo") || "../piercing/fixture/mila.json";
const BASE_IMG = CATALOGO.replace(/[^/]*$/, "").replace(/fixture\/$/, "");   // fotos da fixture são relativas a piercing/
const ORELHA = Q.get("orelha") || "orelhas/ia";
const DEMO = !Q.has("real");

const FURO_TAG = {
  "lóbulo": ["lobulo-1", "lobulo-2", "lobulo-3"], "lobulo": ["lobulo-1", "lobulo-2", "lobulo-3"],
  "hélix": ["helix", "mid-helix"], "helix": ["helix", "mid-helix"], "mid-hélix": ["mid-helix"],
  "forward hélix": ["forward-helix"], "forward helix": ["forward-helix"],
  "flat": ["flat"], "rook": ["rook"], "daith": ["daith"], "conch": ["conch"], "trágus": ["tragus"], "tragus": ["tragus"],
};
// giro inicial da peça em cada furo (graus, horário): o cluster acompanha a curva da hélix
const GIRO = { "cluster-5-navetes": { helix: 228, "mid-helix": 213, flat: 130, conch: 170 } };
const TONS = ["Clara", "Média", "Morena", "Escura"];
function metalDaVariante(nome) {
  const n = (nome || "").toLowerCase();
  if (/18k/.test(n)) return "ouro18";
  if (/14k/.test(n)) return "ouro14";
  if (/dourad|gold|ouro/.test(n)) return "dourado";
  return "titanio";
}

let O, R, produtos = [], atual, variAtual, furoPrevia = null, tom = 1, furoGiro = null;
const combo = {};   // furoId -> { prod, vari, giro }

/* ---------- dados ---------- */
async function inicio() {
  const [o, r, cat] = await Promise.all([
    fetch(`${ORELHA}/orelha.json`).then((x) => x.json()),
    fetch("joias/recortes.json").then((x) => x.json()),
    fetch(CATALOGO).then((x) => x.json()),
  ]);
  O = o; R = r;
  for (const p of cat.products || []) {
    const tags = String(p.tags || "").split(",").map((t) => t.trim()).filter(Boolean);
    const modelo = (tags.find((t) => /^3d:/i.test(t)) || "").slice(3).trim();
    let locais = tags.filter((t) => /^furo:/i.test(t)).map((t) => t.slice(5).trim());
    if (!locais.length && p.local) locais = p.local.split(/,| ou /).map((s) => s.trim()).filter(Boolean);
    const furos = [...new Set(locais.flatMap((l) => FURO_TAG[l.toLowerCase()] || []))].filter((id) => O.furos.some((f) => f.id === id));
    if (!modelo || !R[modelo] || !furos.length) continue;
    const img = p.images?.[0]?.src || "";
    produtos.push({
      id: String(p.id), nome: p.name?.pt || p.name, modelo, furos, locais,
      img: /^https?:|^\//.test(img) ? img : BASE_IMG + img,
      variantes: (p.variants || []).map((v) => ({ id: String(v.id), nome: v.values?.map((x) => x.pt).join(" / ") || "Única", preco: Number(v.price) })),
    });
  }
  // pré-carrega fotos e recortes: trocar de furo, cor ou tom é instantâneo
  O.fotos.forEach((f) => (new Image().src = `${ORELHA}/${f}`));
  Object.values(R).forEach((x) => Object.values(x.metais).forEach((f) => (new Image().src = `joias/${f}`)));
  addEventListener("hashchange", rota);
  rota();
}
function rota() {
  const [, id, modo] = location.hash.match(/^#joia\/([^/]+)(?:\/(provar))?/) || [];
  const p = produtos.find((x) => x.id === id) || produtos[0];
  if (!atual || atual.id !== p.id) { atual = p; variAtual = p.variantes[0]; furoPrevia = null; }
  ficha();
  if (modo) abrirProvador(); else fecharProvador();
}

/* ---------- orelha: foto + recortes ---------- */
function recorte(modelo, vari) {
  const r = R[modelo], m = metalDaVariante(vari?.nome);
  const tras = r.tras && (r.tras[m] || Object.values(r.tras)[0]);
  return { r, arq: `joias/${r.metais[m] || Object.values(r.metais)[0]}`, tras: tras && `joias/${tras}` };
}
// argola: duas camadas no mesmo quadro; a de trás (atras = true) só aparece fora do contorno da orelha
function camadaJoia(prod, vari, furoId, giro, extra = "", atras = false) {
  const f0 = O.furos.find((f) => f.id === furoId); if (!f0) return "";
  const { r, arq: frente, tras } = recorte(prod.modelo, vari);
  if (atras && !tras) return "";
  const arq = atras ? tras : frente;
  const f = r.tipo === "argola" && f0.argola ? f0.argola : f0;
  const s = f.pxmm / r.pxmm;                              // px da foto por px do recorte
  const w = r.tamanho[0] * s, h = r.tamanho[1] * s;
  const L = f.x - r.ancora[0] * s, T = f.y - r.ancora[1] * s;
  const ang = f.angulo + (giro ?? GIRO[prod.modelo]?.[furoId] ?? 0);
  return `<img class="joia ${extra}" src="${arq}" alt="" draggable="false" style="left:${(L / O.largura * 100).toFixed(3)}%;top:${(T / O.altura * 100).toFixed(3)}%;width:${(w / O.largura * 100).toFixed(3)}%;height:${(h / O.altura * 100).toFixed(3)}%;transform-origin:${(r.ancora[0] / r.tamanho[0] * 100).toFixed(2)}% ${(r.ancora[1] / r.tamanho[1] * 100).toFixed(2)}%;transform:rotate(${ang.toFixed(1)}deg)">`;
}
// desenha a orelha num contêiner: combinação + prévia da joia atual; marcadores nos furos permitidos
function orelha(el, { marcadores = true, previa = null } = {}) {
  const foto = `${ORELHA}/${O.fotos[Math.min(tom, O.fotos.length - 1)]}`;
  let html = `<img class="foto" src="${foto}" alt="Orelha de referência" draggable="false">`;
  const camadas = (atras) => {
    let h = "";
    for (const [id, c] of Object.entries(combo)) if (!(previa && previa.furo === id)) h += camadaJoia(c.prod, c.vari, id, c.giro, "", atras);
    if (previa?.furo) h += camadaJoia(previa.prod, previa.vari, previa.furo, previa.giro, "nova", atras);
    return h;
  };
  const tras = O.mascara ? camadas(true) : "";
  if (tras) html += `<div class="tras" style="--mascara:url('${ORELHA}/${O.mascara}')">${tras}</div>`;
  html += camadas(false);
  if (marcadores) for (const f of O.furos) {
    if (!atual.furos.includes(f.id)) continue;
    const tem = combo[f.id]?.prod.id === atual.id;
    html += `<button type="button" class="ponto${combo[f.id] ? " tem" : ""}" data-furo="${f.id}" style="left:${(f.x / O.largura * 100).toFixed(2)}%;top:${(f.y / O.altura * 100).toFixed(2)}%" aria-label="${esc(f.nome)}" aria-pressed="${tem}"><i></i><span>${esc(f.nome)}</span></button>`;
  }
  el.innerHTML = html;
  el.style.aspectRatio = `${O.largura} / ${O.altura}`;
}

/* ---------- ficha da joia ---------- */
function ficha() {
  const p = atual, v = variAtual;
  $("#outras").innerHTML = produtos.map((x) => `<a href="#joia/${x.id}" aria-current="${x.id === p.id}">${esc(x.nome)}</a>`).join("");
  const nomes = p.furos.map((id) => O.furos.find((f) => f.id === id).nome);
  $("#ficha").innerHTML = `
    <div class="ficha-foto"><img src="${esc(p.img)}" alt="${esc(p.nome)}"></div>
    <div class="ficha-info">
      <a class="voltar" href="#">← Joias</a>
      <h1>${esc(p.nome)}</h1>
      <p class="preco">${reais(v.preco)}</p>
      <p class="parcelas">em até 4x de ${reais(v.preco / 4)} sem juros</p>
      <p class="rot">Cor</p>
      <div class="cores" id="f-cores">${p.variantes.map((x) => `<button type="button" data-var="${x.id}" aria-pressed="${x.id === v.id}">${esc(x.nome)}</button>`).join("")}</div>
      <div class="previa">
        <p class="rot">Ver na orelha</p>
        <div class="previa-corpo">
          <div class="orelha mini" id="orelha-mini"></div>
          <div>
            <p class="nota">${furoPrevia ? `Provando no ${esc(O.furos.find((f) => f.id === furoPrevia).nome.toLowerCase())}.` : "Escolha um local para ver a joia no tamanho real."}</p>
            <div class="locais" id="f-locais">${p.furos.map((id) => `<button type="button" data-furo="${id}" aria-pressed="${id === furoPrevia}">${esc(O.furos.find((f) => f.id === id).nome)}</button>`).join("")}</div>
          </div>
        </div>
        <a class="b-linha" href="#joia/${p.id}/provar">Provador em tela cheia</a>
      </div>
      <button type="button" class="b-cheio" id="f-quero">${Object.values(combo).some((c) => c.prod.id === p.id) ? "Na minha combinação · ver" : "Quero esta joia"}</button>
      <dl class="dados">
        <dt>Para os furos</dt><dd>${esc(nomes.join(", "))}</dd>
        <dt>Valor</dt><dd>Só a joia. A perfuração é combinada no estúdio.</dd>
      </dl>
    </div>`;
  orelha($("#orelha-mini"), { marcadores: false, previa: furoPrevia && { prod: p, vari: v, furo: furoPrevia } });
  $("#f-cores").onclick = (e) => { const b = e.target.closest("[data-var]"); if (!b) return; variAtual = p.variantes.find((x) => x.id === b.dataset.var); ficha(); };
  $("#f-locais").onclick = (e) => { const b = e.target.closest("[data-furo]"); if (!b) return; furoPrevia = furoPrevia === b.dataset.furo ? null : b.dataset.furo; ficha(); };
  $("#f-quero").onclick = () => {
    if (!Object.values(combo).some((c) => c.prod.id === p.id)) { const id = furoPrevia || p.furos[0]; combo[id] = { prod: p, vari: v }; furoGiro = id; }
    location.hash = `#joia/${p.id}/provar`;
  };
  contarCombo();
}

/* ---------- provador em tela cheia ---------- */
function abrirProvador() {
  const prov = $("#prov");
  if (prov.hidden) { prov.hidden = false; document.body.classList.add("provando"); requestAnimationFrame(() => prov.classList.add("aberto")); }
  if (furoPrevia && !Object.values(combo).some((c) => c.prod.id === atual.id)) { combo[furoPrevia] = { prod: atual, vari: variAtual }; furoGiro = furoPrevia; }
  provador();
}
function fecharProvador() {
  const prov = $("#prov"); if (prov.hidden) return;
  prov.classList.remove("aberto"); document.body.classList.remove("provando");
  setTimeout(() => { if (!prov.classList.contains("aberto")) prov.hidden = true; }, 260);
}
function provador() {
  const p = atual;
  orelha($("#orelha-grande"));
  $("#prov-nome").textContent = p.nome;
  $("#tons").hidden = O.fotos.length < 2;
  $("#tons").innerHTML = O.fotos.length < 2 ? "" : TONS.map((n, i) => `<button type="button" data-tom="${i}" aria-pressed="${i === tom}" aria-label="Pele ${n.toLowerCase()}" title="Pele ${n.toLowerCase()}"><i style="background:${O.tons?.[i] || "#ccc"}"></i></button>`).join("");
  $("#prov-locais").innerHTML = p.furos.map((id) => {
    const f = O.furos.find((x) => x.id === id), tem = combo[id]?.prod.id === p.id;
    return `<button type="button" data-furo="${id}" aria-pressed="${tem}">${tem ? "✓ " : ""}${esc(f.nome)}</button>`;
  }).join("");
  const minha = Object.entries(combo).filter(([, c]) => c.prod.id === p.id);
  const v = minha[0]?.[1].vari || variAtual;
  $("#prov-cores").innerHTML = p.variantes.map((x) => `<button type="button" data-var="${x.id}" aria-pressed="${x.id === v.id}">${esc(x.nome)}</button>`).join("");
  $("#prov-giro").hidden = !(furoGiro && combo[furoGiro]);
  $("#prov-trocar").innerHTML = produtos.filter((x) => x.id !== p.id).map((x) => `<a href="#joia/${x.id}/provar"><img src="${esc(x.img)}" alt=""><span>${esc(x.nome)}</span></a>`).join("");
  // combinação
  const itens = Object.entries(combo);
  $("#combo-itens").innerHTML = itens.length ? itens.map(([id, c]) => `<li><span><b>${esc(O.furos.find((f) => f.id === id).nome)}</b>${esc(c.prod.nome)} · ${esc(c.vari.nome)}</span><span>${reais(c.vari.preco)}</span><button type="button" data-tira="${id}" aria-label="Tirar">×</button></li>`).join("") : `<li class="vazio">Nenhuma joia ainda.</li>`;
  const total = itens.reduce((s, [, c]) => s + c.vari.preco, 0);
  $("#combo-total").textContent = itens.length ? `${itens.length} ${itens.length === 1 ? "joia" : "joias"} · ${reais(total)}` : "";
  $("#b-zap").disabled = !itens.length;
  contarCombo();
}
function alternarFuro(id) {
  if (combo[id]?.prod.id === atual.id) { delete combo[id]; if (furoGiro === id) furoGiro = null; }
  else { const v = Object.values(combo).find((c) => c.prod.id === atual.id)?.vari || variAtual; combo[id] = { prod: atual, vari: v }; furoGiro = id; }
  provador();
}
function contarCombo() { $("#n-combo").textContent = Object.keys(combo).length; }

document.addEventListener("click", (e) => {
  const prov = e.target.closest("#prov"); if (!prov) return;
  const ponto = e.target.closest(".ponto, #prov-locais [data-furo]");
  if (ponto) return alternarFuro(ponto.dataset.furo);
  const cor = e.target.closest("#prov-cores [data-var]");
  if (cor) {
    variAtual = atual.variantes.find((x) => x.id === cor.dataset.var);
    for (const c of Object.values(combo)) if (c.prod.id === atual.id) c.vari = variAtual;
    return provador();
  }
  const t = e.target.closest("[data-tom]");
  if (t) { tom = Number(t.dataset.tom); return provador(); }
  const g = e.target.closest("#prov-giro [data-g]");
  if (g && combo[furoGiro]) {
    const c = combo[furoGiro];
    c.giro = (c.giro ?? GIRO[c.prod.modelo]?.[furoGiro] ?? 0) + Number(g.dataset.g);
    return provador();
  }
  const x = e.target.closest("[data-tira]");
  if (x) { delete combo[x.dataset.tira]; return provador(); }
});
$("#b-fechar").onclick = () => { location.hash = `#joia/${atual.id}`; };
$("#b-combo").onclick = () => { location.hash = `#joia/${atual.id}/provar`; };
addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#prov").hidden && !$("#msg").open) location.hash = `#joia/${atual.id}`; });

/* ---------- WhatsApp ---------- */
function mensagem() {
  const itens = Object.entries(combo);
  const total = itens.reduce((s, [, c]) => s + c.vari.preco, 0);
  return ["Oi, Mila! Montei esta combinação no provador do site:", "",
    ...itens.map(([id, c]) => `• ${O.furos.find((f) => f.id === id).nome}: ${c.prod.nome} (${c.vari.nome}) · ${reais(c.vari.preco)}`),
    "", `Joias: ${reais(total)} (a perfuração é à parte).`, "Dá para fazer na minha orelha? Quando tem horário?"].join("\n");
}
async function imagemDaMontagem() {
  const c = document.createElement("canvas"); c.width = O.largura; c.height = O.altura;
  const g = c.getContext("2d");
  const carregar = (src) => new Promise((ok) => { const i = new Image(); i.onload = () => ok(i); i.src = src; });
  g.drawImage(await carregar(`${ORELHA}/${O.fotos[Math.min(tom, O.fotos.length - 1)]}`), 0, 0, O.largura, O.altura);
  // desenha cada joia (frente ou trás) girada no furo
  const pinta = async (ctx, atras) => {
    for (const [id, cc] of Object.entries(combo)) {
      const f0 = O.furos.find((f) => f.id === id), { r, arq, tras } = recorte(cc.prod.modelo, cc.vari);
      if (atras && !tras) continue;
      const f = r.tipo === "argola" && f0.argola ? f0.argola : f0, s = f.pxmm / r.pxmm;
      const ang = (f.angulo + (cc.giro ?? GIRO[cc.prod.modelo]?.[id] ?? 0)) * Math.PI / 180;
      ctx.save(); ctx.translate(f.x, f.y); ctx.rotate(ang);
      ctx.shadowColor = "rgba(60,25,15,.45)"; ctx.shadowBlur = 3; ctx.shadowOffsetX = 1; ctx.shadowOffsetY = 2;
      ctx.drawImage(await carregar(atras ? tras : arq), -r.ancora[0] * s, -r.ancora[1] * s, r.tamanho[0] * s, r.tamanho[1] * s);
      ctx.restore();
    }
  };
  if (O.mascara) {   // parte de trás das argolas: só fora do contorno da orelha
    const t = document.createElement("canvas"); t.width = O.largura; t.height = O.altura;
    const tg = t.getContext("2d");
    await pinta(tg, true);
    tg.globalCompositeOperation = "destination-in";
    tg.drawImage(await carregar(`${ORELHA}/${O.mascara}`), 0, 0, O.largura, O.altura);
    g.drawImage(t, 0, 0);
  }
  await pinta(g, false);
  return c.toDataURL("image/jpeg", .88);
}
$("#b-zap").onclick = async () => {
  if (DEMO) { $("#msg-texto").textContent = mensagem(); $("#msg-img").src = await imagemDaMontagem(); $("#msg").showModal(); }
  else open(`https://wa.me/${(window.PC_WHATSAPP || "").replace(/\D/g, "")}?text=${encodeURIComponent(mensagem())}`, "_blank");
};

inicio().catch((e) => { console.error(e); $("#ficha").innerHTML = `<p class="nota">Não foi possível carregar o provador.</p>`; });
