# Documentação Técnica do Projeto Prático — Big Data & Analytics

**Projeto:** Novo CAGED Analytics — GAP Salarial, Funil de Liderança Corporativa e Turnover Setorial  
**Alinhamento ODS:** ODS 5 (Igualdade de Gênero) e ODS 18 (Igualdade Étnico-Racial)  
**Fonte Pública Oficial:** PDET / Ministério do Trabalho e Emprego — `ftp://ftp.mtps.gov.br/pdet/microdados/NOVO CAGED/`  
**Repositório GitHub:** `https://github.com/Engenharia-Software-ucsal/novo-caged-analytics`  
**Stack:** Python 3.11+, Pandas (Chunking), py7zr, PostgreSQL 16 (Aiven Free Tier), Terraform (IaC), GitHub Actions (CI/CD), Streamlit & Plotly

---

## 1. Visão Geral, Problema de Negócio e Conformidade Legal (LGPD)

### 1.1 Problema Interseccional
Médias gerais do mercado de trabalho mascaram desigualdades estruturais persistentes no Brasil. Este projeto implementa um pipeline completo de **Engenharia, Governança e Análise de Big Data em Nuvem a Custo Zero (Free Tier)** para decompor a dinâmica do emprego formal CLT por **Gênero (ODS 5)**, **Raça/Cor (ODS 18)**, **Faixa Etária**, **Escolaridade**, **Nível Hierárquico (CBO 2002)**, **Setor Econômico (CNAE 2.0)** e **Geografia (Região e UF)**.

### 1.2 Conformidade com a LGPD (Lei nº 13.709/2018)
O projeto aplica governança de privacidade em todas as camadas do ciclo de vida:
- **Dados Públicos Não Identificados:** utilização exclusiva dos microdados abertos governamentais do Novo CAGED (sem CPF, PIS, nome ou CNPJ).
- **Minimização de Dados (Column Pruning):** das 28 colunas brutas do Novo CAGED, apenas 14 colunas estritamente analíticas são lidas em chunks; atributos não utilizados (`município`, `subclasse`, `tipodedeficiência`) são descartados na origem.
- **Anti-reidentificação Indireta:** todas as consultas SQL em `sql/analytics_queries.sql` e `dashboard/queries.py` aplicam obrigatoriamente a cláusula `HAVING COUNT(*) >= 5`, suprimindo automaticamente cruzamentos com menos de 5 registros.
- **Segurança da Informação:** zero credenciais versionadas no Git (`.gitignore` bloqueia `.env`, `terraform/*.tfstate*` e arquivos brutos), variáveis Terraform marcadas com `sensitive = true`, GitHub Secrets no CI/CD, suporte a `st.secrets` no Streamlit Cloud e criptografia em trânsito obrigatória (`PGSSLMODE=require`).

---

## 2. Arquitetura Tecnológica e os 5 V's do Big Data

### 2.1 Fluxo Ponta a Ponta (6 Etapas Obrigatórias)

```text
[1. Negócio & LGPD]
        │
        ▼
[2. Ingestão & Tipagem — ftp.mtps.gov.br (CSV ';' + JSON + TXT)]
        │  etl/caged_source.py (Pandas Chunking + Amostragem Controlada)
        ▼
[3. ETL & Tratamento — etl/extract.py -> etl/transform.py]
        │  Limpeza, Salário/Hora, Funil CBO, Padronização ODS 5 & 18
        ▼
[4. Modelagem BD — Star Schema no PostgreSQL 16 (Aiven Free Tier)]
        │  terraform/ (IaC Aiven) + etl/load.py (COPY idempotente + ANALYZE)
        ▼
[5. Regras de Negócio — sql/analytics_queries.sql (HAVING >= 5)]
        │  GAP Salarial, Funil de Liderança, Turnover Setorial & Volumetria
        ▼
[6. Dashboard Dinâmico — dashboard/app.py (Streamlit + Plotly)]
           6 KPIs · Filtros Cruzados · Seletor de Métrica · Drill-Down 4 Níveis
```

### 2.2 Mapeamento dos 5 V's do Big Data

