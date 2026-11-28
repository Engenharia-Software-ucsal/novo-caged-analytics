"""Camada de carga transacional e idempotente do Star Schema Novo CAGED no PostgreSQL 16 (psycopg v3 COPY)."""

from __future__ import annotations

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo

SCHEMA_PATH = Path("sql/schema.sql")
PROCESSED_DIR = Path("data/processed")

TABLE_LOAD_ORDER: list[tuple[str, str]] = [
    ("dim_tempo", "competencia, ano, mes, trimestre, data_referencia"),
    ("dim_localidade", "codigo_uf, sigla_uf, nome_uf, codigo_regiao, regiao"),
    ("dim_setor_cnae", "codigo_secao, nome_secao, macrossetor"),
    ("dim_ocupacao_cbo", "codigo_cbo, titulo_ocupacao, grande_grupo, nivel_hierarquico, is_lideranca"),
    ("dim_perfil_demografico", "id_perfil, sexo, raca_cor, faixa_etaria, escolaridade"),
    (
        "fato_movimentacoes_caged",
        "id_movimentacao, competencia, codigo_uf, codigo_secao, codigo_cbo, id_perfil, "
        "saldo_movimentacao, tipo_movimentacao, porte_estabelecimento, idade, "
        "horas_contratuais, salario_mensal, salario_hora",
    ),
]


def _get_env_or_secret(key: str, default: str | None = None) -> str:
    """Lê variável de ambiente ou Streamlit Secrets (suporte a deploy no Streamlit Cloud)."""
    val = os.getenv(key)
    if val is not None:
        return val
    try:
        import streamlit as st  # type: ignore

        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    if default is not None:
        return default
    raise KeyError(key)


def get_conninfo() -> str:
    """Monta string de conexão PostgreSQL com sslmode=require como padrão obrigatório."""
    load_dotenv()
    host = _get_env_or_secret("PGHOST")
    port = _get_env_or_secret("PGPORT", "5432")
    dbname = _get_env_or_secret("PGDATABASE")
    user = _get_env_or_secret("PGUSER")
    password = _get_env_or_secret("PGPASSWORD")
    sslmode = _get_env_or_secret("PGSSLMODE", "require")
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
    """Remove tabelas legadas (se houver), aplica schema.sql e carrega o Star Schema via COPY."""
    dsn = conninfo or get_conninfo()
    schema_sql = schema_path.read_text(encoding="utf-8")

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            # Remove tabelas do domínio anterior (se existirem) para manter volumetria limpa no Free Tier
            cur.execute(
                "DROP TABLE IF EXISTS avaliacoes_clientes, itens_venda, vendas, produtos, clientes CASCADE;"
            )
            cur.execute(schema_sql)
            cur.execute(
                "TRUNCATE TABLE fato_movimentacoes_caged, dim_perfil_demografico, dim_ocupacao_cbo, "
                "dim_setor_cnae, dim_localidade, dim_tempo RESTART IDENTITY CASCADE;"
            )
            for table, columns in TABLE_LOAD_ORDER:
                csv_path = processed_dir / f"{table}.csv"
                copy_sql = f"COPY {table} ({columns}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE)"
                with csv_path.open("r", encoding="utf-8") as f:
                    with cur.copy(copy_sql) as copy:
                        while chunk := f.read(65536):
                            copy.write(chunk)

            cur.execute("ANALYZE;")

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
