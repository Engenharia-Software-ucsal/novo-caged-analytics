# PrismaVarejo — Especificação Técnica e de Arquitetura (Marco 2)

**Data:** 2026-11-26  
**Status:** Aprovado para elaboração do plano de implementação  
**Fonte de Requisitos:** `Notes_261125_233723.pdf` (Documentação Completa — PrismaVarejo, Marco 2)

---

## 1. Visão Geral e Escopo

O **PrismaVarejo** é um pipeline de engenharia de dados e Big Data para varejo omnichannel (lojas físicas + e-commerce). Ele unifica fontes heterogêneas (CSV, JSON e TXT), aplica higienização, tipagem estrita, destilação de texto e conformidade com a **LGPD (Lei nº 13.709/2018)**, e persiste os dados em uma camada relacional normalizada no **PostgreSQL 16** (Aiven Free Tier, teto de **1 GB**), suportando cinco métricas analíticas interseccionais.

### Escopo deste ciclo (Marco 2 + Ambiente Local Docker)
- **Incluído:**
  - Geração reprodutível de microdados brutos (`etl/seed_raw_data.py` → `data/raw/`).
  - Pipeline ETL modular (`etl/extract.py`, `etl/transform.py`, `etl/load.py`, `etl/main.py`) com exportação intermediária em `data/processed/*.csv`.
  - Modelagem relacional (`sql/schema.sql`) e consultas analíticas interseccionais + volumetria (`sql/analytics_queries.sql`).
  - Infraestrutura como Código com Terraform (`infra/*.tf`) para PostgreSQL 16 na Aiven Free Tier.
  - Automação CI/CD via GitHub Actions (`.github/workflows/etl-pipeline.yml`).
  - `docker-compose.yml` com PostgreSQL 16 para testes de integração e validação ponta a ponta local.
  - Suíte de testes automatizados (`pytest`) unitários e de integração.
  - Documentação completa no `README.md`.
- **Fora de escopo neste ciclo:**
  - Dashboard interativo (Power BI / Metabase / Streamlit) — previsto para a próxima fase.
  - Provisionamento real na conta Aiven do usuário (executado posteriormente com o API Token do usuário).

---

## 2. Restrições Globais

- **Linguagem e Runtime:** Python `>= 3.11` (compatível com Python 3.14 local), Terraform `>= 1.5`, PostgreSQL `16`.
- **Limite de Armazenamento:** Operar com folga abaixo de **1 GB (1024 MB)** no PostgreSQL Free Tier da Aiven, monitorado via `pg_database_size(current_database())`.
- **Recorte Temporal:** Retenção exclusiva dos **últimos 24 meses** de operação comercial.
- **Conformidade LGPD:**
  - Descarte integral de `cpf` e `email` antes da exportação em `data/processed/` e da carga no banco.
  - Pseudonimização de consumidores via `id_cliente`.
  - Proibição de inferência de dados sensíveis (ex.: origem racial ou étnica).
  - Proteção contra reidentificação indireta: todas as consultas interseccionais obrigatórias aplicam `HAVING COUNT(DISTINCT c.id_cliente) >= 5`.
- **Segurança e Gestão de Segredos:**
  - Nenhuma senha, token ou URI versionada no Git.
  - `.gitignore` bloqueia `.env`, `terraform.tfvars`, `*.tfstate*`, `data/raw/`, `.venv/` e caches.
  - Conexão PostgreSQL utiliza `sslmode=require` como padrão obrigatório no código e no `.env.example` (override explícito `PGSSLMODE=disable` permitido apenas para testes no container Docker local).
  - Variáveis sensíveis no Terraform declaradas com `sensitive = true`.