| V do Big Data | Aplicação Técnica no Projeto |
|---|---|
| **Volume** | Cada competência mensal do Novo CAGED supera **3,5 milhões de registros** (~50 MB em `.7z`). O módulo `etl/caged_source.py` usa **Pandas Chunking** (`chunksize=250.000`), poda de colunas e amostragem estatística controlada (`120.000` registros por competência em `202509` e `202609`), resultando em **236.264 registros válidos** e apenas **56,96 MB (5,56% do teto de 1 GB)** na Aiven Free Tier. |
| **Variedade** | Integração de 3 paradigmas de dados públicos oficiais: **Estruturado** (`caged_movimentacoes.csv` delimitado por `;`), **Semiestruturado** (`metadados_caged.json` com dicionários do Layout oficial) e **Não Estruturado** (`cbo_descricoes.txt` com 2.778 títulos textuais de ocupações CBO 2002 e `leia_me_caged.txt`). |
| **Velocidade** | Execução em lote (*batch*) sob demanda e agendada semanalmente via **GitHub Actions** (`.github/workflows/etl-pipeline.yml`), com carga em massa via `COPY ... FROM STDIN` (`psycopg` v3) + `ANALYZE` automático garantindo respostas analíticas em **0,3s – 0,5s**. |
| **Veracidade** | Conversão de decimais brasileiros (`"2.500,90"`, `"44,00"`), descarte de salários inválidos (`< R$ 300` ou `> R$ 100.000`), validação de horas (`0 < h <= 60`), faixa etária legal (`14 <= idade <= 100`), saldos válidos (`-1` ou `+1`), padronização de vazios para `NAO_INFORMADO` e chaves estrangeiras validadas. |
| **Valor** | Entrega de indicadores acionáveis de equidade de gênero (ODS 5) e raça/cor (ODS 18), quantificando o gap salarial real, a sub-representação em cargos de diretoria/gerência e a rotatividade por setor econômico. |

---

## 3. Classificação dos Tipos de Dados

| Fonte em `data/raw/` | Paradigma | Origem Oficial (PDET / MTE) | Função no Pipeline |
|---|---|---|---|
| `caged_movimentacoes.csv` | **Estruturado** (`CSV`, `;`) | `CAGEDMOV202509.7z` e `CAGEDMOV202609.7z` | Registros individuais de admissões/desligamentos, salários, horas, UF, CNAE, CBO, sexo, raça/cor, idade e escolaridade. |
| `metadados_caged.json` | **Semiestruturado** (`JSON`) | `Layout Não-identificado Novo Caged Movimentação.xlsx` | Tabelas de domínio oficiais (27 UFs/5 Regiões IBGE, 22 Seções CNAE, tipos de movimentação, porte do estabelecimento e escolaridade). |
| `cbo_descricoes.txt` e `leia_me_caged.txt` | **Não Estruturado** (`TXT`) | Aba `cbo2002ocupação` do Layout oficial + `Leia-me.txt` | Textos livres dos títulos de ocupações CBO 2002 usados na classificação lexical do Funil de Liderança e notas metodológicas. |

---

## 4. Modelagem Star Schema e Justificativa do Banco de Dados

### 4.1 Justificativa: Banco Relacional (PostgreSQL 16) vs. Não Relacional
Foi adotado o **PostgreSQL 16 (Relacional — Aiven Free Tier)** em **Modelo Estrela (Star Schema)** pelos seguintes fatores técnicos:
1. **Consultas Analíticas Interseccionais:** exige `JOIN` entre tabela fato e 5 dimensões, agregações simultâneas, funções de janela (`OVER (PARTITION BY ...)`) e cálculo exato de mediana via `PERCENTILE_CONT(0.5)`.
2. **Garantia de Veracidade:** integridade referencial nativa (`PRIMARY KEY` / `FOREIGN KEY`), restrições `CHECK` e carga atômica idempotente (`TRUNCATE ... CASCADE` + `COPY` em transação única).
3. **Otimização do Limite de 1 GB:** a normalização dimensional evita repetir descrições extensas (títulos CBO, nomes de setores CNAE e estados) em 236 mil linhas de movimentações, mantendo o banco em **56,96 MB**.

Bancos não relacionais (como Aiven for OpenSearch, opcional no Guia) seriam indicados para busca full-text em grandes volumes de documentos não estruturados; como a classificação lexical dos 2.778 títulos CBO ocorre no ETL, o PostgreSQL 16 entrega máxima eficiência e menor complexidade operacional.

### 4.2 Dicionário de Dados (6 Tabelas do Star Schema — `sql/schema.sql`)

