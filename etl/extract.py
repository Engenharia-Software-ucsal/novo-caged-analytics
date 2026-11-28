"""Camada de extração das 3 variedades brutas do Novo CAGED em data/raw/."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

RAW_DIR = Path("data/raw")


def extract_raw_data(raw_dir: Path = RAW_DIR) -> dict[str, object]:
    """Lê as 3 fontes heterogêneas (CSV ';', JSON de metadados e TXT de descrições CBO)."""
    movimentacoes = pd.read_csv(
        raw_dir / "caged_movimentacoes.csv",
        sep=";",
        dtype=str,
        keep_default_na=False,
    )

    metadados = json.loads((raw_dir / "metadados_caged.json").read_text(encoding="utf-8"))

    cbo_rows: list[dict[str, str]] = []
    cbo_file = raw_dir / "cbo_descricoes.txt"
    if cbo_file.exists():
        for line in cbo_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            parts = line.split("|", 1)
            if len(parts) == 2:
                cbo_rows.append(
                    {
                        "codigo_cbo": parts[0].strip().zfill(6),
                        "titulo_ocupacao": parts[1].strip(),
                    }
                )

    return {
        "movimentacoes": movimentacoes,
        "metadados": metadados,
        "cbo_descricoes": pd.DataFrame(cbo_rows, columns=["codigo_cbo", "titulo_ocupacao"]),
    }
