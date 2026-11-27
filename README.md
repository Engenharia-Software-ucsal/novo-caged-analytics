# PrismaVarejo — Engenharia de Dados e Análise Interseccional no Varejo Omnichannel (Marco 2)

## 1. Visão Geral e Objetivo Central

O **PrismaVarejo** é uma solução de engenharia de dados e Big Data aplicada ao varejo omnichannel (lojas físicas + e-commerce). O nome reflete a proposta central do projeto: **decompor o comportamento de consumo por múltiplos ângulos sociais, econômicos e geográficos** — assim como um prisma decompõe a luz — para revelar desigualdades de acesso e oportunidades comerciais que ficam ocultas em médias gerais.

O objetivo central do **Marco 2** é estruturar uma camada analítica confiável no **PostgreSQL 16** (local via Docker ou gerenciado em nuvem na **Aiven Free Tier**, com teto de **1 GB**), alimentada por um pipeline de ETL modular e idempotente em Python (`etl/`), capaz de transformar microdados brutos heterogêneos (`CSV`, `JSON` e `TXT`) em indicadores estratégicos e métricas interseccionais em total conformidade com a **LGPD (Lei nº 13.709/2018)**.

### Arquitetura e Estrutura do Repositório

```text
Fluxo End-to-End:
Fontes Brutas (CSV / JSON / TXT em data/raw/)
  ──▶ Pipeline ETL Python/Pandas (etl/extract.py → etl/transform.py → data/processed/*.csv)
  ──▶ Carga Idempotente via COPY (etl/load.py → PostgreSQL 16 / Aiven Cloud via Terraform)
  ──▶ Consultas Interseccionais & Volumetria (sql/analytics_queries.sql)
```

```text
big-data/
├── etl/
│   ├── __init__.py
│   ├── seed_raw_data.py          # Gera os 5 arquivos brutos determinísticos (seed=42) em data/raw/
│   ├── extract.py                # Extrai fontes CSV (;), JSON e TXT de data/raw/
│   ├── transform.py              # Tipagem, limpeza, LGPD, recorte 24m, faixa_etaria e léxico
│   ├── load.py                   # Aplica sql/schema.sql e executa TRUNCATE + COPY transacional
│   └── main.py                   # Orquestra extract -> transform -> export -> load -> resumo
├── sql/
│   ├── schema.sql                # DDL das 5 tabelas normalizadas, PKs/FKs e 4 índices estratégicos
│   └── analytics_queries.sql     # 5 métricas interseccionais (HAVING >= 5), contagem e pg_database_size
├── infra/
│   ├── versions.tf               # Terraform >= 1.5.0 e provider aiven/aiven (~> 4.0)
│   ├── variables.tf              # Variáveis do serviço Aiven (aiven_api_token sensitive = true)
│   ├── main.tf                   # Recurso aiven_pg (PostgreSQL 16, plano free-1-5gb)
│   └── outputs.tf                # pg_host, pg_port, pg_user, pg_dbname, pg_password, service_uri
├── .github/workflows/
│   └── etl-pipeline.yml          # CI (testes unitários) + CD/Agendamento ETL para Aiven com Secrets
├── tests/
│   ├── test_seed_raw_data.py     # Valida determinismo, variedade e anomalias simuladas na camada bruta
│   ├── test_transform.py         # Valida BRL, datas, faixa etária, LGPD, léxico e integridade referencial
│   ├── test_sql_contracts.py     # Valida DDL, 5 tabelas, 4 índices e contratos LGPD das queries
│   ├── test_infra_and_ci.py      # Valida Terraform (sensitive) e workflow GitHub Actions
│   └── test_load_integration.py  # Teste ponta a ponta no PostgreSQL 16 (idempotência e métricas)
├── data/
│   ├── raw/                      # Camada bruta local (ignorada no Git; gerada por etl/seed_raw_data.py)
│   └── processed/                # Camada tratada (CSVs prontos para carga via COPY)
├── docker-compose.yml            # PostgreSQL 16 local para desenvolvimento e testes
├── pyproject.toml                # Configuração do pytest
├── requirements.txt              # Dependências Python (pandas, psycopg[binary], python-dotenv, pytest, PyYAML)
├── .env.example                  # Modelo de variáveis de ambiente (PGSSLMODE=require)
├── .gitignore
└── README.md
```

---

## 2. Os 5 Vs do Big Data Aplicados ao Projeto

