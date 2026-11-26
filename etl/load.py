"""Camada de carga transacional e idempotente no PostgreSQL 16 (psycopg v3 COPY)."""

from __future__ import annotations

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo

SCHEMA_PATH = Path("sql/schema.sql")
PROCESSED_DIR = Path("data/processed")

TABLE_LOAD_ORDER: list[tuple[str, str]] = [
    ("clientes", "id_cliente, idade, faixa_etaria, genero, regiao, faixa_renda"),
    ("produtos", "id_produto, nome_produto, categoria, preco"),
    ("vendas", "id_venda, id_cliente, data_venda, valor_total, canal_venda"),
    ("itens_venda", "id_venda, id_produto, quantidade, preco_unitario"),
    ("avaliacoes_clientes", "id_avaliacao, id_venda, sentimento, tema_reclamacao, resumo_texto"),
]


def get_conninfo() -> str:
    """Monta string de conexão PostgreSQL com sslmode=require como padrão obrigatório."""
    load_dotenv()
    host = os.environ["PGHOST"]
    port = os.getenv("PGPORT", "5432")
    dbname = os.environ["PGDATABASE"]
    user = os.environ["PGUSER"]
    password = os.environ["PGPASSWORD"]
    sslmode = os.getenv("PGSSLMODE", "require")
    return make_conninfo(
        host=host,
        port=port,
        dbname=dbname,
        user=user,
        password=password,
        sslmode=sslmode,
    )


def load_to_postgres(
    processed_dir: Path = PROCESSED_DIR,
    schema_path: Path = SCHEMA_PATH,
    conninfo: str | None = None,
) -> dict:
    """Aplica schema.sql e carrega os CSVs tratados em transação única idempotente."""
    dsn = conninfo or get_conninfo()
    schema_sql = schema_path.read_text(encoding="utf-8")

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
            cur.execute(
                "TRUNCATE TABLE avaliacoes_clientes, itens_venda, vendas, produtos, clientes "
                "RESTART IDENTITY CASCADE;"
            )
            for table, columns in TABLE_LOAD_ORDER:
                csv_path = processed_dir / f"{table}.csv"
                copy_sql = f"COPY {table} ({columns}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE)"
                with csv_path.open("r", encoding="utf-8") as f:
                    with cur.copy(copy_sql) as copy:
                        while chunk := f.read(65536):
                            copy.write(chunk)

            counts: dict[str, int] = {}
            for table, _ in TABLE_LOAD_ORDER:
                cur.execute(f"SELECT COUNT(*) FROM {table};")
                counts[table] = int(cur.fetchone()[0])

            cur.execute(
                "SELECT pg_size_pretty(pg_database_size(current_database())), "
                "ROUND(pg_database_size(current_database())::NUMERIC / (1024 * 1024), 2);"
            )
            size_pretty, size_mb = cur.fetchone()
        conn.commit()

    return {
        "counts": counts,
        "db_size_pretty": str(size_pretty),
        "db_size_mb": float(size_mb),
        "pct_limit_1gb": round(float(size_mb) / 1024.0 * 100.0, 4),
    }
