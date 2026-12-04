"""LRGZ Provador na joia · prévia offline: cola joias nos furos do orelha.json (mesma conta do provador.js).

Serve para acertar furo, ângulo e px/mm sem abrir o navegador.
Uso: python previa.py <pasta da orelha> <saída.png> furo=joia[:giro] [furo=joia ...] [--marcas]
Ex.: python previa.py orelhas/ia /tmp/p.png helix=cluster-5-navetes:160 lobulo-1=ponto-luz-3-garras-14k conch=argola-conch-gold
"""
import sys, os, json, math
from PIL import Image, ImageDraw, ImageFilter

AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pasta, saida, *pedidos = sys.argv[1:]
marcas = "--marcas" in pedidos
pedidos = [p for p in pedidos if p != "--marcas"]
O = json.load(open(os.path.join(pasta, "orelha.json"), encoding="utf8"))
R = json.load(open(os.path.join(AQUI, "joias", "recortes.json"), encoding="utf8"))
foto = Image.open(os.path.join(pasta, O["fotos"][0])).convert("RGBA")

for p in pedidos:
    furo, joia = p.split("=")
    joia, _, giro = joia.partition(":")
    f0 = next(f for f in O["furos"] if f["id"] == furo)
    r = R[joia]
    f = f0["argola"] if r["tipo"] == "argola" and "argola" in f0 else f0
    s = f["pxmm"] / r["pxmm"]
    im = Image.open(os.path.join(AQUI, "joias", next(iter(r["metais"].values())))).convert("RGBA")
    im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
    ax, ay = r["ancora"][0] * s, r["ancora"][1] * s
    ang = f["angulo"] + float(giro or 0)
    # gira em volta da âncora (CSS rotate = horário; PIL = anti-horário), numa tela folgada para não cortar
    W, H = im.width, im.height
    big = Image.new("RGBA", (W * 3, H * 3))
    big.alpha_composite(im, (W, H))
    big = big.rotate(-ang, resample=Image.BICUBIC, center=(W + ax, H + ay))
    ox, oy = round(f["x"] - (W + ax)), round(f["y"] - (H + ay))
    sombra = Image.new("RGBA", big.size, (60, 25, 15, 0))
    sombra.putalpha(big.getchannel("A").point(lambda v: v * .5))
    sombra = sombra.filter(ImageFilter.GaussianBlur(2))
    cs = Image.new("RGBA", foto.size); cs.paste(sombra, (ox + 1, oy + 2), sombra); foto.alpha_composite(cs)
    camada = Image.new("RGBA", foto.size); camada.paste(big, (ox, oy), big)
    foto.alpha_composite(camada)

if marcas:
    d = ImageDraw.Draw(foto)
    for f in O["furos"]:
        for q, cor in ((f, (0, 255, 120)), (f.get("argola"), (255, 80, 200))):
            if not q: continue
            x, y, a = q["x"], q["y"], math.radians(q["angulo"])
            d.ellipse((x - 6, y - 6, x + 6, y + 6), outline=cor, width=2)
            d.line((x, y, x + 40 * math.sin(a), y - 40 * math.cos(a)), fill=cor, width=2)
            d.text((x + 8, y + 4), f["id"], fill=cor)
foto.convert("RGB").save(saida)
print("ok", saida)