| V do Big Data | Aplicação no PrismaVarejo |
|---|---|
| **Variedade** | Ingestão simultânea de três paradigmas de formato e estruturação: **estruturado** (`CSV` delimitado por `;`), **semiestruturado** (`JSON` aninhado com array de itens) e **não estruturado** (`TXT` com comentários livres em português). |
| **Volume** | Controle rigoroso de armazenamento para operar com ampla folga abaixo do teto de **1 GB (1024 MB)** do plano Free Tier na Aiven, usando recorte temporal de 24 meses, poda de colunas, destilação de texto e normalização relacional monitorada por `pg_database_size`. |
| **Veracidade** | Higienização estrita na camada `etl/transform.py`: conversão monetária BRL (`"R$ 1.250,90"`), unificação de datas mistas (`DD/MM/YYYY` e `YYYY-MM-DD`), descarte de idades inválidas (`< 16` ou `> 110`), padronização de nulos para `"NAO_INFORMADO"`, reconciliação de `valor_total` e garantia de integridade referencial. |
| **Velocidade** | Pipeline modular reexecutável sob demanda e automatizado semanalmente via **GitHub Actions** (`.github/workflows/etl-pipeline.yml`), com carga em lote via protocolo `COPY ... FROM STDIN` (`psycopg` v3) em transação única idempotente. |
| **Valor** | Entrega de 5 métricas interseccionais prontas para consumo por dashboards analíticos, permitindo identificar disparidades regionais, de gênero, faixa etária e renda entre loja física e e-commerce com proteção estatística LGPD. |

---

## 3. Dados Utilizados e Variedade

A base de dados utiliza os microdados reais do **Brazilian E-Commerce Public Dataset (Olist — Kaggle)** presentes em `archive.zip` (clientes reais com UF mapeada para as 5 regiões brasileiras, catálogo real de ~32 mil produtos em 73 categorias, ~98 mil pedidos reais entre 2016 e 2018 com itens/preços reais e ~42 mil avaliações reais em português). Como o dataset público da Olist é anonimizado e não contém atributos demográficos individuais, o script `etl/seed_raw_data.py` enriquece deterministicamente (`seed = 42`) apenas os campos ausentes (`idade`, `genero`, `faixa_renda` com pesos regionais inspirados na PNAD/IBGE) e separa os pedidos nos formatos heterogêneos exigidos pelo Marco 2 (`vendas_pdv.csv` para `boleto`/`debit_card`/`voucher` e `vendas_ecommerce.json` para `credit_card`). Quando `archive.zip` não está disponível (ex.: execução isolada em CI), o script utiliza o gerador sintético determinístico como fallback.

| Arquivo | Natureza | Formato Original | Origem Real (Olist `archive.zip`) | Informações e Anomalias Tratadas no ETL |
|---|---|---|---|---|
| `clientes.csv` | Estruturado | CSV (`;`, UTF-8) | `olist_customers_dataset.csv` (~95 mil clientes únicos) | `id_cliente;cpf;email;idade;genero;regiao;faixa_renda`. Região real via `customer_state` (27 UFs); CPF/e-mail sintéticos para validação de descarte LGPD e ~1,5% de idades inválidas/nulas. |
| `produtos.csv` | Estruturado | CSV (`;`, UTF-8) | `olist_products_dataset.csv` + `olist_order_items_dataset.csv` (~32 mil produtos) | `id_produto;nome_produto;categoria;preco`. 73 categorias reais em português (`cama_mesa_banho`, `beleza_saude`, `esporte_lazer`, etc.) e preços medianos reais formatados em BRL (`"R$ 1.250,90"`). |
| `vendas_pdv.csv` | Estruturado | CSV (`;`, UTF-8) | `olist_orders_dataset.csv` + `items` + `payments` (~22 mil vendas) | `id_venda;id_cliente;data_venda;id_produto;quantidade;preco_unitario;valor_total`. Pedidos reais com datas em `DD/MM/YYYY` e valores monetários em BRL. |
| `vendas_ecommerce.json` | Semiestruturado | JSON (UTF-8) | `olist_orders_dataset.csv` + `items` + `payments` (~76 mil pedidos) | Lista de objetos `{id_venda, id_cliente, data_venda, valor_total, itens: [{id_produto, quantidade, preco_unitario}]}` com datas reais em ISO-8601 (`YYYY-MM-DD`). |
| `avaliacoes.txt` | Não estruturado | TXT livre (`\|`, UTF-8) | `olist_order_reviews_dataset.csv` (~42 mil comentários reais) | Registros `id_avaliacao\|id_venda\|comentario`. Comentários reais de clientes brasileiros em português sobre entrega, produto, atendimento e preço. |

