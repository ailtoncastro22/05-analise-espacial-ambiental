"""Análise espacial: focos de calor dentro e no entorno de áreas protegidas.

Etapas: CSV → pontos | reprojeção para UTM | buffer de 10 km (zona de amortecimento) |
join espacial | densidade por área | distância à rodovia mais próxima | mapas."""
import re
from pathlib import Path

import folium
import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd

import cartografia as carto
import estilo

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "outputs"

# Subresource Integrity (SRI) dos arquivos de CDN que o Folium 1.0.0 coloca no HTML: se um CDN for
# comprometido, o navegador recusa o arquivo alterado. Ao atualizar o Folium, recalcule cada hash com
#   curl -sL URL | openssl dgst -sha384 -binary | openssl base64 -A
SRI = {
    "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js": "sha384-cxOPjt7s7Iz04uaHJceBmS+qpjv2JkIHNVcuOrM+YHwZOmJGBXI00mdUXEq65HTH",
    "https://code.jquery.com/jquery-3.7.1.min.js": "sha384-1H217gwSVyLSIfaLxHbE7dRb3v4mYCKbpQvzx0cegeju1MVsGrX5xXxAvs/HgeFs",
    "https://cdn.jsdelivr.net/npm/bootstrap@5.2.2/dist/js/bootstrap.bundle.min.js": "sha384-OERcA2EqjJCMA+/3y+gxIOqMEjwtxJY7qPCqsdltbNJuaOe923+mo//f6V8Qbsw3",
    "https://cdnjs.cloudflare.com/ajax/libs/Leaflet.awesome-markers/2.0.2/leaflet.awesome-markers.js": "sha384-p96PkhiqMxDcor51hgckjZOJvsNNKl4Uy25L8da4p+suI14Ftn3sOuFs+IPN4vFm",
    "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css": "sha384-sHL9NAb7lN7rfvG5lfHpm643Xkcjzp4jFvuavGOndn6pjVqS6ny56CAt3nsEVT4H",
    "https://cdn.jsdelivr.net/npm/bootstrap@5.2.2/dist/css/bootstrap.min.css": "sha384-Zenh87qX5JnK2Jl0vWa8Ck2rdkQ2Bzep5IDxbcnCeuOxjzrPF/et3URy9Bv1WTRi",
    "https://cdn.jsdelivr.net/npm/@fortawesome/fontawesome-free@6.2.0/css/all.min.css": "sha384-SOnAn/m2fVJCwnbEYgD4xzrPtvsXdElhOVvR8ND1YjB5nhGNwwf7nBQlhfAwHAZC",
    "https://cdnjs.cloudflare.com/ajax/libs/Leaflet.awesome-markers/2.0.2/leaflet.awesome-markers.css": "sha384-AHhmp36MxTYxqK8q9BF7ifcAjDEpcCT+OOmZrBb8vBP6At1I/htDyRK/M8wgzuqx",
    "https://cdn.jsdelivr.net/gh/python-visualization/folium@v1.0.0/folium/templates/leaflet.awesome.rotate.min.css": "sha384-IIzY2HIbF9a/enaFaCxyNcQApgyDSa0T+Lt/I1qH4Y2fkFMCayzZmG2Fv/J2pyQm",
}
# O Folium referencia o branch padrão do GitHub (conteúdo mutável); fixamos a versão instalada.
CDN_MUTAVEL = ("https://cdn.jsdelivr.net/gh/python-visualization/folium/folium/",
               "https://cdn.jsdelivr.net/gh/python-visualization/folium@v1.0.0/folium/")


def aplicar_sri(html: str) -> str:
    html = html.replace(*CDN_MUTAVEL)
    for url, hash_ in SRI.items():
        for attr in ("src", "href"):
            html = html.replace(f'{attr}="{url}"', f'{attr}="{url}" integrity="{hash_}" crossorigin="anonymous"')
    sem_sri = re.findall(r'<(?:script|link)[^>]*(?:src|href)="(https://[^"]+)"(?![^>]*integrity=)[^>]*>', html)
    if sem_sri:
        raise RuntimeError(f"Recursos de CDN sem hash SRI (Folium foi atualizado?): {sem_sri}")
    return html


