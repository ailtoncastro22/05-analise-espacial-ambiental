"""Análise espacial: focos de calor dentro e no entorno de áreas protegidas.

Etapas: CSV → pontos | reprojeção para UTM | buffer de 10 km (zona de amortecimento) |
join espacial | densidade por área | distância à rodovia mais próxima | mapas."""
from pathlib import Path

import folium
import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "outputs"
CRS_METRICO = "EPSG:31982"  # SIRGAS 2000 / UTM 22S
BUFFER_M = 10_000
CORES = {"UC Proteção Integral": "#15803d", "UC Uso Sustentável": "#65a30d", "Terra Indígena": "#b45309"}


def carregar():
    ap = gpd.read_file(BASE / "data" / "areas_protegidas.geojson").to_crs(CRS_METRICO)
    rod = gpd.read_file(BASE / "data" / "rodovias.geojson").to_crs(CRS_METRICO)
    df = pd.read_csv(BASE / "data" / "focos_calor.csv", parse_dates=["data"])
    focos = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.longitude, df.latitude), crs="EPSG:4326")
    return ap, rod, focos.to_crs(CRS_METRICO)


def classificar(ap, rod, focos):
    ap["area_km2"] = ap.area / 1e6
    # Zona de amortecimento = anel de 10 km ao redor (buffer menos a própria área)
    zona = ap[["nome", "categoria", "geometry"]].copy()
    zona["geometry"] = ap.buffer(BUFFER_M).difference(ap.union_all())
    zona["area_zona_km2"] = zona.area / 1e6

    dentro = gpd.sjoin(focos, ap[["nome", "geometry"]], predicate="within", how="left")
    focos["area_protegida"] = dentro["nome"].groupby(level=0).first()
    entorno = gpd.sjoin(focos[focos.area_protegida.isna()], zona[["nome", "geometry"]], predicate="within")
    focos["zona_de"] = entorno["nome"].groupby(level=0).first()
    focos["situacao"] = "Fora"
    focos.loc[focos.zona_de.notna(), "situacao"] = "Zona de amortecimento"
    focos.loc[focos.area_protegida.notna(), "situacao"] = "Dentro de área protegida"

    focos = gpd.sjoin_nearest(focos, rod[["geometry"]], distance_col="dist_rodovia_m", how="left")
    focos = focos[~focos.index.duplicated()].drop(columns="index_right")
    return ap, zona, focos


def resumo(ap, zona, focos) -> pd.DataFrame:
    dentro = focos.groupby("area_protegida").size()
    em_zona = focos.groupby("zona_de").size()
    tab = ap[["nome", "categoria", "area_km2"]].set_index("nome")
    tab["focos_dentro"] = dentro.reindex(tab.index).fillna(0).astype(int)
    tab["focos_zona_10km"] = em_zona.reindex(tab.index).fillna(0).astype(int)
    tab["densidade_dentro_por_1000km2"] = 1000 * tab.focos_dentro / tab.area_km2
    tab["densidade_zona_por_1000km2"] = 1000 * tab.focos_zona_10km / zona.set_index("nome").area_zona_km2
    tab["efeito_protecao"] = 1 - tab.densidade_dentro_por_1000km2 / tab.densidade_zona_por_1000km2
    return tab.sort_values("densidade_dentro_por_1000km2", ascending=False).round(2)


def mapa_estatico(ap, zona, rod, focos) -> None:
    fig, ax = plt.subplots(figsize=(11, 9))
    zona.plot(ax=ax, color="#fde68a", alpha=0.5, edgecolor="#d97706", linewidth=0.5)
    for cat, cor in CORES.items():
        ap[ap.categoria == cat].plot(ax=ax, color=cor, alpha=0.55, edgecolor="black", linewidth=0.6)
    rod.plot(ax=ax, color="#374151", linewidth=2.2, linestyle="--")
    estilo = {"Fora": ("#9ca3af", 4), "Zona de amortecimento": ("#f97316", 7), "Dentro de área protegida": ("#dc2626", 10)}
    for sit, (cor, tam) in estilo.items():
        focos[focos.situacao == sit].plot(ax=ax, color=cor, markersize=tam, label=f"Focos – {sit.lower()}")
    for _, r in ap.iterrows():
        p = r.geometry.representative_point()
        ax.annotate(r.nome.replace(" ", "\n", 1), (p.x, p.y), ha="center", fontsize=7.5, fontweight="bold")
    handles, labels = ax.get_legend_handles_labels()
    from matplotlib.patches import Patch
    from matplotlib.lines import Line2D
    handles += [Patch(color=c, alpha=0.55, label=k) for k, c in CORES.items()]
    handles += [Patch(color="#fde68a", label="Zona de amortecimento 10 km"), Line2D([], [], color="#374151", ls="--", label="Rodovias")]
    ax.legend(handles=handles, loc="lower left", fontsize=8, frameon=True)
    ax.set_title("Focos de calor × áreas protegidas (jun–nov/2025)", loc="left", fontsize=14)
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(OUT / "mapa_focos_areas_protegidas.png", dpi=150)