- **Período / Recorte Temporal:** Retenção exclusiva dos **últimos 24 meses** de operação comercial ancorados na data mais recente do dataset (`max(data_venda) - 730 dias` até `max(data_venda)`, cobrindo `2016-10-17` a `2018-10-17` na base Olist e descartando automaticamente registros anteriores).
- **Rastreabilidade:** A versão original bruta é armazenada localmente em `data/raw/` (ignorada no Git via `.gitignore`) e a versão tratada final é exportada para `data/processed/*.csv` (`clientes.csv`, `produtos.csv`, `vendas.csv`, `itens_venda.csv`, `avaliacoes_clientes.csv`) antes da carga no PostgreSQL.

---

## 4. Tratamento de Dados, Tipagem e Otimização para o Limite de 1 GB

### Mapeamento de Variedade e Conversão de Tipos (`etl/transform.py`)

| Coluna Original | Tipo Original | Problema Identificado | Tipo Destino (PostgreSQL) | Regra Aplicada no ETL |
|---|---|---|---|---|
| `valor_total`, `preco`, `preco_unitario` | `string` / numérico | Prefixo `"R$"`, separador de milhar `"."` e vírgula decimal (`"R$ 1.250,90"`) | `NUMERIC(10,2)` / `NUMERIC(12,2)` | Remoção de `"R$"` e espaços, remoção de `"."`, troca de `","` por `"."` e arredondamento decimal (`ROUND_HALF_UP`). Valores negativos ou inválidos são descartados. |
| `data_venda` | `string` | Formatos conflitantes entre canais (`DD/MM/YYYY` no PDV vs. `YYYY-MM-DD` no E-commerce) | `DATE` | Parse específico por origem (`%d/%m/%Y` e `%Y-%m-%d`), padronização ISO-8601 (`YYYY-MM-DD`) e filtro para os últimos 24 meses (`730` dias). |
| `idade` | `string` | Valores vazios ou fora de faixa realista (`< 16` ou `> 110`) | `SMALLINT` + `VARCHAR(20)` | Conversão numérica com filtro `16 <= idade <= 110` e derivação da coluna `faixa_etaria` (`16-24`, `25-34`, `35-44`, `45-59`, `60+`). |
| `genero`, `regiao`, `faixa_renda` | `string` | Variações de caixa, espaços extras e campos vazios/nulos | `VARCHAR(30)` | Normalização com `strip()`, colapso de espaços múltiplos, `upper()` e preenchimento de vazios com `"NAO_INFORMADO"`. |
| `cpf`, `email` | `string` | Dados pessoais diretamente identificáveis | *(Removido)* | Descarte integral antes da exportação em `data/processed/` e da persistência no banco (LGPD). |
| `comentario` (`avaliacoes.txt`) | texto livre | Texto não estruturado de tamanho variável (`> 280` chars) | `VARCHAR(20)`, `VARCHAR(50)`, `VARCHAR(280)` | Classificação léxica determinística (normalização ASCII sem acentos para matching) em `sentimento` (`POSITIVO`, `NEGATIVO`, `NEUTRO`), `tema_reclamacao` (`ENTREGA`, `PRODUTO`, `ATENDIMENTO`, `PRECO`, `OUTROS`) e `resumo_texto` truncado em até 280 caracteres. |

Além da tipagem, `etl/transform.py` aplica deduplicação por chave primária, reconciliação de `valor_total` das vendas com a soma de `quantidade * preco_unitario` de seus itens válidos e poda de órfãos para assegurar integridade referencial completa.

### Estratégia de Otimização para o Limite de 1 GB (Aiven Free Tier)

Para operar com folga abaixo do teto de **1 GB (1024 MB)** do plano Free Tier na Aiven, foram adotadas **quatro decisões técnicas**:

1. **Recorte Temporal (24 meses):** Retenção exclusiva do histórico recente (`730` dias) relevante para sazonalidade e tendências comerciais, evitando crescimento ilimitado das tabelas de fatos.
2. **Poda de Colunas (*Column Pruning*):** Remoção imediata de identificadores pessoais (`cpf`, `email`) e atributos sem uso analítico antes da persistência em disco e da carga no banco.
3. **Destilação de Textos Não Estruturados:** Persistência apenas dos atributos estruturados extraídos (`sentimento`, `tema_reclamacao` e `resumo_texto` limitado a 280 caracteres) em vez de armazenar textos brutos extensos.
4. **Normalização Relacional e Monitoramento:** Separação em 5 tabelas normalizadas (eliminando redundância textual de produtos e clientes nas linhas de venda) e monitoramento contínuo de volumetria via `pg_database_size(current_database())`.

