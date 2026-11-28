from pathlib import Path

from etl.extract import extract_raw_data
from etl.seed_raw_data import generate_sample_raw_caged
from etl.transform import (
    classify_age_bracket,
    classify_cbo_hierarchy,
    compute_hourly_wage,
    export_processed_data,
    parse_brl_decimal,
    transform_all,
)


def test_parse_brl_decimal_and_hourly_wage():
    assert parse_brl_decimal("2.500,90") == 2500.90
    assert parse_brl_decimal("44,00") == 44.00
    assert parse_brl_decimal("-10,00") is None
    assert parse_brl_decimal("") is None

    # 1905.20 / (44 * 4.33) = 1905.20 / 190.52 = 10.00
    assert compute_hourly_wage(1905.20, 44.0) == 10.00
    assert compute_hourly_wage(0.0, 44.0) is None


def test_classify_age_bracket_and_cbo_leadership_funnel():
    assert classify_age_bracket(18) == "14-24"
    assert classify_age_bracket(30) == "25-34"
    assert classify_age_bracket(40) == "35-44"
    assert classify_age_bracket(55) == "45-59"
    assert classify_age_bracket(65) == "60+"

    assert classify_cbo_hierarchy("123105", "Diretor Administrativo") == (1, "DIRETORIA", True)
    assert classify_cbo_hierarchy("142105", "Gerente Administrativo") == (1, "GERENCIA", True)
    assert classify_cbo_hierarchy("212405", "Analista de Sistemas") == (2, "ESPECIALISTA", False)
    assert classify_cbo_hierarchy("354125", "Tecnico em Vendas") == (3, "TECNICO", False)
    assert classify_cbo_hierarchy("521110", "Vendedor de Comercio") == (5, "OPERACIONAL", False)


def test_transform_builds_star_schema_with_referential_integrity(tmp_path: Path):
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"
    generate_sample_raw_caged(output_dir=raw_dir, seed=42, num_rows=500)

    raw = extract_raw_data(raw_dir)
    transformed = transform_all(raw)

    expected_tables = {
        "dim_tempo",
        "dim_localidade",
        "dim_setor_cnae",
        "dim_ocupacao_cbo",
        "dim_perfil_demografico",
        "fato_movimentacoes_caged",
    }
    assert set(transformed.keys()) == expected_tables

    fato = transformed["fato_movimentacoes_caged"]
    assert len(fato) > 400
    assert fato["idade"].between(14, 100).all()
    assert (fato["salario_mensal"] >= 300.0).all()
    assert (fato["salario_hora"] > 0).all()
    assert set(fato["saldo_movimentacao"]).issubset({-1, 1})

    # Integridade referencial entre fato e todas as 5 dimensões
    assert set(fato["competencia"]).issubset(set(transformed["dim_tempo"]["competencia"]))
    assert set(fato["codigo_uf"]).issubset(set(transformed["dim_localidade"]["codigo_uf"]))
    assert set(fato["codigo_secao"]).issubset(set(transformed["dim_setor_cnae"]["codigo_secao"]))
    assert set(fato["codigo_cbo"]).issubset(set(transformed["dim_ocupacao_cbo"]["codigo_cbo"]))
    assert set(fato["id_perfil"]).issubset(set(transformed["dim_perfil_demografico"]["id_perfil"]))

    # ODS 5 & 18 presentes na dimensão demográfica
    perfil = transformed["dim_perfil_demografico"]
    assert {"MASCULINO", "FEMININO"}.issubset(set(perfil["sexo"]))
    assert {"BRANCA", "PRETA", "PARDA"}.issubset(set(perfil["raca_cor"]))

    exported = export_processed_data(transformed, processed_dir)
    assert set(exported.keys()) == expected_tables
    for path in exported.values():
        assert path.exists() and path.stat().st_size > 0
