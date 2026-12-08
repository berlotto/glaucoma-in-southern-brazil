"""Lista canônica de municípios do Sul do Brasil (RS, SC, PR) com coordenadas.

Vendoriza localmente um subconjunto do CSV público `kelvins/Municipios-Brasileiros`
para não depender de rede não versionada a cada execução da pipeline (ver
Metodologia/01_extracao/PIPELINE.md). Reaproveitada por doutorado/Metodologia/01_extracao/extract_power.py e Metodologia/01_extracao/extract_sus.py.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.common.config import SOUTH_BRAZIL_STATES

VENDORED_CSV = Path(__file__).resolve().parent / "data" / "municipios_sul.csv"
SOURCE_URL = "https://raw.githubusercontent.com/kelvins/Municipios-Brasileiros/main/csv/municipios.csv"

COLUMN_RENAME = {
    "codigo_ibge": "codigo_municipio",
    "nome": "nome_municipio",
    "latitude": "latitude",
    "longitude": "longitude",
}

# A fonte deixou de publicar uma coluna "uf" (sigla) — agora só tem "codigo_uf"
# (código numérico IBGE da UF). Mapeamos os 3 códigos de interesse (estável,
# são os códigos oficiais IBGE de UF, não mudam) em vez de depender de uma
# coluna que a fonte pode voltar a renomear.
UF_CODE_TO_SIGLA = {41: "PR", 42: "SC", 43: "RS"}


def refresh_municipios() -> pd.DataFrame:
    """Rebusca a lista de municípios do Brasil na fonte externa e revendoriza o subconjunto do Sul."""
    df = pd.read_csv(SOURCE_URL, encoding="utf-8")
    df = df.rename(columns=COLUMN_RENAME)
    df["codigo_municipio"] = df["codigo_municipio"].astype(str).str.zfill(7)
    df["uf"] = df["codigo_uf"].map(UF_CODE_TO_SIGLA)
    df_sul = df[df["uf"].isin(SOUTH_BRAZIL_STATES)].copy()
    df_sul = df_sul[["codigo_municipio", "nome_municipio", "uf", "latitude", "longitude"]]
    df_sul = df_sul.sort_values(["uf", "nome_municipio"]).reset_index(drop=True)

    VENDORED_CSV.parent.mkdir(parents=True, exist_ok=True)
    df_sul.to_csv(VENDORED_CSV, index=False)
    return df_sul


def load_municipios() -> pd.DataFrame:
    """Carrega a lista vendorizada de municípios do Sul; busca da fonte externa na primeira vez."""
    if not VENDORED_CSV.exists():
        return refresh_municipios()
    df = pd.read_csv(VENDORED_CSV, dtype={"codigo_municipio": str})
    df["codigo_municipio"] = df["codigo_municipio"].str.zfill(7)
    return df


if __name__ == "__main__":
    municipios = refresh_municipios()
    print(f"{len(municipios)} municípios de {'/'.join(SOUTH_BRAZIL_STATES)} vendorizados em {VENDORED_CSV}")
