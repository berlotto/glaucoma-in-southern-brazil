"""Captura de estimativas de população residente por município (RS, SC, PR) via API SIDRA do IBGE.

Fonte anual, não diária — a série cobre 2010-2025 usando duas fontes complementares
(avaliação completa em Metodologia/00_planejamento/duvidas/0002_populacao_ibge_responde.md):
  - Tabela SIDRA 6579 (variável 9324, "População residente estimada"): a maioria dos
    anos, mas com buracos estruturais em anos de censo/contagem (2007, 2010, 2022, 2023
    ausentes — o IBGE substitui a estimativa pelo resultado do censo/contagem nesses anos).
  - Tabela SIDRA 200 (variável 93), ano 2010: resultado do Censo Demográfico 2010.
  - Tabela SIDRA 9514 (variável 93), ano 2022: resultado do Censo Demográfico 2022.
2007 e 2023 permanecem sem estimativa (fora do período de estudo 2010-2025, ou sem
tabela SIDRA equivalente identificada) — só 2010 e 2022 foram complementados, decisão
registrada em Metodologia/00_planejamento/planos/0002/003_decisao_preenchimento_buracos_populacao.md.

Sem manifesto incremental (ao contrário de POWER/SUS/INMET/ozônio): esta fonte é anual
e barata — 3 UFs x (1 chamada de estimativa "p/all" + até 2 chamadas de censo) = no
máximo 9 chamadas HTTP para todo o histórico 2010-2025. Não há economia real a proteger
com cache incremental; cada execução rebusca tudo e sobrescreve o CSV de saída. Decisão
registrada em Metodologia/00_planejamento/planos/0002/004_implementar_extrator_populacao.md.

Uso:
    python -m src.extract_populacao_ibge                        # todas as UFs, 2010-ano corrente
    python -m src.extract_populacao_ibge --uf RS
    python -m src.extract_populacao_ibge --start-ano 2015 --end-ano 2020
"""
from __future__ import annotations

import argparse
import sys
import time
import traceback

import pandas as pd
import requests

from src.common.config import IBGE_POPULACAO_DIR, SOUTH_BRAZIL_STATES, STUDY_START_DATE, ensure_data_dirs, today
from src.common.municipios import UF_CODE_TO_SIGLA, load_municipios

SIDRA_BASE_URL = "https://apisidra.ibge.gov.br/values"

# Tabela 6579 (Estimativas de População), variável 9324 — cobre a maioria dos anos,
# mas tem buracos estruturais em 2007/2010/2022/2023 (ver docstring do módulo).
TABELA_ESTIMATIVA = "6579"
VARIAVEL_ESTIMATIVA = "9324"

# Tabelas de censo, usadas só para preencher os buracos que caem dentro do período de
# estudo (2010-2025) — ver Metodologia/00_planejamento/planos/0002/003_decisao_preenchimento_buracos_populacao.md.
TABELAS_CENSO: dict[int, tuple[str, str]] = {
    2010: ("200", "93"),
    2022: ("9514", "93"),
}

SIGLA_TO_UF_CODE = {sigla: codigo for codigo, sigla in UF_CODE_TO_SIGLA.items()}

MAX_TENTATIVAS = 3
ESPERA_ENTRE_CHAMADAS_S = 0.5


def _get_com_retry(url: str) -> list[dict]:
    ultimo_erro: Exception | None = None
    for tentativa in range(1, MAX_TENTATIVAS + 1):
        try:
            resp = requests.get(url, timeout=60)
            resp.raise_for_status()
            dados = resp.json()
            return dados[1:]  # primeira linha da resposta SIDRA é cabeçalho de metadados, não dado
        except Exception as e:
            ultimo_erro = e
            print(f"    tentativa {tentativa}/{MAX_TENTATIVAS} falhou: {str(e)[:100]}")
            time.sleep(2 ** tentativa)
    raise ultimo_erro


def _parse_valor_sidra(bruto: str) -> int | None:
    """Converte o campo `V` da resposta SIDRA para int, ou `None` se for um dos
    marcadores de ausência do IBGE (`...`, `..`, `-`, `X`) — não é erro de captura,
    é o próprio SIDRA reportando que não há dado para aquele município/ano/variável
    (ex. município ainda não emancipado, ou dado omitido)."""
    try:
        return int(bruto)
    except (TypeError, ValueError):
        return None


