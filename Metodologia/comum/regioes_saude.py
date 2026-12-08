"""Mapeamento município → região/macrorregião de saúde do Sul do Brasil (RS, SC, PR).

Vendoriza localmente um subconjunto da base territorial oficial do DATASUS
(`ftp://ftp.datasus.gov.br/territorio/tabelas/`) para não depender de rede não
versionada a cada execução da pipeline (mesmo padrão de `Metodologia/comum/municipios.py`).

Motivado pela decisão de granularidade de análise por macrorregião de saúde
(ver `Metodologia/00_planejamento/planos/0001_pipeline.md` §3): a extração continua por município, mas
a agregação para o dataset analítico final usa `macrorregiao_saude`.

Nota sobre a fonte: o pacote `base_territorial.zip` deixou de existir num
caminho fixo — o DATASUS agora publica uma revisão mensal versionada em
`territorio/tabelas/<ano>/<mes>-base_territorial_<mesabrev><ano2>.zip`
(confirmado em `Metodologia/00_planejamento/planos/0001/011_regioes_saude_investigar_fonte.md`).
`refresh_regioes_saude()` portanto localiza o zip mais recente via FTP em vez
de assumir uma URL fixa.
"""
from __future__ import annotations

import ftplib
import io
import re
import zipfile
from pathlib import Path

import pandas as pd

from src.common.config import SOUTH_BRAZIL_STATES

VENDORED_CSV = Path(__file__).resolve().parent / "data" / "regioes_saude_sul.csv"

FTP_HOST = "ftp.datasus.gov.br"
FTP_BASE_DIR = "territorio/tabelas"
ZIP_NAME_RE = re.compile(r"^\d{2}-base_territorial_.*\.zip$", re.IGNORECASE)

# Arquivos usados de dentro do zip e seus delimitadores/encodings reais
# (documentados na tarefa 011 — não uniformes dentro do próprio pacote:
# tb_regsaud.csv usa vírgula, os demais usam ponto e vírgula).
MUNICIP_CSV = "tb_municip.csv"
REL_MACSAUD_CSV = "rl_municip_macsaud.csv"
TB_MACSAUD_CSV = "tb_macsaud.csv"
REL_REGSAUD_CSV = "rl_municip_regsaud.csv"
TB_REGSAUD_CSV = "tb_regsaud.csv"


def _find_latest_zip_path() -> str:
    """Encontra o caminho FTP do zip da base territorial mais recente.

    Lista os diretórios de ano (mais recente primeiro) e, dentro de cada um,
    os zips `NN-base_territorial_*.zip` (mais recente primeiro por ordenação
    lexicográfica do prefixo numérico do mês); usa o primeiro ano com pelo
    menos um zip.
    """
    ftp = ftplib.FTP(FTP_HOST, timeout=60)
    try:
        ftp.login()
        ftp.cwd(FTP_BASE_DIR)
        year_dirs = sorted((d for d in ftp.nlst() if d.isdigit()), reverse=True)
        for year_dir in year_dirs:
            ftp.cwd(f"/{FTP_BASE_DIR}/{year_dir}")
            zips = sorted(f for f in ftp.nlst() if ZIP_NAME_RE.match(f))
            if zips:
                return f"{FTP_BASE_DIR}/{year_dir}/{zips[-1]}"
        raise FileNotFoundError(
            f"Nenhum zip 'NN-base_territorial_*.zip' encontrado em ftp://{FTP_HOST}/{FTP_BASE_DIR}/<ano>/"
        )
    finally:
        ftp.quit()


def _download_zip_bytes(zip_path: str) -> bytes:
    ftp = ftplib.FTP(FTP_HOST, timeout=60)
    buffer = io.BytesIO()
    try:
        ftp.login()
        ftp.retrbinary(f"RETR {zip_path}", buffer.write)
    finally:
        ftp.quit()
    return buffer.getvalue()


