"""Gera camadas sintéticas para a análise:
- areas_protegidas.geojson: Unidades de Conservação (UC) e Terras Indígenas (TI)
- focos_calor.csv: focos de calor detectados por satélite (lat/lon, data, FRP)
- rodovias.geojson: rodovias (vetor de pressão)

Fontes reais equivalentes: CNUC/MMA (UCs), FUNAI (TIs), BDQueimadas/INPE (focos), DNIT (rodovias)."""
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import LineString, Point, Polygon

RNG = np.random.default_rng(99)
BASE = Path(__file__).resolve().parents[1] / "data"
CRS_METRICO = "EPSG:31982"  # SIRGAS 2000 / UTM 22S


def poligono_irregular(cx: float, cy: float, raio: float, n: int = 18) -> Polygon:
    ang = np.sort(RNG.uniform(0, 2 * np.pi, n))
    r = raio * RNG.uniform(0.6, 1.25, n)
    return Polygon(zip(cx + r * np.cos(ang), cy + r * np.sin(ang))).buffer(0)


def main() -> None:
    BASE.mkdir(exist_ok=True)
    # Trabalhamos em metros (UTM) e depois convertemos para WGS84
    areas = [
        ("Parque Nacional Serra Azul", "UC Proteção Integral", 560_000, 9_350_000, 45_000),
        ("Reserva Biológica Rio Claro", "UC Proteção Integral", 680_000, 9_420_000, 30_000),
        ("Floresta Nacional do Cumaru", "UC Uso Sustentável", 720_000, 9_300_000, 50_000),
        ("Reserva Extrativista Igarapé Grande", "UC Uso Sustentável", 600_000, 9_220_000, 38_000),
        ("Terra Indígena Kaxuyana-Tapiri", "Terra Indígena", 820_000, 9_390_000, 55_000),
        ("Terra Indígena Arapiuns", "Terra Indígena", 500_000, 9_470_000, 35_000),
        ("APA Lago Verde", "UC Uso Sustentável", 790_000, 9_200_000, 42_000),
    ]
    ap = gpd.GeoDataFrame(
        {"nome": [a[0] for a in areas], "categoria": [a[1] for a in areas]},
        geometry=[poligono_irregular(*a[2:]) for a in areas], crs=CRS_METRICO)

    rodovias = gpd.GeoDataFrame(
        {"nome": ["BR-000 (fictícia)", "PA-100 (fictícia)"]},
        geometry=[LineString([(430_000, 9_150_000), (620_000, 9_300_000), (900_000, 9_330_000)]),
                  LineString([(650_000, 9_120_000), (700_000, 9_350_000), (760_000, 9_520_000)])],
        crs=CRS_METRICO)

    # Focos: maioria concentrada perto das rodovias (pressão), alguns aleatórios
    estradas = rodovias.union_all()
    pts = []
    while len(pts) < 2600:
        if RNG.random() < 0.7:
            p = estradas.interpolate(RNG.uniform(0, estradas.length))
            dx, dy = RNG.normal(0, 18_000, 2)
            pts.append(Point(p.x + dx, p.y + dy))
        else:
            pts.append(Point(RNG.uniform(420_000, 920_000), RNG.uniform(9_120_000, 9_540_000)))
    focos = gpd.GeoDataFrame(geometry=pts, crs=CRS_METRICO).to_crs("EPSG:4326")
    datas = pd.to_datetime("2025-06-01") + pd.to_timedelta(RNG.gamma(4, 18, len(pts)).astype(int), unit="D")
    focos_df = pd.DataFrame({
        "latitude": focos.geometry.y.round(5), "longitude": focos.geometry.x.round(5),
        "data": pd.Series(datas).clip(upper=pd.Timestamp("2025-11-30")).dt.date,
        "satelite": RNG.choice(["AQUA_M-T", "NOAA-21", "GOES-19"], len(pts)),
        "frp_mw": RNG.lognormal(2.5, 0.9, len(pts)).round(1),  # potência radiativa do fogo
    })

    ap.to_crs("EPSG:4326").to_file(BASE / "areas_protegidas.geojson", driver="GeoJSON")
    rodovias.to_crs("EPSG:4326").to_file(BASE / "rodovias.geojson", driver="GeoJSON")
    focos_df.to_csv(BASE / "focos_calor.csv", index=False)
    print(f"{len(ap)} áreas protegidas, {len(rodovias)} rodovias e {len(focos_df)} focos salvos.")


if __name__ == "__main__":
    main()
