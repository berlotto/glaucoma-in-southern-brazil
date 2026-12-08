"""Base territorial do DATASUS no bruto (plano 0014, tarefa 2).

Baixa do FTP (`ftp://ftp.datasus.gov.br/territorio/tabelas/<ano>/NN-base_territorial_<mesaa>.zip`) a revisão mais
recente da base territorial (ou a indicada em `--arquivo`) para `bruto/datasus/territorio/tabelas/<ano>/`, só leitura,
com uma linha em `bruto/datasus/manifest.jsonl`: URL, tamanho e data do FTP, SHA-256, data do download e número de
registros (`registros_tb_municip`: linhas de `tb_municip.csv`; `registros_sul_ativos`: municípios ativos de RS/SC/PR
com 7 dígitos, depois da mesma transformação que gerou o CSV vendorizado). Vazio é erro: zip sem `tb_municip.csv`,
sem linhas ou sem município do Sul para sem registrar.

Se o caminho já está no manifesto com o mesmo tamanho e data do FTP, não baixa de novo. Republicado = versão nova em
`_republicados/<data>/` (mesma regra de `src.bruto.datasus`).

`--conferir`: compara, município a município, a tabela montada a partir do zip do bruto com a cópia em uso
(`comum/data/regioes_saude_sul.csv`): mesmo conjunto de códigos de município, mesmo nome, UF, região de saúde
(nome; o CSV vendorizado não guarda o código da região, então o código da região é conferido contra o próprio zip
como informação, não contra a cópia), código e nome da macrorregião. Qualquer diferença: lista em
`planos/0014/002_diferencas_territorio.csv` e sai com código 1. Não troca o arquivo vendorizado em caso nenhum.

Uso: python -m src.bruto.base_territorial [--arquivo 06-base_territorial_jun26.zip] [--conferir]
"""
from __future__ import annotations

import argparse
import io
import re
import sys
import zipfile

import pandas as pd

from src.bruto.comum import Manifesto, Trava, agora, sha256, somente_leitura
from src.bruto.datasus import DESTINO, FTP_HOST, Remoto, _parse_linha, _retentar, baixar, conectar, mesmo_arquivo
from src.common.config import PLANOS_DIR
from src.common.regioes_saude import MUNICIP_CSV, VENDORED_CSV, montar_regioes_sul

DIR_FTP = "/territorio/tabelas"
RX_ZIP = re.compile(r"^\d{2}-base_territorial_.*\.zip$", re.I)
SAIDA_DIF = PLANOS_DIR / "0014" / "002_diferencas_territorio.csv"


def listar(arquivo: str | None) -> Remoto:
    """Remoto do zip pedido, ou do mais recente (ano mais recente com zip; maior prefixo NN de mês)."""
    def ls(d):
        linhas: list[str] = []
        f = conectar()
        try:
            f.retrlines(f"LIST {d}", linhas.append)
        finally:
            f.close()
        return [x for x in (_parse_linha(l) for l in linhas) if x]
    anos = sorted((n for n, t, _ in _retentar(lambda: ls(DIR_FTP), f"LIST {DIR_FTP}") if t is None and n.isdigit()), reverse=True)
    for ano in anos:
        d = f"{DIR_FTP}/{ano}"
        zips = sorted((x for x in _retentar(lambda: ls(d), f"LIST {d}") if x[1] is not None and RX_ZIP.match(x[0])), key=lambda x: x[0])
        if arquivo:
            zips = [x for x in zips if x[0] == arquivo]
        if zips:
            nome, tam, data = zips[-1]
            return Remoto("TERRITORIO", f"{d}/{nome}", f"territorio/tabelas/{ano}/{nome}", tam, data)
    raise SystemExit(f"✗ nenhum zip {'`' + arquivo + '`' if arquivo else 'NN-base_territorial_*.zip'} em ftp://{FTP_HOST}{DIR_FTP}/<ano>/")


def contar(caminho) -> dict:
    b = caminho.read_bytes()
    with zipfile.ZipFile(io.BytesIO(b)) as zf:
        if MUNICIP_CSV not in zf.namelist():
            raise SystemExit(f"✗ {caminho.name} não tem {MUNICIP_CSV}: vazio é erro")
        n = len(pd.read_csv(zf.open(MUNICIP_CSV), sep=";", dtype=str, encoding="utf-8"))
    sul = montar_regioes_sul(b)
    if n == 0 or len(sul) == 0:
        raise SystemExit(f"✗ {caminho.name}: {n} linhas em {MUNICIP_CSV}, {len(sul)} municípios do Sul: vazio é erro")
    return {"registros_tb_municip": n, "registros_sul_ativos": len(sul)}


