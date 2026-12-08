"""Helpers genéricos de manifesto (estado de captura) por fonte de dados.

Cada extrator mantém um único arquivo `manifest.json` dentro da sua pasta em
data/raw/<fonte>/, mapeando uma chave própria da fonte (data, codigo_ibge,
uf+ano+mes+fonte_dado, ano+uf, ...) para metadados de quando/o que foi
capturado. Ver Metodologia/01_extracao/PIPELINE.md para o desenho completo.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_manifest(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_manifest(path: Path, data: dict[str, Any]) -> None:
    """Grava o manifesto de forma atômica (escreve em .tmp e renomeia)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, sort_keys=True)
    tmp_path.replace(path)


def entry_is_usable(entry: dict[str, Any] | None, filepath_key: str = "filepath") -> bool:
    """Um registro do manifesto só é confiável se o arquivo que ele referencia
    ainda existir em disco — protege contra manifesto desatualizado após um
    clone novo do repo (dados brutos não são versionados, ver .gitignore)."""
    if not entry:
        return False
    filepath = entry.get(filepath_key)
    if not filepath:
        return False
    return Path(filepath).exists()
