from pathlib import Path


def test_schema_sql_contains_all_tables_and_strategic_indices():
    schema = Path("sql/schema.sql").read_text(encoding="utf-8")
    for table in ("clientes", "produtos", "vendas", "itens_venda", "avaliacoes_clientes"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in schema
    for idx in (
        "idx_vendas_data_venda",
        "idx_vendas_canal_venda",
        "idx_clientes_regiao_faixa_renda",
        "idx_clientes_genero_faixa_etaria",
    ):
        assert idx in schema


def test_analytics_queries_enforce_lgpd_threshold_and_volumetry():
    sql = Path("sql/analytics_queries.sql").read_text(encoding="utf-8")
    assert sql.count("HAVING COUNT(DISTINCT c.id_cliente) >= 5") >= 5
    assert "pg_database_size(current_database())" in sql
