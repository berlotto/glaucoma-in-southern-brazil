"""Análise 04.18 — teste formal da hipótese secundária: a razão homem/mulher difere entre H40.1 e H40.2? (plano 0012)

Regras fixadas e commitadas antes de qualquer ajuste: `00_planejamento/planos/0012/001_regras_h2.md` (commit f703fb8).

- **Dados:**
  - registros com código H401 ou H402 (o principal prevalece; o secundário só quando o principal não é de glaucoma,
    como no cubo e na 04.05);
  - residência no Sul, 2016–2025, sexo masculino ou feminino;
  - contagem por UF × ano × sexo × faixa × código; offset = ln(população da célula).
- **Conferência de partida:** a razão das taxas padronizadas H/M de 2016–2025, calculada aqui, reproduz
  `04.05/tab8_razao_homem_mulher.csv` (3 casas) e as contagens por sexo. Se falhar, o script para (código 1).
- **Modelo principal:** binomial negativa (NB2), código × (sexo + faixa + ano + UF), offset ln(pop).
  I = exp(β código × sexo) = razão H/M do H40.2 ÷ razão H/M do H40.1, com IC 95% de Wald.
- **Decisão:** H0 rejeitada se o IC de I excluir 1; direção da hipótese H1 se I < 1.
- **Sensibilidades:** (1) só SC e RS; (2) Poisson; (3) pacientes (APAC-mês) no lugar de registros; (4) 2022–2024;
  (5) preditor da proposta original (código × sexo + faixa + ano + UF).

Saídas nesta pasta: `tab_conferencias.csv`, `tab_contagens.csv`, `tab_resultados.csv`, `fig_razao_homem_mulher_codigo.png`.
Uso: python -m src.analises.teste_sexo_codigo
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf

from src.common import taxas_glaucoma as T
from src.common.estilo_graficos import AZUL, VERMELHO, aplicar_estilo, decimal_br, salvar

AQUI = Path(__file__).resolve().parent
REF_0405 = AQUI.parent / "04.05_validade" / "tab8_razao_homem_mulher.csv"
ANOS = list(range(2016, 2026))
CODIGOS = {"H401": "H40.1", "H402": "H40.2"}
SEXOS = {"Masculino": "M", "Feminino": "F"}
LITERATURA = {"H40.1": (1.30, 1.37), "H40.2": (0.71, 0.71)}  # seção 4.2 da dissertação
F_PRINCIPAL = "n ~ C(codigo) * (C(sexo, Treatment('F')) + C(faixa) + C(ano) + C(uf))"
F_ORIGINAL = "n ~ C(codigo) * C(sexo, Treatment('F')) + C(faixa) + C(ano) + C(uf)"
TERMO_INT = "C(codigo)[T.H40.2]:C(sexo, Treatment('F'))[T.M]"
TERMO_SEXO = "C(sexo, Treatment('F'))[T.M]"


def populacao_uf() -> pd.DataFrame:
    p = T.populacao(sexo=True)
    p = p[p.ano.isin(ANOS) & p.sexo.isin(SEXOS)]
    p = p.assign(sexo=p.sexo.map(SEXOS)).groupby(["uf", "ano", "sexo", "faixa_etaria"], as_index=False).populacao.sum()
    return p.rename(columns={"faixa_etaria": "faixa"})


def registros() -> tuple[pd.DataFrame, dict]:
    r = T.registros_residencia(("sexo", "cid", "faixa_etaria", "ano", "registros"), definicao="cid")
    r = r[r.ano.isin(ANOS) & r.cid.isin(CODIGOS)]
    info = {"registros_sexo_ignorado": int(r.loc[~r.sexo.isin(SEXOS), "registros"].sum()),
            "registros_faixa_nao_informada": int(r.loc[~r.faixa_etaria.isin(T.FAIXAS), "registros"].sum())}
    r = r[r.sexo.isin(SEXOS) & r.faixa_etaria.isin(T.FAIXAS)]
    r = r.assign(codigo=r.cid.map(CODIGOS), sexo=r.sexo.map(SEXOS)).rename(columns={"faixa_etaria": "faixa"})
    return r.groupby(["uf", "ano", "sexo", "faixa", "codigo"], as_index=False).registros.sum().rename(columns={"registros": "n"}), info


def pacientes() -> tuple[pd.DataFrame, dict]:
    """APAC-mês com código H401/H402 na linha escolhida pela regra única de `pacientes_apac.apac_mes`."""
    from src.common.pacientes_apac import ARQUIVO, _faixa
    from src.common.procedimentos_glaucoma import procedimentos_definicao

    incl, _ = procedimentos_definicao()
    d = pd.read_parquet(ARQUIVO, columns=["proc", "docorig", "autoriz", "codigo_municipio_6", "idade", "ano", "mes", "sexo",
                                          "cid_principal", "cid_secundario"])
    d = d[d.docorig.isin(["P", "S"]) & d.proc.isin(list(incl))]
    d["ano"] = d.ano.astype(int)
    d["mes"] = d.mes.astype(int)
    d = d[d.ano.isin(ANOS)]
    princ = d.cid_principal.astype(str).str[:4]
    glauc = princ.str.startswith(("H40", "H42", "Q150"))
    d["cod"] = np.where(glauc, princ, d.cid_secundario.astype(str).str[:4])
    mistas = d[d.cod.isin(CODIGOS)].groupby(["autoriz", "ano", "mes"]).cod.nunique()
    d = (d.sort_values(["autoriz", "ano", "mes", "idade", "codigo_municipio_6"], na_position="last")
         .drop_duplicates(["autoriz", "ano", "mes"]).rename(columns={"codigo_municipio_6": "municipio"}))
    d["municipio"] = d.municipio.astype(str)
    d = d.merge(T.territorio(), on="municipio", how="inner")
    info = {"apac_mes_total_2016_2025": int(len(d)), "apac_mes_com_h401_h402_na_linha_escolhida": int(d.cod.isin(CODIGOS).sum()),
            "apac_mes_com_h401_e_h402_no_mesmo_mes": int((mistas > 1).sum())}
    d = d[d.cod.isin(CODIGOS)]
    info["apac_mes_sexo_ignorado"] = int((~d.sexo.isin(["M", "F"])).sum())
    d = d[d.sexo.isin(["M", "F"])]
    d["faixa"] = _faixa(d.idade)
    info["apac_mes_faixa_nao_informada"] = int((~d.faixa.isin(T.FAIXAS)).sum())
    d = d[d.faixa.isin(T.FAIXAS)]
    d["codigo"] = d.cod.map(CODIGOS)
    return d.groupby(["uf", "ano", "sexo", "faixa", "codigo"], as_index=False, observed=True).size().rename(columns={"size": "n"}), info


def completar(c: pd.DataFrame, pop: pd.DataFrame) -> pd.DataFrame:
    """Grade completa UF × ano × sexo × faixa × código (zero onde não há registro) com a população da célula."""
    g = pd.MultiIndex.from_product([T.UFS, ANOS, ["M", "F"], T.FAIXAS, list(CODIGOS.values())],
                                   names=["uf", "ano", "sexo", "faixa", "codigo"]).to_frame(index=False)
    g = g.merge(c, how="left").fillna({"n": 0}).merge(pop, on=["uf", "ano", "sexo", "faixa"], how="left")
    if g.populacao.isna().any() or (g.populacao <= 0).any():
        raise SystemExit("✗ célula sem população: o offset não existe")
    g["log_pop"] = np.log(g.populacao)
    return g


def razao_padronizada(c: pd.DataFrame, pop: pd.DataFrame, codigo: str) -> tuple[float, float, float]:
    """Padronização direta escrita aqui (independente de `taxas_glaucoma.taxas`): Σ w·taxa_faixa ÷ Σ w, padrão Sul 2010."""
    w = T.populacao().query("ano == 2010").groupby("faixa_etaria").populacao.sum()
    x = c[c.codigo == codigo].groupby(["sexo", "faixa"]).n.sum()
    p = pop.groupby(["sexo", "faixa"]).populacao.sum()
    tp = {}
    for s in ("M", "F"):
        taxa = (x.reindex(pd.MultiIndex.from_product([[s], T.FAIXAS])).fillna(0).values
                / p.reindex(pd.MultiIndex.from_product([[s], T.FAIXAS])).values)
        tp[s] = float((taxa * w.reindex(T.FAIXAS).values).sum() / w.sum())
    return tp["M"] / tp["F"], float(x.loc["M"].sum()), float(x.loc["F"].sum())


def ajustar(dados: pd.DataFrame, formula: str, familia: str) -> dict:
    out = {"familia": familia, "formula": formula, "n_celulas": len(dados), "n_total": int(dados.n.sum())}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if familia == "poisson":
            m = smf.glm(formula, data=dados, offset=dados.log_pop, family=sm.families.Poisson()).fit()
            conv, metodo, alpha = bool(m.converged), "IRLS", np.nan
        else:
            mod = smf.negativebinomial(formula, data=dados, offset=dados.log_pop, loglike_method="nb2")
            # valores iniciais: coeficientes da Poisson e alpha = 0,1 (desvio de implementação 1, 0012/001_desvios.md);
            # ajuste aceito só se o otimizador declarar convergência E parâmetros e covariância forem finitos
            ps = smf.glm(formula, data=dados, offset=dados.log_pop, family=sm.families.Poisson()).fit().params
            inicio = np.append(ps.reindex(mod.exog_names[:-1]).values, 0.1)

            def valido(r):
                return (r is not None and r.mle_retvals.get("converged", False) and np.isfinite(r.params).all()
                        and np.isfinite(np.asarray(r.cov_params())).all())
            m = None
            for metodo in ("newton", "bfgs", "nm"):
                try:
                    m = mod.fit(start_params=inicio, method=metodo, maxiter=20000, disp=0)
                except Exception:
                    m = None
                    continue
                if valido(m):
                    break
            conv = valido(m)
            alpha = float(m.params["alpha"]) if m is not None else np.nan
    out.update(metodo=metodo, convergiu=conv, alpha_nb=alpha)
    if not conv:
        return out
    b, V = m.params, m.cov_params()
    z = 1.959963984540054

    def ic(est, var):
        return float(np.exp(est)), float(np.exp(est - z * np.sqrt(var))), float(np.exp(est + z * np.sqrt(var)))
    out["I"], out["I_inf"], out["I_sup"] = ic(b[TERMO_INT], V.loc[TERMO_INT, TERMO_INT])
    out["hm_H40.1"], out["hm_H40.1_inf"], out["hm_H40.1_sup"] = ic(b[TERMO_SEXO], V.loc[TERMO_SEXO, TERMO_SEXO])
    v2 = V.loc[TERMO_SEXO, TERMO_SEXO] + V.loc[TERMO_INT, TERMO_INT] + 2 * V.loc[TERMO_SEXO, TERMO_INT]
    out["hm_H40.2"], out["hm_H40.2_inf"], out["hm_H40.2_sup"] = ic(b[TERMO_SEXO] + b[TERMO_INT], v2)
    out["p_interacao"] = float(m.pvalues[TERMO_INT])
    out["aic"] = float(m.aic)
    out["h0_rejeitada"] = bool(out["I_sup"] < 1 or out["I_inf"] > 1)
    out["direcao"] = ("a de H1 (I < 1)" if out["I"] < 1 else "contrária a H1 (I > 1)")
    for cod, (lo, hi) in LITERATURA.items():
        out[f"literatura_{cod}"] = f"{lo}" if lo == hi else f"{lo}–{hi}"
        out[f"compativel_literatura_{cod}"] = bool(out[f"hm_{cod}_inf"] <= hi and out[f"hm_{cod}_sup"] >= lo)
    return out


def figura(res: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(10, 5.4))
    ordem = list(res.analise)
    y = np.arange(len(ordem))[::-1]
    for k, (cod, cor, dy) in enumerate((("H40.1", AZUL, 0.17), ("H40.2", VERMELHO, -0.17))):
        lo, hi = LITERATURA[cod]
        ax.axvspan(lo - (0.01 if lo == hi else 0), hi + (0.01 if lo == hi else 0), color=cor, alpha=0.18, lw=0)
        r = res.set_index("analise").loc[ordem]
        ax.errorbar(r[f"hm_{cod}"], y + dy, xerr=[r[f"hm_{cod}"] - r[f"hm_{cod}_inf"], r[f"hm_{cod}_sup"] - r[f"hm_{cod}"]],
                    fmt="o", color=cor, ms=5, capsize=2.5, lw=1.4, label=f"{cod}" + (" (ângulo aberto)" if cod == "H40.1" else " (ângulo fechado)"))
    ax.axvline(1, color="#444444", lw=1)
    ax.set_xscale("log")
    ax.set_xticks([0.4, 0.5, 0.7, 1.0, 1.4, 2.0], ["0,4", "0,5", "0,7", "1,0", "1,4", "2,0"])
    ax.minorticks_off()
    ax.set_yticks(y, ordem)
    ax.set_xlabel("Razão homem/mulher (IC 95%), escala log")
    ax.set_title("Razão homem/mulher dos registros por código de glaucoma, Sul do Brasil, 2016 a 2025")
    ax.legend(loc="lower right")
    fig.text(0.01, -0.04, "Faixas sombreadas: valores da literatura (ângulo aberto: razão de chances de 1,30 a 1,37 para homens; ângulo fechado: risco "
             "relativo de 0,71 para homens). Principal: binomial negativa com offset da população, cada código com perfil próprio de idade, ano e "
             "estado; cada sensibilidade muda uma coisa só. Registros, exceto onde indicado; residência no Sul.", fontsize=8, color="#555555", wrap=True)
    salvar(fig, AQUI / "fig_razao_homem_mulher_codigo.png")
    plt.close(fig)


def main() -> int:
    aplicar_estilo()
    pop = populacao_uf()
    c, info = registros()
    # conferência de partida contra a 04.05 (independente: padronização escrita aqui; referência lida do CSV)
    ref = pd.read_csv(REF_0405, sep=";", decimal=",")
    ref = ref[ref.ano == "2016–2025"].set_index("grupo")
    conf = []
    for cod, grupo in (("H40.1", "H40.1 ângulo aberto"), ("H40.2", "H40.2 ângulo fechado")):
        rz, nh, nm = razao_padronizada(c, pop, cod)
        r0 = ref.loc[grupo]
        conf.append({"conferencia": f"{cod}: razão padronizada H/M 2016–2025 = 04.05 (3 casas)", "valor_0418": round(rz, 3),
                     "referencia": r0.razao_padronizada, "passou": round(rz, 3) == round(r0.razao_padronizada, 3)})
        conf.append({"conferencia": f"{cod}: registros de homens = 04.05", "valor_0418": nh, "referencia": r0.registros_h, "passou": nh == r0.registros_h})
        conf.append({"conferencia": f"{cod}: registros de mulheres = 04.05", "valor_0418": nm, "referencia": r0.registros_m, "passou": nm == r0.registros_m})
    conf = pd.DataFrame(conf)
    conf.to_csv(AQUI / "tab_conferencias.csv", sep=";", decimal=",", index=False)
    print(conf.to_string(index=False))
    if not conf.passou.all():
        print("✗ a conferência de partida falhou: nenhum modelo foi ajustado.")
        return 1

    base = completar(c, pop)
    pc, info_p = pacientes()
    info.update(info_p)
    basep = completar(pc, pop)
    cont = pd.concat([base.groupby(["codigo", "sexo"]).n.sum().rename("registros"),
                      basep.groupby(["codigo", "sexo"]).n.sum().rename("apac_mes")], axis=1).reset_index()
    cont.to_csv(AQUI / "tab_contagens.csv", sep=";", decimal=",", index=False)
    print(cont.to_string(index=False), "\n", info)

    analises = [
        ("Principal (registros, binomial negativa)", base, F_PRINCIPAL, "nb"),
        ("S1: só SC e RS", base[base.uf.isin(["SC", "RS"])], F_PRINCIPAL, "nb"),
        ("S2: Poisson", base, F_PRINCIPAL, "poisson"),
        ("S3: pacientes (APAC-mês)", basep, F_PRINCIPAL, "nb"),
        ("S4: 2022–2024", base[base.ano.between(2022, 2024)], F_PRINCIPAL, "nb"),
        ("S5: preditor da proposta original", base, F_ORIGINAL, "nb"),
    ]
    res = []
    for nome, dados, f, fam in analises:
        r = ajustar(dados.reset_index(drop=True), f, fam)
        r = {"analise": nome, **r}
        res.append(r)
        print(nome, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items() if k not in ("formula",)})
    res = pd.DataFrame(res)
    for k, v in info.items():
        res.loc[0, f"info_{k}"] = v
    res.round(4).to_csv(AQUI / "tab_resultados.csv", sep=";", decimal=",", index=False)
    figura(res[res.convergiu])
    p = res.iloc[0]
    if not p.convergiu:
        print("✗ o modelo principal não convergiu: sem decisão.")
        return 1
    print(f"Principal: I = {decimal_br(p.I, 3)} ({decimal_br(p.I_inf, 3)}–{decimal_br(p.I_sup, 3)}); H0 rejeitada = {p.h0_rejeitada}; direção {p.direcao}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