---

## 5. Conformidade Legal (LGPD — Lei nº 13.709/2018)

O pipeline e as consultas analíticas do PrismaVarejo observam os princípios de **finalidade, necessidade, segurança e prevenção**:

- **Minimização e Pseudonimização:** Os campos diretamente identificáveis (`cpf` e `email`) presentes na camada bruta (`clientes.csv`) são descartados na memória logo na abertura da etapa `transform_all()` em `etl/transform.py`, antes da gravação em `data/processed/clientes.csv` e da carga no PostgreSQL. Consumidores são referenciados exclusivamente pelo identificador pseudonimizado `id_cliente`.
- **Proibição de Inferência de Dados Sensíveis:** O pipeline não coleta nem infere atributos sensíveis protegidos pelo Art. 5º, II da LGPD (como origem racial ou étnica, convicção religiosa ou opinião política).
- **Proteção contra Reidentificação Indireta (`HAVING >= 5`):** Todas as 5 consultas interseccionais em `sql/analytics_queries.sql` aplicam obrigatoriamente a cláusula `HAVING COUNT(DISTINCT c.id_cliente) >= 5`, impedindo que cruzamentos de múltiplas variáveis demográficas isolem grupos estatísticos muito pequenos ou permitam reidentificação indireta.

---

## 6. Modelagem do Banco de Dados (`sql/schema.sql`)

### Diagrama Entidade-Relacionamento (DER)

```mermaid
erDiagram
    CLIENTES ||--o{ VENDAS : realiza
    VENDAS ||--|{ ITENS_VENDA : contem
    PRODUTOS ||--o{ ITENS_VENDA : compoe
    VENDAS ||--o| AVALIACOES_CLIENTES : recebe

    CLIENTES {
        INT id_cliente PK
        SMALLINT idade
        VARCHAR faixa_etaria
        VARCHAR genero
        VARCHAR regiao
        VARCHAR faixa_renda
    }
    PRODUTOS {
        INT id_produto PK
        VARCHAR nome_produto
        VARCHAR categoria
        NUMERIC preco
    }
    VENDAS {
        INT id_venda PK
        INT id_cliente FK
        DATE data_venda
        NUMERIC valor_total
        VARCHAR canal_venda
    }
    ITENS_VENDA {
        SERIAL id_item PK
        INT id_venda FK
        INT id_produto FK
        SMALLINT quantidade
        NUMERIC preco_unitario
    }
    AVALIACOES_CLIENTES {
        INT id_avaliacao PK
        INT id_venda FK
        VARCHAR sentimento
        VARCHAR tema_reclamacao
        VARCHAR resumo_texto
    }
```

### Estrutura das 5 Entidades

| Tabela | Campos e Tipos (`sql/schema.sql`) | Papel no Modelo |
|---|---|---|
| `clientes` | `id_cliente` (`INT PK`), `idade` (`SMALLINT NOT NULL CHECK (16..110)`), `faixa_etaria` (`VARCHAR(20)`), `genero` (`VARCHAR(30)`), `regiao` (`VARCHAR(30)`), `faixa_renda` (`VARCHAR(30)`) | Perfil demográfico e socioeconômico pseudonimizado |
| `produtos` | `id_produto` (`INT PK`), `nome_produto` (`VARCHAR(150)`), `categoria` (`VARCHAR(60)`), `preco` (`NUMERIC(10,2) CHECK (>= 0)`) | Catálogo de itens comercializados |
| `vendas` | `id_venda` (`INT PK`), `id_cliente` (`INT FK -> clientes`), `data_venda` (`DATE`), `valor_total` (`NUMERIC(12,2) CHECK (>= 0)`), `canal_venda` (`VARCHAR(30)`) | Fato unificado omnichannel (`LOJA_FISICA` e `E_COMMERCE`) |
| `itens_venda` | `id_item` (`SERIAL PK`), `id_venda` (`INT FK -> vendas`), `id_produto` (`INT FK -> produtos`), `quantidade` (`SMALLINT CHECK (> 0)`), `preco_unitario` (`NUMERIC(10,2) CHECK (>= 0)`) | Granularidade de produtos por pedido |
| `avaliacoes_clientes` | `id_avaliacao` (`INT PK`), `id_venda` (`INT UNIQUE FK -> vendas`), `sentimento` (`VARCHAR(20)`), `tema_reclamacao` (`VARCHAR(50)`), `resumo_texto` (`VARCHAR(280)`) | Dados não estruturados destilados pelo ETL (cardinalidade `1:0..1`) |