def baixar_registrar(r: Remoto, man: Manifesto) -> dict:
    atual = man.estado.get(r.relativo)
    if mesmo_arquivo(atual, r):
        print(f"  já no bruto: {r.relativo} ({atual['baixado_em']})")
        return atual
    versao, relativo = 1, r.relativo
    if atual:
        versao = atual.get("versao", 1) + 1
        relativo = f"_republicados/{agora()[:10]}/{r.relativo}"
    destino = DESTINO / relativo
    baixar(r, destino)
    reg = {"caminho": r.relativo, "arquivo": relativo, "sistema": r.sistema, "url": f"ftp://{r.host}{r.caminho_ftp}",
           "tamanho": r.tamanho, "data_ftp": r.data_ftp, "sha256": sha256(destino), "baixado_em": agora(), "versao": versao,
           **contar(destino)}
    somente_leitura(destino)
    man.registrar(reg)
    print(f"  ✓ {destino} ({r.tamanho:,} bytes; {reg['registros_tb_municip']} linhas em {MUNICIP_CSV}; "
          f"{reg['registros_sul_ativos']} municípios do Sul)")
    return reg


def conferir(reg: dict) -> int:
    z = DESTINO / reg["arquivo"]
    if sha256(z) != reg["sha256"]:
        raise SystemExit(f"✗ {z} com SHA-256 diferente do manifesto")
    novo = montar_regioes_sul(z.read_bytes()).astype(str)
    usado = pd.read_csv(VENDORED_CSV, dtype=str)
    usado["codigo_municipio"] = usado.codigo_municipio.str.zfill(7)
    print(f"  cópia em uso: {len(usado)} municípios ({VENDORED_CSV.name}); zip {reg['caminho']}: {len(novo)}")
    m = usado.merge(novo, on="codigo_municipio", how="outer", suffixes=("_em_uso", "_ftp"), indicator=True)
    campos = ["nome_municipio", "uf", "regiao_saude", "codigo_macrorregiao_saude", "macrorregiao_saude"]
    linhas = []
    for _, x in m.iterrows():
        if x["_merge"] != "both":
            linhas.append({"codigo_municipio": x.codigo_municipio, "campo": "presença",
                           "em_uso": "sim" if x["_merge"] == "left_only" else "não", "ftp": "sim" if x["_merge"] == "right_only" else "não",
                           "nome": x.get("nome_municipio_em_uso") if x["_merge"] == "left_only" else x.get("nome_municipio_ftp")})
            continue
        for c in campos:
            if x[f"{c}_em_uso"] != x[f"{c}_ftp"]:
                linhas.append({"codigo_municipio": x.codigo_municipio, "campo": c, "em_uso": x[f"{c}_em_uso"], "ftp": x[f"{c}_ftp"],
                               "nome": x.nome_municipio_em_uso})
    print(f"  municípios em comum: {(m._merge == 'both').sum()}; só na cópia: {(m._merge == 'left_only').sum()}; só no FTP: {(m._merge == 'right_only').sum()}")
    por_uf = usado.groupby("uf").size().to_dict()
    print(f"  municípios por UF na cópia em uso: {por_uf}")
    if linhas:
        d = pd.DataFrame(linhas)
        SAIDA_DIF.parent.mkdir(parents=True, exist_ok=True)
        d.to_csv(SAIDA_DIF, index=False)
        print(f"✗ {len(d)} diferença(s) em {d.codigo_municipio.nunique()} município(s); lista em {SAIDA_DIF}")
        print(d.to_string(index=False))
        return 1
    print(f"✓ idêntica à cópia em uso nos {len(usado)} municípios: código, nome, UF, região de saúde, código e nome da macrorregião")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arquivo", help="nome do zip (padrão: o mais recente)")
    ap.add_argument("--conferir", action="store_true")
    a = ap.parse_args(argv)
    with Trava(DESTINO):
        man = Manifesto(DESTINO)
        reg = baixar_registrar(listar(a.arquivo), man)
    return conferir(reg) if a.conferir else 0


if __name__ == "__main__":
    sys.exit(main())
