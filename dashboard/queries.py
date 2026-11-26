"""Consultas SQL parametrizadas e compatíveis com LGPD para o dashboard PrismaVarejo."""

from __future__ import annotations

from datetime import date

import pandas as pd
import psycopg

from etl.load import get_conninfo


def _build_where(
    start_date: date,
    end_date: date,
    regioes: list[str],
    generos: list[str],
    faixas_renda: list[str],
    canais: list[str],
) -> tuple[str, list]:
    clauses = ["v.data_venda BETWEEN %s AND %s"]
    params: list = [start_date, end_date]
    if regioes:
        clauses.append("c.regiao = ANY(%s)")
        params.append(regioes)
    if generos:
        clauses.append("c.genero = ANY(%s)")
        params.append(generos)
    if faixas_renda:
        clauses.append("c.faixa_renda = ANY(%s)")
        params.append(faixas_renda)
    if canais:
        clauses.append("v.canal_venda = ANY(%s)")
        params.append(canais)
    return " AND ".join(clauses), params


def _query_df(conn: psycopg.Connection, sql: str, params: list | None = None) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params or [])
        rows = cur.fetchall()
        cols = [d.name for d in cur.description]
    return pd.DataFrame(rows, columns=cols)


def load_filter_options(conninfo: str | None = None) -> dict:
    """Retorna limites de data e valores distintos para os filtros do dashboard."""
    with psycopg.connect(conninfo or get_conninfo()) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT MIN(data_venda), MAX(data_venda) FROM vendas;")
            min_date, max_date = cur.fetchone()
            cur.execute("SELECT DISTINCT regiao FROM clientes ORDER BY regiao;")
            regioes = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT DISTINCT genero FROM clientes ORDER BY genero;")
            generos = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT DISTINCT faixa_renda FROM clientes ORDER BY faixa_renda;")
            faixas_renda = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT DISTINCT canal_venda FROM vendas ORDER BY canal_venda;")
            canais = [r[0] for r in cur.fetchall()]
    return {
        "min_date": min_date,
        "max_date": max_date,
        "regioes": regioes,
        "generos": generos,
        "faixas_renda": faixas_renda,
        "canais": canais,
    }