def _buscar_estimativas_uf(codigo_uf: int, start_ano: int, end_ano: int) -> pd.DataFrame:
    """Busca a tabela 6579 (estimativa intercensitária) para uma UF, todos os anos de uma vez."""
    url = f"{SIDRA_BASE_URL}/t/{TABELA_ESTIMATIVA}/n6/in%20n3%20{codigo_uf}/v/{VARIAVEL_ESTIMATIVA}/p/all"
    linhas = _get_com_retry(url)
    registros = [
        {
            "codigo_municipio": linha["D1C"],
            "ano": int(linha["D3C"]),
            "populacao_estimada": _parse_valor_sidra(linha["V"]),
            "fonte_estimativa": "estimativa_intercensitaria",
        }
        for linha in linhas
        if start_ano <= int(linha["D3C"]) <= end_ano
    ]
    df = pd.DataFrame(registros, columns=["codigo_municipio", "ano", "populacao_estimada", "fonte_estimativa"])
    sem_valor = int(df["populacao_estimada"].isna().sum())
    if sem_valor:
        print(f"[{sem_valor} sem valor no SIDRA] ", end="")
    return df


def _buscar_censo_uf(codigo_uf: int, ano: int, tabela: str, variavel: str) -> pd.DataFrame:
    """Busca uma tabela de censo (200 ou 9514) para uma UF, um ano fixo."""
    url = f"{SIDRA_BASE_URL}/t/{tabela}/n6/in%20n3%20{codigo_uf}/v/{variavel}/p/{ano}"
    linhas = _get_com_retry(url)
    registros = [
        {
            "codigo_municipio": linha["D1C"],
            "ano": ano,
            "populacao_estimada": _parse_valor_sidra(linha["V"]),
            "fonte_estimativa": "censo",
        }
        for linha in linhas
    ]
    df = pd.DataFrame(registros, columns=["codigo_municipio", "ano", "populacao_estimada", "fonte_estimativa"])
    sem_valor = int(df["populacao_estimada"].isna().sum())
    if sem_valor:
        print(f"[{sem_valor} sem valor no SIDRA] ", end="")
    return df


def sync_uf(uf: str, municipios_uf: pd.DataFrame, start_ano: int, end_ano: int) -> pd.DataFrame:
    codigo_uf = SIGLA_TO_UF_CODE[uf]

    print(f"  - {uf}: buscando estimativas ({start_ano}-{end_ano}) ...", end=" ", flush=True)
    df_estimativas = _buscar_estimativas_uf(codigo_uf, start_ano, end_ano)
    print(f"{len(df_estimativas)} registros")
    time.sleep(ESPERA_ENTRE_CHAMADAS_S)

    partes = [df_estimativas]
    for ano_censo, (tabela, variavel) in TABELAS_CENSO.items():
        if start_ano <= ano_censo <= end_ano:
            print(f"  - {uf}: buscando censo {ano_censo} (tabela {tabela}) ...", end=" ", flush=True)
            df_censo = _buscar_censo_uf(codigo_uf, ano_censo, tabela, variavel)
            print(f"{len(df_censo)} registros")
            partes.append(df_censo)
            time.sleep(ESPERA_ENTRE_CHAMADAS_S)

    df = pd.concat(partes, ignore_index=True)
    df = df.merge(municipios_uf[["codigo_municipio", "nome_municipio", "uf"]], on="codigo_municipio", how="left")
    df = df.sort_values(["ano", "codigo_municipio"]).reset_index(drop=True)
    df = df[["codigo_municipio", "nome_municipio", "uf", "ano", "populacao_estimada", "fonte_estimativa"]]

    out_path = IBGE_POPULACAO_DIR / f"{uf}.csv"
    df.to_csv(out_path, index=False)
    return df


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--uf", default=",".join(SOUTH_BRAZIL_STATES), help="UFs separadas por vírgula")
    parser.add_argument("--start-ano", type=int, default=STUDY_START_DATE.year, help="Ano inicial")
    parser.add_argument("--end-ano", type=int, default=today().year, help="Ano final")
    args = parser.parse_args(argv)

    ensure_data_dirs()
    estados = [uf.strip().upper() for uf in args.uf.split(",") if uf.strip()]
    municipios = load_municipios()

    print("=" * 70)
    print("CAPTURA DE POPULAÇÃO MUNICIPAL ESTIMADA (IBGE / SIDRA)")
    print(f"Estados: {', '.join(estados)} | Período: {args.start_ano}-{args.end_ano}")
    print("=" * 70)

    erros = 0
    for uf in estados:
        try:
            municipios_uf = municipios[municipios["uf"] == uf]
            df = sync_uf(uf, municipios_uf, args.start_ano, args.end_ano)
            sem_nome = int(df["nome_municipio"].isna().sum())
            if sem_nome:
                print(f"  ! {uf}: {sem_nome} registro(s) sem nome_municipio — merge com municipios_sul.csv falhou (bug, não ausência do SIDRA)")
        except Exception:
            erros += 1
            print(f"  x falha em {uf}:")
            traceback.print_exc()

    print("=" * 70)
    print(f"Concluído. {erros} UF(s) com erro.")
    return 1 if erros and erros == len(estados) else 0


if __name__ == "__main__":
    sys.exit(main())