def refresh_regioes_saude() -> pd.DataFrame:
    """Rebusca a base territorial do DATASUS e revendoriza o mapeamento município → região/macrorregião de saúde do Sul."""
    zip_path = _find_latest_zip_path()
    df_sul = montar_regioes_sul(_download_zip_bytes(zip_path))
    VENDORED_CSV.parent.mkdir(parents=True, exist_ok=True)
    df_sul.to_csv(VENDORED_CSV, index=False)
    return df_sul


def montar_regioes_sul(zip_bytes: bytes) -> pd.DataFrame:
    """Tabela município → região/macrorregião de saúde do Sul a partir dos bytes do zip da base territorial
    (a mesma transformação que gerou o CSV vendorizado; usada também na conferência do plano 0014)."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        municip = pd.read_csv(zf.open(MUNICIP_CSV), sep=";", dtype=str, encoding="utf-8")
        rel_macsaud = pd.read_csv(zf.open(REL_MACSAUD_CSV), sep=";", dtype=str, encoding="utf-8")
        tb_macsaud = pd.read_csv(zf.open(TB_MACSAUD_CSV), sep=";", dtype=str, encoding="utf-8")
        rel_regsaud = pd.read_csv(zf.open(REL_REGSAUD_CSV), sep=";", dtype=str, encoding="utf-8")
        tb_regsaud = pd.read_csv(zf.open(TB_REGSAUD_CSV), sep=",", dtype=str, encoding="utf-8")

    # CO_MUNICDV é o código IBGE completo (7 dígitos); municípios "ignorados"
    # (registros placeholder por UF, sem instância real) têm CO_MUNICDV de 6
    # dígitos e ficam sem região/macrorregião associada — descartar. Também
    # descartar códigos extintos (CO_STATUS == "EXTIN", ex. codificação
    # anterior de município que se desmembrou de outro), que mantêm 7 dígitos
    # mas não têm região/macrorregião de saúde vigente associada e não
    # aparecem na lista corrente de municípios (`Metodologia/comum/municipios.py`).
    municip = municip[(municip["CO_MUNICDV"].str.len() == 7) & (municip["CO_STATUS"] == "ATIVO")].copy()

    sul = municip[municip["UF"].isin(SOUTH_BRAZIL_STATES)].copy()

    sul = sul.merge(rel_macsaud, on="CO_MUNICIP", how="left")
    sul = sul.merge(
        tb_macsaud[["CO_MACSAUD", "DS_NOME"]].rename(columns={"DS_NOME": "macrorregiao_saude"}),
        on="CO_MACSAUD",
        how="left",
    )
    sul = sul.merge(rel_regsaud, on="CO_MUNICIP", how="left")
    sul = sul.merge(
        tb_regsaud[["CO_REGSAUD", "DS_NOME"]].rename(columns={"DS_NOME": "regiao_saude"}),
        on="CO_REGSAUD",
        how="left",
    )

    sul = sul.rename(columns={
        "CO_MUNICDV": "codigo_municipio",
        "DS_NOME": "nome_municipio",
        "UF": "uf",
        "CO_MACSAUD": "codigo_macrorregiao_saude",
    })
    sul["codigo_municipio"] = sul["codigo_municipio"].str.zfill(7)

    df_sul = sul[[
        "codigo_municipio", "nome_municipio", "uf", "regiao_saude",
        "codigo_macrorregiao_saude", "macrorregiao_saude",
    ]].copy()
    return df_sul.sort_values(["uf", "nome_municipio"]).reset_index(drop=True)


def load_regioes_saude() -> pd.DataFrame:
    """Carrega o mapeamento vendorizado município → região/macrorregião de saúde do Sul; busca da fonte externa na primeira vez."""
    if not VENDORED_CSV.exists():
        return refresh_regioes_saude()
    df = pd.read_csv(VENDORED_CSV, dtype={"codigo_municipio": str})
    df["codigo_municipio"] = df["codigo_municipio"].str.zfill(7)
    return df


if __name__ == "__main__":
    regioes = refresh_regioes_saude()
    print(f"{len(regioes)} municípios de {'/'.join(SOUTH_BRAZIL_STATES)} vendorizados em {VENDORED_CSV}")
