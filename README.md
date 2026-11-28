# Novo CAGED Analytics — GAP Salarial, Funil de Liderança e Turnover Setorial (ODS 5 & ODS 18)

Pipeline completo de **Engenharia, Governança e Análise de Big Data em Nuvem a Custo Zero (Free Tier)** construído exclusivamente sobre **microdados públicos oficiais do Novo CAGED (PDET / Ministério do Trabalho e Emprego)**, com alinhamento explícito às **ODS 5 (Igualdade de Gênero)** e **ODS 18 (Igualdade Étnico-Racial)**, infraestrutura provisionada via **Terraform** na **Aiven**, conformidade **LGPD** e **Dashboard Dinâmico Interativo em Streamlit**.

---

## 1. Diagrama da Arquitetura da Solução

```mermaid
flowchart TD
    subgraph FONTES["1. Fontes Públicas Oficiais (PDET / MTE — ftp.mtps.gov.br)"]
        A1["Estruturado: CAGEDMOV202509.7z & CAGEDMOV202609.7z (CSV ;)"]
        A2["Semiestruturado: Layout Oficial Novo CAGED (JSON de Metadados)"]
        A3["Não Estruturado: Descrições CBO 2002 & Leia-me.txt (TXT)"]
    end

    subgraph ETL["2. Pipeline ETL & Data Wrangling (Python / Pandas Chunking)"]
        B1["etl/caged_source.py — Download FTP, Chunking e Amostragem Controlada"]
        B2["etl/extract.py — Extração das 3 Variedades (CSV, JSON, TXT)"]
        B3["etl/transform.py — Tipagem, Regras de Negócio, Funil CBO & Star Schema"]
        B4["etl/load.py — Carga Idempotente via COPY (psycopg v3, SSL require)"]
    end

    subgraph CLOUD["3. Camada de Dados em Nuvem (Aiven Free Tier — IaC /terraform)"]
        C1[("PostgreSQL 16 — Star Schema<br/>5 Dimensões + 1 Tabela Fato<br/>Limite: 1 GB monitorado via pg_database_size")]
    end

    subgraph BI["4. Camada Analítica & Visualização Dinâmica"]
        D1["sql/analytics_queries.sql — Métricas ODS 5 & 18 (LGPD: HAVING >= 5)"]
        D2["dashboard/app.py — Streamlit + Plotly<br/>Filtros Cruzados · Seletor Dinâmico de Métrica · Drill-Down"]
    end

    subgraph CICD["5. Automação & Qualidade"]
        E1["GitHub Actions — Testes Unitários (pytest) + Execução Agendada (Secrets)"]
    end

    A1 & A2 & A3 --> B1 --> B2 --> B3 --> B4 --> C1
    C1 --> D1 & D2
    E1 -.-> B1
```

### Estrutura do Repositório

```text
big-data/
├── etl/
│   ├── caged_source.py           # Ingestão FTP oficial (ftp.mtps.gov.br), Pandas Chunking e 3 variedades
│   ├── seed_raw_data.py          # Orquestra ingestão FTP oficial (com modo offline determinístico p/ CI)
│   ├── extract.py                # Extração das 3 fontes heterogêneas (CSV ';', JSON e TXT)
│   ├── transform.py              # Tipagem, Regras de Negócio, Funil CBO e construção do Star Schema
│   ├── load.py                   # Carga idempotente via COPY (suporte a .env e st.secrets, SSL require)
│   └── main.py                   # Orquestrador Extract -> Transform -> Export -> Load -> Volumetria
├── terraform/
│   ├── versions.tf               # Terraform >= 1.5.0 e provider aiven/aiven (~> 4.0)
│   ├── variables.tf              # Credenciais marcadas com sensitive = true
│   ├── main.tf                   # Provisionamento aiven_pg (PostgreSQL 16, plano free-1-5gb)
│   └── outputs.tf                # Outputs de conexão (pg_password e service_uri sensitive = true)
├── dashboard/
│   ├── queries.py                # Consultas SQL parametrizadas (LGPD HAVING >= 5) + Drill-Down
│   └── app.py                    # Dashboard Dinâmico (KPIs, Filtros Cruzados, Seletor de Métrica, Drill-Down)
├── sql/
│   ├── schema.sql                # DDL do Star Schema (5 dimensões + 1 fato + 6 índices estratégicos)
│   └── analytics_queries.sql     # 5 consultas interseccionais ODS 5 & 18 + validação + volumetria
├── .github/workflows/
│   └── etl-pipeline.yml          # CI (pytest) + CD/Agendamento semanal via GitHub Secrets
├── tests/                        # Suíte pytest (chunking, transform, Star Schema, SQL, Terraform, Dashboard)
├── docker-compose.yml            # PostgreSQL 16 local para desenvolvimento e testes de integração
├── requirements.txt
└── README.md
```