def salvar_mapa(m: folium.Map, destino: Path) -> None:
    destino.write_text(aplicar_sri(m.get_root().render()), encoding="utf-8")
CRS_METRICO = "EPSG:31982"  # SIRGAS 2000 / UTM 22S
BUFFER_M = 10_000
CORES = {"UC Proteção Integral": "#2F6B45", "UC Uso Sustentável": "#8DB36B", "Terra Indígena": "#B0794A"}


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
    """Prancha A4 com grade UTM, escala, rosa dos ventos, localização e carimbo."""
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    fig = plt.figure(figsize=carto.A4)
    carto.moldura(fig)
    ax = fig.add_axes([0.045, 0.075, 0.64, 0.85])
    escala, xmin, ymin, xmax, ymax = carto.extensao_em_escala(ax, fig, focos.total_bounds, margem=0.02)
    ax.set_facecolor("#FBFBF8")
    zona.plot(ax=ax, color="#F6E7B0", edgecolor="#C9A227", linewidth=0.5, alpha=0.75, zorder=1)
    for cat, cor in CORES.items():
        ap[ap.categoria == cat].plot(ax=ax, color=cor, alpha=0.7, edgecolor=carto.TINTA, linewidth=0.7, zorder=2)
    rod.plot(ax=ax, color="#4A4A4A", linewidth=3, zorder=3)
    rod.plot(ax=ax, color="#F0B44C", linewidth=1.6, zorder=3)
    simb = {"Fora": ("#A3A39A", 3, 0), "Zona de amortecimento": ("#E07B22", 9, 0.3), "Dentro de área protegida": ("#B23A1E", 13, 0.4)}
    for sit, (cor, tam, borda) in simb.items():
        f = focos[focos.situacao == sit]
        ax.scatter(f.geometry.x, f.geometry.y, s=tam, color=cor, edgecolor="white", linewidth=borda, zorder=4)
    for _, r in ap.iterrows():
        p = r.geometry.representative_point()
        ax.text(p.x, p.y, r.nome.replace(" ", "\n", 1), ha="center", va="center", fontsize=6.8, fontweight="bold",
                color=carto.TINTA, path_effects=carto.HALO, zorder=6)
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal")
    carto.grade_utm(ax)
    carto.escala_grafica(ax, escala)
    pos = ax.get_position()
    carto.rosa_dos_ventos(fig, ax, pos.x1 - 0.045, pos.y1 - 0.07)

    x0, larg = 0.715, 0.27
    fig.text(x0, 0.952, "ANÁLISE ESPACIAL · FOGO", fontsize=6.5, color=carto.VERDE, fontweight="bold", va="top")
    fig.text(x0, 0.928, "Focos de calor ×\náreas protegidas", fontsize=13.5, color=carto.TINTA, fontweight="bold", va="top",
             linespacing=1.15)
    fig.text(x0, 0.862, "Junho a novembro de 2025 · estado do Pará", fontsize=8.5, color="#4B5A50", va="top")
    fig.add_artist(Line2D([x0, x0 + larg], [0.838, 0.838], transform=fig.transFigure, color=carto.TINTA, linewidth=0.8))
    n_tot = len(focos)
    numeros = [(carto.numero(n_tot), "focos no período"),
               (f"{100 * (focos.situacao != 'Fora').mean():.0f}%", "em área protegida\nou no entorno"),
               (f"{100 * (focos.dist_rodovia_m <= 20_000).mean():.0f}%", "a até 20 km\nde rodovia")]
    for i, (v, rot) in enumerate(numeros):
        xi = x0 + i * larg / 3
        fig.text(xi, 0.826, v, fontsize=15, fontweight="bold", va="top", color="#B23A1E" if i == 1 else carto.TINTA)
        fig.text(xi, 0.79, rot, fontsize=6.6, color="#4B5A50", va="top", linespacing=1.3)
    simbolos = [Line2D([], [], linestyle="none", marker="o", markersize=ms, markerfacecolor=cor, markeredgecolor="white",
                       label={"Fora": "Foco fora das áreas", "Zona de amortecimento": "Foco na zona de amortecimento",
                              "Dentro de área protegida": "Foco dentro de área protegida"}[sit])
                for sit, (cor, _, _), ms in zip(simb, simb.values(), [3, 5, 6])]
    simbolos += [Patch(facecolor=c, alpha=0.7, edgecolor=carto.TINTA, linewidth=0.5, label=k) for k, c in CORES.items()]
    simbolos += [Patch(facecolor="#F6E7B0", edgecolor="#C9A227", linewidth=0.5, label=f"Zona de amortecimento ({BUFFER_M // 1000} km)"),
                 Line2D([], [], color="#F0B44C", linewidth=2.2, label="Rodovia")]
    leg = fig.add_axes([x0, 0.47, larg, 0.27])
    leg.set_axis_off()
    leg.legend(handles=simbolos, loc="upper left", frameon=False, fontsize=7, title="LEGENDA", alignment="left",
               title_fontproperties={"weight": "bold", "size": 7.5}, borderaxespad=0, labelspacing=0.65)
    ufs = gpd.read_file(BASE / "data" / "ufs_ibge.geojson")
    carto.mapa_localizacao(fig, [x0, 0.225, 0.125, 0.205], ufs, "PA", ap.to_crs(ufs.crs).union_all().centroid)
    fig.text(x0 + 0.14, 0.43, "\n".join(["Situação de cada foco:", "• dentro: no polígono da UC/TI",
                                          f"• entorno: no anel de {BUFFER_M // 1000} km", "• distância à rodovia",
                                          "  pela rodovia mais próxima"]),
             fontsize=6, color="#4B5A50", va="top", linespacing=1.55)
    carto.carimbo(fig, x0, 0.19, larg, [
        ("Projeção", "SIRGAS 2000 / UTM zona 22S (EPSG:31982)"), ("Fontes", "Estilo BDQueimadas/INPE, CNUC, FUNAI, IBGE"),
        ("Período", "01/06/2025 a 30/11/2025"), ("Elaboração", "Ailton Mereles De Castro Junior"),
        ("Data", pd.Timestamp.today().strftime("%d/%m/%Y")), ("Observação", "Dados sintéticos para portfólio")])
    fig.savefig(OUT / "mapa_focos_areas_protegidas.png", dpi=150, facecolor="white")
    plt.close(fig)


