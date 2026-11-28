"""Consultas SQL parametrizadas (Star Schema Novo CAGED + LGPD HAVING >= 5) para o dashboard."""

from __future__ import annotations

import pandas as pd
import psycopg

from etl.load import get_conninfo


def _build_where(
    anos: list[int],
    regioes: list[str],
    ufs: list[str],
    sexos: list[str],
    racas: list[str],
    faixas_etarias: list[str],
    escolaridades: list[str] | None = None,
    macrossetores: list[str] | None = None,
) -> tuple[str, list]:
    clauses: list[str] = ["1 = 1"]
    params: list = []
    if anos:
        clauses.append("t.ano = ANY(%s)")
        params.append(anos)
    if regioes:
        clauses.append("l.regiao = ANY(%s)")
        params.append(regioes)
    if ufs:
        clauses.append("l.sigla_uf = ANY(%s)")
        params.append(ufs)
    if sexos:
        clauses.append("p.sexo = ANY(%s)")
        params.append(sexos)
    if racas:
        clauses.append("p.raca_cor = ANY(%s)")
        params.append(racas)
    if faixas_etarias:
        clauses.append("p.faixa_etaria = ANY(%s)")
        params.append(faixas_etarias)
    if escolaridades:
        clauses.append("p.escolaridade = ANY(%s)")
        params.append(escolaridades)
    if macrossetores:
        clauses.append("s.macrossetor = ANY(%s)")
        params.append(macrossetores)
    return " AND ".join(clauses), params


def _query_df(conn: psycopg.Connection, sql: str, params: list | None = None) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params or [])
        rows = cur.fetchall()
        cols = [d.name for d in cur.description]
    return pd.DataFrame(rows, columns=cols)


def load_filter_options(conninfo: str | None = None) -> dict:
    """Retorna opções distintas para os filtros cruzados do dashboard."""
    with psycopg.connect(conninfo or get_conninfo()) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT DISTINCT ano FROM dim_tempo ORDER BY ano;")
            anos = [int(r[0]) for r in cur.fetchall()]
            cur.execute("SELECT DISTINCT regiao FROM dim_localidade ORDER BY regiao;")
            regioes = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT sigla_uf, regiao FROM dim_localidade ORDER BY sigla_uf;")
            uf_regiao = [(r[0], r[1]) for r in cur.fetchall()]
            cur.execute("SELECT DISTINCT sexo FROM dim_perfil_demografico ORDER BY sexo;")
            sexos = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT DISTINCT raca_cor FROM dim_perfil_demografico ORDER BY raca_cor;")
            racas = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT DISTINCT faixa_etaria FROM dim_perfil_demografico ORDER BY faixa_etaria;")
            faixas_etarias = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT DISTINCT escolaridade FROM dim_perfil_demografico ORDER BY escolaridade;")
            escolaridades = [r[0] for r in cur.fetchall()]
            cur.execute("SELECT DISTINCT macrossetor FROM dim_setor_cnae ORDER BY macrossetor;")
            macrossetores = [r[0] for r in cur.fetchall()]

    return {
        "anos": anos,
        "regioes": regioes,
        "ufs": [u for u, _ in uf_regiao],
        "uf_to_regiao": dict(uf_regiao),
        "sexos": sexos,
        "racas": racas,
        "faixas_etarias": faixas_etarias,
        "escolaridades": escolaridades,
        "macrossetores": macrossetores,
    }


