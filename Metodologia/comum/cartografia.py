"""Elementos cartográficos comuns dos mapas da dissertação (plano 0009, tarefa 2).

Todo mapa de 04.x que entra na dissertação é desenhado em **SIRGAS 2000 / Brazil Polyconic (EPSG:5880)**, em
metros, e recebe:
  - escala gráfica medida nessa projeção métrica (não em graus);
  - indicação do norte;
  - nota "Sistema de referência: SIRGAS 2000" (com a projeção);
  - fonte da malha (IBGE, malha municipal 2022).
A legenda de cor de cada mapa diz como as classes foram definidas (`texto_classes`).

A malha é a da API de malhas v3 do IBGE, qualidade intermediária, **período 2022**: o arquivo em
`bruto/ibge/malhas/` e o cache `processed/malhas_ibge/` são idênticos byte a byte ao que a API devolve com
`periodo=2022` (conferido por SHA-256 em 2026-12-03; com `periodo=2021` e `2020` os bytes diferem, e de 2023 em
diante a API não tem malha).

Norte: a seta aponta o norte da quadrícula da projeção. Na policônica, a convergência meridiana no Sul fica em
poucos graus (maior nas bordas leste e oeste), irrelevante na escala dos mapas.

Uso:
    from src.common import cartografia as C
    macros, estados = C.projetar(macros), C.projetar(estados)
    ... plot ...
    C.elementos(ax)                    # escala, norte, SRC e fonte
    C.elementos(ax, nota=False)        # só escala e norte (a nota vai uma vez na figura: C.nota_figura(fig))
"""
from __future__ import annotations

import numpy as np
from matplotlib.patches import FancyArrow, Rectangle

EPSG = 5880
SRC = "Sistema de referência: SIRGAS 2000 (projeção policônica do Brasil, EPSG:5880)"
FONTE_MALHA = "Malha: IBGE, malha municipal 2022 (API de malhas v3, qualidade intermediária); macrorregiões de saúde: DATASUS"


def projetar(gdf):
    """Reprojeta um GeoDataFrame para SIRGAS 2000 / Brazil Polyconic (metros)."""
    return gdf.to_crs(EPSG)


def _passo_redondo(km: float) -> float:
    """Maior valor 'redondo' (1, 2, 2,5 ou 5 × 10^n) que não passa de km."""
    base = 10 ** np.floor(np.log10(km))
    for m in (5, 2.5, 2, 1):
        if m * base <= km:
            return m * base
    return base


