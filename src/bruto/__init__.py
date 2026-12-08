"""Apelido: `src.bruto` → `Metodologia/01_extracao/bruto/` (DataSUS, IBGE e infraestrutura) e
`doutorado/Metodologia/01_extracao/bruto/` (NASA, ERA5, CDS, POWER, WOUDC). Ver `src/__init__.py`.

Bases brutas imutáveis (plano 0004): cada fonte é guardada como é publicada, byte a byte, em
`$DATA_ROOT_DIR/bruto/`, com manifesto (`manifest.jsonl`, só acréscimo) por fonte. Detalhes em
`Metodologia/01_extracao/README.md`.
"""
from src import caminhos

__path__ = caminhos("01_extracao/bruto")