| Tabela | Registros Carregados (Aiven) | Chave & Principais Colunas | Papel no Modelo |
|---|---:|---|---|
| `dim_tempo` | **2** | `competencia INT PK`, `ano`, `mes`, `trimestre`, `data_referencia` | Recorte temporal (`202509` e `202609` — anos 2025 e 2026). |
| `dim_localidade` | **27** | `codigo_uf SMALLINT PK`, `sigla_uf`, `nome_uf`, `codigo_regiao`, `regiao` | Dimensão geográfica oficial IBGE (27 UFs e 5 Macrorregiões). |
| `dim_setor_cnae` | **22** | `codigo_secao CHAR(1) PK`, `nome_secao`, `macrossetor` | Seções CNAE 2.0 agrupadas em 6 macrossetores econômicos. |
| `dim_ocupacao_cbo` | **1.929** | `codigo_cbo CHAR(6) PK`, `titulo_ocupacao`, `grande_grupo`, `nivel_hierarquico`, `is_lideranca` | Ocupações CBO 2002 com classificação hierárquica do Funil de Liderança. |
| `dim_perfil_demografico` | **266** | `id_perfil INT PK`, `sexo`, `raca_cor`, `faixa_etaria`, `escolaridade` | Combinações demográficas únicas para análises ODS 5 & 18. |
| `fato_movimentacoes_caged` | **236.264** | `id_movimentacao PK`, 5 FKs, `saldo_movimentacao`, `tipo_movimentacao`, `porte_estabelecimento`, `idade`, `horas_contratuais`, `salario_mensal`, `salario_hora` | Fato central de admissões (`+1`) e desligamentos (`-1`). |

**Índices Estratégicos (6):** `idx_fato_competencia`, `idx_fato_codigo_uf`, `idx_fato_codigo_secao`, `idx_fato_codigo_cbo`, `idx_fato_id_perfil` e `idx_perfil_sexo_raca`.

---

## 5. Regras de Negócio e Resultados Empíricos (Aiven PostgreSQL)

### 5.1 Fórmulas Implementadas
- **Salário por Hora Trabalhada:** `salario_hora = ROUND(salario_mensal / (horas_contratuais * 4.33), 2)` (fator CLT de 4,33 semanas/mês).
- **GAP Salarial Interseccional (ODS 5 & 18):** `gap_salarial_pct = 100 * (media_grupo - media_ref) / media_ref`, tendo `MASCULINO / BRANCA` como referência (`0,00%`).
- **Funil de Liderança (CBO 2002 + Análise Textual):** `DIRETORIA` (CBO `11`–`13` ou *diretor/superintendente/presidente*), `GERENCIA` (CBO `14` ou *gerente/coordenador/supervisor*), `ESPECIALISTA` (Grupo 2), `TECNICO` (Grupo 3) e `OPERACIONAL` (demais grupos).
- **Turnover Setorial:** `saldo_liquido = SUM(saldo_movimentacao)` e `taxa_desligamento_pct = 100 * desligamentos / (admissoes + desligamentos)`.

### 5.2 Principais Achados — GAP Salarial Interseccional (Gênero × Raça/Cor)

| Sexo (ODS 5) | Raça/Cor (ODS 18) | Movimentações | Média Salarial (R$) | Mediana (R$) | Salário/Hora (R$/h) | GAP vs. Homem Branco |
|---|---|---:|---:|---:|---:|---:|
| MASCULINO | AMARELA | 878 | 2.962,21 | 2.075,40 | 27,42 | +5,31% |
| MASCULINO | BRANCA *(Ref.)* | 48.703 | 2.812,79 | 2.155,00 | 17,24 | 0,00% |
| FEMININO | AMARELA | 796 | 2.716,26 | 1.882,11 | 15,91 | -3,43% |
| FEMININO | BRANCA | 42.872 | 2.449,61 | 1.987,72 | 14,92 | -12,91% |
| MASCULINO | PARDA | 71.951 | 2.331,62 | 1.993,17 | 14,44 | -17,11% |
| MASCULINO | PRETA | 13.379 | 2.325,43 | 2.005,00 | 15,58 | -17,33% |
| **FEMININO** | **PRETA** | **8.788** | **2.086,17** | **1.837,40** | **12,06** | **-25,83%** |
| **FEMININO** | **PARDA** | **47.259** | **2.053,48** | **1.800,00** | **12,31** | **-26,99%** |

**Destaque Analítico:** Os dados oficiais evidenciam a dupla penalização interseccional: mulheres pretas (`-25,83%`) e pardas (`-26,99%`) recebem em média mais de um quarto a menos que homens brancos, diferença que se mantém tanto na mediana quanto no valor da hora trabalhada.

### 5.3 Funil de Liderança Corporativa (CBO 2002)

