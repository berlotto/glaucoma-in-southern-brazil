"""Estilo dos gráficos do projeto: padrão definido pelo orientador (Prof. Dr. Gilmar S. Erzinger).

Origem: skill `dissertacao-univille-ppgsma` (cores amostradas pixel a pixel nos gráficos do orientador).
Fundo branco, grade #F0F0F0, sem bordas de cima e da direita, título em negrito à esquerda, legenda sem
moldura no canto superior esquerdo, separador de milhar em ponto. Série bruta fina e transparente; média
móvel sólida grossa; tendência tracejada; cenário alternativo pontilhado.

O padrão medido define só duas cores (VERMELHO, AZUL). Para gráficos com mais séries, `CORES` acrescenta
tons discretos na mesma família (extensão nossa, não medida). O Explorer usa as mesmas cores
(`Metodologia/05_explorer/src/lib/palette.js`).

Uso:
    from src.common.estilo_graficos import aplicar_estilo, CORES, formatar_eixo_milhar, serie_com_tendencia
    aplicar_estilo()
"""
from __future__ import annotations

import matplotlib as mpl
import numpy as np
from matplotlib.ticker import FuncFormatter, PercentFormatter

VERMELHO = "#C03B04"  # primeira categoria (ex.: feminino)
AZUL = "#1849D7"      # segunda categoria (ex.: masculino)
VERDE = "#2F7D4A"     # extensão
OCRE = "#B8860B"      # extensão
ROXO = "#6B3FA0"      # extensão
CINZA = "#8A8A8A"     # "outros", "não informado"
CORES = [VERMELHO, AZUL, VERDE, OCRE, ROXO, CINZA]
COR_UF = {"RS": VERMELHO, "SC": AZUL, "PR": VERDE}
GRADE = "#F0F0F0"
TEXTO = "#222222"
ALPHA_BRUTO = 0.35
# mapa de calor 0–100%: sequencial claro → vermelho do padrão (sem arco-íris)
CMAP_PCT = mpl.colors.LinearSegmentedColormap.from_list("pct_orientador", ["#FFFFFF", "#F6D2BF", "#E07A45", VERMELHO, "#6E2102"])


def aplicar_estilo():
    mpl.rcParams.update({
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
        "axes.edgecolor": "#CCCCCC",
        "axes.linewidth": 0.8,
        "axes.grid": True,
        "grid.color": GRADE,
        "grid.linewidth": 0.9,
        "axes.axisbelow": True,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titlelocation": "left",
        "axes.titleweight": "bold",
        "axes.titlesize": 13,
        "axes.titlepad": 12,
        "axes.labelsize": 10,
        "axes.labelcolor": "#555555",
        "xtick.color": "#555555",
        "ytick.color": "#555555",
        "xtick.labelsize": 10,
        "ytick.labelsize": 10,
        "legend.frameon": False,
        "legend.loc": "upper left",
        "legend.fontsize": 9,
        "font.family": "sans-serif",
        "font.sans-serif": ["Inter", "Arial", "DejaVu Sans", "Helvetica"],
        "text.color": TEXTO,
        "figure.dpi": 110,
        "axes.formatter.use_locale": False,
    })


def milhar_br(valor, _pos=None):
    """17500 -> '17.500'."""
    return f"{valor:,.0f}".replace(",", ".")


def decimal_br(valor, casas=1):
    return f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_eixo_milhar(ax, eixo="y"):
    f = FuncFormatter(milhar_br)
    if eixo in ("y", "ambos"):
        ax.yaxis.set_major_formatter(f)
    if eixo in ("x", "ambos"):
        ax.xaxis.set_major_formatter(f)
    return ax


def formatar_eixo_pct(ax, eixo="y", maximo=100):
    f = PercentFormatter(xmax=maximo, decimals=0)
    (ax.yaxis if eixo == "y" else ax.xaxis).set_major_formatter(f)
    return ax


def media_movel(y, janela=12):
    """Média móvel centrada sem artefato de borda: as pontas ficam NaN (np.convolve 'same' cria queda falsa)."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    saida = np.full(n, np.nan)
    meia = janela // 2
    for i in range(n):
        ini, fim = i - meia, i + meia + (janela % 2)
        if ini >= 0 and fim <= n:
            janela_y = y[ini:fim]
            if np.isfinite(janela_y).all():
                saida[i] = janela_y.mean()
    return saida


def serie_com_tendencia(ax, x, y, cor, rotulo, grau=3, janela=12, tendencia=True):
    """Trio padrão: bruto fino, média móvel sólida, tendência tracejada (polinômio ajustado só aos pontos finitos)."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    ax.plot(x, y, color=cor, alpha=ALPHA_BRUTO, linewidth=0.8, marker="o", markersize=2.2, label="_nolegend_")
    ax.plot(x, media_movel(y, janela), color=cor, linewidth=2.2, label=f"{rotulo} – média móvel {janela}m")
    if tendencia:
        ok = np.isfinite(y)
        coef = np.polyfit(x[ok], y[ok], grau)
        ax.plot(x, np.polyval(coef, x), color=cor, linewidth=1.6, linestyle="--", label=f"{rotulo} – tendência (polinomial grau {grau})")
    return ax


def salvar(fig, caminho, dpi=200):
    fig.savefig(caminho, dpi=dpi, bbox_inches="tight")