def graficos(tab, focos) -> None:
    estilo.aplicar()
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), gridspec_kw={"width_ratios": [1.5, 1]})
    t = tab.sort_values("densidade_dentro_por_1000km2")
    y = range(len(t))
    axes[0].barh([i + 0.2 for i in y], t.densidade_zona_por_1000km2, height=0.4, color="#E07B22", label=f"Entorno ({BUFFER_M // 1000} km)")
    axes[0].barh([i - 0.2 for i in y], t.densidade_dentro_por_1000km2, height=0.4, color=estilo.VERDE, label="Dentro da área")
    axes[0].set_yticks(list(y), t.index, fontsize=8.5)
    axes[0].set_title("Focos por 1.000 km²: dentro × entorno")
    axes[0].legend(loc="lower right")
    axes[0].grid(axis="x")
    axes[0].grid(axis="y", visible=False)
    faixas = pd.cut(focos.dist_rodovia_m / 1000, [0, 5, 10, 20, 40, 1000], labels=["0–5", "5–10", "10–20", "20–40", "> 40"])
    cont = faixas.value_counts().sort_index()
    axes[1].bar(cont.index.astype(str), cont.values, color=[estilo.AZUL] * 3 + ["#9FBFCB"] * 2, width=0.7)
    for i, v in enumerate(cont.values):
        axes[1].text(i, v, estilo.numero(v), ha="center", va="bottom", fontsize=9, color=estilo.TINTA)
    axes[1].set(title="Focos por distância da rodovia", xlabel="Distância até a rodovia mais próxima (km)", ylabel="")
    axes[1].yaxis.set_major_formatter(estilo.fmt_num())
    fig.tight_layout()
    fig.savefig(OUT / "graficos_densidade_rodovias.png", dpi=150)
    plt.close(fig)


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
    salvar_mapa(m, OUT / "mapa_interativo.html")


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
