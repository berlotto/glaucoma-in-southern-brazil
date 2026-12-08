"""Camada de apelidos de import (plano 0006).

O código do projeto mora nas pastas numeradas da metodologia, que o Python não consegue
importar pelo nome (`01_extracao` começa com número). Este pacote só aponta para elas, para
que `python -m src.<modulo>` e `from src.<modulo> import ...` continuem funcionando:

    src.<modulo>          → Metodologia/{01_extracao,02_tratamento,03_base_analitica}/
    src.common.<modulo>   → Metodologia/comum/
    src.bruto.<modulo>    → Metodologia/01_extracao/bruto/
    src.analises.<modulo> → cada subpasta de Metodologia/04_analises/

Nesta cópia (versão final da metodologia) só existem as pastas do mestrado; no repositório de trabalho o apelido
também aponta para `doutorado/Metodologia/`.

Não coloque código aqui. Um módulo novo vai para a etapa a que pertence; o nome do arquivo
precisa ser único entre todas as pastas listadas acima (é o que o apelido enxerga).
Mapa completo: `Metodologia/README.md`.
"""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BASES = (RAIZ / "Metodologia",)  # versão final da metodologia: só o mestrado (plano 0016)
ETAPAS = ("01_extracao", "02_tratamento", "03_base_analitica", "05_visualizacao")


def caminhos(*relativos: str) -> list[str]:
    """Diretórios existentes `<base>/<relativo>` para mestrado e doutorado, nessa ordem."""
    return [str(b / r) for b in BASES for r in relativos if (b / r).is_dir()]


def subpastas(relativo: str) -> list[str]:
    """Cada subpasta de `<base>/<relativo>` (ex.: uma pasta por análise em 04_analises)."""
    return [str(p) for b in BASES if (b / relativo).is_dir()
            for p in sorted((b / relativo).iterdir()) if p.is_dir() and p.name != "__pycache__"]


__path__ = [str(Path(__file__).resolve().parent)] + caminhos(*ETAPAS)