### Índices Estratégicos

Para acelerar os agrupamentos e filtros das métricas interseccionais e de futuros dashboards, `sql/schema.sql` define 4 índices:

- `idx_vendas_data_venda ON vendas (data_venda)` — acelera recortes temporais e séries históricas.
- `idx_vendas_canal_venda ON vendas (canal_venda)` — acelera comparações entre `LOJA_FISICA` e `E_COMMERCE`.
- `idx_clientes_regiao_faixa_renda ON clientes (regiao, faixa_renda)` — acelera cruzamentos geográficos e socioeconômicos.
- `idx_clientes_genero_faixa_etaria ON clientes (genero, faixa_etaria)` — acelera cruzamentos demográficos.

---

## 7. Métricas Interseccionais Implementadas (`sql/analytics_queries.sql`)

Todas as consultas analíticas aplicam `HAVING COUNT(DISTINCT c.id_cliente) >= 5`:

1. **Gênero × Faixa Etária:** Calcula `clientes_unicos`, `total_vendas` e a frequência média de compras por cliente (`COUNT(v.id_venda)::NUMERIC / COUNT(DISTINCT c.id_cliente)`).
2. **Região × Faixa de Renda:** Calcula `clientes_unicos`, `total_vendas`, `ticket_medio` (`AVG(v.valor_total)`) e `faturamento_total` (`SUM(v.valor_total)`).
3. **Gênero × Região:** Calcula `volume_vendas`, `faturamento_total` e `participacao_regional_pct` usando função de janela (`OVER (PARTITION BY c.regiao)`).
4. **Faixa Etária × Canal de Venda:** Calcula `total_pedidos` e `participacao_canal_pct` (`LOJA_FISICA` vs. `E_COMMERCE`) dentro de cada faixa etária (`OVER (PARTITION BY c.faixa_etaria)`).
5. **Faixa de Renda × Categoria de Produto:** Cruza `clientes`, `vendas`, `itens_venda` e `produtos` para apurar `total_itens_vendidos`, `faturamento_categoria` e `participacao_renda_pct` (`OVER (PARTITION BY c.faixa_renda)`).
6. **Validação de Carga:** Retorna a contagem de registros nas 5 tabelas (`clientes`, `produtos`, `vendas`, `itens_venda`, `avaliacoes_clientes`).
7. **Monitoramento de Volumetria (1 GB):** Consulta `current_database()`, `pg_size_pretty(pg_database_size(current_database()))`, tamanho em MB e percentual consumido do limite de `1024 MB`.

---

## 8. Infraestrutura como Código (`infra/`), Segurança e CI/CD

### Provisionamento Terraform (`infra/*.tf`)

- **`infra/versions.tf`:** Exige Terraform `>= 1.5.0` e declara o provider oficial `aiven/aiven` (`~> 4.0`).
- **`infra/variables.tf`:** Define `aiven_api_token` (marcado com `sensitive = true`), `aiven_project_name`, `cloud_name` (padrão `"do-nyc"`), `service_name` (padrão `"prismavarejo-pg"`), `pg_plan` (padrão `"free-1-5gb"`) e `pg_version` (padrão `"16"`).
- **`infra/main.tf`:** Configura o provider `aiven` e provisiona o recurso gerenciado `aiven_pg.prismavarejo` com `pg_version = var.pg_version` e `public_access.pg = true`.
- **`infra/outputs.tf`:** Exporta `pg_host`, `pg_port`, `pg_user`, `pg_dbname`, além de `pg_password` e `service_uri` (ambos marcados com `sensitive = true`).

### Segurança e Gestão de Segredos

- **Zero segredos versionados:** `.gitignore` bloqueia `.env`, `.env.*` (exceto `.env.example`), `infra/.terraform/`, `infra/*.tfstate*`, `infra/terraform.tfvars`, `infra/*.auto.tfvars`, `data/raw/`, `data/processed/*.csv` e `.venv/`.
- **Criptografia em trânsito obrigatória:** A função `get_conninfo()` em `etl/load.py` e o template `.env.example` definem `PGSSLMODE=require` por padrão. O override `PGSSLMODE=disable` é utilizado apenas para o container Docker local de desenvolvimento/testes.
- **Variáveis sensíveis protegidas:** Credenciais Terraform usam `sensitive = true` e são injetadas via `TF_VAR_aiven_api_token` ou `terraform.tfvars` local.

