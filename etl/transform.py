"""Camada de transformação, tipagem, LGPD e classificação léxica do PrismaVarejo."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

import pandas as pd

PROCESSED_DIR = Path("data/processed")

POSITIVE_WORDS = {
    "excelente",
    "otimo",
    "otima",
    "rapida",
    "rapido",
    "impecavel",
    "recomendo",
    "justo",
    "educacao",
    "perfeito",
    "perfeita",
    "satisfeito",
    "satisfeita",
    "adorei",
    "gostei",
    "amei",
    "parabens",
    "antes do prazo",
    "chegou antes",
    "confiavel",
    "maravilhoso",
    "maravilhosa",
    "certinho",
    "bem embalado",
    "bom",
    "boa",
    "lindo",
    "linda",
}
NEGATIVE_WORDS = {
    "atraso",
    "atrasou",
    "atrasado",
    "atrasada",
    "defeito",
    "pessimo",
    "pessima",
    "demora",
    "absurda",
    "absurdo",
    "reclamacao",
    "caro",
    "nao vale",
    "abaixo",
    "nao recebi",
    "nao chegou",
    "nunca chegou",
    "nao recomendo",
    "errado",
    "errada",
    "quebrado",
    "quebrada",
    "danificado",
    "danificada",
    "ruim",
    "horrivel",
    "cancelado",
    "cancelada",
    "faltando",
    "faltou",
    "decepcionado",
    "decepcionada",
    "decepcao",
    "insatisfeito",
    "insatisfeita",
    "estragado",
    "avaria",
}
THEME_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    (
        "ENTREGA",
        (
            "entrega",
            "atraso",
            "atrasou",
            "atrasado",
            "atrasada",
            "transportadora",
            "rastreamento",
            "embalagem",
            "prazo",
            "correio",
            "correios",
            "chegou",
            "frete",
            "envio",
            "entregue",
            "nao recebi",
        ),
    ),
    (
        "PRODUTO",
        (
            "produto",
            "defeito",
            "qualidade",
            "tela",
            "troca",
            "quebrado",
            "quebrada",
            "danificado",
            "danificada",
            "errado",
            "errada",
            "tamanho",
            "material",
            "funciona",
            "faltando",
            "avaria",
        ),
    ),
    (
        "ATENDIMENTO",
        (
            "atendimento",
            "suporte",
            "pos-venda",
            "educacao",
            "responder",
            "vendedor",
            "loja",
            "contato",
            "resposta",
            "cancelamento",
            "estorno",
            "reembolso",
        ),
    ),
    ("PRECO", ("preco", "caro", "barato", "custo-beneficio", "valor", "desconto", "promocao")),
]


def _normalize_ascii(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()


def parse_brl_currency(value: str | float | int | None) -> float | None:
    """Converte moeda BRL ('R$ 1.250,90') ou numérico para float com 2 casas (>= 0)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        dec = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return float(dec) if dec >= 0 else None

    cleaned = str(value).strip().replace("R$", "").replace(" ", "")
    if not cleaned:
        return None
    if "," in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    try:
        dec = Decimal(cleaned).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None
    return float(dec) if dec >= 0 else None


def classify_age_bracket(age: int) -> str:
    """Deriva faixa_etaria a partir de idade válida (16..110)."""
    if age <= 24:
        return "16-24"
    if age <= 34:
        return "25-34"
    if age <= 44:
        return "35-44"
    if age <= 59:
        return "45-59"
    return "60+"


def _clean_categorical(series: pd.Series) -> pd.Series:
    cleaned = series.fillna("").astype(str).str.strip().str.replace(r"\s+", " ", regex=True).str.upper()
    return cleaned.replace("", "NAO_INFORMADO")


def classify_review(text: str) -> tuple[str, str, str]:
    """Classifica texto livre em (sentimento, tema_reclamacao, resumo_texto <= 280 chars)."""
    collapsed = re.sub(r"\s+", " ", str(text or "")).strip()
    resumo = collapsed[:280]
    norm = _normalize_ascii(collapsed)

    pos_hits = sum(1 for w in POSITIVE_WORDS if w in norm)
    neg_hits = sum(1 for w in NEGATIVE_WORDS if w in norm)
    if neg_hits > pos_hits:
        sentimento = "NEGATIVO"
    elif pos_hits > neg_hits:
        sentimento = "POSITIVO"
    else:
        sentimento = "NEUTRO"

    tema = "OUTROS"
    for candidate_theme, keywords in THEME_KEYWORDS:
        if any(k in norm for k in keywords):
            tema = candidate_theme
            break

    return sentimento, tema, resumo