- **Idempotência:** Reexecuções do pipeline (`python -m etl.main`) não duplicam registros nem acumulam volume; a carga usa `TRUNCATE ... RESTART IDENTITY CASCADE` + `COPY ... FROM STDIN` em transação atômica única.
- **Commits:** Padrão Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`, `test:`, `refactor:`).

---

## 3. Arquitetura e Estrutura de Diretórios

```text
big-data/
├── etl/
│   ├── __init__.py
│   ├── seed_raw_data.py          # Gera os 5 arquivos brutos determinísticos em data/raw/
│   ├── extract.py                # Extrai CSV (;), JSON e TXT de data/raw/
│   ├── transform.py              # Limpeza, tipagem, LGPD, faixa_etaria e classificação léxica
│   ├── load.py                   # Aplica sql/schema.sql e executa carga COPY transacional
│   └── main.py                   # Orquestra extract -> transform -> export -> load -> resumo
├── sql/
│   ├── schema.sql                # DDL das 5 tabelas normalizadas + PKs/FKs + 4 índices
│   └── analytics_queries.sql     # 5 métricas interseccionais + contagem + pg_database_size
├── infra/
│   ├── versions.tf               # Terraform >= 1.5 e provider aiven/aiven
│   ├── variables.tf              # aiven_api_token (sensitive), aiven_project_name, cloud_name, etc.
│   ├── main.tf                   # Recurso aiven_pg (PostgreSQL 16, Free Tier)
│   └── outputs.tf                # pg_host, pg_port, pg_user, pg_dbname, pg_password (sensitive), service_uri (sensitive)
├── .github/workflows/
│   └── etl-pipeline.yml          # Testes unitários + execução agendada/manual do ETL com GitHub Secrets
├── tests/
│   ├── test_seed_raw_data.py     # Valida determinismo, formatos e variedade dos dados brutos
│   ├── test_transform.py         # Valida moeda, datas, idade, LGPD, léxico e integridade referencial
│   └── test_load_integration.py  # Teste ponta a ponta no PostgreSQL 16 (Docker) + idempotência + queries
├── data/
│   ├── raw/                      # Ignorado no Git (gerado por etl/seed_raw_data.py)
│   └── processed/                # CSVs tratados prontos para carga via COPY
├── docker-compose.yml            # PostgreSQL 16 local para desenvolvimento e testes
├── .env.example                  # Modelo de variáveis de ambiente (sslmode=require)
├── .gitignore
├── requirements.txt
└── README.md
```

---

## 4. Contratos de Dados e Regras do Pipeline ETL

### 4.1 Camada Bruta (`etl/seed_raw_data.py` → `data/raw/`)

Gerada de forma 100% determinística (`seed = 42`, `reference_date` configurável com padrão `date.today()`), simulando microdados Olist + recortes socioeconômicos IBGE nos últimos 24 meses (incluindo ~5% de registros fora da janela de 24 meses para validar o filtro temporal):

| Arquivo | Natureza | Formato | Volume Alvo | Campos e Anomalias Intencionais |
|---|---|---|---|---|
| `clientes.csv` | Estruturado | CSV (`;`, UTF-8) | 5.000 linhas | `id_cliente;cpf;email;idade;genero;regiao;faixa_renda`. Inclui CPF/e-mail sintéticos (para descarte LGPD), ~3% de idades inválidas (`< 16`, `> 110` ou vazias), espaços extras, caixa mista e nulos em categóricas. |
| `produtos.csv` | Estruturado | CSV (`;`, UTF-8) | 150 linhas | `id_produto;nome_produto;categoria;preco`. Preços formatados em BRL (`"R$ 1.250,90"`). Categorias: `ELETRONICOS`, `MODA`, `CASA_DECORACAO`, `BELEZA_SAUDE`, `ESPORTE_LAZER`, `LIVROS_PAPELARIA`, `ALIMENTOS_BEBIDAS`, `BRINQUEDOS`. |
| `vendas_pdv.csv` | Estruturado | CSV (`;`, UTF-8) | ~12.500 vendas (~27.500 linhas de itens) | `id_venda;id_cliente;data_venda;id_produto;quantidade;preco_unitario;valor_total`. Datas em `DD/MM/YYYY`, valores em BRL (`"R$ 1.250,90"`). |
| `vendas_ecommerce.json` | Semiestruturado | JSON (UTF-8) | ~12.500 pedidos (~27.500 itens) | Lista de objetos `{id_venda, id_cliente, data_venda, valor_total, itens: [{id_produto, quantidade, preco_unitario}]}`. Datas em ISO-8601 (`YYYY-MM-DD`), valores em BRL string ou numéricos. |
| `avaliacoes.txt` | Não estruturado | TXT livre (UTF-8) | ~8.000 linhas | Uma avaliação por linha: `id_avaliacao|id_venda|comentario`. Comentários livres em português sobre entrega, produto, atendimento e preço (positivos, neutros e negativos, incluindo comentários longos `> 280` caracteres para validar truncamento). |

### 4.2 Camada de Transformação (`etl/transform.py` → `data/processed/*.csv`)

| Coluna / Origem | Tipo Destino (PostgreSQL) | Regra de Transformação |
|---|---|---|
| `valor_total`, `preco`, `preco_unitario` | `NUMERIC(12,2)` / `NUMERIC(10,2)` | Remover `"R$"`, espaços e `"."`, substituir `","` por `"."`, converter para decimal com 2 casas (`ROUND_HALF_UP`). Descartar valores negativos ou inválidos. |
| `data_venda` | `DATE` | Parse específico por fonte (`%d/%m/%Y` para PDV; `%Y-%m-%d` para E-commerce), padronização ISO-8601 (`YYYY-MM-DD`). Manter apenas datas dentro dos últimos 24 meses (`reference_date - 730 dias` até `reference_date`). |
| `idade` | `SMALLINT` | Converter para inteiro; manter apenas `16 <= idade <= 110`. Derivar `faixa_etaria`: `16-24`, `25-34`, `35-44`, `45-59`, `60+`. |
| `genero`, `regiao`, `faixa_renda` | `VARCHAR` | `strip().upper()`, espaços múltiplos colapsados; nulos ou strings vazias → `"NAO_INFORMADO"`. |
| `cpf`, `email` | *(Removido)* | Descarte integral antes de qualquer persistência em `data/processed/` ou banco (LGPD). |
| `canal_venda` | `VARCHAR` | Derivado da fonte: `"LOJA_FISICA"` (PDV) ou `"E_COMMERCE"` (JSON). |
| `comentario` (`avaliacoes.txt`) | `sentimento VARCHAR(20)`, `tema_reclamacao VARCHAR(50)`, `resumo_texto VARCHAR(280)` | Classificação léxica determinística (normalização sem acentos e lowercase apenas para matching):<br>- **`sentimento`**: conta ocorrências em léxico positivo vs. negativo → `POSITIVO`, `NEGATIVO` ou `NEUTRO`.<br>- **`tema_reclamacao`**: prioridade de palavras-chave para `ENTREGA`, `PRODUTO`, `ATENDIMENTO`, `PRECO`; fallback `OUTROS`.<br>- **`resumo_texto`**: texto original com espaços colapsados, truncado em no máximo 280 caracteres. |

**Garantia de Integridade Referencial:**
1. Deduplicação por chave primária (`id_cliente`, `id_produto`, `id_venda`, `id_avaliacao`).
2. `vendas` mantém apenas registros cujo `id_cliente` existe em `clientes` tratado e `data_venda` está na janela de 24 meses.
3. `itens_venda` mantém apenas itens cujos `id_venda` existem em `vendas` e `id_produto` existem em `produtos`.
4. `valor_total` de cada venda é reconciliado (consistente com `SUM(quantidade * preco_unitario)` dos seus itens).
5. `avaliacoes_clientes` mantém apenas avaliações cujo `id_venda` existe em `vendas` (no máximo 1 avaliação por venda, conforme cardinalidade `1:0..1` do DER).

**Arquivos exportados em `data/processed/`:**
`clientes.csv`, `produtos.csv`, `vendas.csv`, `itens_venda.csv`, `avaliacoes_clientes.csv` (UTF-8, delimitador `,`, cabeçalho compatível com as colunas do `sql/schema.sql`).

---

## 5. Modelagem do Banco de Dados e Consultas SQL

### 5.1 Schema (`sql/schema.sql`)

```mermaid
erDiagram
    CLIENTES ||--o{ VENDAS : realiza
    VENDAS ||--|{ ITENS_VENDA : contem
    PRODUTOS ||--o{ ITENS_VENDA : compoe
    VENDAS ||--o| AVALIACOES_CLIENTES : recebe
```

- **`clientes`**: `id_cliente INT PRIMARY KEY`, `idade SMALLINT NOT NULL`, `faixa_etaria VARCHAR(20) NOT NULL`, `genero VARCHAR(30) NOT NULL`, `regiao VARCHAR(30) NOT NULL`, `faixa_renda VARCHAR(30) NOT NULL`.
- **`produtos`**: `id_produto INT PRIMARY KEY`, `nome_produto VARCHAR(150) NOT NULL`, `categoria VARCHAR(60) NOT NULL`, `preco NUMERIC(10,2) NOT NULL`.
- **`vendas`**: `id_venda INT PRIMARY KEY`, `id_cliente INT NOT NULL REFERENCES clientes(id_cliente)`, `data_venda DATE NOT NULL`, `valor_total NUMERIC(12,2) NOT NULL`, `canal_venda VARCHAR(30) NOT NULL`.
- **`itens_venda`**: `id_item SERIAL PRIMARY KEY`, `id_venda INT NOT NULL REFERENCES vendas(id_venda)`, `id_produto INT NOT NULL REFERENCES produtos(id_produto)`, `quantidade SMALLINT NOT NULL`, `preco_unitario NUMERIC(10,2) NOT NULL`.
- **`avaliacoes_clientes`**: `id_avaliacao INT PRIMARY KEY`, `id_venda INT NOT NULL UNIQUE REFERENCES vendas(id_venda)`, `sentimento VARCHAR(20) NOT NULL`, `tema_reclamacao VARCHAR(50) NOT NULL`, `resumo_texto VARCHAR(280) NOT NULL`.
- **Índices estratégicos:**
  - `idx_vendas_data_venda ON vendas (data_venda)`
  - `idx_vendas_canal_venda ON vendas (canal_venda)`
  - `idx_clientes_regiao_faixa_renda ON clientes (regiao, faixa_renda)`
  - `idx_clientes_genero_faixa_etaria ON clientes (genero, faixa_etaria)`

### 5.2 Consultas Analíticas e Volumetria (`sql/analytics_queries.sql`)

Todas as 5 consultas interseccionais aplicam `HAVING COUNT(DISTINCT c.id_cliente) >= 5`:
1. **Gênero × Faixa Etária:** frequência média de compras por cliente (`COUNT(v.id_venda)::NUMERIC / COUNT(DISTINCT c.id_cliente)`).
2. **Região × Faixa de Renda:** ticket médio (`AVG(v.valor_total)`) e faturamento total (`SUM(v.valor_total)`).
3. **Gênero × Região:** volume de vendas (`COUNT(v.id_venda)`), faturamento e participação percentual regional (`SUM(...) / SUM(SUM(...)) OVER (PARTITION BY c.regiao)`).
4. **Faixa Etária × Canal de Venda:** volume de pedidos e taxa de participação por canal (`LOJA_FISICA` vs. `E_COMMERCE`) dentro de cada faixa etária.
5. **Faixa de Renda × Categoria de Produto:** quantidade de itens, faturamento e participação percentual por categoria dentro de cada faixa de renda.
6. **Validação de Carga:** contagem de registros nas 5 tabelas.
7. **Monitoramento de Volumetria (1 GB):** `pg_size_pretty(pg_database_size(current_database()))`, tamanho em MB e percentual consumido do limite de `1024 MB`.

---

## 6. Carga, Infraestrutura (Terraform), CI/CD e Testes

### 6.1 Carga (`etl/load.py` e `etl/main.py`)
- Lê configuração de ambiente via `python-dotenv`: `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `PGSSLMODE` (padrão `"require"`).
- Aplica `sql/schema.sql` de forma idempotente.
- Em uma única transação:
  1. `TRUNCATE TABLE avaliacoes_clientes, itens_venda, vendas, produtos, clientes RESTART IDENTITY CASCADE;`
  2. Carrega cada CSV de `data/processed/` usando `cursor.copy(...)` (`psycopg` v3) na ordem de dependência: `clientes` → `produtos` → `vendas` → `itens_venda` (explicitando colunas sem `id_item`) → `avaliacoes_clientes`.
- `etl/main.py` executa `extract` → `transform` → exportação `data/processed/*.csv` → `load` → imprime contagem por tabela e tamanho do banco (`pg_database_size`).

### 6.2 Infraestrutura (`infra/`)
- `versions.tf`: `required_version = ">= 1.5.0"` e provider `aiven/aiven`.
- `variables.tf`: `aiven_api_token` (`sensitive = true`), `aiven_project_name`, `cloud_name` (default `"aws-sa-east-1"`), `service_name` (default `"prismavarejo-pg"`), `pg_plan` (plano Free Tier Aiven), `pg_version` (default `"16"`).
- `main.tf`: provider `aiven` + recurso `aiven_pg`.
- `outputs.tf`: `pg_host`, `pg_port`, `pg_user`, `pg_dbname`, `pg_password` (`sensitive = true`), `service_uri` (`sensitive = true`).

### 6.3 CI/CD (`.github/workflows/etl-pipeline.yml`)
- Gatilhos: `push`/`pull_request` (roda `pytest` unitário) e `schedule` semanal + `workflow_dispatch` (executa `python -m etl.seed_raw_data && python -m etl.main` usando GitHub Secrets `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `PGSSLMODE=require`).

### 6.4 Estratégia de Testes e Critérios de Aceite
- **Testes unitários (`tests/test_seed_raw_data.py`, `tests/test_transform.py`):**
  - Determinismo do seed (execuções repetidas produzem saída idêntica).
  - Parsing de BRL, padronização de datas e recorte de 24 meses.
  - Filtro de idade `16..110`, faixas etárias corretas e normalização `"NAO_INFORMADO"`.
  - Conformidade LGPD: `cpf` e `email` ausentes no DataFrame e no CSV exportado.
  - Classificação léxica de `sentimento` e `tema_reclamacao` + truncamento `<= 280` chars.
  - Remoção de órfãos (integridade referencial).
- **Teste de integração (`tests/test_load_integration.py`):**
  - Roda contra PostgreSQL 16 via `docker-compose.yml`.
  - Executa o pipeline completo **duas vezes consecutivas** e verifica contagens idênticas (idempotência).
  - Executa todas as queries de `sql/analytics_queries.sql` verificando retorno não vazio, `COUNT(DISTINCT id_cliente) >= 5` em todas as linhas retornadas e uso de disco `< 1024 MB`.