def fetch_dashboard_data(
    anos: list[int],
    regioes: list[str],
    ufs: list[str],
    sexos: list[str],
    racas: list[str],
    faixas_etarias: list[str],
    escolaridades: list[str] | None = None,
    macrossetores: list[str] | None = None,
    conninfo: str | None = None,
) -> dict:
    """Executa KPIs, análises ODS 5 & 18 (HAVING >= 5), Funil de Liderança, Turnover e Volumetria."""
    where_sql, params = _build_where(
        anos, regioes, ufs, sexos, racas, faixas_etarias, escolaridades, macrossetores
    )

    base_joins = """
        FROM fato_movimentacoes_caged f
        JOIN dim_tempo t ON t.competencia = f.competencia
        JOIN dim_localidade l ON l.codigo_uf = f.codigo_uf
        JOIN dim_setor_cnae s ON s.codigo_secao = f.codigo_secao
        JOIN dim_ocupacao_cbo o ON o.codigo_cbo = f.codigo_cbo
        JOIN dim_perfil_demografico p ON p.id_perfil = f.id_perfil
    """

    with psycopg.connect(conninfo or get_conninfo()) as conn:
        kpis_df = _query_df(
            conn,
            f"""
            SELECT
                COUNT(*)::INT AS total_movimentacoes,
                COUNT(*) FILTER (WHERE f.saldo_movimentacao = 1)::INT AS admissoes,
                COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1)::INT AS desligamentos,
                COALESCE(SUM(f.saldo_movimentacao), 0)::INT AS saldo_liquido,
                COALESCE(ROUND(AVG(f.salario_mensal), 2), 0)::FLOAT AS media_salarial,
                COALESCE(ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.salario_mensal)::NUMERIC, 2), 0)::FLOAT AS mediana_salarial,
                COALESCE(ROUND(AVG(f.salario_hora), 2), 0)::FLOAT AS salario_hora_medio,
                COALESCE(ROUND(100.0 * COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1) / NULLIF(COUNT(*), 0), 2), 0)::FLOAT AS taxa_desligamento_pct
            {base_joins}
            WHERE {where_sql};
            """,
            params,
        )

        genero_raca = _query_df(
            conn,
            f"""
            SELECT
                p.sexo,
                p.raca_cor,
                COUNT(*)::INT AS total_movimentacoes,
                COUNT(*) FILTER (WHERE f.saldo_movimentacao = 1)::INT AS admissoes,
                COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1)::INT AS desligamentos,
                SUM(f.saldo_movimentacao)::INT AS saldo_liquido,
                ROUND(AVG(f.salario_mensal), 2)::FLOAT AS media_salarial,
                ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.salario_mensal)::NUMERIC, 2)::FLOAT AS mediana_salarial,
                ROUND(AVG(f.salario_hora), 2)::FLOAT AS salario_hora_medio,
                ROUND(100.0 * COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1) / NULLIF(COUNT(*), 0), 2)::FLOAT AS taxa_desligamento_pct
            {base_joins}
            WHERE {where_sql}
            GROUP BY p.sexo, p.raca_cor
            HAVING COUNT(*) >= 5
            ORDER BY media_salarial DESC;
            """,
            params,
        )

        funil_lideranca = _query_df(
            conn,
            f"""
            SELECT
                o.nivel_hierarquico,
                p.sexo,
                p.raca_cor,
                COUNT(*)::INT AS total_movimentacoes,
                ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY o.nivel_hierarquico), 2)::FLOAT AS participacao_nivel_pct,
                ROUND(AVG(f.salario_mensal), 2)::FLOAT AS media_salarial,
                ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.salario_mensal)::NUMERIC, 2)::FLOAT AS mediana_salarial,
                ROUND(AVG(f.salario_hora), 2)::FLOAT AS salario_hora_medio,
                SUM(f.saldo_movimentacao)::INT AS saldo_liquido,
                ROUND(100.0 * COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1) / NULLIF(COUNT(*), 0), 2)::FLOAT AS taxa_desligamento_pct
            {base_joins}
            WHERE {where_sql}
            GROUP BY o.nivel_hierarquico, p.sexo, p.raca_cor
            HAVING COUNT(*) >= 5
            ORDER BY o.nivel_hierarquico, participacao_nivel_pct DESC;
            """,
            params,
        )

        turnover_setor = _query_df(
            conn,
            f"""
            SELECT
                t.ano,
                s.codigo_secao,
                s.macrossetor,
                s.nome_secao,
                COUNT(*)::INT AS total_movimentacoes,
                COUNT(*) FILTER (WHERE f.saldo_movimentacao = 1)::INT AS admissoes,
                COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1)::INT AS desligamentos,
                SUM(f.saldo_movimentacao)::INT AS saldo_liquido,
                ROUND(100.0 * COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1) / NULLIF(COUNT(*), 0), 2)::FLOAT AS taxa_desligamento_pct,
                ROUND(AVG(f.salario_mensal), 2)::FLOAT AS media_salarial,
                ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.salario_mensal)::NUMERIC, 2)::FLOAT AS mediana_salarial,
                ROUND(AVG(f.salario_hora), 2)::FLOAT AS salario_hora_medio
            {base_joins}
            WHERE {where_sql}
            GROUP BY t.ano, s.codigo_secao, s.macrossetor, s.nome_secao
            HAVING COUNT(*) >= 5
            ORDER BY t.ano DESC, total_movimentacoes DESC;
            """,
            params,
        )

        regiao_uf = _query_df(
            conn,
            f"""
            SELECT
                l.regiao,
                l.sigla_uf,
                l.nome_uf,
                p.sexo,
                p.raca_cor,
                COUNT(*)::INT AS total_movimentacoes,
                SUM(f.saldo_movimentacao)::INT AS saldo_liquido,
                ROUND(AVG(f.salario_mensal), 2)::FLOAT AS media_salarial,
                ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.salario_mensal)::NUMERIC, 2)::FLOAT AS mediana_salarial,
                ROUND(AVG(f.salario_hora), 2)::FLOAT AS salario_hora_medio,
                ROUND(100.0 * COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1) / NULLIF(COUNT(*), 0), 2)::FLOAT AS taxa_desligamento_pct
            {base_joins}
            WHERE {where_sql}
            GROUP BY l.regiao, l.sigla_uf, l.nome_uf, p.sexo, p.raca_cor
            HAVING COUNT(*) >= 5
            ORDER BY l.regiao, l.sigla_uf;
            """,
            params,
        )

        escolaridade_intersec = _query_df(
            conn,
            f"""
            SELECT
                p.escolaridade,
                p.sexo,
                p.raca_cor,
                COUNT(*)::INT AS total_movimentacoes,
                SUM(f.saldo_movimentacao)::INT AS saldo_liquido,
                ROUND(AVG(f.salario_mensal), 2)::FLOAT AS media_salarial,
                ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.salario_mensal)::NUMERIC, 2)::FLOAT AS mediana_salarial,
                ROUND(AVG(f.salario_hora), 2)::FLOAT AS salario_hora_medio,
                ROUND(100.0 * COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1) / NULLIF(COUNT(*), 0), 2)::FLOAT AS taxa_desligamento_pct
            {base_joins}
            WHERE {where_sql}
            GROUP BY p.escolaridade, p.sexo, p.raca_cor
            HAVING COUNT(*) >= 5
            ORDER BY p.escolaridade, media_salarial DESC;
            """,
            params,
        )

        faixa_etaria_intersec = _query_df(
            conn,
            f"""
            SELECT
                p.faixa_etaria,
                p.sexo,
                COUNT(*)::INT AS total_movimentacoes,
                SUM(f.saldo_movimentacao)::INT AS saldo_liquido,
                ROUND(AVG(f.salario_mensal), 2)::FLOAT AS media_salarial,
                ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.salario_mensal)::NUMERIC, 2)::FLOAT AS mediana_salarial,
                ROUND(AVG(f.salario_hora), 2)::FLOAT AS salario_hora_medio,
                ROUND(100.0 * COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1) / NULLIF(COUNT(*), 0), 2)::FLOAT AS taxa_desligamento_pct
            {base_joins}
            WHERE {where_sql}
            GROUP BY p.faixa_etaria, p.sexo
            HAVING COUNT(*) >= 5
            ORDER BY p.faixa_etaria, p.sexo;
            """,
            params,
        )

        table_counts = _query_df(
            conn,
            """
            SELECT 'dim_tempo' AS tabela, COUNT(*) AS total_registros FROM dim_tempo
            UNION ALL SELECT 'dim_localidade', COUNT(*) FROM dim_localidade
            UNION ALL SELECT 'dim_setor_cnae', COUNT(*) FROM dim_setor_cnae
            UNION ALL SELECT 'dim_ocupacao_cbo', COUNT(*) FROM dim_ocupacao_cbo
            UNION ALL SELECT 'dim_perfil_demografico', COUNT(*) FROM dim_perfil_demografico
            UNION ALL SELECT 'fato_movimentacoes_caged', COUNT(*) FROM fato_movimentacoes_caged;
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
        "genero_raca": genero_raca,
        "funil_lideranca": funil_lideranca,
        "turnover_setor": turnover_setor,
        "regiao_uf": regiao_uf,
        "escolaridade_intersec": escolaridade_intersec,
        "faixa_etaria_intersec": faixa_etaria_intersec,
        "table_counts": table_counts,
        "volumetry": volumetry.iloc[0].to_dict(),
    }


def fetch_drilldown_data(
    level: str,
    anos: list[int],
    regioes: list[str],
    ufs: list[str],
    sexos: list[str],
    racas: list[str],
    faixas_etarias: list[str],
    selected_regiao: str | None = None,
    selected_uf: str | None = None,
    selected_setor: str | None = None,
    conninfo: str | None = None,
) -> pd.DataFrame:
    """Consulta de drill-down hierárquico (Região -> UF -> Setor CNAE -> Top Ocupações CBO)."""
    eff_regioes = [selected_regiao] if selected_regiao else regioes
    eff_ufs = [selected_uf] if selected_uf else ufs
    where_sql, params = _build_where(anos, eff_regioes, eff_ufs, sexos, racas, faixas_etarias)

    if selected_setor:
        where_sql += " AND s.nome_secao = %s"
        params.append(selected_setor)

    level_map = {
        "Região": ("l.regiao", "l.regiao"),
        "Estado (UF)": ("l.sigla_uf || ' - ' || l.nome_uf", "l.sigla_uf, l.nome_uf"),
        "Setor (CNAE)": ("s.nome_secao", "s.nome_secao"),
        "Ocupação (CBO)": ("o.titulo_ocupacao", "o.titulo_ocupacao"),
    }
    select_col, group_col = level_map.get(level, level_map["Região"])
    limit_clause = "LIMIT 20" if level == "Ocupação (CBO)" else ""

    sql = f"""
        SELECT
            {select_col} AS segmento,
            COUNT(*)::INT AS total_movimentacoes,
            COUNT(*) FILTER (WHERE f.saldo_movimentacao = 1)::INT AS admissoes,
            COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1)::INT AS desligamentos,
            SUM(f.saldo_movimentacao)::INT AS saldo_liquido,
            ROUND(AVG(f.salario_mensal), 2)::FLOAT AS media_salarial,
            ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.salario_mensal)::NUMERIC, 2)::FLOAT AS mediana_salarial,
            ROUND(AVG(f.salario_hora), 2)::FLOAT AS salario_hora_medio,
            ROUND(100.0 * COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1) / NULLIF(COUNT(*), 0), 2)::FLOAT AS taxa_desligamento_pct
        FROM fato_movimentacoes_caged f
        JOIN dim_tempo t ON t.competencia = f.competencia
        JOIN dim_localidade l ON l.codigo_uf = f.codigo_uf
        JOIN dim_setor_cnae s ON s.codigo_secao = f.codigo_secao
        JOIN dim_ocupacao_cbo o ON o.codigo_cbo = f.codigo_cbo
        JOIN dim_perfil_demografico p ON p.id_perfil = f.id_perfil
        WHERE {where_sql}
        GROUP BY {group_col}
        HAVING COUNT(*) >= 5
        ORDER BY total_movimentacoes DESC
        {limit_clause};
    """
    with psycopg.connect(conninfo or get_conninfo()) as conn:
        return _query_df(conn, sql, params)
