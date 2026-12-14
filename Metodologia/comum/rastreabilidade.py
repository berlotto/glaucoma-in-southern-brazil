"""Matriz de rastreabilidade da dissertação (plano 0009, tarefa 7).

Cada figura, tabela e quadro da dissertação (numeração da v11.11 desde o plano 0026; da v11.10 com a seção descritiva desde o plano 0023; da v11.3 desde o plano 0016; antes v9, v7/v8) →
legenda como está no .docx → script → comando → arquivo de saída → SHA-256 (figuras) → commit. O commit é o último que alterou o arquivo de saída (`git log -1`);
se o arquivo tem mudança ainda não commitada, isso é dito na coluna `estado_git`. Depois, a versão do Python e dos
pacotes que fazem conta, lidas do `Pipfile.lock`.

Conferências (podem falhar; saem com código 1): todo arquivo de saída e todo script listados existem; os números de
Tabela/Gráfico/Figura/Quadro do .docx são exatamente os da lista abaixo (nenhum a mais, nenhum a menos).
Saída: `Metodologia/04_analises/rastreabilidade_dissertacao.csv` (duas tabelas separadas por uma linha em branco).
A conferência imagem a imagem é `04_analises/conferir_figuras_dissertacao.py`, que lê este CSV.
Uso: python -m src.common.rastreabilidade <dissertacao.docx>   (o .docx só é lido)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

from src.common.config import METODOLOGIA_DIR

RAIZ = METODOLOGIA_DIR.parent
A = METODOLOGIA_DIR / "04_analises"
SAIDA = A / "rastreabilidade_dissertacao.csv"
PY = "PYTHONIOENCODING=utf-8 pipenv run python -m "
# pasta → (script, módulo)
SCRIPTS = {
    "04.02_qualidade_registro": ("qualidade_registro.py", "src.analises.qualidade_registro"),
    "04.03_serie_crua": ("serie_crua.py", "src.analises.serie_crua"),
    "04.04_taxas_idade": ("taxas_idade.py", "src.analises.taxas_idade"),
    "04.05_validade": ("validade.py", "src.analises.validade"),
    "04.06_desigualdade": ("desigualdade_territorial.py", "src.analises.desigualdade_territorial"),
    "04.07_choque_2020": ("choque_2020.py", "src.analises.choque_2020"),
    "04.08_definicao_caso": ("comparacao_definicoes.py", "src.analises.comparacao_definicoes"),
    "04.09_atendimentos_esperados": ("atendimentos_esperados.py", "src.analises.atendimentos_esperados"),
    "04.10_projecao_demanda": ("projecao_demanda.py", "src.analises.projecao_demanda"),
    "04.11_pacientes_macrorregiao": ("pacientes_macrorregiao.py", "src.analises.pacientes_macrorregiao"),
    "04.12_insumos_bym2": ("insumos_bym2.py", "src.analises.insumos_bym2"),
    "04.13_area_estudo": ("area_estudo.py", "src.analises.area_estudo"),
    "04.14_fluxo_selecao": ("fluxo_selecao.py", "src.analises.fluxo_selecao"),
    "04.15_validacao_pacientes": ("validacao_pacientes.py", "src.analises.validacao_pacientes"),
    "04.16_deslocamento": ("deslocamento.py", "src.analises.deslocamento"),
    "04.17_modelo_espacial": ("modelo_espacial.py", "src.analises.modelo_espacial"),
    "04.18_teste_sexo_codigo": ("teste_sexo_codigo.py", "src.analises.teste_sexo_codigo"),
    "04.19_oferta_cnes": ("oferta_cnes.py", "src.analises.oferta_cnes"),
    "04.20_descritiva_distribuicao": ("descritiva_distribuicao.py", "src.analises.descritiva_distribuicao"),
}
# exceções: (pasta, arquivo) → (script, módulo)
ESPECIAIS = {
    ("04.02_qualidade_registro", "tab5_cobertura_por_instrumento.csv"): ("cobertura_por_instrumento.py", "src.analises.cobertura_por_instrumento"),
    ("04.04_taxas_idade", "tab_projecao_ibge_2024_60mais.csv"): ("projecao_ibge_60mais.py", "src.analises.projecao_ibge_60mais"),
    ("04.10_projecao_demanda", "fig_validacao_fora_amostra.png"): ("validacao_projecao.py", "src.analises.validacao_projecao"),
    ("04.10_projecao_demanda", "tab_validacao_fora_amostra.csv"): ("validacao_projecao.py", "src.analises.validacao_projecao"),
    ("04.17_modelo_espacial", "saida/rr_area.csv"): ("bym2.R", "src.analises.modelo_espacial"),
    ("04.17_modelo_espacial", "saida/decisoes.csv"): ("bym2.R", "src.analises.modelo_espacial"),
    ("04.17_modelo_espacial", "saida/comparacao_modelos.csv"): ("bym2.R", "src.analises.modelo_espacial"),
    ("04.17_modelo_espacial", "saida/decomposicao_melhor_interacao.csv"): ("bym2.R", "src.analises.modelo_espacial"),
    ("04.06_desigualdade", "tab_macrorregioes_consolidada.csv"): ("tabela_macrorregioes_consolidada.py", "src.analises.tabela_macrorregioes_consolidada"),
    ("04.17_modelo_espacial", "fig_posthoc_variancia_entre_dentro.png"): ("modelo_espacial_posthoc.py", "src.analises.modelo_espacial_posthoc"),
    ("04.17_modelo_espacial", "saida_posthoc/t2_t3_quantidades_padrao.csv"): ("bym2_posthoc.R", "src.analises.modelo_espacial_posthoc"),
    ("04.17_modelo_espacial", "saida_posthoc/t5_classificacao.csv"): ("bym2_posthoc.R", "src.analises.modelo_espacial_posthoc"),
    ("04.17_modelo_espacial", "saida_posthoc/t1_variancia_trienio.csv"): ("bym2_posthoc.R", "src.analises.modelo_espacial_posthoc"),
}
# fora de 04_analises: (pasta relativa a Metodologia/, arquivo) → (script relativo a Metodologia/, módulo)
OUTROS = {
    ("03_base_analitica/catalogo_dados", "quadro_fontes.csv"): ("03_base_analitica/quadro_fontes.py", "src.quadro_fontes"),
    ("03_base_analitica/catalogo_dados", "dicionario_base_analitica.csv"): ("03_base_analitica/dicionario_base_analitica.py", "src.dicionario_base_analitica"),
    ("03_base_analitica/catalogo_dados", "exemplo_tabela_modelo.csv"): ("03_base_analitica/dicionario_base_analitica.py", "src.dicionario_base_analitica"),
    ("00_planejamento/planos/0007", "lista_procedimentos_glaucoma.csv"): ("02_tratamento/lista_procedimentos_glaucoma.py", "src.lista_procedimentos_glaucoma"),
}
SEM_CODIGO = "(sem saída de código: texto ou literatura)"
# Numeração da dissertação v11.11 (plano 0026: saiu a Tabela 24 do cronograma, e a do Apêndice B passou de 25 para 24; seções 7.2–7.19
# viraram 7.1–7.18, e o conteúdo da antiga 7.1 está na 6.9; linhas "Texto (…)" ligam números do texto a uma saída).
# Antes, v11.10 com a seção descritiva (plano 0023: Tabelas 11 e 12 e Gráfico 15 novos, da 04.20; tabelas
# antigas a partir da 11 + 2, gráficos a partir do 15 + 1). Antes, numeração da v11.3 (plano 0016, tarefa 1): figuras conferidas pelo SHA-256 da imagem no .docx; tabelas e
# quadros pela legenda e pelo conteúdo. Linhas com sufixo entre parênteses são partes de um elemento vindas de outro arquivo.
ELEMENTOS = [  # (elemento na dissertação, pasta, arquivo)
    ("Tabela 1", "", SEM_CODIGO),
    ("Tabela 2", "", SEM_CODIGO),
    ("Tabela 3", "04.04_taxas_idade", "tab_projecao_ibge_2024_60mais.csv"),
    ("Figura 1", "04.13_area_estudo", "fig_mapa_referencia_macrorregioes.png"),
    ("Tabela 4", "04.13_area_estudo", "tab_macrorregioes_referencia.csv"),
    ("Quadro 1", "03_base_analitica/catalogo_dados", "quadro_fontes.csv"),
    ("Tabela 5", "04.14_fluxo_selecao", "tab_fluxo_selecao.csv"),
    ("Figura 2", "04.14_fluxo_selecao", "fig_fluxo_selecao.png"),
    ("Quadro 2", "", SEM_CODIGO),
    ("Tabela 6", "", SEM_CODIGO),
    ("Gráfico 1", "04.02_qualidade_registro", "fig1b_inespecificos_sem_h400_macro_ano.png"),
    ("Gráfico 2", "04.02_qualidade_registro", "fig1_inespecificos_macro_ano.png"),
    ("Tabela 7", "04.02_qualidade_registro", "tab5_cobertura_por_instrumento.csv"),
    ("Gráfico 3", "04.02_qualidade_registro", "fig2d_cid_apac_glaucoma_uf.png"),
    ("Gráfico 4", "04.02_qualidade_registro", "fig2e_cid_apac_glaucoma_macro_ano.png"),
    ("Texto (6.4, 7.2 e 9): cobertura do diagnóstico nas APAC de glaucoma por estado", "04.02_qualidade_registro", "tab2_cid_apac_glaucoma_uf_ano.csv"),
    ("Texto (7.2): cobertura do diagnóstico nas APAC de glaucoma por macrorregião", "04.02_qualidade_registro", "tab2_cid_apac_glaucoma_macro_ano.csv"),
    ("Tabela 8", "04.08_definicao_caso", "tab_comparacao_uf_ano.csv"),
    ("Gráfico 5", "04.08_definicao_caso", "fig_razao_definicoes_uf.png"),
    ("Tabela 9", "04.09_atendimentos_esperados", "README.md"),
    ("Gráfico 6", "04.02_qualidade_registro", "fig3b_raca_informada_sistema_ano.png"),
    ("Gráfico 7", "04.02_qualidade_registro", "fig3_raca_informada_sia.png"),
    ("Gráfico 8", "04.02_qualidade_registro", "fig3_raca_informada_sih.png"),
    ("Gráfico 9", "04.03_serie_crua", "fig4_serie_mensal_sih_sia.png"),
    ("Gráfico 10", "04.03_serie_crua", "fig5_composicao_cid_mensal.png"),
    ("Gráfico 11", "04.04_taxas_idade", "fig6_taxa_bruta_padronizada_uf.png"),
    ("Gráfico 12", "04.04_taxas_idade", "fig7_taxa_especifica_faixa_uf.png"),
    ("Gráfico 13", "04.05_validade", "fig8_razao_homem_mulher.png"),
    ("Tabela 10", "04.18_teste_sexo_codigo", "tab_resultados.csv"),
    ("Gráfico 14", "04.18_teste_sexo_codigo", "fig_razao_homem_mulher_codigo.png"),
    ("Tabela 11", "04.20_descritiva_distribuicao", "tab_descritiva_macro_ano.csv"),
    ("Tabela 12", "04.20_descritiva_distribuicao", "tab_descritiva_entre_macros.csv"),
    ("Tabela 12 (Shapiro–Wilk, assimetria e curtose no log)", "04.20_descritiva_distribuicao", "tab_distribuicao.csv"),
    ("Gráfico 15", "04.20_descritiva_distribuicao", "fig_qq_macrorregioes.png"),
    ("Texto (7.10): superdispersão", "04.20_descritiva_distribuicao", "tab_superdispersao.csv"),
    ("Figura 3", "04.06_desigualdade", "fig10_mapa_taxa_padronizada_macro.png"),
    ("Gráfico 16", "04.06_desigualdade", "fig11_boxplot_macro_por_estado.png"),
    ("Figura 4", "04.06_desigualdade", "fig12_mapa_observado_esperado.png"),
    ("Figura 5", "04.11_pacientes_macrorregiao", "fig_mapa_pacientes_macro.png"),
    ("Gráfico 17", "04.11_pacientes_macrorregiao", "fig_boxplot_pacientes_por_estado.png"),
    ("Tabela 13", "04.06_desigualdade", "tab_macrorregioes_consolidada.csv"),
    ("Tabela 13 (coluna % esp.)", "04.09_atendimentos_esperados", "tab_oe_externo_macro_2022_2024.csv"),
    ("Gráfico 18", "04.07_choque_2020", "fig13_indice_2019_macro.png"),
    ("Gráfico 19", "04.07_choque_2020", "fig13b_base_x_recuperacao.png"),
    ("Tabela 14", "04.05_validade", "tab9_taxas_procedimento.csv"),
    ("Tabela 14 (referências)", "04.05_validade", "referencias_internacionais.csv"),
    ("Texto (7.12): internações com cirurgia da Tabela 14 e parte do SIH nas trabeculectomias", "04.05_validade", "tab9b_sobreposicao_internacao_cirurgia.csv"),
    ("Tabela 15", "04.09_atendimentos_esperados", "tab_esperado_uf_ano.csv"),
    ("Gráfico 20", "04.09_atendimentos_esperados", "fig_pacientes_tratamento_macro.png"),
    ("Tabela 16", "04.10_projecao_demanda", "tab_projecao_2030_2040_2050.csv"),
    ("Texto (9): 2050 no cenário de cobertura e na tendência linear (÷ 2025 da 04.09)", "04.10_projecao_demanda", "tab_projecao_2030_2040_2050.csv"),
    ("Gráfico 21", "04.10_projecao_demanda", "fig_projecao_cenarios.png"),
    ("Tabela 17", "04.10_projecao_demanda", "tab_validacao_fora_amostra.csv"),
    ("Gráfico 22", "04.10_projecao_demanda", "fig_validacao_fora_amostra.png"),
    ("Gráfico 23", "04.10_projecao_demanda", "fig_projecao_sensibilidade_teto.png"),
    ("Tabela 18", "04.15_validacao_pacientes", "tab_efeito_numeros_dissertacao.csv"),
    ("Figura 6", "04.16_deslocamento", "fig_mapa_propria_macro.png"),
    ("Tabela 19", "04.16_deslocamento", "tab_propria_macro_2022_2024.csv"),
    ("Gráfico 24", "04.16_deslocamento", "fig_serie_fora_macro.png"),
    ("Tabela 20", "04.17_modelo_espacial", "saida/comparacao_modelos.csv"),
    ("Gráfico 25", "04.17_modelo_espacial", "fig_posthoc_variancia_entre_dentro.png"),
    ("Texto (8.4): variância entre e dentro dos estados, 2016–2018 e 2023–2025 (tipo IV)", "04.17_modelo_espacial", "saida_posthoc/t1_variancia_trienio.csv"),
    ("Tabela 21", "04.17_modelo_espacial", "saida/decisoes.csv"),
    ("Tabela 21 (tipo IV)", "04.17_modelo_espacial", "saida/decomposicao_melhor_interacao.csv"),
    ("Tabela 21 (linhas post hoc)", "04.17_modelo_espacial", "saida_posthoc/t2_t3_quantidades_padrao.csv"),
    ("Figura 7", "04.17_modelo_espacial", "fig_mapa_rr_excedencia.png"),
    ("Tabela 22", "04.17_modelo_espacial", "saida/rr_area.csv"),
    ("Tabela 22 (tipo IV e estabilidade)", "04.17_modelo_espacial", "saida_posthoc/t5_classificacao.csv"),
    ("Figura 8", "04.19_oferta_cnes", "fig_mapa_oftalmologistas_eti.png"),
    ("Tabela 23", "04.19_oferta_cnes", "tab_comparacao_2022_2024.csv"),
    ("Gráfico 26", "04.19_oferta_cnes", "fig_dispersao_oftalmologistas_pacientes.png"),
    ("Texto (oferta CNES): correlações de Spearman", "04.19_oferta_cnes", "tab_spearman_2022_2024.csv"),
    ("Quadro 3", "00_planejamento/planos/0007", "lista_procedimentos_glaucoma.csv"),
    ("Quadro 4", "03_base_analitica/catalogo_dados", "dicionario_base_analitica.csv"),
    ("Tabela 24", "03_base_analitica/catalogo_dados", "exemplo_tabela_modelo.csv"),
]
PACOTES = ["pandas", "numpy", "scipy", "statsmodels", "geopandas", "shapely", "pyproj", "matplotlib", "networkx", "pyarrow",
           "openpyxl", "pyreaddbc", "pysus", "requests"]


def git(*args) -> str:
    return subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8").stdout.strip()


def legendas_docx(docx: Path) -> dict[str, str]:
    """Número → legenda, lidos pelo mesmo leitor da conferência das figuras (só leitura do .docx)."""
    spec = importlib.util.spec_from_file_location("conferir_figuras_dissertacao", A / "conferir_figuras_dissertacao.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    legendas, _ = mod.ler_docx(docx)
    return {l["elemento"]: l["legenda"] for l in legendas}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("docx", type=Path, help="versão da dissertação (.docx), só leitura")
    leg = legendas_docx(ap.parse_args().docx)
    base = lambda el: re.sub(r"\s*\(.*\)$", "", el)
    numerados = {base(el) for el, _, _ in ELEMENTOS if re.match(r"^(Tabela|Gráfico|Figura|Quadro) \d+", el)}
    a_mais, a_menos = sorted(set(leg) - numerados), sorted(numerados - set(leg))
    linhas, faltam = [], []
    for el, pasta, arq in ELEMENTOS:
        legenda = leg.get(base(el), "")
        if arq.startswith("("):
            linhas.append({"elemento": el, "legenda": legenda, "pasta": pasta, "script": "", "comando": "", "arquivo_saida": arq,
                           "sha256": "", "commit": "", "estado_git": ""})
            continue
        if pasta.startswith("04."):
            scr, mod = ESPECIAIS.get((pasta, arq), SCRIPTS[pasta])
            p, ps = A / pasta / arq, A / pasta / scr
        else:
            scr, mod = OUTROS[(pasta, arq)]
            p, ps = METODOLOGIA_DIR / pasta / arq, METODOLOGIA_DIR / scr
        rel = p.relative_to(RAIZ).as_posix()
        for x in (p, ps):
            if not x.exists():
                faltam.append(str(x.relative_to(RAIZ)))
        status = git("status", "--porcelain", "--", rel)
        linhas.append({"elemento": el, "legenda": legenda, "pasta": pasta, "script": ps.relative_to(RAIZ).as_posix(),
                       "comando": mod if mod.startswith("(") else PY + mod, "arquivo_saida": rel,
                       "sha256": hashlib.sha256(p.read_bytes()).hexdigest() if p.suffix == ".png" and p.exists() else "",
                       "commit": git("log", "-1", "--format=%h", "--", rel) or "(nunca commitado)",
                       "estado_git": ("novo, sem commit" if status.startswith("??") else
                                     "alterado depois do último commit" if status else "igual ao commit")})
    lock = json.loads((RAIZ / "Pipfile.lock").read_text(encoding="utf-8"))
    py = lock["_meta"]["requires"].get("python_version", "")
    vers = [{"pacote": "python (Pipfile)", "versao": py}, {"pacote": "python (interpretador desta rodada)", "versao": sys.version.split()[0]}] + [
        {"pacote": k, "versao": lock["default"].get(k, {}).get("version", "não está no Pipfile.lock").lstrip("=")} for k in PACOTES]
    with open(SAIDA, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]), delimiter=";")
        w.writeheader()
        w.writerows(linhas)
        f.write("\n")
        w2 = csv.DictWriter(f, fieldnames=["pacote", "versao"], delimiter=";")
        w2.writeheader()
        w2.writerows(vers)
    for l in linhas:
        print(f"{l['elemento']:<28} {l['arquivo_saida'][-55:]:<55} {l['commit']:<9} {l['estado_git']}")
    print(vers)
    erro = False
    if faltam:
        print("✗ não existem:", faltam)
        erro = True
    if a_mais or a_menos:
        print("✗ numeração diferente do .docx; no .docx e não na lista:", a_mais, "; na lista e não no .docx:", a_menos)
        erro = True
    if erro:
        return 1
    print(f"✓ {len(linhas)} linhas; {len(numerados)} elementos numerados, iguais aos do .docx; todos os arquivos e scripts existem")
    return 0


if __name__ == "__main__":
    sys.exit(main())
