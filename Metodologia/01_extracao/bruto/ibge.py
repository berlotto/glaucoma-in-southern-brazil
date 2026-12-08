"""Bruto do IBGE: respostas das APIs SIDRA e de malhas, guardadas como vieram (plano 0004, fase 2).

Escopo (municípios de RS, SC e PR, códigos de UF 43, 42, 41):
  - `sidra/6579_estimativas/<UF>.json`: estimativas anuais de população (tabela 6579, var 9324),
    todos os anos (2001 →). É a fonte de `Metodologia/01_extracao/extract_populacao_ibge.py`.
  - `sidra/200_censo/<UF>_<ano>_sexo<c>.json`: censos 1970, 1980, 1991, 2000 e 2010 (tabela 200,
    var 93), por sexo (0 total, 4 homens, 5 mulheres) × 50 grupos de idade (c58), situação total.
    O de 2010 total é a fonte do preenchimento de 2010 no extrator; a estrutura etária é para
    padronização por idade (glaucoma depende fortemente da idade).
  - `sidra/9514_censo2022/<UF>_sexo<c>.json`: censo 2022 (tabela 9514, var 93), por sexo
    (6794 total, 4, 5) × idade em anos (c287, 134 categorias), forma de declaração total.
  - `projecao_2024/projecoes_2024_tab2_grupo_quinquenal.xlsx`: Projeções da População, revisão 2024 (pós-Censo
    2022), Brasil e UFs, por sexo × grupo quinquenal, até 2070. Não está na API do SIDRA (lá só a revisão 2018,
    tabela 7358); vem do FTP do IBGE. Usada na projeção da demanda (plano 0007, tarefa 7). Não há projeção
    municipal oficial.
  - `malhas/municipios_<UF>.geojson` e `malhas/ufs_brasil.geojson`: API de malhas v3, qualidade
    intermediária (as mesmas URLs de `doutorado/Metodologia/comum/malhas_municipais.py` e
    `doutorado/Metodologia/03_base_analitica/build_ozonio_ufs_brasil.py`).
Cada consulta fica abaixo do limite de 100 mil valores do SIDRA (por isso a divisão por UF e sexo).

Conferência: status 200, JSON válido; SIDRA = lista com cabeçalho e ao menos 1 linha de dados;
malha = FeatureCollection com feições. SHA-256 no manifesto. O SIDRA não publica ETag nem data:
numa execução nova, cada consulta é refeita e, se os bytes mudarem, a resposta nova vira versão
em `_republicados/<data>/`, sem tocar na anterior.

Uso:
    python -m src.bruto.ibge --listar
    python -m src.bruto.ibge
    python -m src.bruto.ibge --conferir
    python -m src.bruto.ibge --apenas projecao_2024   # só as consultas cujo caminho começa assim
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import date

import requests

from src.bruto.comum import BRUTO_DIR, Manifesto, Trava, agora, sha256, somente_leitura

DESTINO = BRUTO_DIR / "ibge"
SIDRA = "https://apisidra.ibge.gov.br/values"
MALHAS = "https://servicodados.ibge.gov.br/api/v3/malhas"
PROJECAO_2024 = "https://ftp.ibge.gov.br/Projecao_da_Populacao/Projecao_da_Populacao_2024"
UFS = {"RS": 43, "SC": 42, "PR": 41}
CENSOS_200 = (1970, 1980, 1991, 2000, 2010)
TENTATIVAS = 5


def consultas() -> list[tuple[str, str, str]]:
    """(caminho relativo, URL, tipo)."""
    out = []
    for uf, c in UFS.items():
        terr = f"n6/in%20n3%20{c}"
        out.append((f"sidra/6579_estimativas/{uf}.json", f"{SIDRA}/t/6579/{terr}/v/9324/p/all", "sidra"))
        for ano in CENSOS_200:
            for s in (0, 4, 5):
                out.append((f"sidra/200_censo/{uf}_{ano}_sexo{s}.json",
                            f"{SIDRA}/t/200/{terr}/v/93/p/{ano}/c2/{s}/c1/0/c58/all", "sidra"))
        for s in (6794, 4, 5):
            out.append((f"sidra/9514_censo2022/{uf}_sexo{s}.json",
                        f"{SIDRA}/t/9514/{terr}/v/93/p/2022/c2/{s}/c287/all/c286/113635", "sidra"))
        out.append((f"malhas/municipios_{uf}.geojson",
                    f"{MALHAS}/estados/{c}?formato=application/vnd.geo%2Bjson&intrarregiao=municipio&qualidade=intermediaria",
                    "malha"))
    out.append(("malhas/ufs_brasil.geojson",
                f"{MALHAS}/paises/BR?formato=application/vnd.geo%2Bjson&qualidade=intermediaria&intrarregiao=UF", "malha"))
    out.append(("projecao_2024/projecoes_2024_tab2_grupo_quinquenal.xlsx",
                f"{PROJECAO_2024}/projecoes_2024_tab2_grupo_quinquenal.xlsx", "xlsx"))
    return out


def _valida(conteudo: bytes, tipo: str) -> int:
    if tipo == "xlsx":
        import io
        import openpyxl
        if conteudo[:2] != b"PK":
            raise ValueError("não é xlsx (zip)")
        wb = openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True)
        return sum(ws.max_row or 0 for ws in wb.worksheets)
    d = json.loads(conteudo)
    if tipo == "sidra":
        if not isinstance(d, list) or len(d) < 2:
            raise ValueError(f"SIDRA sem linhas de dados ({str(d)[:120]})")
        return len(d) - 1
    if d.get("type") != "FeatureCollection" or not d.get("features"):
        raise ValueError("malha sem feições")
    return len(d["features"])


def buscar(url: str, tipo: str) -> tuple[bytes, int]:
    erro = None
    for t in range(TENTATIVAS):
        try:
            r = requests.get(url, timeout=300)
            r.raise_for_status()
            return r.content, _valida(r.content, tipo)
        except (OSError, ValueError, requests.RequestException) as e:
            erro = e
            espera = min(10 * 2 ** t, 300)
            print(f"  ⚠️ {url[:90]}: {str(e)[:90]} — nova tentativa em {espera}s", flush=True)
            time.sleep(espera)
    raise RuntimeError(f"{url}: falhou {TENTATIVAS}x ({erro})")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--listar", action="store_true")
    ap.add_argument("--conferir", action="store_true")
    ap.add_argument("--forcar-trava", action="store_true")
    ap.add_argument("--apenas", default=None, help="só as consultas cujo caminho relativo começa com isto")
    a = ap.parse_args(argv)

    lista = [c for c in consultas() if not a.apenas or c[0].startswith(a.apenas)]
    with Trava(DESTINO, a.forcar_trava):
        man = Manifesto(DESTINO)
        if a.listar:
            for rel, url, _ in lista:
                print(f"  {'✓' if rel in man.estado else ' '} {rel}  {url}")
            print(f"{len(lista)} consultas; {sum(r in man.estado for r, _, _ in lista)} já no bruto.")
            return 0
        if a.conferir:
            prob = 0
            for rel, e in sorted(man.estado.items()):
                p = DESTINO / e["arquivo"]
                if not p.exists() or sha256(p) != e["sha256"]:
                    print(f"  {'SUMIU' if not p.exists() else 'CORROMPIDO'} {rel}")
                    prob += 1
            faltam = [r for r, _, _ in lista if r not in man.estado]
            for r in faltam:
                print(f"  FALTA {r}")
            print(f"Conferência: {prob + len(faltam)} problema(s).")
            return 1 if prob or faltam else 0

        erros, cont = [], {"novo": 0, "igual": 0, "republicado": 0}
        for i, (rel, url, tipo) in enumerate(lista, 1):
            try:
                conteudo, linhas = buscar(url, tipo)
            except RuntimeError as e:
                erros.append(str(e))
                print(f"  ✗ {rel}: {str(e)[:120]}", flush=True)
                continue
            h = hashlib.sha256(conteudo).hexdigest()
            atual = man.estado.get(rel)
            if atual and atual["sha256"] == h:
                cont["igual"] += 1
                continue
            versao = (atual.get("versao", 1) + 1) if atual else 1
            arquivo = f"_republicados/{date.today().isoformat()}/{rel}" if atual else rel
            destino = DESTINO / arquivo
            destino.parent.mkdir(parents=True, exist_ok=True)
            tmp = destino.with_name(destino.name + ".part")
            tmp.write_bytes(conteudo)
            tmp.replace(destino)
            if sha256(destino) != h:
                raise RuntimeError(f"{rel}: SHA-256 do arquivo gravado difere do baixado")
            somente_leitura(destino)
            man.registrar({"caminho": rel, "arquivo": arquivo, "url": url, "tipo": tipo, "tamanho": len(conteudo),
                           "sha256": h, "linhas_ou_feicoes": linhas, "baixado_em": agora(), "versao": versao})
            cont["novo" if versao == 1 else "republicado"] += 1
            print(f"[{agora()}] {i}/{len(lista)} {rel}: {linhas} linhas/feições, {len(conteudo) / 1e6:.1f} MB", flush=True)
            time.sleep(0.5)
        print(f"Resumo: {cont}, {len(erros)} erro(s).")
        return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
