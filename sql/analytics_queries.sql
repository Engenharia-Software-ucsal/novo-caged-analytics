-- Novo CAGED (PDET/MTE) — Métricas Interseccionais ODS 5 & 18, Funil de Liderança, Turnover e Volumetria
-- Conformidade LGPD: todas as consultas agregadas aplicam HAVING COUNT(*) >= 5

-- 1. ODS 5 & 18 — GAP Salarial Interseccional (Gênero x Raça/Cor) com Média, Mediana e Salário/Hora
WITH grupos AS (
    SELECT
        p.sexo,
        p.raca_cor,
        COUNT(*) AS total_movimentacoes,
        ROUND(AVG(f.salario_mensal), 2) AS media_salarial,
        ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.salario_mensal)::NUMERIC, 2) AS mediana_salarial,
        ROUND(AVG(f.salario_hora), 2) AS salario_hora_medio,
        SUM(f.saldo_movimentacao) AS saldo_liquido
    FROM fato_movimentacoes_caged f
    JOIN dim_perfil_demografico p ON p.id_perfil = f.id_perfil
    GROUP BY p.sexo, p.raca_cor
    HAVING COUNT(*) >= 5
),
ref AS (
    SELECT MAX(media_salarial) FILTER (WHERE sexo = 'MASCULINO' AND raca_cor = 'BRANCA') AS ref_salario
    FROM grupos
)
SELECT
    g.sexo,
    g.raca_cor,
    g.total_movimentacoes,
    g.media_salarial,
    g.mediana_salarial,
    g.salario_hora_medio,
    g.saldo_liquido,
    ROUND(100.0 * (g.media_salarial - r.ref_salario) / NULLIF(r.ref_salario, 0), 2) AS gap_salarial_pct
FROM grupos g
CROSS JOIN ref r
ORDER BY g.media_salarial DESC;

-- 2. Funil de Liderança Corporativa (Nível Hierárquico CBO x Gênero x Raça/Cor)
SELECT
    o.nivel_hierarquico,
    p.sexo,
    p.raca_cor,
    COUNT(*) AS total_movimentacoes,
    ROUND(
        100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY o.nivel_hierarquico),
        2
    ) AS participacao_nivel_pct,
    ROUND(AVG(f.salario_mensal), 2) AS media_salarial,
    ROUND(AVG(f.salario_hora), 2) AS salario_hora_medio
FROM fato_movimentacoes_caged f
JOIN dim_ocupacao_cbo o ON o.codigo_cbo = f.codigo_cbo
JOIN dim_perfil_demografico p ON p.id_perfil = f.id_perfil
GROUP BY o.nivel_hierarquico, p.sexo, p.raca_cor
HAVING COUNT(*) >= 5
ORDER BY o.nivel_hierarquico, participacao_nivel_pct DESC;

-- 3. Dinâmica de Emprego Formal e Turnover Setorial (Setor CNAE x Ano)
SELECT
    t.ano,
    s.macrossetor,
    s.nome_secao,
    COUNT(*) AS total_movimentacoes,
    COUNT(*) FILTER (WHERE f.saldo_movimentacao = 1) AS admissoes,
    COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1) AS desligamentos,
    SUM(f.saldo_movimentacao) AS saldo_liquido,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE f.saldo_movimentacao = -1) / NULLIF(COUNT(*), 0),
        2
    ) AS taxa_desligamento_pct,
    ROUND(AVG(f.salario_mensal), 2) AS media_salarial
FROM fato_movimentacoes_caged f
JOIN dim_tempo t ON t.competencia = f.competencia
JOIN dim_setor_cnae s ON s.codigo_secao = f.codigo_secao
GROUP BY t.ano, s.macrossetor, s.nome_secao
HAVING COUNT(*) >= 5
ORDER BY t.ano DESC, total_movimentacoes DESC;

-- 4. Disparidade Regional (Região x Gênero x Raça/Cor)
SELECT
    l.regiao,
    p.sexo,
    p.raca_cor,
    COUNT(*) AS total_movimentacoes,
    ROUND(AVG(f.salario_mensal), 2) AS media_salarial,
    ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY f.salario_mensal)::NUMERIC, 2) AS mediana_salarial,
    ROUND(AVG(f.salario_hora), 2) AS salario_hora_medio,
    SUM(f.saldo_movimentacao) AS saldo_liquido
FROM fato_movimentacoes_caged f
JOIN dim_localidade l ON l.codigo_uf = f.codigo_uf
JOIN dim_perfil_demografico p ON p.id_perfil = f.id_perfil
GROUP BY l.regiao, p.sexo, p.raca_cor
HAVING COUNT(*) >= 5
ORDER BY l.regiao, media_salarial DESC;

-- 5. Retorno Educacional Interseccional (Escolaridade x Gênero x Raça/Cor)
SELECT
    p.escolaridade,
    p.sexo,
    p.raca_cor,
    COUNT(*) AS total_movimentacoes,
    ROUND(AVG(f.salario_mensal), 2) AS media_salarial,
    ROUND(AVG(f.salario_hora), 2) AS salario_hora_medio
FROM fato_movimentacoes_caged f
JOIN dim_perfil_demografico p ON p.id_perfil = f.id_perfil
GROUP BY p.escolaridade, p.sexo, p.raca_cor
HAVING COUNT(*) >= 5
ORDER BY p.escolaridade, media_salarial DESC;

-- 6. Validação de Carga: Contagem de registros nas 6 tabelas do Star Schema
SELECT 'dim_tempo' AS tabela, COUNT(*) AS total_registros FROM dim_tempo
UNION ALL
SELECT 'dim_localidade', COUNT(*) FROM dim_localidade
UNION ALL
SELECT 'dim_setor_cnae', COUNT(*) FROM dim_setor_cnae
UNION ALL
SELECT 'dim_ocupacao_cbo', COUNT(*) FROM dim_ocupacao_cbo
UNION ALL
SELECT 'dim_perfil_demografico', COUNT(*) FROM dim_perfil_demografico
UNION ALL
SELECT 'fato_movimentacoes_caged', COUNT(*) FROM fato_movimentacoes_caged;

-- 7. Monitoramento de Volumetria (Limite de 1 GB — Aiven Free Tier)
SELECT
    current_database() AS banco,
    pg_size_pretty(pg_database_size(current_database())) AS tamanho_legivel,
    ROUND(pg_database_size(current_database())::NUMERIC / (1024 * 1024), 2) AS tamanho_mb,
    ROUND(100.0 * pg_database_size(current_database())::NUMERIC / (1024 * 1024 * 1024), 4) AS percentual_limite_1gb;
