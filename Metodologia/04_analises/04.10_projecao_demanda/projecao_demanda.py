"""Análise 04.10 — projeção da demanda até 2050 (plano 0007, tarefa 7).

Série (unidade principal): **pacientes em tratamento de glaucoma por APAC por mês** (APAC distintas por competência,
`comum/pacientes_apac.py`), definição ampliada, residência no Sul; valor anual = média mensal. Teto K(t) = pessoas
com glaucoma esperadas = população projetada por faixa × prevalência por faixa (Projeto Glaucoma, Tabela 3; plano 0010),
sensibilidade multiplicando o perfil por 2,5/3,4 e 4,3/3,4 (limites do IC95% global do estudo). A unidade
mudou porque PR fatura o tratamento como procedimento 03.03 e SC como dispensação 06.04 (análise 04.09).
Unidade secundária (a do prompt do plano 0007, saídas com sufixo `_atendimentos`): atendimentos do SIA sem a
dispensação 06.04, teto = pessoas esperadas × f (f = 2, 3, 4 por ano); não capta SC. O texto abaixo descreve a
secundária quando fala em f; na principal, f é substituído pelo multiplicador da prevalência. Ajuste no total do Sul e por estado;
janela 2014-01 a 2026-08 (o FTP do DataSUS vai até 2026-08; os meses de 2026 são completos, o ANO de 2026 não é:
nenhum total anual de 2026 entra em média ou teto).

Três cenários:
  1. **Demográfico**: taxas por faixa etária de 2023–2025 (registros ÷ população municipal, por UF) aplicadas à
     população projetada do IBGE (Projeções da População, revisão 2024, por UF × sexo × grupo quinquenal; bruto
     `ibge/projecao_2024/`). Faixa de incerteza: as mesmas contas com as taxas de cada ano de 2022 a 2025 (mín.–máx.).
  2. **Cobertura**: curva logística (forma de Verhulst, como no ajuste do orientador) com **teto epidemiológico
     fixo**, que resolve a falta de identificabilidade entre assíntota e ponto de inflexão:
         atendimentos(t) = K(t) · c(t) · sazonalidade(mês),   c(t) = 1 / (1 + exp(−r (t − t0)))
     K(t) = pessoas com glaucoma esperadas (prevalência por faixa da 04.09 × população projetada do IBGE) × f / 12,
     f = 2, 3 ou 4 atendimentos por pessoa por ano (sensibilidade; 3 = central). c(t) é a fração da demanda
     esperada que aparece como atendimento registrado.
     Estimação: mínimos quadrados não lineares no log, 11 efeitos de mês, **erro AR(1)** estimado junto
     (Levenberg–Marquardt via `scipy.optimize.least_squares`, método "lm"); intervalo de 95% por reamostragem
     em blocos de 12 meses dos resíduos (200 réplicas). Meses com resíduo padronizado > 4 no primeiro ajuste são
     excluídos e listados (o orientador excluiu set/2022 como ponto isolado).
  3. **Tendência linear** (plano 0009, tarefa 11): o modelo que a validação fora da amostra prefere (04.10,
     `validacao_projecao.py`: MAPE 7,1% contra 12,7% da logística no Sul). Mesma estimação (log, 11 efeitos de mês,
     erro AR(1), meses excluídos do ajuste central da logística) e mesmo intervalo por reamostragem em blocos, com
     gerador aleatório próprio (os intervalos da logística não mudam). Se a reta passar do teto central antes de 2050,
     o valor (e os limites do intervalo) é truncado no teto e o ano em que isso acontece é marcado.
  Comparação de forma funcional (mesma resposta, log, mesmo AR(1)): linear, exponencial, logística e Gompertz com
  o mesmo teto, por AIC, BIC e R² (este na escala original, que superestima o ajuste em série autocorrelacionada).

Macrorregiões: não se ajusta curva por macrorregião (3 parâmetros, ~12 anos: pedir demais dos dados). O volume de
cada estado é distribuído às macrorregiões pela participação de cada uma no cenário demográfico do estado
(taxas por faixa de 2023–2025 × população da macrorregião em 2025, mantida a participação na população do estado).

Entradas: cubo de glaucoma (mensal), população por faixa (etapa 03), projeção do IBGE (bruto), prevalência da 04.09.
Saídas: fig_projecao_cenarios.png, fig_projecao_sensibilidade_teto.png, tab_projecao_2030_2040_2050.csv,
tab_comparacao_modelos.csv, tab_parametros_logistica.csv, projecao_explorer.json (aba Projeção do Explorer).
Uso: python -m src.analises.projecao_demanda
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from src.common import taxas_glaucoma as T
from src.common.pacientes_apac import apac_mes, pacientes_mes_medio
from src.common.config import DATA_PROCESSED_DIR, DATA_ROOT_DIR, na_janela_analitica
from src.common.estilo_graficos import AZUL, CINZA, COR_UF, VERDE, VERMELHO, aplicar_estilo, decimal_br, formatar_eixo_milhar, milhar_br, salvar

AQUI = Path(__file__).resolve().parent
CUBO = DATA_PROCESSED_DIR / "glaucoma_cubo.parquet"
PROJ = DATA_ROOT_DIR / "bruto" / "ibge" / "projecao_2024" / "projecoes_2024_tab2_grupo_quinquenal.xlsx"
PREV = AQUI.parent / "04.09_atendimentos_esperados" / "prevalencia_referencia.csv"
INICIO = 2014
ANOS_TAXA = [2023, 2024, 2025]
UNIDADES = {
    # principal: pacientes em tratamento por APAC num mês (média do ano). Teto = pessoas com glaucoma esperadas;
    # sensibilidade: perfil de prevalência por idade × 2,5/3,4 e × 4,3/3,4 (IC95% global do Projeto Glaucoma; total central 3,4%).
    "pacientes": {"sufixo": "", "tetos": {"2,5": 2.5 / 3.4, "3,4": 1.0, "4,3": 4.3 / 3.4}, "central": "3,4", "por_mes": 1.0, "media": True,
                  "eixo": "Pacientes em tratamento por mês (média do ano)",
                  "rotulo_teto": "prevalência total no estudo de referência (%), perfil por idade",
                  "legenda_teto": lambda k: f"teto: perfil por idade, total de {k}%",
                  "unidade": "pacientes em tratamento de glaucoma por APAC num mês (média do ano; APAC distintas por competência), definição ampliada",
                  "nota_fig": "Pacientes = APAC distintas por competência com procedimento da definição ampliada (03.03, 03.01, 02.11 ou 06.04), média mensal do ano; residência. "
                              "Unidade escolhida porque PR fatura o tratamento como procedimento 03.03 e SC como dispensação 06.04: registros não são comparáveis. "
                              "Cobertura: logística com teto = pessoas com glaucoma esperadas (prevalência por faixa etária do Projeto Glaucoma)"},
    # secundária (a do prompt): atendimentos do SIA sem a 06.04; teto = pessoas esperadas × f atendimentos/ano.
    # Não capta o tratamento de SC (faturado como 06.04): ler só para PR e RS.
    "atendimentos": {"sufixo": "_atendimentos", "tetos": {"2": 2.0, "3": 3.0, "4": 4.0}, "central": "3", "por_mes": 1 / 12, "media": False,
                     "eixo": "Atendimentos por ano",
                     "rotulo_teto": "atendimentos por pessoa com glaucoma por ano",
                     "legenda_teto": lambda k: f"teto com {k} atendimentos/ano",
                     "unidade": "atendimentos por ano (registros do SIA, definição ampliada, sem dispensação 06.04)",
                     "nota_fig": "Atendimentos = registros do SIA na definição ampliada (CID ou procedimento), sem a dispensação 06.04; residência. "
                                 "ATENÇÃO: não capta SC, que fatura o tratamento como 06.04. Cobertura: logística com teto = pessoas com glaucoma esperadas × 3 atendimentos/ano"},
}
MARCOS = (2030, 2040, 2050)
ATE = 2050
N_BOOT = 200
SEMENTE = 20261203
TERRITORIOS = ["Sul", "RS", "SC", "PR"]
COR_T = {"Sul": "#222222", **COR_UF}

# grupos quinquenais do IBGE → faixas do estudo (15–19 dividido 3/5 para 0–17 e 2/5 para 18–29, idades simples supostas uniformes)
MAPA_FAIXA = {
    "00-04": {"0-17 anos": 1}, "05-09": {"0-17 anos": 1}, "10-14": {"0-17 anos": 1}, "15-19": {"0-17 anos": 0.6, "18-29 anos": 0.4},
    "20-24": {"18-29 anos": 1}, "25-29": {"18-29 anos": 1}, "30-34": {"30-39 anos": 1}, "35-39": {"30-39 anos": 1},
    "40-44": {"40-49 anos": 1}, "45-49": {"40-49 anos": 1}, "50-54": {"50-59 anos": 1}, "55-59": {"50-59 anos": 1},
    "60-64": {"60-69 anos": 1}, "65-69": {"60-69 anos": 1}, "70-74": {"70-79 anos": 1}, "75-79": {"70-79 anos": 1},
    "80-84": {"80+ anos": 1}, "85-89": {"80+ anos": 1}, "90+": {"80+ anos": 1},
}


# ------------------------------------------------------------------------------------------------ entradas
def projecao_ibge() -> pd.DataFrame:
    """uf, ano, faixa_etaria, populacao (ambos os sexos), revisão 2024."""
    x = pd.read_excel(PROJ, header=None)
    cab = x.iloc[5].tolist()
    d = x.iloc[6:].copy()
    d.columns = ["grupo", "sexo", "cod", "sigla", "local"] + [int(c) for c in cab[5:]]
    d = d[(d.sexo == "Ambos") & d.sigla.isin(T.UFS)]
    d["grupo"] = d.grupo.astype(str).str.strip()
    faltam = set(MAPA_FAIXA) - set(d.grupo)
    if faltam:
        raise SystemExit(f"✗ projeção do IBGE sem os grupos {faltam}")
    longa = d.melt(id_vars=["grupo", "sigla"], value_vars=[c for c in d.columns if isinstance(c, int)], var_name="ano", value_name="pop")
    partes = []
    for g, destino in MAPA_FAIXA.items():
        for faixa, peso in destino.items():
            s = longa[longa.grupo == g].assign(faixa_etaria=faixa, populacao=lambda z: z["pop"].astype(float) * peso)
            partes.append(s)
    p = pd.concat(partes).groupby(["sigla", "ano", "faixa_etaria"], as_index=False).populacao.sum().rename(columns={"sigla": "uf"})
    p["ano"] = p.ano.astype(int)
    return p


def prevalencia() -> pd.Series:
    p = pd.read_csv(PREV, sep=";", decimal=",", encoding="utf-8")
    return p.set_index("faixa_etaria").prevalencia_pct / 100


def serie_mensal(unidade: str, apac: pd.DataFrame) -> pd.DataFrame:
    """Série mensal por UF de residência: pacientes (APAC distintas no mês) ou atendimentos do SIA (ampliada, sem 06.04)."""
    if unidade == "pacientes":
        a = apac[apac.ano >= INICIO]
        s = a.groupby(["ano", "mes", "uf"]).size().unstack("uf").reindex(columns=T.UFS).fillna(0)
        s["Sul"] = s[T.UFS].sum(axis=1)
        return s.sort_index()
    c = pd.read_parquet(CUBO, columns=["fonte", "macrorregiao", "ano", "mes", "proc", "registros", "origem_caso"],
                        filters=[("fonte", "==", "SIA"), ("origem_caso", "in", list(T.DEFINICOES["ampliada"]))])
    c["proc"] = c.proc.astype(str)
    c["uf"] = c.macrorregiao.astype(str).str[:2]
    c = c[c.uf.isin(T.UFS) & ~c.proc.str.startswith("0604") & (c.ano.astype(int) >= INICIO)
          & na_janela_analitica(c.ano.astype(int), c.mes.astype(int))]  # janela analítica (plano 0011)
    s = c.groupby(["uf", "ano", "mes"]).registros.sum().unstack("uf").fillna(0)
    s["Sul"] = s[T.UFS].sum(axis=1)
    s.index = pd.MultiIndex.from_tuples([(int(a), int(m)) for a, m in s.index], names=["ano", "mes"])
    return s.sort_index()


# ------------------------------------------------------------------------------------------------ modelos
def forma(nome, p, t, logK):
    if nome == "linear":
        a, b = p
        nivel = a + b * (t - 2020)
        return np.log(np.clip(nivel, 1e-9, None))
    if nome == "exponencial":
        a, b = p
        return a + b * (t - 2020)
    r, t0 = p
    if nome == "logistica":
        return logK - np.logaddexp(0, -r * (t - t0))
    if nome == "gompertz":
        return logK - np.exp(-r * (t - t0))
    raise ValueError(nome)


def chute(nome, y, t, logK):
    if nome == "linear":
        b = np.polyfit(t - 2020, y, 1)
        return [b[1], b[0]]
    if nome == "exponencial":
        b = np.polyfit(t - 2020, np.log(y), 1)
        return [b[1], b[0]]
    c = np.clip(y / np.exp(logK), 1e-4, 0.95)
    return [0.15, float(t[-1] + np.log(1 / c[-1] - 1) / 0.15)]


def ajustar(nome, y, t, mes, logK, usar=None):
    """Mínimos quadrados no log com 11 efeitos de mês e AR(1) nos erros (φ estimado junto). Devolve dict."""
    usar = np.ones(len(y), bool) if usar is None else usar
    ly = np.log(y)
    M = np.zeros((len(y), 12))
    M[np.arange(len(y)), mes - 1] = 1
    M = M[:, 1:]  # janeiro = referência

    def resid_base(theta):
        p, s = theta[:2], theta[2:13]
        return ly - forma(nome, p, t, logK) - M @ s

    def inov(theta):
        e = resid_base(theta[:-1])
        phi = np.tanh(theta[-1])
        u = e[1:] - phi * e[:-1]
        ok = usar[1:] & usar[:-1]
        return u[ok]

    x0 = np.r_[chute(nome, y[usar], t[usar], logK[usar]), np.zeros(11), 0.5]
    f = least_squares(inov, x0, method="lm", max_nfev=20000)
    u = inov(f.x)
    n = len(u)
    sigma2 = float(u @ u / n)
    k = len(f.x) + 1  # + variância
    ll = -0.5 * n * (np.log(2 * np.pi * sigma2) + 1)
    e = resid_base(f.x[:-1])
    nivel_aj = np.exp(ly - e)
    r2 = 1 - np.sum((y[usar] - nivel_aj[usar]) ** 2) / np.sum((y[usar] - y[usar].mean()) ** 2)
    return {"nome": nome, "theta": f.x, "phi": float(np.tanh(f.x[-1])), "sigma": float(np.sqrt(sigma2)), "aic": 2 * k - 2 * ll,
            "bic": k * np.log(n) - 2 * ll, "r2": float(r2), "n": n, "resid": e, "ok": bool(f.success), "sazon": np.r_[0, f.x[2:13]]}


def prever(aj, t, mes, logK):
    p = aj["theta"][:2]
    return np.exp(forma(aj["nome"], p, t, logK) + aj["sazon"][mes - 1])


def bootstrap(nome, aj, y, t, mes, logK, usar, t_f, mes_f, logK_f, rng):
    """Reamostragem em blocos de 12 meses dos resíduos do log; refaz o ajuste e projeta. Devolve matriz (réplicas × meses futuros)."""
    ly_aj = np.log(y) - aj["resid"]
    e = aj["resid"] - aj["resid"].mean()
    n = len(e)
    out = []
    for _ in range(N_BOOT):
        idx = np.concatenate([np.arange(i, i + 12) for i in rng.integers(0, n - 12, size=n // 12 + 1)])[:n]
        yb = np.exp(ly_aj + e[idx])
        try:
            ab = ajustar(nome, yb, t, mes, logK, usar)
            out.append(prever(ab, t_f, mes_f, logK_f))
        except Exception:  # noqa: BLE001 — réplica que não converge é descartada e contada
            continue
    return np.array(out)


# ------------------------------------------------------------------------------------------------ principal
def main(unidade: str = "pacientes") -> int:
    U = UNIDADES[unidade]
    sfx = U["sufixo"]
    print(f"===== unidade: {unidade}")
    aplicar_estilo()
    rng = np.random.default_rng(SEMENTE)
    prev = prevalencia()
    proj = projecao_ibge()
    apac = apac_mes()
    serie = serie_mensal(unidade, apac)
    div = 12 if U["media"] else 1
    ult_ano, ult_mes = serie.index[-1]
    print(f"série {serie.index[0]}–{serie.index[-1]}; Sul em {ult_ano}: {milhar_br(serie.loc[ult_ano, 'Sul'].sum())} em {ult_mes} meses")

    # casos esperados por UF e ano (projeção do IBGE, 2014–2050)
    proj["casos"] = proj.populacao * proj.faixa_etaria.map(prev)
    casos = proj.groupby(["uf", "ano"]).casos.sum().unstack("uf")
    casos["Sul"] = casos[T.UFS].sum(axis=1)

    # cenário demográfico: taxas por faixa (registros ÷ pop municipal) × população projetada
    if unidade == "pacientes":
        reg = pacientes_mes_medio(["uf", "macrorregiao", "faixa_etaria", "ano"], apac).rename("registros").reset_index()
    else:
        reg = T.registros_residencia(("fonte", "proc", "faixa_etaria", "ano", "registros"), definicao="ampliada")
        reg = reg[(reg.fonte == "SIA") & ~reg.proc.str.startswith("0604")]
    pop = T.populacao()
    taxa = {}
    for a in [2022] + ANOS_TAXA:
        r_ = reg[reg.ano == a].groupby(["uf", "faixa_etaria"]).registros.sum()
        p_ = pop[pop.ano == a].groupby(["uf", "faixa_etaria"]).populacao.sum()
        taxa[a] = (r_ / p_).fillna(0)
    r_ = reg[reg.ano.isin(ANOS_TAXA)].groupby(["uf", "faixa_etaria"]).registros.sum()
    p_ = pop[pop.ano.isin(ANOS_TAXA)].groupby(["uf", "faixa_etaria"]).populacao.sum()
    taxa["base"] = (r_ / p_).fillna(0)
    pj = proj.set_index(["uf", "faixa_etaria", "ano"]).populacao
    anos_f = list(range(2026, ATE + 1))

    def demog(tx):
        v = pj.reset_index()
        v = v[v.ano.isin(anos_f)]
        v["vol"] = v.populacao * [tx.get((u, f), 0) for u, f in zip(v.uf, v.faixa_etaria)]
        d = v.groupby(["ano", "uf"]).vol.sum().unstack("uf")
        d["Sul"] = d[T.UFS].sum(axis=1)
        return d

    dem = demog(taxa["base"])
    dem_var = [demog(taxa[a]) for a in [2022] + ANOS_TAXA]
    dem_inf = pd.concat(dem_var).groupby(level=0).min()
    dem_sup = pd.concat(dem_var).groupby(level=0).max()

    # cenário de cobertura e comparação de modelos
    t_all = np.array([a + (m - 0.5) / 12 for a, m in serie.index])
    mes_all = np.array([m for _, m in serie.index])
    meses_f = [(a, m) for a in range(ult_ano, ATE + 1) for m in range(1, 13) if (a, m) > (ult_ano, ult_mes)]
    t_f = np.array([a + (m - 0.5) / 12 for a, m in meses_f])
    mes_fut = np.array([m for _, m in meses_f])
    ano_f = np.array([a for a, _ in meses_f])

    res, comp, params, excluidos = {}, [], [], []
    rng_lin = np.random.default_rng(SEMENTE + 1)  # gerador próprio: não altera as réplicas da logística
    for terr in TERRITORIOS:
        y = serie[terr].to_numpy(float)
        res[terr] = {"cob": {}}
        for f, mult in U["tetos"].items():
            K_ano = casos[terr] * mult * U["por_mes"]
            logK = np.log(K_ano.reindex([a for a, _ in serie.index]).to_numpy())
            logK_f = np.log(K_ano.reindex(ano_f).to_numpy())
            if np.any(y > np.exp(logK)):
                print(f"  {terr} f={f}: registros acima do teto em {int(np.sum(y > np.exp(logK)))} meses — logística inviável com esse teto")
            a0 = ajustar("logistica", y, t_all, mes_all, logK)
            z = a0["resid"] / a0["resid"].std()
            usar = np.abs(z) <= 4
            for (a, m), zz in zip(serie.index[~usar], z[~usar]):
                excluidos.append({"territorio": terr, "f": f, "ano": a, "mes": m, "residuo_padronizado": round(float(zz), 1)})
            aj = ajustar("logistica", y, t_all, mes_all, logK, usar)
            boot = bootstrap("logistica", aj, y, t_all, mes_all, logK, usar, t_f, mes_fut, logK_f, rng)
            central = prever(aj, t_f, mes_fut, logK_f)
            anual = pd.DataFrame({"ano": ano_f, "v": central}).groupby("ano").v.sum()
            banual = pd.DataFrame(boot.T, index=ano_f).groupby(level=0).sum()
            obs_parcial = serie.loc[ult_ano, terr].sum() if ult_mes < 12 else 0
            anual.loc[ult_ano] += obs_parcial
            banual.loc[ult_ano] += obs_parcial
            anual, banual = anual / div, banual / div
            res[terr]["cob"][f] = {"valor": anual, "inf": banual.quantile(0.025, axis=1), "sup": banual.quantile(0.975, axis=1),
                                   "teto": casos[terr].reindex(anual.index) * mult, "n_boot": len(boot)}
            r, t0 = aj["theta"][:2]
            params.append({"territorio": terr, "f": f, "r": r, "t0": t0, "phi_ar1": aj["phi"], "sigma_log": aj["sigma"], "r2": aj["r2"],
                           "replicas_validas": len(boot), "meses_excluidos": int((~usar).sum()),
                           "cobertura_2025": float(1 / (1 + np.exp(-r * (2025.5 - t0))))})
            if f == U["central"]:
                # cenário de tendência linear (plano 0009): mesmo erro, sazonalidade, meses excluídos e reamostragem
                al = ajustar("linear", y, t_all, mes_all, logK, usar)
                bl = bootstrap("linear", al, y, t_all, mes_all, logK, usar, t_f, mes_fut, logK_f, rng_lin)
                la = pd.DataFrame({"ano": ano_f, "v": prever(al, t_f, mes_fut, logK_f)}).groupby("ano").v.sum()
                lb = pd.DataFrame(bl.T, index=ano_f).groupby(level=0).sum()
                la.loc[ult_ano] += obs_parcial
                lb.loc[ult_ano] += obs_parcial
                la, lb = la / div, lb / div
                teto = casos[terr].reindex(la.index) * mult
                acima = la[la > teto]
                # validade do ajuste: no log, a reta só vale onde o nível a + b(t − 2020) é positivo; se ela cruza zero
                # dentro da janela de ajuste, os primeiros meses viram resíduos enormes (log de 1e-9) e o ajuste e as
                # réplicas degeneram. Nesse caso o cenário é marcado como inválido no território e fica sem intervalo.
                a_, b_ = al["theta"][:2]
                nivel_min = float(np.min(a_ + b_ * (t_all[usar] - 2020)))
                valido = nivel_min > 0
                res[terr]["lin"] = {"valor": la.clip(upper=teto), "inf": lb.quantile(0.025, axis=1).clip(upper=teto),
                                    "sup": lb.quantile(0.975, axis=1).clip(upper=teto), "teto": teto, "n_boot": len(bl),
                                    "ano_teto": int(acima.index.min()) if len(acima) else None,
                                    "sem_truncar": la, "valido": valido, "nivel_min": nivel_min,
                                    "replicas_phi_maior_0_95": None}
                if not valido:
                    print(f"  {terr}: reta cruza zero na janela de ajuste (nível mínimo {nivel_min:.0f}): tendência linear inválida, sem intervalo")
                    res[terr]["lin"]["inf"] = res[terr]["lin"]["sup"] = pd.Series(np.nan, index=la.index)
                for nome in ("linear", "exponencial", "logistica", "gompertz"):
                    try:
                        m_ = ajustar(nome, y, t_all, mes_all, logK, usar)
                        comp.append({"territorio": terr, "modelo": nome, "aic": m_["aic"], "bic": m_["bic"], "r2_escala_original": m_["r2"],
                                     "phi_ar1": m_["phi"], "convergiu": m_["ok"]})
                    except Exception as e:  # noqa: BLE001
                        comp.append({"territorio": terr, "modelo": nome, "erro": str(e)[:80]})
        res[terr]["obs"] = serie[terr].groupby(level="ano").sum() / div
        res[terr]["obs"] = res[terr]["obs"][res[terr]["obs"].index < ult_ano] if ult_mes < 12 else res[terr]["obs"]

    pd.DataFrame(comp).round(4).to_csv(AQUI / f"tab_comparacao_modelos{sfx}.csv", sep=";", decimal=",", index=False)
    pd.DataFrame(params).round(4).to_csv(AQUI / f"tab_parametros_logistica{sfx}.csv", sep=";", decimal=",", index=False)
    pd.DataFrame(excluidos, columns=["territorio", "f", "ano", "mes", "residuo_padronizado"]).to_csv(AQUI / f"tab_meses_excluidos{sfx}.csv", sep=";", decimal=",", index=False)
    cen = U["central"]
    mcen = U["tetos"][cen]

    # tabela 2030/2040/2050 (+ macrorregiões pelo cenário demográfico)
    linhas = []
    for terr in TERRITORIOS:
        for a in MARCOS:
            linhas.append({"territorio": terr, "cenario": "demografico", "f": "", "ano": a, "valor": dem.loc[a, terr], "inf": dem_inf.loc[a, terr],
                           "sup": dem_sup.loc[a, terr], "teto": casos.loc[a, terr] * mcen, "razao_teto": dem.loc[a, terr] / (casos.loc[a, terr] * mcen)})
            for f in U["tetos"]:
                c_ = res[terr]["cob"][f]
                linhas.append({"territorio": terr, "cenario": "cobertura", "f": f, "ano": a, "valor": c_["valor"][a], "inf": c_["inf"][a], "sup": c_["sup"][a],
                               "teto": c_["teto"][a], "razao_teto": c_["valor"][a] / c_["teto"][a]})
            l_ = res[terr]["lin"]
            linhas.append({"territorio": terr, "cenario": "tendencia linear", "f": cen, "ano": a, "valor": l_["valor"][a], "inf": l_["inf"][a],
                           "sup": l_["sup"][a], "teto": l_["teto"][a], "razao_teto": l_["valor"][a] / l_["teto"][a],
                           "ano_atinge_teto": l_["ano_teto"] if l_["ano_teto"] else "", "valor_sem_truncar": l_["sem_truncar"][a],
                           "observacao": "" if l_["valido"] else f"inválido: a reta cruza zero na janela de ajuste (nível mínimo {l_['nivel_min']:.0f}); não usar"})
    # macrorregiões: participação no cenário demográfico do estado (taxa por faixa × população da macro em 2025)
    pm = pop[pop.ano == 2025].groupby(["uf", "macrorregiao", "faixa_etaria"]).populacao.sum().reset_index()
    pm["vol"] = pm.populacao * [taxa["base"].get((u, f), 0) for u, f in zip(pm.uf, pm.faixa_etaria)]
    share = pm.groupby(["uf", "macrorregiao"]).vol.sum()
    share = share / share.groupby(level="uf").transform("sum")
    rot = T.rotulos_macro()
    for (u, mac), sh in share.items():
        for a in MARCOS:
            linhas.append({"territorio": rot.get(mac, mac), "cenario": "demografico (distribuído)", "f": "", "ano": a, "valor": dem.loc[a, u] * sh,
                           "inf": dem_inf.loc[a, u] * sh, "sup": dem_sup.loc[a, u] * sh})
            c_ = res[u]["cob"][cen]
            linhas.append({"territorio": rot.get(mac, mac), "cenario": "cobertura (distribuído)", "f": cen, "ano": a, "valor": c_["valor"][a] * sh,
                           "inf": c_["inf"][a] * sh, "sup": c_["sup"][a] * sh})
    tab = pd.DataFrame(linhas)
    tab = tab.rename(columns={"f": "teto_cenario"})
    tab.round(3).to_csv(AQUI / f"tab_projecao_2030_2040_2050{sfx}.csv", sep=";", decimal=",", index=False)

    # ---------------------------------------------------------------- figuras
    def painel(ax, terr, so_cobertura=False):
        o = res[terr]["obs"]
        ax.plot(o.index, o.values, color="#222222", linewidth=2.2, label="observado")
        if not so_cobertura:
            ax.plot(dem.index, dem[terr], color=AZUL, linewidth=2, linestyle="--", label="cenário demográfico")
            ax.fill_between(dem.index, dem_inf[terr], dem_sup[terr], color=AZUL, alpha=0.12, linewidth=0)
            c_ = res[terr]["cob"][cen]
            ax.plot(c_["valor"].index, c_["valor"], color=VERMELHO, linewidth=2, linestyle=":", label="cenário de cobertura")
            ax.fill_between(c_["valor"].index, c_["inf"], c_["sup"], color=VERMELHO, alpha=0.12, linewidth=0)
            l_ = res[terr]["lin"]
            ax.plot(l_["valor"].index, l_["valor"], color=VERDE, linewidth=1.8, linestyle="-." if l_["valido"] else (0, (1, 3)),
                    alpha=1 if l_["valido"] else 0.5, label="tendência linear")
            if not l_["valido"]:
                ax.text(0.02, 0.55, "tendência linear inválida\n(reta cruza zero no ajuste)", transform=ax.transAxes, fontsize=5.8, color=VERDE)
            ax.fill_between(l_["valor"].index, l_["inf"], l_["sup"], color=VERDE, alpha=0.12, linewidth=0)
            if l_["ano_teto"]:
                ax.axvline(l_["ano_teto"], color=VERDE, linewidth=0.7, linestyle=":")
            ax.plot(c_["teto"].index, c_["teto"], color=CINZA, linewidth=1, label=U["legenda_teto"](cen))
        formatar_eixo_milhar(ax)
        ax.set_xlim(INICIO, ATE)
        ax.tick_params(labelsize=6.5)
        ax.set_title(terr, loc="left", fontweight="bold", fontsize=8.5, pad=4)

    fig = plt.figure(figsize=(6.3, 6.4))
    gs = fig.add_gridspec(2, 3, height_ratios=[1.35, 1])
    ax0 = fig.add_subplot(gs[0, :])
    painel(ax0, "Sul")
    ax0.legend(loc="upper left", fontsize=6.3)
    ax0.set_ylabel(U["eixo"], fontsize=7)
    for j, u in enumerate(T.UFS):
        painel(fig.add_subplot(gs[1, j]), u)
    tit = "Pacientes em tratamento de glaucoma por APAC" if unidade == "pacientes" else "Atendimentos de glaucoma no SIA (sem 06.04)"
    fig.suptitle(f"{tit}: observado e cenários até 2050", x=0.02, ha="left", fontweight="bold", fontsize=9)
    fig.tight_layout(rect=(0, 0.17, 1, 0.97), h_pad=0.8, w_pad=0.6)
    anos_teto = "; ".join(f"{t_} em {res[t_]['lin']['ano_teto']}" for t_ in TERRITORIOS if res[t_]["lin"]["ano_teto"]) or "nenhum território"
    fig.text(0.02, 0.15, U["nota_fig"] + ". Faixas = 95% por reamostragem em blocos de 12 meses. Demográfico: taxas por idade de "
             "2023–2025 × população projetada (IBGE, revisão 2024); faixa = taxas de 2022 a 2025. Tendência linear: mesmo erro AR(1) e sazonalidade da "
             f"logística; truncada no teto (linha vertical = ano em que o atinge: {anos_teto}); inválida onde a reta cruza zero dentro da janela de ajuste "
             f"({', '.join(t_ for t_ in TERRITORIOS if not res[t_]['lin']['valido']) or 'nenhum'}: pontilhada, sem faixa). A validação fora da amostra (2023–2025) favorece a reta; "
             "a logística é o limite superior. Prevalência por faixa etária do Projeto Glaucoma (Sakata et al., 2007).",
             fontsize=5.9, color="#555555", va="top", wrap=True)
    salvar(fig, AQUI / f"fig_projecao_cenarios{sfx}.png", dpi=300)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(12, 5.2))
    painel(ax, "Sul", so_cobertura=True)
    for f, cor in zip(U["tetos"], ("#E9A27E", VERMELHO, "#6E2102")):
        c_ = res["Sul"]["cob"][f]
        ax.plot(c_["valor"].index, c_["valor"], color=cor, linewidth=2, linestyle=":", label="cobertura, " + U["legenda_teto"](f))
        ax.fill_between(c_["valor"].index, c_["inf"], c_["sup"], color=cor, alpha=0.10, linewidth=0)
        ax.plot(c_["teto"].index, c_["teto"], color=cor, linewidth=0.9, alpha=0.7)
    ax.legend(loc="upper left")
    ax.set_ylabel(U["eixo"])
    ax.set_title("Sul: sensibilidade do cenário de cobertura ao teto (linhas finas: tetos)", loc="left", fontweight="bold", fontsize=12)
    salvar(fig, AQUI / f"fig_projecao_sensibilidade_teto{sfx}.png")
    plt.close(fig)

    # ---------------------------------------------------------------- JSON do Explorer
    def num_js(v):  # NaN/inf não são JSON válido: viram null (o Explorer desenha lacuna)
        return None if v is None or not np.isfinite(v) else round(float(v), 1)

    def serie_js(s, inf=None, sup=None):
        out = {"anos": [int(a) for a in s.index], "valor": [num_js(v) for v in s.values]}
        if inf is not None:
            out["inf"] = [num_js(v) for v in inf.reindex(s.index).values]
            out["sup"] = [num_js(v) for v in sup.reindex(s.index).values]
        return out

    js = {"unidade": U["unidade"], "rotulo_teto": U["rotulo_teto"], "teto_central": cen,
          "nota": "Cenário demográfico: taxas por idade atuais × população projetada (IBGE 2024). Cenário de cobertura: logística com teto epidemiológico. "
                  "Prevalência por faixa etária do Projeto Glaucoma (Sakata et al., 2007, tabela 3; transcrição conferida contra o PDF).",
          "figuras": [f"fig_projecao_cenarios{sfx}.png", f"fig_projecao_sensibilidade_teto{sfx}.png"], "territorios": {}}
    for terr in TERRITORIOS:
        d = {"observado": serie_js(res[terr]["obs"]), "demografico": serie_js(dem[terr], dem_inf[terr], dem_sup[terr]), "cobertura": {}, "razao_teto": {},
             "tendencia_linear": {**serie_js(res[terr]["lin"]["valor"], res[terr]["lin"]["inf"], res[terr]["lin"]["sup"]), "ano_atinge_teto": res[terr]["lin"]["ano_teto"]}}
        for f in U["tetos"]:
            c_ = res[terr]["cob"][f]
            s = serie_js(c_["valor"], c_["inf"], c_["sup"])
            s["teto"] = [num_js(v) for v in c_["teto"].values]
            d["cobertura"][str(f)] = s
            d["razao_teto"][str(f)] = {str(a): {"projetado": float(c_["valor"][a]), "teto": float(c_["teto"][a]), "razao": float(c_["valor"][a] / c_["teto"][a])} for a in MARCOS}
        js["territorios"][terr] = d
    (AQUI / f"projecao_explorer{sfx}.json").write_text(json.dumps(js, ensure_ascii=False, allow_nan=False), encoding="utf-8")

    print(pd.DataFrame(params).round(3).to_string(index=False))
    print(pd.DataFrame(comp).round(1).to_string(index=False))
    print(tab[tab.territorio.isin(TERRITORIOS)].round(2).to_string(index=False))
    print("meses excluídos:", excluidos)
    print("observado anual Sul:", res["Sul"]["obs"].round(0).to_dict())
    return 0


if __name__ == "__main__":
    sys.exit(main("pacientes") or main("atendimentos"))
