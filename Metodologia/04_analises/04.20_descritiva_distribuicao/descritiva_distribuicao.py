"""Análise 04.20 — estatística descritiva e distribuição por macrorregião (plano 0022, tarefa 2).

Especificação registrada antes de rodar: `00_planejamento/planos/0022/000_especificacao.md`.

Variáveis (só saídas e funções já usadas; nada é recalculado por outro caminho):
  (a) taxa padronizada por idade de pacientes em tratamento num mês típico, por 100 mil (04.11);
  (b) taxa padronizada por idade de registros, definição ampliada, por 100 mil hab.-ano (mesma função da 04.06,
      `taxas_glaucoma.taxas`, agrupada também por ano; 2022–2024 da 04.06);
  (c) % das pessoas com glaucoma esperadas que estão em tratamento, 2022–2024 (04.09).
Saídas: descritivas por macrorregião em 2016–2025 (a, b) e entre as 19 macrorregiões em 2022–2024 (a, b, c);
Shapiro–Wilk, assimetria e curtose nas escalas original e log; Q–Q 3 × 2; superdispersão (Poisson, χ² de Pearson ÷ gl).
**Não é teste de pressuposto de nenhum modelo**: o modelo espacial é de contagem (binomial negativa com offset).

Conferências (podem falhar; o script sai com código 1): (b) reproduz a 04.06 em 2022–2024; os valores de 2022–2024
usados = 04.06 consolidada, 04.09 e 04.11; contagens anuais = 04.12; Shapiro–Wilk = `shapiro.test` do R até a 4ª casa;
com `--docx`, colunas da tabela consolidada por macrorregião da dissertação, cujo número vem do CSV de rastreabilidade (plano 0024; o .docx só é lido).

Uso: python -m src.analises.descritiva_distribuicao [--docx <dissertacao.docx>]
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats

from src.common import taxas_glaucoma as T
from src.common.config import DATA_ROOT_DIR
from src.common.estilo_graficos import AZUL, CINZA, aplicar_estilo, decimal_br, milhar_br, salvar

AQUI = Path(__file__).resolve().parent
A = AQUI.parent
ANOS = list(range(2016, 2026))
P2 = [2022, 2023, 2024]
RSCRIPT = Path(os.environ.get("RSCRIPT", r"C:\Program Files\R\R-4.5.3\bin\Rscript.exe"))
VARS = {
    "a": "Taxa padronizada de pacientes em tratamento (por 100 mil, mês típico)",
    "b": "Taxa padronizada de registros (por 100 mil hab.-ano)",
    "c": "Pessoas esperadas em tratamento (%)",
}
CURTO = {"a": "(a) Pacientes em tratamento", "b": "(b) Registros", "c": "(c) % dos esperados em tratamento"}


def ler(rel: str, **kw) -> pd.DataFrame:
    return pd.read_csv(A / rel, sep=";", decimal=",", **kw)


# ------------------------------------------------------------------ dados
def dados():
    rot = T.rotulos_macro()
    # (a) por ano e 2022–2024
    pa = ler("04.11_pacientes_macrorregiao/tab_pacientes_macro_ano.csv")
    pa = pa[pa.ano.isin(ANOS)]
    a_ano = pa.pivot(index="macrorregiao", columns="ano", values="taxa_padronizada")
    a_p2 = ler("04.11_pacientes_macrorregiao/tab_pacientes_macro_2022_2024.csv").set_index("macrorregiao").taxa_padronizada
    # (b) por ano, mesma função da 04.06
    reg = T.registros_residencia(("faixa_etaria", "ano", "registros"))
    pop = T.populacao()
    w = T.peso_padrao()
    tb = T.taxas(reg[reg.ano.isin(ANOS)], pop[pop.ano.isin(ANOS)], ["macrorregiao", "ano"], w)
    b_ano = tb.pivot(index="macrorregiao", columns="ano", values="taxa_padronizada")
    b_reg_ano = tb.pivot(index="macrorregiao", columns="ano", values="registros")
    b_p2_calc = T.taxas(reg[reg.ano.isin(P2)], pop[pop.ano.isin(P2)], ["macrorregiao"], w).set_index("macrorregiao").taxa_padronizada
    t10 = pd.read_csv(A / "04.06_desigualdade/tab10_taxa_padronizada_macro.csv", sep=";", decimal=",", header=[0, 1], index_col=0)
    t10 = t10[t10.index.notna() & (t10.index != "macrorregiao")]
    b_p2 = t10[("2022–2024", "taxa_padronizada")].astype(float)
    # (c)
    c_p2 = ler("04.09_atendimentos_esperados/tab_oe_externo_macro_2022_2024.csv").set_index("macrorregiao").pct_esperados_em_tratamento
    cons = ler("04.06_desigualdade/tab_macrorregioes_consolidada.csv", comment="#").set_index("macrorregiao")
    ent = ler("04.12_insumos_bym2/tab_entrada_modelo.csv")
    return dict(rot=rot, pa=pa, a_ano=a_ano, a_p2=a_p2, b_ano=b_ano, b_reg_ano=b_reg_ano, b_p2_calc=b_p2_calc, b_p2=b_p2,
                c_p2=c_p2, cons=cons, ent=ent)


# ------------------------------------------------------------------ conferências
def conferencias(d) -> list[dict]:
    out = []

    def add(nome, ok, ref, obt, det=""):
        out.append({"conferencia": nome, "passou": bool(ok), "referencia": ref, "obtido": obt, "detalhe": det})

    macros = sorted(d["cons"].index)
    # 1. (b) pela função da 04.06 reproduz a 04.06 em 2022–2024 (2 casas, como a saída)
    dif = (d["b_p2_calc"].reindex(macros).round(2) - d["b_p2"].reindex(macros)).abs()
    add("1. (b) 2022–2024 pela função da 04.06 = 04.06 tab10 (2 casas)", (dif < 1e-9).all(), "19 iguais", f"{int((dif < 1e-9).sum())} iguais",
        f"maior diferença {dif.max():.4f}")
    # 2. valores de 2022–2024 usados = origem e consolidada
    cons = d["cons"]
    for nome, s1, s2, casas in (("(a) 04.11 = consolidada pac_taxa_padronizada", d["a_p2"], cons.pac_taxa_padronizada, 4),
                                ("(b) 04.06 tab10 = consolidada taxa_pad_reg_2022_2024", d["b_p2"], cons.taxa_pad_reg_2022_2024, 2),
                                ("(c) 04.09 = consolidada pct_esperados_em_tratamento", d["c_p2"], cons.pct_esperados_em_tratamento, 4)):
        x = (s1.reindex(macros).round(casas) - s2.reindex(macros).round(casas)).abs()
        add(f"2. {nome} ({casas} casas)", x.notna().all() and (x < 1e-9).all(), "19 iguais", f"{int((x < 1e-9).sum())} iguais", f"maior diferença {x.max():.6f}")
    # 3. contagens anuais = 04.12
    ent = d["ent"].set_index(["macrorregiao", "ano"])
    rb = d["b_reg_ano"].stack().rename("registros")
    x = (rb - ent.registros.reindex(rb.index)).abs()
    add("3. registros por macrorregião e ano (b) = 04.12 registros, 2016–2025", len(x) == 190 and (x < 1e-6).all(), "190 iguais",
        f"{int((x < 1e-6).sum())} iguais de {len(x)}")
    pm = d["pa"].set_index(["macrorregiao", "ano"]).pacientes_mes
    x = (pm - ent.pacientes_mes.reindex(pm.index)).abs()
    add("3. pacientes_mes por macrorregião e ano (04.11) = 04.12, 2016–2025", len(x) == 190 and (x < 1e-6).all(), "190 iguais",
        f"{int((x < 1e-6).sum())} iguais de {len(x)}")
    return out


def conferir_docx(d, docx: Path) -> list[dict]:
    """Tabela consolidada por macrorregião da dissertação: Reg. 2022–24 (b), Pac. (a), % esp. (c), no arredondamento do
    documento. O número da tabela vem do CSV de rastreabilidade (arquivo `04.06_desigualdade/tab_macrorregioes_consolidada.csv`),
    como no conferidor geral (plano 0024): era a Tabela 11 até a v11.10 sem a seção descritiva e é a 13 depois dela."""
    from src.common.conferencia_dissertacao import ler_docx, num, rastro, tabela
    elementos = [e for e in rastro().get("04.06_desigualdade/tab_macrorregioes_consolidada.csv", []) if e.startswith("Tabela")]
    if not elementos:
        return [{"conferencia": f"4. tabela consolidada de {docx.name}", "passou": False, "referencia": "57 iguais",
                 "obtido": "tab_macrorregioes_consolidada.csv fora do CSV de rastreabilidade", "detalhe": ""}]
    numero = elementos[0]
    t = tabela(ler_docx(docx), numero)
    cab = [h.strip() for h in t[0]]
    j = {"b": cab.index("Reg. 2022–24"), "a": cab.index("Pac."), "c": cab.index("% esp.")}
    rot = d["cons"].reset_index().set_index("rotulo").macrorregiao
    serie = {"a": d["a_p2"], "b": d["b_p2"], "c": d["c_p2"]}
    ok, n, falhas = 0, 0, []
    for r in t[1:]:
        if not r[0][:1].isdigit():
            continue
        m = rot[int(r[0].split(".")[0])]
        for k, col in j.items():
            v, casas = num(r[col])
            s = float(serie[k][m])
            n += 1
            if abs(s - v) <= 0.5 * 10 ** (-casas) + 1e-9:
                ok += 1
            else:
                falhas.append(f"{m} {k}: doc {r[col]} × {s:.4f}")
    return [{"conferencia": f"4. {numero} (consolidada) de {docx.name}: Reg. 2022–24, Pac. e % esp. = valores usados", "passou": ok == n and n == 57,
             "referencia": "57 iguais", "obtido": f"{ok} iguais de {n}", "detalhe": "; ".join(falhas[:5])}]


# ------------------------------------------------------------------ descritivas
def desc_ano(d) -> pd.DataFrame:
    linhas = []
    for k in ("a", "b"):
        tab = d[f"{k}_ano"]
        for m, s in tab.iterrows():
            s = s.reindex(ANOS).astype(float)
            q1, med, q3 = np.percentile(s, [25, 50, 75])
            dp = s.std(ddof=1)
            linhas.append({"variavel": k, "macrorregiao": m, "nome": d["rot"].get(m, m), "uf": m[:2], "n_anos": int(s.notna().sum()),
                           "media": s.mean(), "dp": dp, "mediana": med, "q1": q1, "q3": q3, "minimo": s.min(), "maximo": s.max(),
                           "cv_pct": 100 * dp / s.mean(), "var_pct_2016_2025": 100 * (s[2025] / s[2016] - 1)})
    return pd.DataFrame(linhas)


def resumo(x: np.ndarray) -> dict:
    q1, med, q3 = np.percentile(x, [25, 50, 75])
    dp = x.std(ddof=1)
    return {"n": len(x), "media": x.mean(), "dp": dp, "mediana": med, "q1": q1, "q3": q3, "iiq": q3 - q1, "minimo": x.min(),
            "maximo": x.max(), "razao_max_min": x.max() / x.min(), "cv_pct": 100 * dp / x.mean(),
            "assimetria": stats.skew(x, bias=False), "curtose_excesso": stats.kurtosis(x, fisher=True, bias=False)}


def valores_p2(d) -> dict[str, pd.Series]:
    macros = sorted(d["cons"].index)
    return {"a": d["a_p2"].reindex(macros).astype(float), "b": d["b_p2"].reindex(macros).astype(float),
            "c": d["c_p2"].reindex(macros).astype(float)}


# ------------------------------------------------------------------ Shapiro–Wilk (scipy e R)
def shapiro_r(vals: dict[str, np.ndarray]) -> dict[str, tuple[float, float]]:
    tmp = DATA_ROOT_DIR / "tmp" / "04.20_shapiro"
    tmp.mkdir(parents=True, exist_ok=True)
    entrada = tmp / "valores.csv"
    pd.DataFrame({k: v for k, v in vals.items()}).to_csv(entrada, index=False)
    codigo = ("x <- read.csv(commandArgs(TRUE)[1]); for (n in names(x)) { s <- shapiro.test(x[[n]]); "
              "cat(n, sprintf('%.12f', s$statistic), sprintf('%.12f', s$p.value), '\\n') }")
    r = subprocess.run([str(RSCRIPT), "-e", codigo, str(entrada)], capture_output=True, text=True, check=True)
    out = {}
    for linha in r.stdout.strip().splitlines():
        n, w, p = linha.split()
        out[n] = (float(w), float(p))
    vers = subprocess.run([str(RSCRIPT), "-e", "cat(R.version.string)"], capture_output=True, text=True, check=True).stdout.strip()
    return out, vers


# ------------------------------------------------------------------ superdispersão
def superdispersao(ent: pd.DataFrame) -> pd.DataFrame:
    e = ent[ent.ano.isin(ANOS)].copy()
    e["y_media_arred"] = np.round(e.media_mensal.astype(float))  # numpy: meio arredonda para o par, como o R
    linhas = []
    for rot, y, off in (("pacientes-mês por ano (soma dos 12 meses)", "pacientes_mes", "esperado_pacientes_mes"),
                        ("registros por ano", "registros", "esperado_registros"),
                        ("média mensal de pacientes arredondada (contagem do modelo espacial; informativa)", "y_media_arred", "esperado_media_mensal")):
        df = e[["macrorregiao", "ano", y, off]].rename(columns={y: "y", off: "esp"})
        f = smf.glm("y ~ C(macrorregiao) + C(ano)", data=df, family=sm.families.Poisson(), offset=np.log(df.esp.astype(float))).fit()
        gl = int(f.df_resid)
        linhas.append({"contagem": rot, "n": int(f.nobs), "parametros": int(f.df_model) + 1, "gl": gl,
                       "chi2_pearson": f.pearson_chi2, "razao_pearson_gl": f.pearson_chi2 / gl,
                       "desviancia": f.deviance, "razao_desviancia_gl": f.deviance / gl,
                       "media_contagem": df.y.mean(), "mediana_contagem": df.y.median()})
    return pd.DataFrame(linhas)


# ------------------------------------------------------------------ figura
def rotulo_eixo(v, _pos=None) -> str:
    """Rótulo do eixo sem arredondar o valor do tique: até 2 casas, sem zeros à direita; milhar com ponto."""
    if abs(v) >= 1000:
        return milhar_br(v)
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s.replace("-", "−").replace(".", ",")


def figura(vals: dict[str, pd.Series]):
    aplicar_estilo()
    fig, axs = plt.subplots(3, 2, figsize=(8.2, 10.2))
    for i, k in enumerate(("a", "b", "c")):
        for j, (escala, x) in enumerate((("escala original", vals[k].to_numpy()), ("escala logarítmica (ln)", np.log(vals[k].to_numpy())))):
            ax = axs[i, j]
            (osm, osr), (incl, inter, r) = stats.probplot(x, dist="norm")
            ax.scatter(osm, osr, s=22, color=AZUL, zorder=3)
            xx = np.array([osm.min(), osm.max()])
            ax.plot(xx, inter + incl * xx, color=CINZA, linewidth=1.2, zorder=2)
            sw = stats.shapiro(x)
            ax.set_title(f"{CURTO[k]}, {escala}", fontsize=9.5, pad=6)
            ax.text(0.03, 0.95, f"Shapiro–Wilk: W = {decimal_br(sw.statistic, 3)}; p = {decimal_br(sw.pvalue, 3)}",
                    transform=ax.transAxes, fontsize=8, va="top", color="#333333")
            ax.set_xlabel("Quantis teóricos da normal", fontsize=8.5)
            ax.set_ylabel("Valores observados" if j == 0 else "ln dos valores observados", fontsize=8.5)
            ax.tick_params(labelsize=8)
            ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(rotulo_eixo))
            ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(rotulo_eixo))
    fig.suptitle("Gráficos Q–Q das 19 macrorregiões de saúde, 2022–2024", x=0.02, y=0.995, ha="left", va="top", fontweight="bold", fontsize=11)
    fig.text(0.02, 0.005,
             "Cada ponto é uma macrorregião. (a) taxa padronizada por idade de pacientes em tratamento num mês típico, por 100 mil habitantes; "
             "(b) taxa padronizada por idade de registros\n(definição ampliada), por 100 mil habitantes-ano; (c) porcentagem das pessoas com "
             "glaucoma esperadas pela prevalência por idade que estão em tratamento. Reta: mínimos quadrados.",
             fontsize=7, color="#555555", va="bottom")
    fig.tight_layout(rect=(0, 0.04, 1, 0.97))
    salvar(fig, AQUI / "fig_qq_macrorregioes.png", dpi=300)
    plt.close(fig)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--docx", type=Path, default=None, help="dissertação para conferir a tabela consolidada, achada pelo CSV de rastreabilidade (só leitura)")
    a = ap.parse_args(argv)

    d = dados()
    conf = conferencias(d)
    if a.docx:
        conf += conferir_docx(d, a.docx)

    vals = valores_p2(d)
    # Shapiro–Wilk nas duas implementações
    dist, para_r = [], {}
    for k, s in vals.items():
        for escala, x in (("original", s.to_numpy()), ("log", np.log(s.to_numpy()))):
            sw = stats.shapiro(x)
            dist.append({"variavel": k, "descricao": VARS[k], "escala": escala, "n": len(x), "W": sw.statistic, "p": sw.pvalue,
                         "assimetria": stats.skew(x, bias=False), "curtose_excesso": stats.kurtosis(x, fisher=True, bias=False)})
            para_r[f"{k}_{escala}"] = x
    r, versao_r = shapiro_r(para_r)
    for linha in dist:
        wr, pr = r[f"{linha['variavel']}_{linha['escala']}"]
        linha["W_R"], linha["p_R"] = wr, pr
        ok = round(linha["W"], 4) == round(wr, 4) and round(linha["p"], 4) == round(pr, 4)
        conf.append({"conferencia": f"5. Shapiro–Wilk ({linha['variavel']}, {linha['escala']}): scipy = R shapiro.test até a 4ª casa",
                     "passou": ok, "referencia": f"W {wr:.6f}; p {pr:.6f} ({versao_r})", "obtido": f"W {linha['W']:.6f}; p {linha['p']:.6f}",
                     "detalhe": ""})

    tc = pd.DataFrame(conf)
    tc.to_csv(AQUI / "tab_conferencias.csv", sep=";", index=False)
    for c in conf:
        print(("✓" if c["passou"] else "✗"), c["conferencia"], "| ref", c["referencia"], "| obtido", c["obtido"], c["detalhe"])
    if not tc.passou.all():
        print("✗ conferência falhou: parar e reportar (plano 0022). Nenhuma outra saída foi gravada.")
        return 1

    da = desc_ano(d)
    da.round(4).to_csv(AQUI / "tab_descritiva_macro_ano.csv", sep=";", decimal=",", index=False)
    de = pd.DataFrame([{"variavel": k, "descricao": VARS[k], "periodo": "2022–2024", **resumo(v.to_numpy())} for k, v in vals.items()])
    de.round(4).to_csv(AQUI / "tab_descritiva_entre_macros.csv", sep=";", decimal=",", index=False)
    pd.DataFrame(dist).round(6).to_csv(AQUI / "tab_distribuicao.csv", sep=";", decimal=",", index=False)
    sd = superdispersao(d["ent"])
    sd.round(4).to_csv(AQUI / "tab_superdispersao.csv", sep=";", decimal=",", index=False)
    figura(vals)

    pd.set_option("display.width", 250)
    print(de.round(3).to_string(index=False))
    print(pd.DataFrame(dist).round(4).to_string(index=False))
    print(sd.round(3).to_string(index=False))
    for k in ("a", "b"):
        x = da[da.variavel == k]
        print(k, "maior CV:", x.nlargest(3, "cv_pct")[["nome", "cv_pct"]].round(1).to_string(index=False))
        print(k, "maior variação 2016→2025:", x.reindex(x.var_pct_2016_2025.abs().sort_values(ascending=False).index).head(3)[["nome", "var_pct_2016_2025"]].round(1).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