---

## 2. Análise dos 5 V's do Big Data Aplicada ao Novo CAGED

| V do Big Data | Aplicação no Projeto |
|---|---|
| **Volume** | Cada competência mensal bruta do Novo CAGED (`CAGEDMOV*.7z`) ultrapassa **3,5 milhões de registros** (~50 MB compactado / centenas de MB descompactado). Para operar com folga abaixo do teto de **1 GB (1024 MB)** da Aiven Free Tier, o pipeline utiliza **Pandas Chunking** (`chunksize=250.000`), **poda de colunas** (leitura apenas de 14 das 28 colunas) e **amostragem estatística controlada** (`120.000` registros por competência em 2025 e 2026 = ~240 mil movimentações), mantendo o banco abaixo de **10% do limite de 1 GB**, monitorado continuamente via `pg_database_size(current_database())`. |
| **Variedade** | Ingestão integrada dos três paradigmas de dados públicos oficiais: **estruturado** (`caged_movimentacoes.csv` delimitado por `;`), **semiestruturado** (`metadados_caged.json` com dicionários hierárquicos extraídos do Layout oficial) e **não estruturado** (`cbo_descricoes.txt` com 2.778 títulos textuais de ocupações CBO 2002 e `leia_me_caged.txt`). |
| **Velocidade** | Ingestão em lote (*batch*) reexecutável sob demanda e automatizada semanalmente via **GitHub Actions** (`.github/workflows/etl-pipeline.yml`), com carga transacional em alta velocidade via protocolo `COPY ... FROM STDIN` (`psycopg` v3). |
| **Veracidade** | Higienização rigorosa em `etl/transform.py`: conversão de decimais brasileiros (`"2.500,90"`, `"44,00"`), remoção de salários zerados ou outliers (`< R$ 300` ou `> R$ 100.000`), validação de horas contratuais (`0 < h <= 60`), faixa etária legal (`14 <= idade <= 100`), saldos válidos (`-1` ou `+1`), padronização de nulos para `NAO_INFORMADO` e integridade referencial completa no Star Schema. |
| **Valor** | Geração de evidências quantitativas sobre **equidade de gênero (ODS 5)** e **equidade étnico-racial (ODS 18)** no mercado de trabalho formal brasileiro, expondo o **GAP Salarial**, o **Funil de Liderança Corporativa (CBO)** e a **Dinâmica de Turnover Setorial (CNAE)** em tempo real. |

---

## 3. Classificação dos Tipos de Dados Utilizados

| Arquivo em `data/raw/` | Tipo de Dado | Origem Pública Oficial (PDET / MTE) | Uso no Pipeline |
|---|---|---|---|
| `caged_movimentacoes.csv` | **Estruturado** (`CSV`, sep `;`, UTF-8) | `CAGEDMOV202509.7z` e `CAGEDMOV202609.7z` (`ftp.mtps.gov.br`) | Fatos de admissões, desligamentos, salários, horas contratuais, UF, CNAE, CBO, sexo, raça/cor, idade e escolaridade. |
| `metadados_caged.json` | **Semiestruturado** (`JSON` aninhado) | `Layout Não-identificado Novo Caged Movimentação.xlsx` | Tabelas de domínio oficiais (27 UFs/5 Regiões IBGE, 21 Seções CNAE, tipos de movimentação, porte do estabelecimento, escolaridade, sexo e raça/cor). |
| `cbo_descricoes.txt` e `leia_me_caged.txt` | **Não Estruturado** (`TXT` livre) | Aba `cbo2002ocupação` do Layout oficial + `Leia-me.txt` do MTE | Classificação lexical dos títulos textuais de ocupações CBO 2002 para derivar o **Funil de Liderança** (`DIRETORIA`, `GERENCIA`, `ESPECIALISTA`, `TECNICO`, `OPERACIONAL`) e documentação metodológica. |

---

