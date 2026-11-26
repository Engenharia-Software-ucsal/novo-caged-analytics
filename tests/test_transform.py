from datetime import date
from pathlib import Path

import pandas as pd

from etl.extract import extract_raw_data
from etl.seed_raw_data import generate_raw_data
from etl.transform import (
    classify_age_bracket,
    classify_review,
    export_processed_data,
    parse_brl_currency,
    transform_all,
)


def test_parse_brl_currency():
    assert parse_brl_currency("R$ 1.250,90") == 1250.90
    assert parse_brl_currency("R$ 49,90") == 49.90
    assert parse_brl_currency(120.5) == 120.50
    assert parse_brl_currency("-10,00") is None
    assert parse_brl_currency("") is None


def test_classify_age_bracket():
    assert classify_age_bracket(16) == "16-24"
    assert classify_age_bracket(25) == "25-34"
    assert classify_age_bracket(40) == "35-44"
    assert classify_age_bracket(55) == "45-59"
    assert classify_age_bracket(70) == "60+"


def test_classify_review_lexical_and_truncation():
    long_text = "Atraso absurdo na entrega, transportadora pessima! " * 10
    sentimento, tema, resumo = classify_review(long_text)
    assert sentimento == "NEGATIVO"
    assert tema == "ENTREGA"
    assert len(resumo) <= 280

    s2, t2, _ = classify_review("Produto excelente, recomendo demais!")
    assert s2 == "POSITIVO"
    assert t2 == "PRODUTO"

    s3, t3, _ = classify_review("Pedido recebido dentro do normal.")
    assert s3 == "NEUTRO"
    assert t3 == "OUTROS"


def test_transform_enforces_lgpd_24m_window_and_referential_integrity(tmp_path: Path):
    ref_date = date(2026, 11, 26)
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"

    generate_raw_data(
        output_dir=raw_dir,
        seed=42,
        reference_date=ref_date,
        num_clientes=250,
        num_produtos=25,
        num_vendas_pdv=150,
        num_vendas_ecommerce=150,
        num_avaliacoes=100,
    )

    raw = extract_raw_data(raw_dir)
    transformed = transform_all(raw, reference_date=ref_date)

    # LGPD: cpf e email removidos
    clientes = transformed["clientes"]
    assert "cpf" not in clientes.columns
    assert "email" not in clientes.columns
    assert clientes["idade"].between(16, 110).all()
    assert not clientes["genero"].isna().any()
    assert "NAO_INFORMADO" in set(clientes["genero"]).union(set(clientes["regiao"])).union(set(clientes["faixa_renda"]))

    # Recorte de 24 meses e integridade referencial
    vendas = transformed["vendas"]
    cutoff = pd.Timestamp(ref_date) - pd.Timedelta(days=730)
    assert (pd.to_datetime(vendas["data_venda"]) >= cutoff).all()
    assert set(vendas["id_cliente"]).issubset(set(clientes["id_cliente"]))
    assert set(vendas["canal_venda"]) == {"LOJA_FISICA", "E_COMMERCE"}

    itens = transformed["itens_venda"]
    assert set(itens["id_venda"]).issubset(set(vendas["id_venda"]))
    assert set(itens["id_produto"]).issubset(set(transformed["produtos"]["id_produto"]))

    avaliacoes = transformed["avaliacoes_clientes"]
    assert set(avaliacoes["id_venda"]).issubset(set(vendas["id_venda"]))
    assert avaliacoes["id_venda"].is_unique
    assert (avaliacoes["resumo_texto"].str.len() <= 280).all()

    # Exportação CSV em data/processed/
    exported = export_processed_data(transformed, processed_dir)
    assert set(exported.keys()) == {"clientes", "produtos", "vendas", "itens_venda", "avaliacoes_clientes"}
    clientes_csv = pd.read_csv(exported["clientes"])
    assert "cpf" not in clientes_csv.columns and "email" not in clientes_csv.columns
