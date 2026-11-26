-- PrismaVarejo — Métricas Interseccionais Obrigatórias (LGPD: HAVING >= 5) e Volumetria

-- 1. Gênero x Faixa Etária: Frequência média de compras por cliente
SELECT
    c.genero,
    c.faixa_etaria,
    COUNT(DISTINCT c.id_cliente) AS clientes_unicos,
    COUNT(v.id_venda) AS total_vendas,
    ROUND(COUNT(v.id_venda)::NUMERIC / COUNT(DISTINCT c.id_cliente), 2) AS frequencia_media_compras
FROM clientes c
JOIN vendas v ON v.id_cliente = c.id_cliente
GROUP BY c.genero, c.faixa_etaria
HAVING COUNT(DISTINCT c.id_cliente) >= 5
ORDER BY c.genero, c.faixa_etaria;

-- 2. Região x Faixa de Renda: Ticket médio e faturamento total
SELECT
    c.regiao,
    c.faixa_renda,
    COUNT(DISTINCT c.id_cliente) AS clientes_unicos,
    COUNT(v.id_venda) AS total_vendas,
    ROUND(AVG(v.valor_total), 2) AS ticket_medio,
    ROUND(SUM(v.valor_total), 2) AS faturamento_total
FROM clientes c
JOIN vendas v ON v.id_cliente = c.id_cliente
GROUP BY c.regiao, c.faixa_renda
HAVING COUNT(DISTINCT c.id_cliente) >= 5
ORDER BY faturamento_total DESC;

-- 3. Gênero x Região: Volume de vendas e participação regional
SELECT
    c.regiao,
    c.genero,
    COUNT(DISTINCT c.id_cliente) AS clientes_unicos,
    COUNT(v.id_venda) AS volume_vendas,
    ROUND(SUM(v.valor_total), 2) AS faturamento_total,
    ROUND(
        100.0 * COUNT(v.id_venda) / SUM(COUNT(v.id_venda)) OVER (PARTITION BY c.regiao),
        2
    ) AS participacao_regional_pct
FROM clientes c
JOIN vendas v ON v.id_cliente = c.id_cliente
GROUP BY c.regiao, c.genero
HAVING COUNT(DISTINCT c.id_cliente) >= 5
ORDER BY c.regiao, volume_vendas DESC;

-- 4. Idade (Faixa Etária) x Canal de Venda: Participação / conversão entre loja física e e-commerce
SELECT
    c.faixa_etaria,
    v.canal_venda,
    COUNT(DISTINCT c.id_cliente) AS clientes_unicos,
    COUNT(v.id_venda) AS total_pedidos,
    ROUND(
        100.0 * COUNT(v.id_venda) / SUM(COUNT(v.id_venda)) OVER (PARTITION BY c.faixa_etaria),
        2
    ) AS participacao_canal_pct
FROM clientes c
JOIN vendas v ON v.id_cliente = c.id_cliente
GROUP BY c.faixa_etaria, v.canal_venda
HAVING COUNT(DISTINCT c.id_cliente) >= 5
ORDER BY c.faixa_etaria, v.canal_venda;

-- 5. Renda x Categoria de Produto: Preferência de consumo por faixa socioeconômica
SELECT
    c.faixa_renda,
    p.categoria,
    COUNT(DISTINCT c.id_cliente) AS clientes_unicos,
    SUM(iv.quantidade) AS total_itens_vendidos,
    ROUND(SUM(iv.quantidade * iv.preco_unitario), 2) AS faturamento_categoria,
    ROUND(
        100.0 * SUM(iv.quantidade * iv.preco_unitario)
        / SUM(SUM(iv.quantidade * iv.preco_unitario)) OVER (PARTITION BY c.faixa_renda),
        2
    ) AS participacao_renda_pct
FROM clientes c
JOIN vendas v ON v.id_cliente = c.id_cliente
JOIN itens_venda iv ON iv.id_venda = v.id_venda
JOIN produtos p ON p.id_produto = iv.id_produto
GROUP BY c.faixa_renda, p.categoria
HAVING COUNT(DISTINCT c.id_cliente) >= 5
ORDER BY c.faixa_renda, faturamento_categoria DESC;

-- 6. Validação de Carga: Contagem de registros por tabela
SELECT 'clientes' AS tabela, COUNT(*) AS total_registros FROM clientes
UNION ALL
SELECT 'produtos', COUNT(*) FROM produtos
UNION ALL
SELECT 'vendas', COUNT(*) FROM vendas
UNION ALL
SELECT 'itens_venda', COUNT(*) FROM itens_venda
UNION ALL
SELECT 'avaliacoes_clientes', COUNT(*) FROM avaliacoes_clientes;

-- 7. Monitoramento de Volumetria (Limite de 1 GB — Aiven Free Tier)
SELECT
    current_database() AS banco,
    pg_size_pretty(pg_database_size(current_database())) AS tamanho_legivel,
    ROUND(pg_database_size(current_database())::NUMERIC / (1024 * 1024), 2) AS tamanho_mb,
    ROUND(100.0 * pg_database_size(current_database())::NUMERIC / (1024 * 1024 * 1024), 4) AS percentual_limite_1gb;