## 4. Dicionário de Dados, Modelagem Star Schema e Regras de Negócio

### Diagrama Entidade-Relacionamento (Star Schema — `sql/schema.sql`)

```mermaid
erDiagram
    DIM_TEMPO ||--o{ FATO_MOVIMENTACOES_CAGED : competencia
    DIM_LOCALIDADE ||--o{ FATO_MOVIMENTACOES_CAGED : codigo_uf
    DIM_SETOR_CNAE ||--o{ FATO_MOVIMENTACOES_CAGED : codigo_secao
    DIM_OCUPACAO_CBO ||--o{ FATO_MOVIMENTACOES_CAGED : codigo_cbo
    DIM_PERFIL_DEMOGRAFICO ||--o{ FATO_MOVIMENTACOES_CAGED : id_perfil

    DIM_TEMPO {
        INT competencia PK
        SMALLINT ano
        SMALLINT mes
        SMALLINT trimestre
        DATE data_referencia
    }
    DIM_LOCALIDADE {
        SMALLINT codigo_uf PK
        CHAR sigla_uf
        VARCHAR nome_uf
        SMALLINT codigo_regiao
        VARCHAR regiao
    }
    DIM_SETOR_CNAE {
        CHAR codigo_secao PK
        VARCHAR nome_secao
        VARCHAR macrossetor
    }
    DIM_OCUPACAO_CBO {
        CHAR codigo_cbo PK
        VARCHAR titulo_ocupacao
        SMALLINT grande_grupo
        VARCHAR nivel_hierarquico
        BOOLEAN is_lideranca
    }
    DIM_PERFIL_DEMOGRAFICO {
        INT id_perfil PK
        VARCHAR sexo
        VARCHAR raca_cor
        VARCHAR faixa_etaria
        VARCHAR escolaridade
    }
    FATO_MOVIMENTACOES_CAGED {
        INT id_movimentacao PK
        INT competencia FK
        SMALLINT codigo_uf FK
        CHAR codigo_secao FK
        CHAR codigo_cbo FK
        INT id_perfil FK
        SMALLINT saldo_movimentacao
        VARCHAR tipo_movimentacao
        VARCHAR porte_estabelecimento
        SMALLINT idade
        NUMERIC horas_contratuais
        NUMERIC salario_mensal
        NUMERIC salario_hora
    }
```

### Dicionário de Dados

| Tabela | Coluna | Tipo PostgreSQL | Descrição |
|---|---|---|---|
| `dim_tempo` | `competencia`, `ano`, `mes`, `trimestre`, `data_referencia` | `INT PK`, `SMALLINT`, `DATE` | Competência mensal (`AAAAMM`), ano (`2025`, `2026`), mês e trimestre. |
| `dim_localidade` | `codigo_uf`, `sigla_uf`, `nome_uf`, `codigo_regiao`, `regiao` | `SMALLINT PK`, `CHAR(2)`, `VARCHAR` | Código IBGE da UF, sigla (`SP`, `BA`, ...), nome do estado e macrorregião (`NORTE`, `NORDESTE`, `SUDESTE`, `SUL`, `CENTRO-OESTE`). |
| `dim_setor_cnae` | `codigo_secao`, `nome_secao`, `macrossetor` | `CHAR(1) PK`, `VARCHAR` | Seção CNAE 2.0 (`A`–`U`) e agrupamento em macrossetor (`COMERCIO`, `SERVICOS`, `INDUSTRIA`, `CONSTRUCAO`, `AGROPECUARIA`). |
| `dim_ocupacao_cbo` | `codigo_cbo`, `titulo_ocupacao`, `grande_grupo`, `nivel_hierarquico`, `is_lideranca` | `CHAR(6) PK`, `VARCHAR`, `SMALLINT`, `BOOLEAN` | Ocupação CBO 2002, Grande Grupo (0–9), nível hierárquico derivado e indicador de cargo de liderança. |
| `dim_perfil_demografico` | `id_perfil`, `sexo`, `raca_cor`, `faixa_etaria`, `escolaridade` | `INT PK`, `VARCHAR` | Perfil interseccional único (ODS 5 & 18): `MASCULINO`/`FEMININO`, `BRANCA`/`PRETA`/`PARDA`/`AMARELA`/`INDIGENA`/`NAO_INFORMADO`, faixas etárias (`14-24`, `25-34`, `35-44`, `45-59`, `60+`) e escolaridade agrupada. |
| `fato_movimentacoes_caged` | `saldo_movimentacao`, `tipo_movimentacao`, `porte_estabelecimento`, `idade`, `horas_contratuais`, `salario_mensal`, `salario_hora` | `SMALLINT`, `VARCHAR`, `NUMERIC` | Movimentação individual (`+1` admissão / `-1` desligamento), horas semanais, remuneração mensal declarada e salário/hora calculado. |