def fetch_dashboard_data(
    start_date: date,
    end_date: date,
    regioes: list[str],
    generos: list[str],
    faixas_renda: list[str],
    canais: list[str],
    conninfo: str | None = None,
) -> dict:
    """Executa KPIs, 5 métricas interseccionais (LGPD HAVING >= 5), avaliações e volumetria."""
    where_sql, params = _build_where(start_date, end_date, regioes, generos, faixas_renda, canais)

    with psycopg.connect(conninfo or get_conninfo()) as conn:
        kpis_df = _query_df(
            conn,
            f"""
            SELECT
                COALESCE(SUM(v.valor_total), 0)::FLOAT AS faturamento_total,
                COUNT(v.id_venda)::INT AS total_vendas,
                COALESCE(ROUND(AVG(v.valor_total), 2), 0)::FLOAT AS ticket_medio,
                COUNT(DISTINCT c.id_cliente)::INT AS clientes_unicos
            FROM clientes c
            JOIN vendas v ON v.id_cliente = c.id_cliente
            WHERE {where_sql};
            """,
            params,
        )

        genero_faixa_etaria = _query_df(
            conn,
            f"""
            SELECT
                c.genero,
                c.faixa_etaria,
                COUNT(DISTINCT c.id_cliente) AS clientes_unicos,
                COUNT(v.id_venda) AS total_vendas,
                ROUND(COUNT(v.id_venda)::NUMERIC / COUNT(DISTINCT c.id_cliente), 2)::FLOAT AS frequencia_media_compras
            FROM clientes c
            JOIN vendas v ON v.id_cliente = c.id_cliente
            WHERE {where_sql}
            GROUP BY c.genero, c.faixa_etaria
            HAVING COUNT(DISTINCT c.id_cliente) >= 5
            ORDER BY c.faixa_etaria, c.genero;
            """,
            params,
        )

        regiao_faixa_renda = _query_df(
            conn,
            f"""
            SELECT
                c.regiao,
                c.faixa_renda,
                COUNT(DISTINCT c.id_cliente) AS clientes_unicos,
                ROUND(AVG(v.valor_total), 2)::FLOAT AS ticket_medio,
                ROUND(SUM(v.valor_total), 2)::FLOAT AS faturamento_total
            FROM clientes c
            JOIN vendas v ON v.id_cliente = c.id_cliente
            WHERE {where_sql}
            GROUP BY c.regiao, c.faixa_renda
            HAVING COUNT(DISTINCT c.id_cliente) >= 5
            ORDER BY faturamento_total DESC;
            """,
            params,
        )

        genero_regiao = _query_df(
            conn,
            f"""
            SELECT
                c.regiao,
                c.genero,
                COUNT(DISTINCT c.id_cliente) AS clientes_unicos,
                COUNT(v.id_venda) AS volume_vendas,
                ROUND(
                    100.0 * COUNT(v.id_venda) / SUM(COUNT(v.id_venda)) OVER (PARTITION BY c.regiao),
                    2
                )::FLOAT AS participacao_regional_pct
            FROM clientes c
            JOIN vendas v ON v.id_cliente = c.id_cliente
            WHERE {where_sql}
            GROUP BY c.regiao, c.genero
            HAVING COUNT(DISTINCT c.id_cliente) >= 5
            ORDER BY c.regiao, volume_vendas DESC;
            """,
            params,
        )

        faixa_etaria_canal = _query_df(
            conn,
            f"""
            SELECT
                c.faixa_etaria,
                v.canal_venda,
                COUNT(DISTINCT c.id_cliente) AS clientes_unicos,
                COUNT(v.id_venda) AS total_pedidos,
                ROUND(
                    100.0 * COUNT(v.id_venda) / SUM(COUNT(v.id_venda)) OVER (PARTITION BY c.faixa_etaria),
                    2
                )::FLOAT AS participacao_canal_pct
            FROM clientes c
            JOIN vendas v ON v.id_cliente = c.id_cliente
            WHERE {where_sql}
            GROUP BY c.faixa_etaria, v.canal_venda
            HAVING COUNT(DISTINCT c.id_cliente) >= 5
            ORDER BY c.faixa_etaria, v.canal_venda;
            """,
            params,
        )

        renda_categoria = _query_df(
            conn,
            f"""
            SELECT
                c.faixa_renda,
                p.categoria,
                COUNT(DISTINCT c.id_cliente) AS clientes_unicos,
                SUM(iv.quantidade)::INT AS total_itens_vendidos,
                ROUND(SUM(iv.quantidade * iv.preco_unitario), 2)::FLOAT AS faturamento_categoria
            FROM clientes c
            JOIN vendas v ON v.id_cliente = c.id_cliente
            JOIN itens_venda iv ON iv.id_venda = v.id_venda
            JOIN produtos p ON p.id_produto = iv.id_produto
            WHERE {where_sql}
            GROUP BY c.faixa_renda, p.categoria
            HAVING COUNT(DISTINCT c.id_cliente) >= 5
            ORDER BY c.faixa_renda, faturamento_categoria DESC;
            """,
            params,
        )

        reviews_agg = _query_df(
            conn,
            f"""
            SELECT
                a.sentimento,
                a.tema_reclamacao,
                COUNT(*)::INT AS total_avaliacoes
            FROM avaliacoes_clientes a
            JOIN vendas v ON v.id_venda = a.id_venda
            JOIN clientes c ON c.id_cliente = v.id_cliente
            WHERE {where_sql}
            GROUP BY a.sentimento, a.tema_reclamacao
            ORDER BY total_avaliacoes DESC;
            """,
            params,
        )

        reviews_sample = _query_df(
            conn,
            f"""
            SELECT
                v.data_venda,
                v.canal_venda,
                a.sentimento,
                a.tema_reclamacao,
                a.resumo_texto
            FROM avaliacoes_clientes a
            JOIN vendas v ON v.id_venda = a.id_venda
            JOIN clientes c ON c.id_cliente = v.id_cliente
            WHERE {where_sql}
            ORDER BY v.data_venda DESC, a.id_avaliacao DESC
            LIMIT 50;
            """,
            params,
        )

        table_counts = _query_df(
            conn,
            """
            SELECT 'clientes' AS tabela, COUNT(*) AS total_registros FROM clientes
            UNION ALL SELECT 'produtos', COUNT(*) FROM produtos
            UNION ALL SELECT 'vendas', COUNT(*) FROM vendas
            UNION ALL SELECT 'itens_venda', COUNT(*) FROM itens_venda
            UNION ALL SELECT 'avaliacoes_clientes', COUNT(*) FROM avaliacoes_clientes;
            """,
        )

        volumetry = _query_df(
            conn,
            """
            SELECT
                current_database() AS banco,
                pg_size_pretty(pg_database_size(current_database())) AS tamanho_legivel,
                ROUND(pg_database_size(current_database())::NUMERIC / (1024 * 1024), 2)::FLOAT AS tamanho_mb,
                ROUND(100.0 * pg_database_size(current_database())::NUMERIC / (1024 * 1024 * 1024), 4)::FLOAT AS pct_1gb;
            """,
        )

    return {
        "kpis": kpis_df.iloc[0].to_dict(),
        "genero_faixa_etaria": genero_faixa_etaria,
        "regiao_faixa_renda": regiao_faixa_renda,
        "genero_regiao": genero_regiao,
        "faixa_etaria_canal": faixa_etaria_canal,
        "renda_categoria": renda_categoria,
        "reviews_agg": reviews_agg,
        "reviews_sample": reviews_sample,
        "table_counts": table_counts,
        "volumetry": volumetry.iloc[0].to_dict(),
    }
