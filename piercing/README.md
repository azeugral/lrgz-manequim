# Provador de piercing 3D (protótipo de validação)

Orelha escaneada de verdade + joias modeladas em milímetros a partir das fotos da loja. Valida a qualidade com 3 peças
da Mila antes de levar para o catálogo inteiro, umbigo e mamilo. Não está ligado a nenhum cliente nem ao build
(`tools/build.py` não sabe dele); é uma página solta em `/piercing/`.

## Rodar

```
python -m http.server 8791
```
Abrir `http://localhost:8791/piercing/`. Parâmetros: `?furo=helix` (já abre no furo), `?catalogo=<url>` (outro JSON no
formato do Hub), `?real` (abre o WhatsApp de verdade em vez da prévia), `?fps` (desenha sem parar, para medir).

## Peças

| Arquivo | O que é |
|---|---|
| `index.html`, `piercing.css`, `piercing.js` | A página. three.js 0.170 + three-mesh-bvh 0.9.18 (CDN). |
| `modelos/orelha.glb` | Orelha direita (22 mil triângulos) + pele da cabeça em volta, Draco. Atributo de cor = AO, espessura, máscara. |
| `modelos/ancoras.json` | 11 furos: posição, normal e "rumo" (para a borda) em metros, coordenadas do three.js. Conch tem um 2º ponto para argola. |
| `modelos/<id>.glb` | Joias. Origem na boca do furo, +Z para fora da pele, +Y para a borda. Materiais `metal` e `pedra` (trocados no provador). |
| `modelos/biblioteca.glb` | Vitrine da biblioteca: redonda, navete, gota, trilliant, baguete, bezel, seamless, segmento. |
| `fixture/mila.json` | Catálogo no formato do LRGZ Hub (3 produtos reais da Mila, preços de 03/12/2026). |
| `hdri/studio_small_09_1k.hdr` | Luz de estúdio, Poly Haven, CC0. |
| `tools/orelha.py` | Escaneamento → GLB (limpa o cabelo, cria a cabeça, reduz, grava AO/espessura). |
| `tools/ancoras.py` | Marca os furos em pixels na vista frontal e projeta na malha. |
| `tools/joias.py` | Biblioteca paramétrica e as 3 peças do catálogo. |

Regerar (Blender 5.x):
```
blender -b --factory-startup -P piercing/tools/orelha.py  -- Ear_obj.obj piercing/modelos/orelha.glb [frente.png]
blender -b --factory-startup -P piercing/tools/ancoras.py -- piercing/modelos/orelha.glb piercing/modelos/ancoras.json [conferencia.png]
blender -b --factory-startup -P piercing/tools/joias.py   -- piercing/modelos [previas/]
```
O OBJ da orelha não está no repositório: baixar em https://www.artec3d.com/3d-models/ear ("Free download", OBJ, 1,2 MB).
A licença que vem no zip está em `fontes/orelha-artec-license.txt`.

## Catálogo → joia 3D

Na Nuvemshop, cada produto ganha as tags `furo:<local>` (já usadas pelo site) e `3d:<modelo>`. O Hub devolve `tags`
e `local`; o provador lê `3d:` para achar `modelos/<modelo>.glb` e `furo:` para saber em quais furos ela aparece
(`Hélix` = hélix e mid-hélix; `Lóbulo` = lóbulo 1 a 3). Produto sem `3d:` não aparece no provador.
Variante → metal pelo nome: "Dourado" = titânio PVD dourado, "Prata" = titânio, "14K"/"18K" = ouro.

Como cada modelo senta no furo fica em `PECAS` (`piercing.js`): `topo` (labret: haste e fundo esticam até a espessura
da orelha medida no furo; o topo sobe o necessário para não entrar na cartilagem curva) ou `argola` (aro no plano
normal × rumo, abraçando a borda). `giroPorFuro` dá o giro inicial; a pessoa ajusta de 15 em 15°.

## Licenças e créditos

- Orelha: "Ear" by Artec 3D, CC BY (a página diz 4.0, o arquivo diz 3.0; as duas permitem uso comercial com crédito).
  O crédito está no rodapé da página e precisa continuar lá.
- HDRI: Poly Haven, CC0. Fotos das joias: da loja da Mila (só na fixture).
- Shader das pedras adaptado do exemplo "diamond" do three-mesh-bvh (MIT).