### Regras de Negócio Implementadas

1. **Salário por Hora Trabalhada (`etl/transform.py`):**
   $$\text{salario\_hora} = \text{ROUND}\left(\frac{\text{salario\_mensal}}{\text{horas\_contratuais} \times 4{,}33},\ 2\right)$$
   *(Considerando o fator trabalhista padrão CLT de 4,33 semanas/mês; ex.: 44h/sem ≈ 190,52h/mês).*
2. **GAP Salarial Interseccional — ODS 5 & 18 (`sql/analytics_queries.sql` e `dashboard/app.py`):**
   $$\text{gap\_salarial\_pct} = \frac{\overline{\text{salario}}_{\text{grupo}} - \overline{\text{salario}}_{\text{ref}}}{\overline{\text{salario}}_{\text{ref}}} \times 100$$
   Utiliza `MASCULINO / BRANCA` como baseline de comparação e disponibiliza **Média Salarial**, **Mediana Salarial** (`PERCENTILE_CONT(0.5)`) e **Salário/Hora Médio**.
3. **Funil de Liderança Corporativa (`etl/transform.py`):**
   Combina o código estrutural CBO 2002 com análise lexical do título textual em `cbo_descricoes.txt`:
   - `DIRETORIA` (`is_lideranca = TRUE`): CBO `11xxxx`/`12xxxx`/`13xxxx` ou títulos contendo *diretor*, *superintendente*, *presidente*, *dirigente*.
   - `GERENCIA` (`is_lideranca = TRUE`): CBO `14xxxx` ou títulos contendo *gerente*, *coordenador*, *supervisor*, *chefe*.
   - `ESPECIALISTA` (Grande Grupo 2), `TECNICO` (Grande Grupo 3) e `OPERACIONAL` (demais grupos).
4. **Dinâmica de Emprego e Taxa de Rotatividade / Desligamento (`sql/analytics_queries.sql`):**
   - `admissoes = COUNT(*) FILTER (WHERE saldo_movimentacao = 1)`
   - `desligamentos = COUNT(*) FILTER (WHERE saldo_movimentacao = -1)`
   - `saldo_liquido = SUM(saldo_movimentacao)`
   - `taxa_desligamento_pct = ROUND(100.0 * desligamentos / NULLIF(admissoes + desligamentos, 0), 2)`
5. **Conformidade Legal (LGPD — Lei nº 13.709/2018):**
   - Utilização exclusiva de **microdados públicos não identificados** (ausência de CPF, PIS, CNPJ ou nome na origem governamental).
   - **Minimização de dados:** poda de colunas não analíticas (`município`, `subclasse`, `tipodedeficiência`) durante o chunking.
   - **Proteção contra reidentificação indireta:** todas as consultas SQL analíticas e do dashboard aplicam obrigatoriamente `HAVING COUNT(*) >= 5`.

---

## 5. Justificativa da Escolha do Banco de Dados (Relacional vs. Não Relacional)

Foi escolhido o **PostgreSQL 16 (Banco Relacional — Aiven Free Tier)** estruturado em **Modelo Estrela (Star Schema)** pelas seguintes razões técnicas:

| Critério | Relacional (PostgreSQL 16 — Escolhido) | Não Relacional (ex.: OpenSearch / MongoDB) |
|---|---|---|
| **Natureza das Consultas** | Agregações analíticas pesadas com `JOIN` entre fato e 5 dimensões, funções de janela (`OVER PARTITION BY`) e medianas exatas (`PERCENTILE_CONT(0.5)`). | Otimizado para busca textual livre (full-text search), logs e documentos sem esquema rígido. |
| **Integridade & Veracidade** | Chaves estrangeiras (`FK`), restrições `CHECK` (`salario_mensal > 0`, `saldo_movimentacao IN (-1, 1)`) e transações ACID garantem **Veracidade** na carga. | Integridade referencial precisa ser mantida na aplicação; maior risco de duplicidade ou inconsistência de tipos. |
| **Eficiência no Limite de 1 GB** | A normalização em Star Schema evita repetir strings longas (nomes de setores CNAE, títulos de 2.778 ocupações CBO e estados) em centenas de milhares de linhas, reduzindo drasticamente o consumo de disco. | Documentos desnormalizados replicam strings em cada registro, consumindo rapidamente o limite de armazenamento gratuito. |

