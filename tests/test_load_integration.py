import os
from datetime import date
from pathlib import Path

import psycopg
import pytest

from etl.load import get_conninfo
from etl.main import run_pipeline
from etl.seed_raw_data import generate_raw_data


def _local_pg_available() -> bool:
    conninfo = os.getenv(
        "TEST_PG_CONNINFO",
        "host=localhost port=5432 dbname=prismavarejo user=prisma_user password=prisma_local_password sslmode=disable",
    )
    try:
        with psycopg.connect(conninfo, connect_timeout=2):
            return True
    except Exception:
        return False


def test_get_conninfo_defaults_to_sslmode_require(monkeypatch):
    monkeypatch.setenv("PGHOST", "db.example.com")
    monkeypatch.setenv("PGPORT", "5432")
    monkeypatch.setenv("PGDATABASE", "defaultdb")
    monkeypatch.setenv("PGUSER", "avnadmin")
    monkeypatch.setenv("PGPASSWORD", "secret")
    monkeypatch.delenv("PGSSLMODE", raising=False)

    conninfo = get_conninfo()
    assert "sslmode=require" in conninfo


@pytest.mark.skipif(not _local_pg_available(), reason="PostgreSQL 16 local (docker-compose) não está rodando")
def test_end_to_end_pipeline_idempotency_and_analytics(tmp_path: Path):
    conninfo = os.getenv(
        "TEST_PG_CONNINFO",
        "host=localhost port=5432 dbname=prismavarejo user=prisma_user password=prisma_local_password sslmode=disable",
    )
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"
    ref_date = date(2026, 11, 26)

    generate_raw_data(
        output_dir=raw_dir,
        seed=42,
        reference_date=ref_date,
        num_clientes=600,
        num_produtos=40,
        num_vendas_pdv=800,
        num_vendas_ecommerce=800,
        num_avaliacoes=400,
    )

    summary_1 = run_pipeline(
        raw_dir=raw_dir,
        processed_dir=processed_dir,
        schema_path=Path("sql/schema.sql"),
        reference_date=ref_date,
        conninfo=conninfo,
    )
    summary_2 = run_pipeline(
        raw_dir=raw_dir,
        processed_dir=processed_dir,
        schema_path=Path("sql/schema.sql"),
        reference_date=ref_date,
        conninfo=conninfo,
    )

    # Idempotência: contagens idênticas em 2 execuções seguidas
    assert summary_1["counts"] == summary_2["counts"]
    assert all(v > 0 for v in summary_1["counts"].values())
    assert summary_1["db_size_mb"] < 1024.0

    # Validar execução de todas as 7 queries de sql/analytics_queries.sql
    sql_text = Path("sql/analytics_queries.sql").read_text(encoding="utf-8")
    statements = [s.strip() for s in sql_text.split(";") if s.strip()]
    assert len(statements) == 7

    with psycopg.connect(conninfo) as conn:
        with conn.cursor() as cur:
            for idx, stmt in enumerate(statements, start=1):
                cur.execute(stmt)
                rows = cur.fetchall()
                assert len(rows) > 0, f"Query {idx} retornou vazio"
                if idx <= 5:
                    # Coluna 2 (índice 2) em todas as 5 métricas é clientes_unicos >= 5
                    assert all(row[2] >= 5 for row in rows)