def escala(ax, x=0.05, y=0.05, fracao=0.25, segmentos=4, cor="#222222", fonte=7.5):
    """Escala gráfica alternada (preto/branco) no canto do eixo. O eixo precisa estar em metros (EPSG:5880)."""
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    largura_m = (x1 - x0) * fracao
    total_km = _passo_redondo(largura_m / 1000)
    passo_m = total_km * 1000 / segmentos
    bx, by = x0 + (x1 - x0) * x, y0 + (y1 - y0) * y
    alt = (y1 - y0) * 0.008
    for i in range(segmentos):
        ax.add_patch(Rectangle((bx + i * passo_m, by), passo_m, alt, facecolor=cor if i % 2 == 0 else "white",
                               edgecolor=cor, linewidth=0.6, zorder=10))
    for i in (0, segmentos // 2, segmentos):
        v = total_km * i / segmentos
        txt = f"{v:g}".replace(".", ",")
        ax.text(bx + i * passo_m, by + alt * 1.8, txt, ha="center", va="bottom", fontsize=fonte, color=cor, zorder=10)
    ax.text(bx + segmentos * passo_m + passo_m * 0.25, by + alt / 2, "km", ha="left", va="center", fontsize=fonte, color=cor, zorder=10)
    return total_km


def norte(ax, x=0.93, y=0.86, tamanho=0.07, cor="#222222"):
    """Seta do norte (norte da quadrícula da projeção) em coordenadas do eixo."""
    ax.add_patch(FancyArrow(x, y, 0, tamanho, width=0.012, head_width=0.035, head_length=0.03,
                            length_includes_head=True, transform=ax.transAxes, color=cor, zorder=10))
    ax.text(x, y + tamanho + 0.012, "N", transform=ax.transAxes, ha="center", va="bottom", fontsize=11,
            fontweight="bold", color=cor, zorder=10)


def elementos(ax, nota=True, escala_kw=None, norte_kw=None, fonte=7):
    """Escala + norte; com nota=True, também o SRC e a fonte da malha no pé do eixo."""
    km = escala(ax, **(escala_kw or {}))
    norte(ax, **(norte_kw or {}))
    if nota:
        ax.text(0.0, -0.02, f"{SRC}.\n{FONTE_MALHA}.", transform=ax.transAxes, ha="left", va="top", fontsize=fonte, color="#555555")
    return km


def nota_figura(fig, x=0.05, y=0.005, fonte=7.5):
    """SRC e fonte da malha uma vez só, no pé da figura (mapas com vários painéis)."""
    fig.text(x, y, f"{SRC}. {FONTE_MALHA}.", ha="left", va="bottom", fontsize=fonte, color="#555555")


LARGURA_15CM = 6.3  # polegadas: a figura sai em 16 cm e, reduzida a 15 cm no A4, mantém ~94% do tamanho das letras


def mapa_valores(ax, macros, estados, valores, cmap, norm, titulo, fmt, fonte=6.2):
    """Coroplético das macrorregiões em EPSG:5880 com o valor escrito em cada uma, limites estaduais fortes,
    escala e norte. `macros`/`estados` em qualquer CRS (são projetados aqui)."""
    g = projetar(macros).merge(valores.rename("v"), left_on="macrorregiao", right_index=True, how="left")
    g.plot(ax=ax, column="v", cmap=cmap, norm=norm, edgecolor="white", linewidth=0.5, missing_kwds={"color": "#E9E9E9"})
    projetar(estados).boundary.plot(ax=ax, color="#222222", linewidth=0.9)
    for _, r in g.iterrows():
        p = r.geometry.representative_point()
        ax.text(p.x, p.y, fmt(r.v), ha="center", va="center", fontsize=fonte, color="#111111",
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.8))
    ax.set_title(titulo, fontsize=8.5)
    ax.set_axis_off()
    ax.set_aspect("equal")
    escala(ax, x=0.03, y=0.03, fracao=0.3, fonte=5.8)
    norte(ax, x=0.90, y=0.84, tamanho=0.08)


def painel_duplo(altura=5.4):
    """Figura de 15 cm com dois mapas lado a lado e espaço embaixo para a barra de cor e as notas."""
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 2, figsize=(LARGURA_15CM, altura))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.88, bottom=0.21, wspace=0.02)
    return fig, axs


def barra_cor(fig, cmap, norm, rotulo, ret=(0.15, 0.155, 0.70, 0.018), fonte=6.5):
    """Barra de cor horizontal num eixo próprio (`ret` em fração da figura)."""
    import matplotlib.pyplot as plt
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    cax = fig.add_axes(ret)
    cb = fig.colorbar(sm, cax=cax, orientation="horizontal")
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=fonte)
    cb.set_label(rotulo, fontsize=fonte)
    return cb


def texto_classes(tipo: str, vmin: float, vmax: float, fmt=lambda v: f"{v:g}") -> str:
    """Frase para a legenda de cor: como as classes foram definidas, com os limites."""
    if tipo == "continua":
        return f"Escala contínua linear, de {fmt(vmin)} a {fmt(vmax)} (sem classes)"
    if tipo == "continua_log":
        return f"Escala contínua logarítmica, de {fmt(vmin)} a {fmt(vmax)}, simétrica em torno de 1 (sem classes)"
    if tipo == "categorica":
        return "Cores categóricas (uma por unidade), sem escala de valor"
    raise ValueError(tipo)