Um banco não relacional (como o **Aiven for OpenSearch**, listado como opcional no Guia) só seria necessário caso o projeto exigisse indexação full-text em milhões de documentos não estruturados; como a classificação lexical dos 2.778 títulos CBO é executada no ETL antes da carga, o **PostgreSQL 16** atende integralmente os requisitos com menor complexidade e máximo desempenho.

---

## 6. Infraestrutura como Código (`/terraform`), Segurança e CI/CD

- **Provisionamento Terraform (`terraform/`):**
  - `terraform/versions.tf`: Terraform `>= 1.5.0` e provider oficial `aiven/aiven` (`~> 4.0`).
  - `terraform/variables.tf`: declara `aiven_api_token` (`sensitive = true`), `aiven_project_name`, `cloud_name`, `service_name`, `pg_plan` (`free-1-5gb`) e `pg_version` (`16`).
  - `terraform/main.tf`: provisiona `aiven_pg.prismavarejo` com `public_access.pg = true`.
  - `terraform/outputs.tf`: exporta credenciais com `pg_password` e `service_uri` marcados como `sensitive = true`.
- **Segurança:** `.gitignore` bloqueia `.env`, `terraform/*.tfstate*`, `terraform/terraform.tfvars`, `data/caged/`, `data/raw/` e `data/processed/*.csv`. Conexões PostgreSQL usam **`PGSSLMODE=require`** por padrão.
- **CI/CD (`.github/workflows/etl-pipeline.yml`):** executa `pytest -v -k "not integration"` a cada `push`/`pull_request` e agenda execução periódica do ETL na Aiven usando **GitHub Secrets**.

---

## 7. Guia de Reprodução e Deploy (Deployment Guide)

### Pré-requisitos
- **Python `>= 3.11`**, **Terraform `>= 1.5.0`** (para Aiven) e **Docker** (opcional para PostgreSQL local).

### Passo 1 — Instalar Dependências

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### Passo 2 — Provisionar PostgreSQL 16 na Aiven via Terraform (ou subir Docker local)

**Opção A (Nuvem — Aiven Free Tier):**
```bash
cd terraform
export TF_VAR_aiven_api_token="SEU_TOKEN_AIVEN"
terraform init
terraform apply -var="aiven_project_name=SEU_PROJETO_AIVEN"
terraform output
cd ..
cp .env.example .env
# Preencha .env com PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD e PGSSLMODE=require
```

**Opção B (Local — Docker Compose):**
```bash
docker compose up -d --wait
```

### Passo 3 — Baixar Microdados Oficiais do Novo CAGED (FTP MTPS) e Rodar o ETL

```bash
# 1. Baixa CAGEDMOV202509.7z, CAGEDMOV202609.7z, Layout oficial e Leia-me.txt do FTP do MTE
python -m etl.caged_source

# 2. Executa Extract -> Transform (Star Schema) -> Export CSV -> Load PostgreSQL (Aiven)
python -m etl.main
```

### Passo 4 — Executar o Dashboard Dinâmico (Local ou Streamlit Community Cloud)

**Local:**
```bash
streamlit run dashboard/app.py
```

**Deploy Online no Streamlit Community Cloud:**
1. Conecte o repositório GitHub em [share.streamlit.io](https://share.streamlit.io).
2. Defina o arquivo principal como `dashboard/app.py`.
3. Em **App Settings → Secrets**, adicione as credenciais da Aiven:
   ```toml
   PGHOST = "seu-host.aivencloud.com"
   PGPORT = "27056"
   PGDATABASE = "defaultdb"
   PGUSER = "avnadmin"
   PGPASSWORD = "sua-senha-aqui"
   PGSSLMODE = "require"
   ```

### Passo 5 — Executar Testes Automatizados (`pytest`)

```bash
# Testes unitários e de contrato (sem depender de banco externo)
pytest -v -k "not integration"

# Suíte completa (incluindo validação contra o PostgreSQL configurado no .env)
pytest -v
```