### Automação CI/CD (`.github/workflows/etl-pipeline.yml`)

- **Job `test`:** Executado em todo `push` e `pull_request` na branch `main` (e como pré-requisito para o ETL). Instala `requirements.txt` em Python `3.11` e roda os testes unitários (`pytest -v -k "not integration"`).
- **Job `run-etl`:** Executado após `test` em agendamentos semanais (`cron: "0 6 * * 1"`) ou disparo manual (`workflow_dispatch`). Gera os dados brutos com `python -m etl.seed_raw_data` e executa `python -m etl.main` contra a Aiven injetando `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER` e `PGPASSWORD` via **GitHub Secrets** com `PGSSLMODE: require`.

---

## 9. Guia de Execução e Reprodução

### Pré-requisitos

- **Python `>= 3.11`**
- **Docker e Docker Compose** (para execução local — Opção A)
- **Terraform `>= 1.5.0`** e conta na **Aiven** com API Token (para provisionamento em nuvem — Opção B)

### Instalação das Dependências Python

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
```

---

### Opção A: Ambiente Local com Docker Compose (PostgreSQL 16)

1. **Subir o banco PostgreSQL 16 local:**

   ```bash
   docker compose up -d --wait
   ```

   O `docker-compose.yml` inicia o container `prismavarejo-pg-local` (`postgres:16-alpine`) na porta `5432` com banco `prismavarejo`, usuário `prisma_user` e senha `prisma_local_password`.

2. **Gerar os microdados brutos (`data/raw/`) e executar o pipeline ETL completo:**

   ```bash
   python -m etl.seed_raw_data
   PGHOST=localhost PGPORT=5432 PGDATABASE=prismavarejo PGUSER=prisma_user PGPASSWORD=prisma_local_password PGSSLMODE=disable python -m etl.main
   ```

3. **Executar as consultas interseccionais e verificar volumetria (`sql/analytics_queries.sql`):**

   ```bash
   docker exec -i prismavarejo-pg-local psql -U prisma_user -d prismavarejo < sql/analytics_queries.sql
   ```

---

### Opção B: Provisionamento em Nuvem (Aiven Free Tier via Terraform)

1. **Provisionar o PostgreSQL 16 na Aiven:**

   ```bash
   cd infra
   export TF_VAR_aiven_api_token="SEU_TOKEN_AIVEN"
   terraform init
   terraform apply -var="aiven_project_name=SEU_PROJETO_AIVEN"
   ```

2. **Obter os outputs e configurar o `.env` na raiz do projeto:**

   ```bash
   terraform output
   terraform output -raw pg_password
   cd ..
   cp .env.example .env
   ```

   Preencha o `.env` com `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` e mantenha `PGSSLMODE=require`.

3. **Executar a geração de dados e o pipeline ETL para a Aiven:**

   ```bash
   python -m etl.seed_raw_data
   python -m etl.main
   ```

4. **Validar as métricas e o consumo do limite de 1 GB:**

   Execute o arquivo `sql/analytics_queries.sql` utilizando a `service_uri` gerada pelo Terraform (`terraform output -raw service_uri`) via `psql` ou cliente SQL compatível com SSL.

---

### Dashboard Interativo (Streamlit)

Com o `.env` configurado (Aiven Cloud ou PostgreSQL local):

```bash
.venv/bin/streamlit run dashboard/app.py
```

O painel abrirá em `http://localhost:8501` com filtros interativos (período, região, gênero, faixa de renda e canal), KPIs executivos, os 5 gráficos interseccionais (com proteção LGPD `HAVING COUNT(DISTINCT c.id_cliente) >= 5`), análise de avaliações e monitoramento de volumetria (`pg_database_size`).

---

### Execução dos Testes Automatizados (`pytest -v`)

Para executar apenas os testes unitários e de contrato (sem necessidade de Docker):

```bash
pytest -v -k "not integration"
```

Para executar a suíte completa (incluindo o teste de integração ponta a ponta de idempotência e métricas no PostgreSQL 16, com o container do Docker Compose ativo):

```bash
docker compose up -d --wait
pytest -v
```
