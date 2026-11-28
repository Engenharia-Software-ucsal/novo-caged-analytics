from pathlib import Path


def test_schema_sql_contains_star_schema_tables_and_indices():
    schema = Path("sql/schema.sql").read_text(encoding="utf-8")
    for table in (
        "dim_tempo",
        "dim_localidade",
        "dim_setor_cnae",
        "dim_ocupacao_cbo",
        "dim_perfil_demografico",
        "fato_movimentacoes_caged",
    ):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in schema
    for idx in (
        "idx_fato_competencia",
        "idx_fato_codigo_uf",
        "idx_fato_codigo_secao",
        "idx_fato_codigo_cbo",
        "idx_fato_id_perfil",
        "idx_perfil_sexo_raca",
    ):
        assert idx in schema


def test_analytics_queries_enforce_lgpd_threshold_ods_and_volumetry():
    sql = Path("sql/analytics_queries.sql").read_text(encoding="utf-8")
    assert sql.count("HAVING COUNT(*) >= 5") >= 5
    assert "raca_cor" in sql
    assert "salario_hora" in sql
    assert "PERCENTILE_CONT(0.5)" in sql
    assert "pg_database_size(current_database())" in sql