def graficos(tab, focos) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    t = tab.sort_values("densidade_dentro_por_1000km2")
    y = range(len(t))
    axes[0].barh([i + 0.2 for i in y], t.densidade_zona_por_1000km2, height=0.4, color="#f97316", label="Zona 10 km")
    axes[0].barh([i - 0.2 for i in y], t.densidade_dentro_por_1000km2, height=0.4, color="#15803d", label="Dentro")
    axes[0].set_yticks(list(y), t.index, fontsize=8)
    axes[0].set_title("Focos por 1.000 km²: dentro × entorno", loc="left")
    axes[0].legend(frameon=False)
    faixas = pd.cut(focos.dist_rodovia_m / 1000, [0, 5, 10, 20, 40, 1000], labels=["0–5", "5–10", "10–20", "20–40", ">40"])
    faixas.value_counts().sort_index().plot.bar(ax=axes[1], color="#6b7280", rot=0)
    axes[1].set_title("Focos por distância da rodovia (km)", loc="left")
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "graficos_densidade_rodovias.png", dpi=150)


def mapa_interativo(ap, zona, rod, focos) -> None:
    ap4, zona4, rod4, f4 = (g.to_crs("EPSG:4326") for g in (ap, zona, rod, focos))
    c = ap4.union_all().centroid
    m = folium.Map([c.y, c.x], zoom_start=7, tiles="OpenStreetMap")
    folium.GeoJson(zona4[["nome", "geometry"]].to_json(), name="Zona de amortecimento 10 km",
                   style_function=lambda _: {"color": "#d97706", "weight": 1, "fillColor": "#fde68a", "fillOpacity": 0.4}).add_to(m)
    folium.GeoJson(ap4[["nome", "categoria", "area_km2", "geometry"]].round(0).to_json(), name="Áreas protegidas",
                   style_function=lambda f: {"color": "black", "weight": 1, "fillColor": CORES[f["properties"]["categoria"]], "fillOpacity": 0.5},
                   tooltip=folium.GeoJsonTooltip(["nome", "categoria", "area_km2"], ["Nome", "Categoria", "Área (km²)"])).add_to(m)
    folium.GeoJson(rod4.to_json(), name="Rodovias", style_function=lambda _: {"color": "#374151", "weight": 3, "dashArray": "6"}).add_to(m)
    cores = {"Fora": "#9ca3af", "Zona de amortecimento": "#f97316", "Dentro de área protegida": "#dc2626"}
    for sit, cor in cores.items():
        grupo = folium.FeatureGroup(name=f"Focos – {sit}", show=sit != "Fora")
        for _, r in f4[f4.situacao == sit].iterrows():
            folium.CircleMarker([r.geometry.y, r.geometry.x], radius=3, color=cor, fill=True, fill_opacity=0.8, weight=0,
                                tooltip=f"{r.data:%d/%m/%Y} · FRP {r.frp_mw} MW").add_to(grupo)
        grupo.add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    m.save(OUT / "mapa_interativo.html")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    ap, rod, focos = carregar()
    ap, zona, focos = classificar(ap, rod, focos)
    tab = resumo(ap, zona, focos)
    tab.to_csv(OUT / "resumo_areas_protegidas.csv")
    mapa_estatico(ap, zona, rod, focos)
    graficos(tab, focos)
    mapa_interativo(ap, zona, rod, focos)
    print(focos.situacao.value_counts().to_string(), "\n")
    print(tab.to_string())
    perto = (focos.dist_rodovia_m <= 20_000).mean()
    print(f"\n{perto:.1%} dos focos estão a até 20 km de uma rodovia")


if __name__ == "__main__":
    main()
