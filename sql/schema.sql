-- Novo CAGED (PDET/MTE) — Modelagem Estrela (Star Schema) no PostgreSQL 16 (Aiven Free Tier)
-- Alinhamento: ODS 5 (Igualdade de Gênero) e ODS 18 (Igualdade Étnico-Racial)

CREATE TABLE IF NOT EXISTS dim_tempo (
    competencia INT PRIMARY KEY,
    ano SMALLINT NOT NULL CHECK (ano BETWEEN 2020 AND 2030),
    mes SMALLINT NOT NULL CHECK (mes BETWEEN 1 AND 12),
    trimestre SMALLINT NOT NULL CHECK (trimestre BETWEEN 1 AND 4),
    data_referencia DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_localidade (
    codigo_uf SMALLINT PRIMARY KEY,
    sigla_uf CHAR(2) NOT NULL UNIQUE,
    nome_uf VARCHAR(40) NOT NULL,
    codigo_regiao SMALLINT NOT NULL,
    regiao VARCHAR(20) NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_setor_cnae (
    codigo_secao CHAR(1) PRIMARY KEY,
    nome_secao VARCHAR(120) NOT NULL,
    macrossetor VARCHAR(40) NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_ocupacao_cbo (
    codigo_cbo CHAR(6) PRIMARY KEY,
    titulo_ocupacao VARCHAR(180) NOT NULL,
    grande_grupo SMALLINT NOT NULL CHECK (grande_grupo BETWEEN 0 AND 9),
    nivel_hierarquico VARCHAR(40) NOT NULL,
    is_lideranca BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS dim_perfil_demografico (
    id_perfil INT PRIMARY KEY,
    sexo VARCHAR(20) NOT NULL,
    raca_cor VARCHAR(20) NOT NULL,
    faixa_etaria VARCHAR(20) NOT NULL,
    escolaridade VARCHAR(40) NOT NULL,
    UNIQUE (sexo, raca_cor, faixa_etaria, escolaridade)
);

CREATE TABLE IF NOT EXISTS fato_movimentacoes_caged (
    id_movimentacao INT PRIMARY KEY,
    competencia INT NOT NULL REFERENCES dim_tempo (competencia),
    codigo_uf SMALLINT NOT NULL REFERENCES dim_localidade (codigo_uf),
    codigo_secao CHAR(1) NOT NULL REFERENCES dim_setor_cnae (codigo_secao),
    codigo_cbo CHAR(6) NOT NULL REFERENCES dim_ocupacao_cbo (codigo_cbo),
    id_perfil INT NOT NULL REFERENCES dim_perfil_demografico (id_perfil),
    saldo_movimentacao SMALLINT NOT NULL CHECK (saldo_movimentacao IN (-1, 1)),
    tipo_movimentacao VARCHAR(80) NOT NULL,
    porte_estabelecimento VARCHAR(30) NOT NULL,
    idade SMALLINT NOT NULL CHECK (idade BETWEEN 14 AND 100),
    horas_contratuais NUMERIC(5, 2) NOT NULL CHECK (horas_contratuais > 0 AND horas_contratuais <= 60),
    salario_mensal NUMERIC(12, 2) NOT NULL CHECK (salario_mensal > 0),
    salario_hora NUMERIC(10, 2) NOT NULL CHECK (salario_hora > 0)
);

-- Índices estratégicos para aceleração das consultas interseccionais, drill-down e dashboard
CREATE INDEX IF NOT EXISTS idx_fato_competencia ON fato_movimentacoes_caged (competencia);
CREATE INDEX IF NOT EXISTS idx_fato_codigo_uf ON fato_movimentacoes_caged (codigo_uf);
CREATE INDEX IF NOT EXISTS idx_fato_codigo_secao ON fato_movimentacoes_caged (codigo_secao);
CREATE INDEX IF NOT EXISTS idx_fato_codigo_cbo ON fato_movimentacoes_caged (codigo_cbo);
CREATE INDEX IF NOT EXISTS idx_fato_id_perfil ON fato_movimentacoes_caged (id_perfil);
CREATE INDEX IF NOT EXISTS idx_perfil_sexo_raca ON dim_perfil_demografico (sexo, raca_cor);
