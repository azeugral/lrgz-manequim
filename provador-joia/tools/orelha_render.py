"""LRGZ Provador na joia · foto provisória da orelha a partir do render do Cycles (piercing/tools/foto.py).

Recorta o render (4:5, 1080 × 1350), põe sobre o fundo e grava orelha.json com cada furo em pixels da foto:
x, y, ângulo do "rumo" (graus, horário a partir de "para cima") e px/mm. Quando houver foto de verdade, o mesmo
orelha.json é preenchido à mão (marcar o ponto, a direção e medir px/mm por uma régua ou pelo tamanho médio da orelha).

Uso: python orelha_render.py <pasta do render: pele-*.png + foto.json> <piercing/modelos/ancoras.json> <saída>
"""
import sys, os, json, math
import numpy as np
from PIL import Image

REN, ANC, OUT = sys.argv[1:4]
os.makedirs(OUT, exist_ok=True)
F = json.load(open(os.path.join(REN, "foto.json"), encoding="utf8"))
T = F["tamanho"]
LW, LH = 1080, 1350
FUNDO = (29, 27, 26)

# câmera do render (coordenadas do three.js) -> pixel do render
pos, alvo = np.array(F["pos"]), np.array(F["alvo"])
fz = pos - alvo; fz /= np.linalg.norm(fz)
fx = np.cross([0, 1, 0], fz); fx /= np.linalg.norm(fx)
fy = np.cross(fz, fx)
t = math.tan(math.radians(F["fov"]) / 2)
def px(p):
    v = np.array(p) - pos
    c = np.array([v @ fx, v @ fy, v @ fz])
    return np.array([(c[0] / (-c[2] * t) + 1) / 2 * T, (1 - c[1] / (-c[2] * t)) / 2 * T])

# recorte 4:5 em volta da orelha
x0, y0, x1, y1 = F["caixa"]
h = (y1 - y0) * 1.1; w = h * LW / LH
cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
rx0, ry0 = cx - w / 2, cy - h / 2
k = LW / w
for f in sorted(os.listdir(REN)):
    if not (f.startswith("pele-") and f.endswith(".png")): continue
    im = Image.open(os.path.join(REN, f)).convert("RGBA")
    bg = Image.new("RGBA", im.size, FUNDO + (255,)); bg.alpha_composite(im)
    bg = bg.crop((round(rx0), round(ry0), round(rx0 + w), round(ry0 + h))).resize((LW, LH), Image.LANCZOS).convert("RGB")
    bg.save(os.path.join(OUT, f.replace("pele-", "foto-").replace(".png", ".webp")), quality=88, method=6)

anc = json.load(open(ANC, encoding="utf8"))
furos = []
for a in anc["furos"]:
    def ponto(o):
        p = np.array(o["p"]); r = np.array(o["rumo"])
        a_, b_ = px(p), px(p + r * .003)
        # px/mm no ponto: 1 mm perpendicular à visão
        mm = np.linalg.norm(px(p + fx * .001) - a_)
        d = b_ - a_
        return {"x": round((a_[0] - rx0) * k, 1), "y": round((a_[1] - ry0) * k, 1),
                "angulo": round(math.degrees(math.atan2(d[0], -d[1])), 1), "pxmm": round(mm * k, 2)}
    item = {"id": a["id"], "nome": a["nome"], **ponto(a)}
    if a.get("argola"): item["argola"] = ponto(a["argola"])
    furos.append(item)
json.dump({"largura": LW, "altura": LH, "lado": "direita", "fotos": [f"foto-{i}.webp" for i in range(4)],
           "tons": F.get("tons"), "furos": furos}, open(os.path.join(OUT, "orelha.json"), "w", encoding="utf8"), ensure_ascii=False, indent=1)
print(len(furos), "furos; px/mm", furos[0]["pxmm"])