def transform_all(
    raw: dict[str, pd.DataFrame],
    reference_date: date | None = None,
) -> dict[str, pd.DataFrame]:
    """Executa limpeza, tipagem, LGPD, recorte de 24 meses e integridade referencial."""
    # 1. Clientes (descarta cpf e email — LGPD)
    clientes = raw["clientes"].copy()
    clientes = clientes.drop(columns=[c for c in ("cpf", "email") if c in clientes.columns])
    clientes["id_cliente"] = pd.to_numeric(clientes["id_cliente"], errors="coerce")
    clientes["idade"] = pd.to_numeric(clientes["idade"], errors="coerce")
    clientes = clientes.dropna(subset=["id_cliente", "idade"])
    clientes["id_cliente"] = clientes["id_cliente"].astype(int)
    clientes["idade"] = clientes["idade"].astype(int)
    clientes = clientes[clientes["idade"].between(16, 110)].drop_duplicates(subset=["id_cliente"])
    clientes["faixa_etaria"] = clientes["idade"].map(classify_age_bracket)
    for col in ("genero", "regiao", "faixa_renda"):
        clientes[col] = _clean_categorical(clientes[col])
    clientes = clientes[["id_cliente", "idade", "faixa_etaria", "genero", "regiao", "faixa_renda"]].reset_index(
        drop=True
    )

    # 2. Produtos
    produtos = raw["produtos"].copy()
    produtos["id_produto"] = pd.to_numeric(produtos["id_produto"], errors="coerce")
    produtos["preco"] = produtos["preco"].map(parse_brl_currency)
    produtos = produtos.dropna(subset=["id_produto", "preco"]).drop_duplicates(subset=["id_produto"])
    produtos["id_produto"] = produtos["id_produto"].astype(int)
    produtos["nome_produto"] = produtos["nome_produto"].astype(str).str.strip()
    produtos["categoria"] = _clean_categorical(produtos["categoria"])
    produtos = produtos[["id_produto", "nome_produto", "categoria", "preco"]].reset_index(drop=True)

    # 3. Vendas e Itens (PDV + E-commerce)
    pdv = raw["vendas_pdv"].copy()
    pdv["id_venda"] = pd.to_numeric(pdv["id_venda"], errors="coerce")
    pdv["id_cliente"] = pd.to_numeric(pdv["id_cliente"], errors="coerce")
    pdv["id_produto"] = pd.to_numeric(pdv["id_produto"], errors="coerce")
    pdv["quantidade"] = pd.to_numeric(pdv["quantidade"], errors="coerce")
    pdv["preco_unitario"] = pdv["preco_unitario"].map(parse_brl_currency)
    pdv["data_venda"] = pd.to_datetime(pdv["data_venda"], format="%d/%m/%Y", errors="coerce")
    pdv = pdv.dropna(subset=["id_venda", "id_cliente", "id_produto", "quantidade", "preco_unitario", "data_venda"])
    pdv["canal_venda"] = "LOJA_FISICA"

    pdv_vendas = (
        pdv[["id_venda", "id_cliente", "data_venda", "canal_venda"]]
        .drop_duplicates(subset=["id_venda"])
    )
    pdv_itens = pdv[["id_venda", "id_produto", "quantidade", "preco_unitario"]].copy()

    ecom_vendas = raw["vendas_ecommerce_vendas"].copy()
    ecom_vendas["id_venda"] = pd.to_numeric(ecom_vendas["id_venda"], errors="coerce")
    ecom_vendas["id_cliente"] = pd.to_numeric(ecom_vendas["id_cliente"], errors="coerce")
    ecom_vendas["valor_total"] = ecom_vendas["valor_total"].map(parse_brl_currency)
    ecom_vendas["data_venda"] = pd.to_datetime(ecom_vendas["data_venda"], format="%Y-%m-%d", errors="coerce")
    ecom_vendas = ecom_vendas.dropna(subset=["id_venda", "id_cliente", "valor_total", "data_venda"])
    ecom_vendas["canal_venda"] = "E_COMMERCE"

    ecom_itens = raw["vendas_ecommerce_itens"].copy()
    ecom_itens["id_venda"] = pd.to_numeric(ecom_itens["id_venda"], errors="coerce")
    ecom_itens["id_produto"] = pd.to_numeric(ecom_itens["id_produto"], errors="coerce")
    ecom_itens["quantidade"] = pd.to_numeric(ecom_itens["quantidade"], errors="coerce")
    ecom_itens["preco_unitario"] = ecom_itens["preco_unitario"].map(parse_brl_currency)
    ecom_itens = ecom_itens.dropna(subset=["id_venda", "id_produto", "quantidade", "preco_unitario"])

    vendas = pd.concat([pdv_vendas, ecom_vendas], ignore_index=True).drop_duplicates(subset=["id_venda"])
    vendas["id_venda"] = vendas["id_venda"].astype(int)
    vendas["id_cliente"] = vendas["id_cliente"].astype(int)
    if reference_date is not None:
        ref_ts = pd.Timestamp(reference_date)
    elif not vendas.empty:
        ref_ts = vendas["data_venda"].max()
    else:
        ref_ts = pd.Timestamp(date.today())
    cutoff_date = ref_ts - pd.Timedelta(days=730)
    vendas = vendas[vendas["data_venda"].between(cutoff_date, ref_ts)]
    vendas = vendas[vendas["id_cliente"].isin(clientes["id_cliente"])]

    itens = pd.concat([pdv_itens, ecom_itens], ignore_index=True)
    itens["id_venda"] = itens["id_venda"].astype(int)
    itens["id_produto"] = itens["id_produto"].astype(int)
    itens["quantidade"] = itens["quantidade"].astype(int)
    itens = itens[
        itens["id_venda"].isin(vendas["id_venda"])
        & itens["id_produto"].isin(produtos["id_produto"])
        & (itens["quantidade"] > 0)
    ].reset_index(drop=True)

    # Reconciliar valor_total com soma dos itens válidos e garantir que toda venda tenha >= 1 item
    reconciled_totals = (
        itens.assign(subtotal=itens["quantidade"] * itens["preco_unitario"])
        .groupby("id_venda")["subtotal"]
        .sum()
        .round(2)
    )
    vendas = vendas[vendas["id_venda"].isin(reconciled_totals.index)].copy()
    vendas["valor_total"] = vendas["id_venda"].map(reconciled_totals)
    vendas["data_venda"] = vendas["data_venda"].dt.strftime("%Y-%m-%d")
    vendas = vendas[["id_venda", "id_cliente", "data_venda", "valor_total", "canal_venda"]].reset_index(drop=True)

    # 4. Avaliações (destilação léxica + cardinalidade 1:0..1 por venda)
    avaliacoes = raw["avaliacoes"].copy()
    avaliacoes["id_avaliacao"] = pd.to_numeric(avaliacoes["id_avaliacao"], errors="coerce")
    avaliacoes["id_venda"] = pd.to_numeric(avaliacoes["id_venda"], errors="coerce")
    avaliacoes = avaliacoes.dropna(subset=["id_avaliacao", "id_venda"])
    avaliacoes["id_avaliacao"] = avaliacoes["id_avaliacao"].astype(int)
    avaliacoes["id_venda"] = avaliacoes["id_venda"].astype(int)
    avaliacoes = (
        avaliacoes[avaliacoes["id_venda"].isin(vendas["id_venda"])]
        .drop_duplicates(subset=["id_avaliacao"])
        .drop_duplicates(subset=["id_venda"])
    )
    avaliacoes[["sentimento", "tema_reclamacao", "resumo_texto"]] = (
        avaliacoes["comentario"].map(classify_review).tolist()
    )
    avaliacoes = avaliacoes[
        ["id_avaliacao", "id_venda", "sentimento", "tema_reclamacao", "resumo_texto"]
    ].reset_index(drop=True)

    return {
        "clientes": clientes,
        "produtos": produtos,
        "vendas": vendas,
        "itens_venda": itens,
        "avaliacoes_clientes": avaliacoes,
    }


def export_processed_data(
    transformed: dict[str, pd.DataFrame],
    processed_dir: Path = PROCESSED_DIR,
) -> dict[str, Path]:
    """Exporta os 5 DataFrames tratados para CSV em data/processed/."""
    processed_dir.mkdir(parents=True, exist_ok=True)
    exported: dict[str, Path] = {}
    for table_name, df in transformed.items():
        path = processed_dir / f"{table_name}.csv"
        df.to_csv(path, index=False, encoding="utf-8")
        exported[table_name] = path
    return exported
