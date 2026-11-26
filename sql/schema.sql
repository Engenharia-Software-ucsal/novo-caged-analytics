-- PrismaVarejo — Modelagem Relacional Normalizada (PostgreSQL 16)

CREATE TABLE IF NOT EXISTS clientes (
    id_cliente INT PRIMARY KEY,
    idade SMALLINT NOT NULL CHECK (idade BETWEEN 16 AND 110),
    faixa_etaria VARCHAR(20) NOT NULL,
    genero VARCHAR(30) NOT NULL,
    regiao VARCHAR(30) NOT NULL,
    faixa_renda VARCHAR(30) NOT NULL
);

CREATE TABLE IF NOT EXISTS produtos (
    id_produto INT PRIMARY KEY,
    nome_produto VARCHAR(150) NOT NULL,
    categoria VARCHAR(60) NOT NULL,
    preco NUMERIC(10, 2) NOT NULL CHECK (preco >= 0)
);

CREATE TABLE IF NOT EXISTS vendas (
    id_venda INT PRIMARY KEY,
    id_cliente INT NOT NULL REFERENCES clientes (id_cliente),
    data_venda DATE NOT NULL,
    valor_total NUMERIC(12, 2) NOT NULL CHECK (valor_total >= 0),
    canal_venda VARCHAR(30) NOT NULL
);

CREATE TABLE IF NOT EXISTS itens_venda (
    id_item SERIAL PRIMARY KEY,
    id_venda INT NOT NULL REFERENCES vendas (id_venda),
    id_produto INT NOT NULL REFERENCES produtos (id_produto),
    quantidade SMALLINT NOT NULL CHECK (quantidade > 0),
    preco_unitario NUMERIC(10, 2) NOT NULL CHECK (preco_unitario >= 0)
);

CREATE TABLE IF NOT EXISTS avaliacoes_clientes (
    id_avaliacao INT PRIMARY KEY,
    id_venda INT NOT NULL UNIQUE REFERENCES vendas (id_venda),
    sentimento VARCHAR(20) NOT NULL,
    tema_reclamacao VARCHAR(50) NOT NULL,
    resumo_texto VARCHAR(280) NOT NULL
);

-- Índices estratégicos para aceleração das consultas interseccionais e dashboards
CREATE INDEX IF NOT EXISTS idx_vendas_data_venda ON vendas (data_venda);
CREATE INDEX IF NOT EXISTS idx_vendas_canal_venda ON vendas (canal_venda);
CREATE INDEX IF NOT EXISTS idx_clientes_regiao_faixa_renda ON clientes (regiao, faixa_renda);
CREATE INDEX IF NOT EXISTS idx_clientes_genero_faixa_etaria ON clientes (genero, faixa_etaria);