| Nível Hierárquico | Sexo | Movimentações | Participação no Nível | Média Salarial (R$) |
|---|---|---:|---:|---:|
| **DIRETORIA** | MASCULINO | 191 | 51,48% | **15.949,11** |
| **DIRETORIA** | FEMININO | 180 | 48,52% | **8.345,13** |
| **GERENCIA** | MASCULINO | 4.360 | 54,77% | 5.790,89 |
| **GERENCIA** | FEMININO | 3.600 | 45,23% | 4.726,90 |
| **ESPECIALISTA** | FEMININO | 6.161 | 58,73% | 4.363,81 |
| **ESPECIALISTA** | MASCULINO | 4.330 | 41,27% | 5.931,81 |
| **TECNICO** | FEMININO | 8.921 | 53,04% | 2.526,66 |
| **TECNICO** | MASCULINO | 7.898 | 46,96% | 3.156,01 |
| **OPERACIONAL** | MASCULINO | 119.135 | 59,38% | 2.198,19 |
| **OPERACIONAL** | FEMININO | 81.488 | 40,62% | 1.915,11 |

**Destaque Analítico:** Embora mulheres sejam maioria entre especialistas (`58,73%`) e técnicas (`53,04%`), perdem participação em cargos de gerência (`45,23%`) e apresentam forte disparidade salarial na diretoria (`R$ 8.345,13` vs. `R$ 15.949,11`).

### 5.4 Dinâmica de Emprego e Turnover por Macrossetor (CNAE)

| Macrossetor | Movimentações | Admissões | Desligamentos | Saldo Líquido | Taxa de Desligamento | Média Salarial (R$) |
|---|---:|---:|---:|---:|---:|---:|
| SERVICOS | 111.765 | 58.402 | 53.363 | +5.039 | 47,75% | 2.454,81 |
| COMERCIO | 54.884 | 28.039 | 26.845 | +1.194 | 48,91% | 2.109,87 |
| INDUSTRIA | 36.446 | 19.077 | 17.369 | +1.708 | 47,66% | 2.517,20 |
| CONSTRUCAO | 22.819 | 11.699 | 11.120 | +579 | 48,73% | 2.609,11 |
| AGROPECUARIA | 9.766 | 4.977 | 4.789 | +188 | 49,04% | 2.205,93 |
| ADMINISTRACAO_PUBLICA | 583 | 342 | 241 | +101 | 41,34% | 3.097,03 |

---

## 6. Infraestrutura como Código (`/terraform`), CI/CD e Dashboard Dinâmico

### 6.1 Infraestrutura Aiven via Terraform (`terraform/`)
- `terraform/versions.tf`, `variables.tf`, `main.tf` e `outputs.tf` provisionam o serviço gerenciado `aiven_pg` (PostgreSQL 16, plano `free-1-5gb`) com `aiven_api_token`, `pg_password` e `service_uri` marcados como `sensitive = true`.
- Volumetria validada em produção na Aiven: **56,96 MB** (**5,56%** do limite gratuito de 1.024 MB).

### 6.2 Automação CI/CD e Qualidade (`tests/` e `.github/workflows/etl-pipeline.yml`)
- **Suíte automatizada (`pytest -v`):** **13 testes aprovados** (1 skipped de Docker local), cobrindo chunking, extração das 3 variedades, tipagem, regras de negócio (salário/hora e funil CBO), contratos SQL/LGPD, contratos Terraform/CI e integração real das consultas do dashboard contra a Aiven.

### 6.3 Funcionalidades do Dashboard Dinâmico (`dashboard/app.py`)
- **6 KPIs Executivos:** Total de Movimentações, Saldo Líquido, Média Salarial, Mediana Salarial, Salário/Hora Médio e GAP Mulheres Negras vs. Homens Brancos (+ monitoramento do uso de disco).
- **Filtros Dinâmicos Cruzados:** Ano (`2025`, `2026`), Região, Estado (UF em cascata), Sexo (ODS 5), Raça/Cor (ODS 18), Faixa Etária, Escolaridade e Macrossetor CNAE.
- **Seletor Dinâmico de Métrica:** alterna instantaneamente os gráficos entre *Média Salarial (R$)*, *Mediana Salarial (R$)*, *Salário/Hora (R$/h)*, *Taxa de Rotatividade (%)* e *Saldo Líquido*.
- **Drill-Down em 4 Níveis:** navegação hierárquica **Região → Estado (UF) → Setor (CNAE) → Top 20 Ocupações (CBO)** com atualização em tempo real diretamente no PostgreSQL Aiven.
- **Pronto para Deploy Online:** `etl/load.py` suporta `.env` local e `st.secrets` do **Streamlit Community Cloud**.

---

## 7. Guia Rápido de Execução

```bash
# 1. Instalar dependências
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Provisionar PostgreSQL 16 na Aiven via Terraform
cd terraform && terraform init && terraform apply && cd ..

# 3. Baixar Novo CAGED (FTP MTPS) e executar ETL para a Aiven
python -m etl.caged_source
python -m etl.main

# 4. Rodar testes automatizados e abrir Dashboard
pytest -v
streamlit run dashboard/app.py
```
