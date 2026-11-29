# 🔥 Focos de Calor × Áreas Protegidas — Análise Espacial

🇧🇷 Português · [🇺🇸 English](README.en.md)

As áreas protegidas estão realmente protegendo? Este projeto cruza **2.600 focos de calor** (jun–nov/2025) com **7 Unidades de Conservação e Terras Indígenas**, compara a densidade de fogo **dentro** de cada área com a sua **zona de amortecimento de 10 km** e mede a influência das **rodovias**.

![Mapa](outputs/mapa_focos_areas_protegidas.png)

🗺️ **[Abrir o mapa interativo](https://ailtoncastro22.github.io/mapas/mapa_focos.html)** (camadas liga/desliga, tooltip em cada foco)

## ⚙️ Geoprocessamento
| Etapa | Operação | Ferramenta |
|---|---|---|
| 1 | CSV de lat/lon → camada de pontos | `points_from_xy` |
| 2 | Reprojeção para **SIRGAS 2000 / UTM 22S** (metros) | `to_crs("EPSG:31982")` |
| 3 | Zona de amortecimento = buffer de 10 km **menos** as áreas protegidas | `buffer` + `difference` |
| 4 | Classificação dos focos: dentro / zona / fora | **join espacial** `sjoin(predicate="within")` |
| 5 | Distância de cada foco à rodovia mais próxima | `sjoin_nearest` |
| 6 | Densidade (focos/1.000 km²) e "efeito proteção" = 1 − densidade dentro ÷ densidade no entorno | pandas |

## 🔍 Resultados
| Área | Categoria | Focos dentro | Densidade dentro | Densidade entorno | Efeito proteção |
|---|---|---|---|---|---|
| Floresta Nacional do Cumaru | UC Uso Sustentável | 237 | 42,3 | 30,2 | **−40%** ⚠️ |
| Reserva Biológica Rio Claro | UC Proteção Integral | 17 | 9,4 | 11,0 | 15% |
| TI Kaxuyana-Tapiri | Terra Indígena | 40 | 5,4 | 13,4 | 60% |
| Resex Igarapé Grande | UC Uso Sustentável | 16 | 4,4 | 15,4 | **71%** ✅ |
| Parque Nacional Serra Azul | UC Proteção Integral | 15 | 4,4 | 4,6 | 5% |
| APA Lago Verde | UC Uso Sustentável | 14 | 3,4 | 4,3 | 20% |
| TI Arapiuns | Terra Indígena | 7 | 2,3 | 4,2 | 46% |

*Densidade em focos por 1.000 km².*

- **57%** de todos os focos estão a até **20 km de uma rodovia** → estradas são o principal vetor de pressão.
- A **Floresta Nacional do Cumaru**, cortada pelas duas rodovias, tem **mais fogo dentro do que no entorno** — prioridade nº 1 de fiscalização.
- As **Terras Indígenas** e a **Resex** reduzem a densidade de focos em 46–71% frente ao entorno.

![Gráficos](outputs/graficos_densidade_rodovias.png)

## 🗂️ Dados
> ⚠️ Camadas **sintéticas** geradas por `src/gerar_dados.py`, com a mesma estrutura das fontes oficiais:
> [BDQueimadas/INPE](https://terrabrasilis.dpi.inpe.br/queimadas/bdqueimadas/) (focos) · [CNUC/MMA](https://www.gov.br/mma/pt-br/assuntos/biodiversidade-e-biomas/areas-protegidas/plataforma-cnuc-1) (UCs) · [FUNAI](https://www.gov.br/funai/pt-br/atuacao/terras-indigenas/geoprocessamento-e-mapas) (TIs) · DNIT (rodovias)

## ▶️ Como rodar
```bash
pip install -r requirements.txt
python src/gerar_dados.py
python src/analise.py
```
As camadas em `data/` (GeoJSON/CSV) também abrem direto no **QGIS**.

## 🛠️ Tecnologias
Python · GeoPandas · Shapely · Folium · Matplotlib · SIRGAS 2000 / UTM
