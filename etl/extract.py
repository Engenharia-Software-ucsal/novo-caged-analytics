"""Camada de extração de dados brutos (CSV, JSON e TXT) em data/raw/."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

RAW_DIR = Path("data/raw")


def extract_raw_data(raw_dir: Path = RAW_DIR) -> dict[str, pd.DataFrame]:
    """Lê as 5 fontes heterogêneas de raw_dir e retorna DataFrames brutos."""
    clientes = pd.read_csv(raw_dir / "clientes.csv", sep=";", dtype=str, keep_default_na=False)
    produtos = pd.read_csv(raw_dir / "produtos.csv", sep=";", dtype=str, keep_default_na=False)
    vendas_pdv = pd.read_csv(raw_dir / "vendas_pdv.csv", sep=";", dtype=str, keep_default_na=False)

    ecom_raw = json.loads((raw_dir / "vendas_ecommerce.json").read_text(encoding="utf-8"))
    ecom_vendas_rows = []
    ecom_itens_rows = []
    for order in ecom_raw:
        ecom_vendas_rows.append(
            {
                "id_venda": order["id_venda"],
                "id_cliente": order["id_cliente"],
                "data_venda": order["data_venda"],
                "valor_total": order["valor_total"],
            }
        )
        for item in order.get("itens", []):
            ecom_itens_rows.append(
                {
                    "id_venda": order["id_venda"],
                    "id_produto": item["id_produto"],
                    "quantidade": item["quantidade"],
                    "preco_unitario": item["preco_unitario"],
                }
            )

    avaliacoes_rows = []
    for line in (raw_dir / "avaliacoes.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        parts = line.split("|", 2)
        if len(parts) == 3:
            avaliacoes_rows.append(
                {
                    "id_avaliacao": parts[0].strip(),
                    "id_venda": parts[1].strip(),
                    "comentario": parts[2].strip(),
                }
            )

    return {
        "clientes": clientes,
        "produtos": produtos,
        "vendas_pdv": vendas_pdv,
        "vendas_ecommerce_vendas": pd.DataFrame(ecom_vendas_rows),
        "vendas_ecommerce_itens": pd.DataFrame(ecom_itens_rows),
        "avaliacoes": pd.DataFrame(avaliacoes_rows),
    }
