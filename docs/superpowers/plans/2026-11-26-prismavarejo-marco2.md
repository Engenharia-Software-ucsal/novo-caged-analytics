# PrismaVarejo (Marco 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construir o projeto completo **PrismaVarejo (Marco 2)** — gerador reprodutível de microdados omnichannel, pipeline ETL em Python/Pandas com conformidade LGPD e classificação léxica, schema e consultas interseccionais no PostgreSQL 16, IaC Terraform para Aiven Free Tier, CI/CD no GitHub Actions, Docker Compose local e documentação completa.

**Architecture:** Pipeline modular em Python (`etl/seed_raw_data.py` → `etl/extract.py` → `etl/transform.py` → `etl/load.py` → `etl/main.py`) que transforma 5 fontes heterogêneas (CSV `;`, JSON e TXT) em 5 CSVs tratados (`data/processed/*.csv`) e realiza carga idempotente (`TRUNCATE ... RESTART IDENTITY CASCADE` + `COPY ... FROM STDIN` em transação única via `psycopg` v3) em 5 tabelas normalizadas no PostgreSQL 16.

**Tech Stack:** Python 3.11+ (3.14 local), `pandas`, `psycopg[binary]` (v3), `python-dotenv`, `pytest`, `PyYAML`, PostgreSQL 16 (Docker local / Aiven Cloud), Terraform `>= 1.5` (`aiven/aiven`), GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-11-26-prismavarejo-design.md`

## Global Constraints

- **Linguagem e Runtime:** Python `>= 3.11` (compatível com Python 3.14 local), Terraform `>= 1.5`, PostgreSQL `16`.
- **Limite de Armazenamento:** Operar com folga abaixo de **1 GB (1024 MB)** no PostgreSQL Free Tier da Aiven, monitorado via `pg_database_size(current_database())`.
- **Recorte Temporal:** Retenção exclusiva dos **últimos 24 meses** de operação comercial (`reference_date - 730 dias` até `reference_date`).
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

## File Map & Dependency Order

- **Task 1** (base): `.gitignore`, `.env.example`, `requirements.txt`, `docker-compose.yml`, `etl/__init__.py`
- **Task 2** (depende de Task 1): `etl/seed_raw_data.py`, `tests/test_seed_raw_data.py`
- **Task 3** (depende de Task 2): `etl/extract.py`, `etl/transform.py`, `tests/test_transform.py`
- **Task 4** (independente após Task 1): `sql/schema.sql`, `sql/analytics_queries.sql`, `tests/test_sql_contracts.py`
- **Task 5** (depende de Tasks 3 e 4): `etl/load.py`, `etl/main.py`, `tests/test_load_integration.py`
- **Task 6** (independente após Task 1): `infra/versions.tf`, `infra/variables.tf`, `infra/main.tf`, `infra/outputs.tf`, `.github/workflows/etl-pipeline.yml`, `tests/test_infra_and_ci.py`
- **Task 7** (depende de Tasks 5 e 6): `README.md` + validação ponta a ponta no PostgreSQL 16 Docker

---

### Task 1: Project Scaffolding, Environment & Docker Local DB

**Files:**
- Create: `.gitignore`
- Create: `.env.example`
- Create: `requirements.txt`
- Create: `docker-compose.yml`
- Create: `etl/__init__.py`

**Interfaces:**
- Consumes: nenhum
- Produces: ambiente virtual `.venv`, dependências Python instaladas (`pandas`, `psycopg[binary]`, `python-dotenv`, `pytest`, `PyYAML`), serviço Docker `postgres` (PostgreSQL 16) e pacote `etl`.

- [ ] **Step 1: Criar `.gitignore`, `.env.example`, `requirements.txt`, `docker-compose.yml` e `etl/__init__.py`**

`.gitignore`:
```gitignore
# Python
.venv/
__pycache__/
*.py[cod]
.pytest_cache/

# Secrets & Environment
.env
.env.*
!.env.example

# Terraform
infra/.terraform/
infra/.terraform.lock.hcl
infra/*.tfstate
infra/*.tfstate.*
infra/terraform.tfvars
infra/*.auto.tfvars

# Raw and generated data
data/raw/
data/processed/*.csv
```

`.env.example`:
```env
# PostgreSQL Connection (Aiven Cloud default uses sslmode=require)
PGHOST=seu-host.aivencloud.com
PGPORT=12345
PGDATABASE=defaultdb
PGUSER=avnadmin
PGPASSWORD=sua_senha_aqui
PGSSLMODE=require
```

`requirements.txt`:
```text
pandas>=2.2.0
psycopg[binary]>=3.2.0
python-dotenv>=1.0.1
pytest>=8.3.0
PyYAML>=6.0.2
```

`docker-compose.yml`:
```yaml
services:
  postgres:
    image: postgres:16-alpine
    container_name: prismavarejo-pg-local
    environment:
      POSTGRES_DB: prismavarejo
      POSTGRES_USER: prisma_user
      POSTGRES_PASSWORD: prisma_local_password
    ports:
      - "5432:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U prisma_user -d prismavarejo"]
      interval: 5s
      timeout: 5s
      retries: 10
```

`etl/__init__.py`:
```python
"""Pacote ETL do projeto PrismaVarejo."""
```

- [ ] **Step 2: Criar `.venv`, instalar dependências e validar o ambiente**

Run:
```bash
python3 -m venv .venv && .venv/bin/pip install --upgrade pip && .venv/bin/pip install -r requirements.txt && .venv/bin/python -c "import pandas, psycopg, dotenv, pytest, yaml; print('OK')"
```
Expected: `OK` (exit code 0)

- [ ] **Step 3: Verificar regras do `.gitignore`**

Run:
```bash
git check-ignore .env infra/terraform.tfvars infra/terraform.tfstate data/raw/clientes.csv
```
Expected: todas as 4 linhas listadas como ignoradas (exit code 0).

- [ ] **Step 4: Commit**

```bash
git add .gitignore .env.example requirements.txt docker-compose.yml etl/__init__.py
git commit -m "chore: scaffold project config, dependencies, and local postgres docker"
```

---

### Task 2: Reproducible Raw Data Seeder (`etl/seed_raw_data.py`)

**Files:**
- Create: `tests/test_seed_raw_data.py`
- Create: `etl/seed_raw_data.py`

**Interfaces:**
- Consumes: pacote `etl` (Task 1)
- Produces:
  - `generate_raw_data(output_dir: Path, seed: int = 42, reference_date: date | None = None, num_clientes: int = 5000, num_produtos: int = 150, num_vendas_pdv: int = 12500, num_vendas_ecommerce: int = 12500, num_avaliacoes: int = 8000) -> dict[str, Path]`
  - CLI: `python -m etl.seed_raw_data` gerando `data/raw/{clientes.csv,produtos.csv,vendas_pdv.csv,vendas_ecommerce.json,avaliacoes.txt}`

- [ ] **Step 1: Escrever o teste que falha em `tests/test_seed_raw_data.py`**

```python
import csv
import json
from datetime import date
from pathlib import Path

from etl.seed_raw_data import generate_raw_data


def test_generate_raw_data_creates_all_five_sources_with_expected_variety(tmp_path: Path):
    ref_date = date(2026, 11, 26)
    outputs = generate_raw_data(
        output_dir=tmp_path,
        seed=42,
        reference_date=ref_date,
        num_clientes=200,
        num_produtos=20,
        num_vendas_pdv=100,
        num_vendas_ecommerce=100,
        num_avaliacoes=60,
    )

    expected_keys = {
        "clientes",
        "produtos",
        "vendas_pdv",
        "vendas_ecommerce",
        "avaliacoes",
    }
    assert set(outputs.keys()) == expected_keys
    for path in outputs.values():
        assert path.exists() and path.stat().st_size > 0

    # clientes.csv: CSV ';' com CPF e email (LGPD) e idades inválidas intencionais
    with outputs["clientes"].open("r", encoding="utf-8") as f:
        clientes_rows = list(csv.DictReader(f, delimiter=";"))
    assert len(clientes_rows) == 200
    assert {"id_cliente", "cpf", "email", "idade", "genero", "regiao", "faixa_renda"} == set(
        clientes_rows[0].keys()
    )
    assert any(r["idade"] == "" or int(r["idade"]) < 16 or int(r["idade"]) > 110 for r in clientes_rows)

    # produtos.csv: preços formatados em BRL ("R$ ...")
    with outputs["produtos"].open("r", encoding="utf-8") as f:
        produtos_rows = list(csv.DictReader(f, delimiter=";"))
    assert len(produtos_rows) == 20
    assert all(r["preco"].startswith("R$ ") for r in produtos_rows)

    # vendas_pdv.csv: datas DD/MM/YYYY e valores em BRL
    with outputs["vendas_pdv"].open("r", encoding="utf-8") as f:
        pdv_rows = list(csv.DictReader(f, delimiter=";"))
    assert len(pdv_rows) >= 100
    assert "/" in pdv_rows[0]["data_venda"]
    assert pdv_rows[0]["valor_total"].startswith("R$ ")

    # vendas_ecommerce.json: JSON com datas ISO-8601 e lista de itens
    ecom_orders = json.loads(outputs["vendas_ecommerce"].read_text(encoding="utf-8"))
    assert len(ecom_orders) == 100
    assert "-" in ecom_orders[0]["data_venda"]
    assert len(ecom_orders[0]["itens"]) >= 1

    # avaliacoes.txt: texto livre com delimitador '|' e ao menos um comentário > 280 chars
    lines = outputs["avaliacoes"].read_text(encoding="utf-8").splitlines()
    assert len(lines) == 60
    assert all(len(line.split("|", 2)) == 3 for line in lines)
    assert any(len(line.split("|", 2)[2]) > 280 for line in lines)


def test_generate_raw_data_is_deterministic(tmp_path: Path):
    ref_date = date(2026, 11, 26)
    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"

    out_a = generate_raw_data(dir_a, seed=42, reference_date=ref_date, num_clientes=50, num_produtos=10, num_vendas_pdv=30, num_vendas_ecommerce=30, num_avaliacoes=20)
    out_b = generate_raw_data(dir_b, seed=42, reference_date=ref_date, num_clientes=50, num_produtos=10, num_vendas_pdv=30, num_vendas_ecommerce=30, num_avaliacoes=20)

    for key in out_a:
        assert out_a[key].read_text(encoding="utf-8") == out_b[key].read_text(encoding="utf-8")
```

- [ ] **Step 2: Rodar teste para confirmar falha**

Run: `.venv/bin/pytest tests/test_seed_raw_data.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'etl.seed_raw_data'`)

- [ ] **Step 3: Implementar `etl/seed_raw_data.py`**

```python
"""Gerador reprodutível de microdados brutos do PrismaVarejo (data/raw/)."""

from __future__ import annotations

import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

RAW_DIR = Path("data/raw")

CATEGORIAS = [
    ("ELETRONICOS", 250.0, 3200.0),
    ("MODA", 49.9, 420.0),
    ("CASA_DECORACAO", 65.0, 1450.0),
    ("BELEZA_SAUDE", 29.9, 380.0),
    ("ESPORTE_LAZER", 75.0, 1800.0),
    ("LIVROS_PAPELARIA", 19.9, 190.0),
    ("ALIMENTOS_BEBIDAS", 15.0, 260.0),
    ("BRINQUEDOS", 39.9, 550.0),
]

GENEROS_RAW = ["Feminino", "FEMININO", " masculino ", "Masculino", "Nao_Binario", ""]
REGIOES_RAW = ["Sudeste", " sudeste ", "Nordeste", "SUL", "Centro-Oeste", "Norte", ""]
FAIXAS_RENDA_RAW = [
    "Ate_2_SM",
    "2_a_5_SM",
    "5_a_10_SM",
    "Acima_10_SM",
    " ate_2_sm ",
    "",
]

COMENTARIOS_TEMPLATES = [
    "Entrega super rapida, produto excelente e embalagem impecavel. Recomendo muito!",
    "Atraso na entrega de mais de 10 dias, transportadora nao atualizou o rastreamento.",
    "Produto chegou com defeito na tela e qualidade abaixo do esperado, solicitei troca.",
    "Atendimento excelente pelo suporte, resolveram minha duvida com muita educacao.",
    "Atendimento pessimo no pos-venda, demora absurda para responder minha reclamacao.",
    "Preco muito justo e otimo custo-beneficio comparado a outras lojas do mercado.",
    "Achei o preco caro demais pelo que entrega, nao vale o valor cobrado.",
    "Pedido ok, dentro do esperado, nada excepcional mas atendeu a necessidade basica.",
]


def _format_brl(value: float) -> str:
    formatted = f"{value:,.2f}"
    return "R$ " + formatted.replace(",", "X").replace(".", ",").replace("X", ".")


def _random_cpf(rng: random.Random) -> str:
    digits = [rng.randint(0, 9) for _ in range(11)]
    return (
        f"{digits[0]}{digits[1]}{digits[2]}."
        f"{digits[3]}{digits[4]}{digits[5]}."
        f"{digits[6]}{digits[7]}{digits[8]}-"
        f"{digits[9]}{digits[10]}"
    )


def generate_raw_data(
    output_dir: Path = RAW_DIR,
    seed: int = 42,
    reference_date: date | None = None,
    num_clientes: int = 5000,
    num_produtos: int = 150,
    num_vendas_pdv: int = 12500,
    num_vendas_ecommerce: int = 12500,
    num_avaliacoes: int = 8000,
) -> dict[str, Path]:
    """Gera os 5 arquivos brutos (CSV, JSON e TXT) em output_dir de forma determinística."""
    rng = random.Random(seed)
    ref_date = reference_date or date.today()
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. clientes.csv (inclui PII para LGPD + ~3% de idades inválidas + variações de caixa/nulos)
    clientes_path = output_dir / "clientes.csv"
    with clientes_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["id_cliente", "cpf", "email", "idade", "genero", "regiao", "faixa_renda"])
        for cid in range(1, num_clientes + 1):
            roll = rng.random()
            if roll < 0.01:
                idade = ""
            elif roll < 0.02:
                idade = str(rng.randint(5, 15))
            elif roll < 0.03:
                idade = str(rng.randint(111, 130))
            else:
                idade = str(rng.randint(16, 82))

            genero = rng.choices(GENEROS_RAW, weights=[30, 18, 22, 22, 5, 3], k=1)[0]
            regiao = rng.choices(REGIOES_RAW, weights=[28, 12, 25, 16, 10, 7, 2], k=1)[0]
            faixa_renda = rng.choices(FAIXAS_RENDA_RAW, weights=[28, 30, 20, 12, 7, 3], k=1)[0]
            writer.writerow(
                [
                    cid,
                    _random_cpf(rng),
                    f"cliente{cid}@exemplo.com.br",
                    idade,
                    genero,
                    regiao,
                    faixa_renda,
                ]
            )

    # 2. produtos.csv
    produtos_path = output_dir / "produtos.csv"
    produtos_catalog: list[tuple[int, float]] = []
    with produtos_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["id_produto", "nome_produto", "categoria", "preco"])
        for pid in range(1, num_produtos + 1):
            categoria, p_min, p_max = CATEGORIAS[(pid - 1) % len(CATEGORIAS)]
            preco = round(rng.uniform(p_min, p_max), 2)
            produtos_catalog.append((pid, preco))
            writer.writerow([pid, f"Produto {categoria.title()} #{pid:03d}", categoria, _format_brl(preco)])

    # 3. vendas_pdv.csv (datas DD/MM/YYYY, ~5% fora da janela de 24 meses)
    vendas_pdv_path = output_dir / "vendas_pdv.csv"
    all_venda_ids: list[int] = []
    with vendas_pdv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(
            ["id_venda", "id_cliente", "data_venda", "id_produto", "quantidade", "preco_unitario", "valor_total"]
        )
        for vid in range(1, num_vendas_pdv + 1):
            all_venda_ids.append(vid)
            cid = rng.randint(1, num_clientes)
            days_ago = rng.randint(735, 950) if rng.random() < 0.05 else rng.randint(0, 729)
            sale_date = (ref_date - timedelta(days=days_ago)).strftime("%d/%m/%Y")
            num_items = rng.randint(1, 3)
            chosen_products = rng.sample(produtos_catalog, k=min(num_items, len(produtos_catalog)))
            items = [(pid, rng.randint(1, 3), price) for pid, price in chosen_products]
            total = round(sum(q * p for _, q, p in items), 2)
            for pid, qty, unit_price in items:
                writer.writerow(
                    [vid, cid, sale_date, pid, qty, _format_brl(unit_price), _format_brl(total)]
                )

    # 4. vendas_ecommerce.json (datas ISO-8601, ~5% fora da janela de 24 meses)
    vendas_ecom_path = output_dir / "vendas_ecommerce.json"
    ecom_orders = []
    for offset in range(1, num_vendas_ecommerce + 1):
        vid = num_vendas_pdv + offset
        all_venda_ids.append(vid)
        cid = rng.randint(1, num_clientes)
        days_ago = rng.randint(735, 950) if rng.random() < 0.05 else rng.randint(0, 729)
        sale_date = (ref_date - timedelta(days=days_ago)).isoformat()
        num_items = rng.randint(1, 3)
        chosen_products = rng.sample(produtos_catalog, k=min(num_items, len(produtos_catalog)))
        items_payload = []
        total = 0.0
        for pid, price in chosen_products:
            qty = rng.randint(1, 3)
            total += qty * price
            items_payload.append(
                {
                    "id_produto": pid,
                    "quantidade": qty,
                    "preco_unitario": _format_brl(price),
                }
            )
        ecom_orders.append(
            {
                "id_venda": vid,
                "id_cliente": cid,
                "data_venda": sale_date,
                "valor_total": _format_brl(round(total, 2)),
                "itens": items_payload,
            }
        )
    vendas_ecom_path.write_text(
        json.dumps(ecom_orders, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 5. avaliacoes.txt (texto livre; inclui comentários > 280 chars para testar destilação)
    avaliacoes_path = output_dir / "avaliacoes.txt"
    sampled_vendas = rng.sample(all_venda_ids, k=min(num_avaliacoes, len(all_venda_ids)))
    lines: list[str] = []
    for idx, vid in enumerate(sampled_vendas, start=1):
        base = rng.choice(COMENTARIOS_TEMPLATES)
        if idx % 20 == 0:
            comment = (base + " ") * 5 + "Detalhamento adicional extenso sobre a experiencia de compra no canal omnichannel."
        else:
            comment = base
        lines.append(f"{idx}|{vid}|{comment}")
    avaliacoes_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "clientes": clientes_path,
        "produtos": produtos_path,
        "vendas_pdv": vendas_pdv_path,
        "vendas_ecommerce": vendas_ecom_path,
        "avaliacoes": avaliacoes_path,
    }


def main() -> None:
    outputs = generate_raw_data()
    print("Dados brutos gerados com sucesso em data/raw/:")
    for name, path in outputs.items():
        print(f"  - {name}: {path} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Rodar testes para verificar que passam**

Run: `.venv/bin/pytest tests/test_seed_raw_data.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add etl/seed_raw_data.py tests/test_seed_raw_data.py
git commit -m "feat: add reproducible raw data seeder for omnichannel sources"
```

---

### Task 3: Extract & Transform Pipeline with LGPD & Lexical Classifier (`etl/extract.py`, `etl/transform.py`)

**Files:**
- Create: `tests/test_transform.py`
- Create: `etl/extract.py`
- Create: `etl/transform.py`

**Interfaces:**
- Consumes: arquivos gerados por `etl/seed_raw_data.py` (Task 2)
- Produces:
  - `extract_raw_data(raw_dir: Path) -> dict[str, pd.DataFrame]` em `etl/extract.py` (chaves: `clientes`, `produtos`, `vendas_pdv`, `vendas_ecommerce_vendas`, `vendas_ecommerce_itens`, `avaliacoes`)
  - `parse_brl_currency(value: str | float | int | None) -> float | None`
  - `classify_age_bracket(age: int) -> str`
  - `classify_review(text: str) -> tuple[str, str, str]` → `(sentimento, tema_reclamacao, resumo_texto)`
  - `transform_all(raw: dict[str, pd.DataFrame], reference_date: date | None = None) -> dict[str, pd.DataFrame]` (chaves: `clientes`, `produtos`, `vendas`, `itens_venda`, `avaliacoes_clientes`)
  - `export_processed_data(transformed: dict[str, pd.DataFrame], processed_dir: Path) -> dict[str, Path]`

- [ ] **Step 1: Escrever testes unitários em `tests/test_transform.py`**

```python
from datetime import date
from pathlib import Path

import pandas as pd

from etl.extract import extract_raw_data
from etl.seed_raw_data import generate_raw_data
from etl.transform import (
    classify_age_bracket,
    classify_review,
    export_processed_data,
    parse_brl_currency,
    transform_all,
)


def test_parse_brl_currency():
    assert parse_brl_currency("R$ 1.250,90") == 1250.90
    assert parse_brl_currency("R$ 49,90") == 49.90
    assert parse_brl_currency(120.5) == 120.50
    assert parse_brl_currency("-10,00") is None
    assert parse_brl_currency("") is None


def test_classify_age_bracket():
    assert classify_age_bracket(16) == "16-24"
    assert classify_age_bracket(25) == "25-34"
    assert classify_age_bracket(40) == "35-44"
    assert classify_age_bracket(55) == "45-59"
    assert classify_age_bracket(70) == "60+"


def test_classify_review_lexical_and_truncation():
    long_text = "Atraso absurdo na entrega, transportadora pessima! " * 10
    sentimento, tema, resumo = classify_review(long_text)
    assert sentimento == "NEGATIVO"
    assert tema == "ENTREGA"
    assert len(resumo) <= 280

    s2, t2, _ = classify_review("Produto excelente, recomendo demais!")
    assert s2 == "POSITIVO"
    assert t2 == "PRODUTO"

    s3, t3, _ = classify_review("Pedido recebido dentro do normal.")
    assert s3 == "NEUTRO"
    assert t3 == "OUTROS"


def test_transform_enforces_lgpd_24m_window_and_referential_integrity(tmp_path: Path):
    ref_date = date(2026, 11, 26)
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"

    generate_raw_data(
        output_dir=raw_dir,
        seed=42,
        reference_date=ref_date,
        num_clientes=250,
        num_produtos=25,
        num_vendas_pdv=150,
        num_vendas_ecommerce=150,
        num_avaliacoes=100,
    )

    raw = extract_raw_data(raw_dir)
    transformed = transform_all(raw, reference_date=ref_date)

    # LGPD: cpf e email removidos
    clientes = transformed["clientes"]
    assert "cpf" not in clientes.columns
    assert "email" not in clientes.columns
    assert clientes["idade"].between(16, 110).all()
    assert not clientes["genero"].isna().any()
    assert "NAO_INFORMADO" in set(clientes["genero"]).union(set(clientes["regiao"])).union(set(clientes["faixa_renda"]))

    # Recorte de 24 meses e integridade referencial
    vendas = transformed["vendas"]
    cutoff = pd.Timestamp(ref_date) - pd.Timedelta(days=730)
    assert (pd.to_datetime(vendas["data_venda"]) >= cutoff).all()
    assert set(vendas["id_cliente"]).issubset(set(clientes["id_cliente"]))
    assert set(vendas["canal_venda"]) == {"LOJA_FISICA", "E_COMMERCE"}

    itens = transformed["itens_venda"]
    assert set(itens["id_venda"]).issubset(set(vendas["id_venda"]))
    assert set(itens["id_produto"]).issubset(set(transformed["produtos"]["id_produto"]))

    avaliacoes = transformed["avaliacoes_clientes"]
    assert set(avaliacoes["id_venda"]).issubset(set(vendas["id_venda"]))
    assert avaliacoes["id_venda"].is_unique
    assert (avaliacoes["resumo_texto"].str.len() <= 280).all()

    # Exportação CSV em data/processed/
    exported = export_processed_data(transformed, processed_dir)
    assert set(exported.keys()) == {"clientes", "produtos", "vendas", "itens_venda", "avaliacoes_clientes"}
    clientes_csv = pd.read_csv(exported["clientes"])
    assert "cpf" not in clientes_csv.columns and "email" not in clientes_csv.columns
```

- [ ] **Step 2: Rodar testes para confirmar falha**

Run: `.venv/bin/pytest tests/test_transform.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'etl.extract'`)

- [ ] **Step 3: Implementar `etl/extract.py` e `etl/transform.py`**

`etl/extract.py`:
```python
"""Camada de extração de dados brutos (CSV, JSON e TXT) em data/raw/."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

RAW_DIR = Path("data/raw")


def extract_raw_data(raw_dir: Path = RAW_DIR) -> dict[str, pd.DataFrame]:
    """Lê as 5 fontes heterogêneas de raw_dir e retorna DataFrames brutos."""
    clientes = pd.read_csv(raw_dir / "clientes.csv", sep=";", dtype=str, keep_default_na=False)
    produtos = pd.read_csv(raw_dir / "produtos.csv", sep=";", dtype=str, keep_default_na=False)
    vendas_pdv = pd.read_csv(raw_dir / "vendas_pdv.csv", sep=";", dtype=str, keep_default_na=False)

    ecom_raw = json.loads((raw_dir / "vendas_ecommerce.json").read_text(encoding="utf-8"))
    ecom_vendas_rows = []
    ecom_itens_rows = []
    for order in ecom_raw:
        ecom_vendas_rows.append(
            {
                "id_venda": order["id_venda"],
                "id_cliente": order["id_cliente"],
                "data_venda": order["data_venda"],
                "valor_total": order["valor_total"],
            }
        )
        for item in order.get("itens", []):
            ecom_itens_rows.append(
                {
                    "id_venda": order["id_venda"],
                    "id_produto": item["id_produto"],
                    "quantidade": item["quantidade"],
                    "preco_unitario": item["preco_unitario"],
                }
            )

    avaliacoes_rows = []
    for line in (raw_dir / "avaliacoes.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        parts = line.split("|", 2)
        if len(parts) == 3:
            avaliacoes_rows.append(
                {
                    "id_avaliacao": parts[0].strip(),
                    "id_venda": parts[1].strip(),
                    "comentario": parts[2].strip(),
                }
            )

    return {
        "clientes": clientes,
        "produtos": produtos,
        "vendas_pdv": vendas_pdv,
        "vendas_ecommerce_vendas": pd.DataFrame(ecom_vendas_rows),
        "vendas_ecommerce_itens": pd.DataFrame(ecom_itens_rows),
        "avaliacoes": pd.DataFrame(avaliacoes_rows),
    }
```

`etl/transform.py`:
```python
"""Camada de transformação, tipagem, LGPD e classificação léxica do PrismaVarejo."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

import pandas as pd

PROCESSED_DIR = Path("data/processed")

POSITIVE_WORDS = {
    "excelente",
    "otimo",
    "rapida",
    "rapido",
    "impecavel",
    "recomendo",
    "justo",
    "educacao",
    "perfeito",
    "satisfeito",
}
NEGATIVE_WORDS = {
    "atraso",
    "defeito",
    "pessimo",
    "pessima",
    "demora",
    "absurda",
    "absurdo",
    "reclamacao",
    "caro",
    "nao vale",
    "abaixo",
}
THEME_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("ENTREGA", ("entrega", "atraso", "transportadora", "rastreamento", "embalagem", "prazo")),
    ("PRODUTO", ("produto", "defeito", "qualidade", "tela", "troca")),
    ("ATENDIMENTO", ("atendimento", "suporte", "pos-venda", "educacao", "responder")),
    ("PRECO", ("preco", "caro", "custo-beneficio", "valor")),
]


def _normalize_ascii(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()


def parse_brl_currency(value: str | float | int | None) -> float | None:
    """Converte moeda BRL ('R$ 1.250,90') ou numérico para float com 2 casas (>= 0)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        dec = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return float(dec) if dec >= 0 else None

    cleaned = str(value).strip().replace("R$", "").replace(" ", "")
    if not cleaned:
        return None
    if "," in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    try:
        dec = Decimal(cleaned).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None
    return float(dec) if dec >= 0 else None


def classify_age_bracket(age: int) -> str:
    """Deriva faixa_etaria a partir de idade válida (16..110)."""
    if age <= 24:
        return "16-24"
    if age <= 34:
        return "25-34"
    if age <= 44:
        return "35-44"
    if age <= 59:
        return "45-59"
    return "60+"


def _clean_categorical(series: pd.Series) -> pd.Series:
    cleaned = series.fillna("").astype(str).str.strip().str.replace(r"\s+", " ", regex=True).str.upper()
    return cleaned.replace("", "NAO_INFORMADO")


def classify_review(text: str) -> tuple[str, str, str]:
    """Classifica texto livre em (sentimento, tema_reclamacao, resumo_texto <= 280 chars)."""
    collapsed = re.sub(r"\s+", " ", str(text or "")).strip()
    resumo = collapsed[:280]
    norm = _normalize_ascii(collapsed)

    pos_hits = sum(1 for w in POSITIVE_WORDS if w in norm)
    neg_hits = sum(1 for w in NEGATIVE_WORDS if w in norm)
    if neg_hits > pos_hits:
        sentimento = "NEGATIVO"
    elif pos_hits > neg_hits:
        sentimento = "POSITIVO"
    else:
        sentimento = "NEUTRO"

    tema = "OUTROS"
    for candidate_theme, keywords in THEME_KEYWORDS:
        if any(k in norm for k in keywords):
            tema = candidate_theme
            break

    return sentimento, tema, resumo


def transform_all(
    raw: dict[str, pd.DataFrame],
    reference_date: date | None = None,
) -> dict[str, pd.DataFrame]:
    """Executa limpeza, tipagem, LGPD, recorte de 24 meses e integridade referencial."""
    ref_date = reference_date or date.today()
    cutoff_date = pd.Timestamp(ref_date - timedelta(days=730))
    ref_ts = pd.Timestamp(ref_date)

    # 1. Clientes (descarta cpf e email — LGPD)
    clientes = raw["clientes"].copy()
    clientes = clientes.drop(columns=[c for c in ("cpf", "email") if c in clientes.columns])
    clientes["id_cliente"] = pd.to_numeric(clientes["id_cliente"], errors="coerce")
    clientes["idade"] = pd.to_numeric(clientes["idade"], errors="coerce")
    clientes = clientes.dropna(subset=["id_cliente", "idade"])
    clientes["id_cliente"] = clientes["id_cliente"].astype(int)
    clientes["idade"] = clientes["idade"].astype(int)
    clientes = clientes[clientes["idade"].between(16, 110)].drop_duplicates(subset=["id_cliente"])
    clientes["faixa_etaria"] = clientes["idade"].map(classify_age_bracket)
    for col in ("genero", "regiao", "faixa_renda"):
        clientes[col] = _clean_categorical(clientes[col])
    clientes = clientes[["id_cliente", "idade", "faixa_etaria", "genero", "regiao", "faixa_renda"]].reset_index(
        drop=True
    )

    # 2. Produtos
    produtos = raw["produtos"].copy()
    produtos["id_produto"] = pd.to_numeric(produtos["id_produto"], errors="coerce")
    produtos["preco"] = produtos["preco"].map(parse_brl_currency)
    produtos = produtos.dropna(subset=["id_produto", "preco"]).drop_duplicates(subset=["id_produto"])
    produtos["id_produto"] = produtos["id_produto"].astype(int)
    produtos["nome_produto"] = produtos["nome_produto"].astype(str).str.strip()
    produtos["categoria"] = _clean_categorical(produtos["categoria"])
    produtos = produtos[["id_produto", "nome_produto", "categoria", "preco"]].reset_index(drop=True)

    # 3. Vendas e Itens (PDV + E-commerce)
    pdv = raw["vendas_pdv"].copy()
    pdv["id_venda"] = pd.to_numeric(pdv["id_venda"], errors="coerce")
    pdv["id_cliente"] = pd.to_numeric(pdv["id_cliente"], errors="coerce")
    pdv["id_produto"] = pd.to_numeric(pdv["id_produto"], errors="coerce")
    pdv["quantidade"] = pd.to_numeric(pdv["quantidade"], errors="coerce")
    pdv["preco_unitario"] = pdv["preco_unitario"].map(parse_brl_currency)
    pdv["valor_total"] = pdv["valor_total"].map(parse_brl_currency)
    pdv["data_venda"] = pd.to_datetime(pdv["data_venda"], format="%d/%m/%Y", errors="coerce")
    pdv = pdv.dropna(subset=["id_venda", "id_cliente", "id_produto", "quantidade", "preco_unitario", "data_venda"])
    pdv["canal_venda"] = "LOJA_FISICA"

    pdv_vendas = (
        pdv[["id_venda", "id_cliente", "data_venda", "valor_total", "canal_venda"]]
        .drop_duplicates(subset=["id_venda"])
    )
    pdv_itens = pdv[["id_venda", "id_produto", "quantidade", "preco_unitario"]].copy()

    ecom_vendas = raw["vendas_ecommerce_vendas"].copy()
    ecom_vendas["id_venda"] = pd.to_numeric(ecom_vendas["id_venda"], errors="coerce")
    ecom_vendas["id_cliente"] = pd.to_numeric(ecom_vendas["id_cliente"], errors="coerce")
    ecom_vendas["valor_total"] = ecom_vendas["valor_total"].map(parse_brl_currency)
    ecom_vendas["data_venda"] = pd.to_datetime(ecom_vendas["data_venda"], format="%Y-%m-%d", errors="coerce")
    ecom_vendas = ecom_vendas.dropna(subset=["id_venda", "id_cliente", "valor_total", "data_venda"])
    ecom_vendas["canal_venda"] = "E_COMMERCE"

    ecom_itens = raw["vendas_ecommerce_itens"].copy()
    ecom_itens["id_venda"] = pd.to_numeric(ecom_itens["id_venda"], errors="coerce")
    ecom_itens["id_produto"] = pd.to_numeric(ecom_itens["id_produto"], errors="coerce")
    ecom_itens["quantidade"] = pd.to_numeric(ecom_itens["quantidade"], errors="coerce")
    ecom_itens["preco_unitario"] = ecom_itens["preco_unitario"].map(parse_brl_currency)
    ecom_itens = ecom_itens.dropna(subset=["id_venda", "id_produto", "quantidade", "preco_unitario"])

    vendas = pd.concat([pdv_vendas, ecom_vendas], ignore_index=True).drop_duplicates(subset=["id_venda"])
    vendas["id_venda"] = vendas["id_venda"].astype(int)
    vendas["id_cliente"] = vendas["id_cliente"].astype(int)
    vendas = vendas[vendas["data_venda"].between(cutoff_date, ref_ts)]
    vendas = vendas[vendas["id_cliente"].isin(clientes["id_cliente"])]

    itens = pd.concat([pdv_itens, ecom_itens], ignore_index=True)
    itens["id_venda"] = itens["id_venda"].astype(int)
    itens["id_produto"] = itens["id_produto"].astype(int)
    itens["quantidade"] = itens["quantidade"].astype(int)
    itens = itens[
        itens["id_venda"].isin(vendas["id_venda"])
        & itens["id_produto"].isin(produtos["id_produto"])
        & (itens["quantidade"] > 0)
    ].reset_index(drop=True)

    # Reconciliar valor_total com soma dos itens válidos e garantir que toda venda tenha >= 1 item
    reconciled_totals = (
        itens.assign(subtotal=itens["quantidade"] * itens["preco_unitario"])
        .groupby("id_venda")["subtotal"]
        .sum()
        .round(2)
    )
    vendas = vendas[vendas["id_venda"].isin(reconciled_totals.index)].copy()
    vendas["valor_total"] = vendas["id_venda"].map(reconciled_totals)
    vendas["data_venda"] = vendas["data_venda"].dt.strftime("%Y-%m-%d")
    vendas = vendas[["id_venda", "id_cliente", "data_venda", "valor_total", "canal_venda"]].reset_index(drop=True)

    # 4. Avaliações (destilação léxica + cardinalidade 1:0..1 por venda)
    avaliacoes = raw["avaliacoes"].copy()
    avaliacoes["id_avaliacao"] = pd.to_numeric(avaliacoes["id_avaliacao"], errors="coerce")
    avaliacoes["id_venda"] = pd.to_numeric(avaliacoes["id_venda"], errors="coerce")
    avaliacoes = avaliacoes.dropna(subset=["id_avaliacao", "id_venda"])
    avaliacoes["id_avaliacao"] = avaliacoes["id_avaliacao"].astype(int)
    avaliacoes["id_venda"] = avaliacoes["id_venda"].astype(int)
    avaliacoes = (
        avaliacoes[avaliacoes["id_venda"].isin(vendas["id_venda"])]
        .drop_duplicates(subset=["id_avaliacao"])
        .drop_duplicates(subset=["id_venda"])
    )
    classified = avaliacoes["comentario"].map(classify_review)
    avaliacoes["sentimento"] = [c[0] for c in classified]
    avaliacoes["tema_reclamacao"] = [c[1] for c in classified]
    avaliacoes["resumo_texto"] = [c[2] for c in classified]
    avaliacoes = avaliacoes[
        ["id_avaliacao", "id_venda", "sentimento", "tema_reclamacao", "resumo_texto"]
    ].reset_index(drop=True)

    return {
        "clientes": clientes,
        "produtos": produtos,
        "vendas": vendas,
        "itens_venda": itens,
        "avaliacoes_clientes": avaliacoes,
    }


def export_processed_data(
    transformed: dict[str, pd.DataFrame],
    processed_dir: Path = PROCESSED_DIR,
) -> dict[str, Path]:
    """Exporta os 5 DataFrames tratados para CSV em data/processed/."""
    processed_dir.mkdir(parents=True, exist_ok=True)
    exported: dict[str, Path] = {}
    for table_name, df in transformed.items():
        path = processed_dir / f"{table_name}.csv"
        df.to_csv(path, index=False, encoding="utf-8")
        exported[table_name] = path
    return exported
```

- [ ] **Step 4: Rodar testes para verificar que passam**

Run: `.venv/bin/pytest tests/test_transform.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add etl/extract.py etl/transform.py tests/test_transform.py
git commit -m "feat: add extract and transform pipeline with LGPD and lexical classification"
```

---

### Task 4: PostgreSQL Schema & Intersectional Analytics SQL (`sql/schema.sql`, `sql/analytics_queries.sql`)

**Files:**
- Create: `tests/test_sql_contracts.py`
- Create: `sql/schema.sql`
- Create: `sql/analytics_queries.sql`

**Interfaces:**
- Consumes: nenhum
- Produces:
  - `sql/schema.sql` (DDL idempotente das 5 tabelas + 4 índices)
  - `sql/analytics_queries.sql` (5 queries interseccionais com `HAVING COUNT(DISTINCT c.id_cliente) >= 5`, contagem por tabela e `pg_database_size`)

- [ ] **Step 1: Escrever teste de contrato SQL em `tests/test_sql_contracts.py`**

```python
from pathlib import Path


def test_schema_sql_contains_all_tables_and_strategic_indices():
    schema = Path("sql/schema.sql").read_text(encoding="utf-8")
    for table in ("clientes", "produtos", "vendas", "itens_venda", "avaliacoes_clientes"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in schema
    for idx in (
        "idx_vendas_data_venda",
        "idx_vendas_canal_venda",
        "idx_clientes_regiao_faixa_renda",
        "idx_clientes_genero_faixa_etaria",
    ):
        assert idx in schema


def test_analytics_queries_enforce_lgpd_threshold_and_volumetry():
    sql = Path("sql/analytics_queries.sql").read_text(encoding="utf-8")
    assert sql.count("HAVING COUNT(DISTINCT c.id_cliente) >= 5") >= 5
    assert "pg_database_size(current_database())" in sql
```

- [ ] **Step 2: Rodar teste para confirmar falha**

Run: `.venv/bin/pytest tests/test_sql_contracts.py -v`
Expected: FAIL (`FileNotFoundError`)

- [ ] **Step 3: Criar `sql/schema.sql` e `sql/analytics_queries.sql`**

`sql/schema.sql`:
```sql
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
```

`sql/analytics_queries.sql`:
```sql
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
```

- [ ] **Step 4: Rodar testes para verificar que passam**

Run: `.venv/bin/pytest tests/test_sql_contracts.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add sql/schema.sql sql/analytics_queries.sql tests/test_sql_contracts.py
git commit -m "feat: add PostgreSQL relational schema and LGPD-compliant intersectional queries"
```

---

### Task 5: PostgreSQL Loader & Pipeline Orchestrator (`etl/load.py`, `etl/main.py`) + Integration Test

**Files:**
- Create: `tests/test_load_integration.py`
- Create: `etl/load.py`
- Create: `etl/main.py`

**Interfaces:**
- Consumes: `etl/extract.py`, `etl/transform.py` (Task 3), `sql/schema.sql`, `sql/analytics_queries.sql` (Task 4)
- Produces:
  - `get_conninfo() -> str` em `etl/load.py` (default `sslmode=require`)
  - `load_to_postgres(processed_dir: Path, schema_path: Path, conninfo: str | None = None) -> dict`
  - `run_pipeline(raw_dir: Path, processed_dir: Path, schema_path: Path, reference_date: date | None = None, conninfo: str | None = None) -> dict` em `etl/main.py`
  - CLI: `python -m etl.main`

- [ ] **Step 1: Escrever teste de integração em `tests/test_load_integration.py`**

```python
import os
from datetime import date
from pathlib import Path

import psycopg
import pytest

from etl.load import get_conninfo
from etl.main import run_pipeline
from etl.seed_raw_data import generate_raw_data


def _local_pg_available() -> bool:
    conninfo = os.getenv(
        "TEST_PG_CONNINFO",
        "host=localhost port=5432 dbname=prismavarejo user=prisma_user password=prisma_local_password sslmode=disable",
    )
    try:
        with psycopg.connect(conninfo, connect_timeout=2):
            return True
    except Exception:
        return False


def test_get_conninfo_defaults_to_sslmode_require(monkeypatch):
    monkeypatch.setenv("PGHOST", "db.example.com")
    monkeypatch.setenv("PGPORT", "5432")
    monkeypatch.setenv("PGDATABASE", "defaultdb")
    monkeypatch.setenv("PGUSER", "avnadmin")
    monkeypatch.setenv("PGPASSWORD", "secret")
    monkeypatch.delenv("PGSSLMODE", raising=False)

    conninfo = get_conninfo()
    assert "sslmode=require" in conninfo


@pytest.mark.skipif(not _local_pg_available(), reason="PostgreSQL 16 local (docker-compose) não está rodando")
def test_end_to_end_pipeline_idempotency_and_analytics(tmp_path: Path):
    conninfo = os.getenv(
        "TEST_PG_CONNINFO",
        "host=localhost port=5432 dbname=prismavarejo user=prisma_user password=prisma_local_password sslmode=disable",
    )
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"
    ref_date = date(2026, 11, 26)

    generate_raw_data(
        output_dir=raw_dir,
        seed=42,
        reference_date=ref_date,
        num_clientes=600,
        num_produtos=40,
        num_vendas_pdv=800,
        num_vendas_ecommerce=800,
        num_avaliacoes=400,
    )

    summary_1 = run_pipeline(
        raw_dir=raw_dir,
        processed_dir=processed_dir,
        schema_path=Path("sql/schema.sql"),
        reference_date=ref_date,
        conninfo=conninfo,
    )
    summary_2 = run_pipeline(
        raw_dir=raw_dir,
        processed_dir=processed_dir,
        schema_path=Path("sql/schema.sql"),
        reference_date=ref_date,
        conninfo=conninfo,
    )

    # Idempotência: contagens idênticas em 2 execuções seguidas
    assert summary_1["counts"] == summary_2["counts"]
    assert all(v > 0 for v in summary_1["counts"].values())
    assert summary_1["db_size_mb"] < 1024.0

    # Validar execução de todas as 7 queries de sql/analytics_queries.sql
    sql_text = Path("sql/analytics_queries.sql").read_text(encoding="utf-8")
    statements = [s.strip() for s in sql_text.split(";") if s.strip()]
    assert len(statements) == 7

    with psycopg.connect(conninfo) as conn:
        with conn.cursor() as cur:
            for idx, stmt in enumerate(statements, start=1):
                cur.execute(stmt)
                rows = cur.fetchall()
                assert len(rows) > 0, f"Query {idx} retornou vazio"
                if idx <= 5:
                    # Coluna 2 (índice 2) em todas as 5 métricas é clientes_unicos >= 5
                    assert all(row[2] >= 5 for row in rows)
```

- [ ] **Step 2: Rodar teste para confirmar falha**

Run: `.venv/bin/pytest tests/test_load_integration.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'etl.load'`)

- [ ] **Step 3: Implementar `etl/load.py` e `etl/main.py`**

`etl/load.py`:
```python
"""Camada de carga transacional e idempotente no PostgreSQL 16 (psycopg v3 COPY)."""

from __future__ import annotations

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

SCHEMA_PATH = Path("sql/schema.sql")
PROCESSED_DIR = Path("data/processed")

TABLE_LOAD_ORDER: list[tuple[str, str]] = [
    ("clientes", "id_cliente, idade, faixa_etaria, genero, regiao, faixa_renda"),
    ("produtos", "id_produto, nome_produto, categoria, preco"),
    ("vendas", "id_venda, id_cliente, data_venda, valor_total, canal_venda"),
    ("itens_venda", "id_venda, id_produto, quantidade, preco_unitario"),
    ("avaliacoes_clientes", "id_avaliacao, id_venda, sentimento, tema_reclamacao, resumo_texto"),
]


def get_conninfo() -> str:
    """Monta string de conexão PostgreSQL com sslmode=require como padrão obrigatório."""
    load_dotenv()
    host = os.environ["PGHOST"]
    port = os.getenv("PGPORT", "5432")
    dbname = os.environ["PGDATABASE"]
    user = os.environ["PGUSER"]
    password = os.environ["PGPASSWORD"]
    sslmode = os.getenv("PGSSLMODE", "require")
    return f"host={host} port={port} dbname={dbname} user={user} password={password} sslmode={sslmode}"


def load_to_postgres(
    processed_dir: Path = PROCESSED_DIR,
    schema_path: Path = SCHEMA_PATH,
    conninfo: str | None = None,
) -> dict:
    """Aplica schema.sql e carrega os CSVs tratados em transação única idempotente."""
    dsn = conninfo or get_conninfo()
    schema_sql = schema_path.read_text(encoding="utf-8")

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
            cur.execute(
                "TRUNCATE TABLE avaliacoes_clientes, itens_venda, vendas, produtos, clientes "
                "RESTART IDENTITY CASCADE;"
            )
            for table, columns in TABLE_LOAD_ORDER:
                csv_path = processed_dir / f"{table}.csv"
                copy_sql = f"COPY {table} ({columns}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE)"
                with csv_path.open("r", encoding="utf-8") as f:
                    with cur.copy(copy_sql) as copy:
                        while chunk := f.read(65536):
                            copy.write(chunk)

            counts: dict[str, int] = {}
            for table, _ in TABLE_LOAD_ORDER:
                cur.execute(f"SELECT COUNT(*) FROM {table};")
                counts[table] = int(cur.fetchone()[0])

            cur.execute(
                "SELECT pg_size_pretty(pg_database_size(current_database())), "
                "ROUND(pg_database_size(current_database())::NUMERIC / (1024 * 1024), 2);"
            )
            size_pretty, size_mb = cur.fetchone()
        conn.commit()

    return {
        "counts": counts,
        "db_size_pretty": str(size_pretty),
        "db_size_mb": float(size_mb),
        "pct_limit_1gb": round(float(size_mb) / 1024.0 * 100.0, 4),
    }
```

`etl/main.py`:
```python
"""Orquestrador principal do pipeline ETL PrismaVarejo."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from etl.extract import RAW_DIR, extract_raw_data
from etl.load import SCHEMA_PATH, load_to_postgres
from etl.transform import PROCESSED_DIR, export_processed_data, transform_all


def run_pipeline(
    raw_dir: Path = RAW_DIR,
    processed_dir: Path = PROCESSED_DIR,
    schema_path: Path = SCHEMA_PATH,
    reference_date: date | None = None,
    conninfo: str | None = None,
) -> dict:
    """Executa Extract -> Transform -> Export CSV -> Load PostgreSQL."""
    raw = extract_raw_data(raw_dir)
    transformed = transform_all(raw, reference_date=reference_date)
    export_processed_data(transformed, processed_dir)
    return load_to_postgres(processed_dir=processed_dir, schema_path=schema_path, conninfo=conninfo)


def main() -> None:
    summary = run_pipeline()
    print("Pipeline PrismaVarejo concluído com sucesso!")
    for table, count in summary["counts"].items():
        print(f"  - {table}: {count:,} registros")
    print(
        f"Volumetria do banco: {summary['db_size_pretty']} "
        f"({summary['db_size_mb']} MB — {summary['pct_limit_1gb']}% do limite de 1 GB)"
    )


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Subir PostgreSQL 16 local via Docker Compose e rodar testes de integração**

Run:
```bash
docker compose up -d --wait && .venv/bin/pytest tests/test_load_integration.py -v
```
Expected: 2 passed (sem skip!)

- [ ] **Step 5: Commit**

```bash
git add etl/load.py etl/main.py tests/test_load_integration.py
git commit -m "feat: add idempotent psycopg COPY loader and pipeline orchestrator"
```

---

### Task 6: Infrastructure as Code (Terraform Aiven) & CI/CD (GitHub Actions)

**Files:**
- Create: `tests/test_infra_and_ci.py`
- Create: `infra/versions.tf`
- Create: `infra/variables.tf`
- Create: `infra/main.tf`
- Create: `infra/outputs.tf`
- Create: `.github/workflows/etl-pipeline.yml`

**Interfaces:**
- Consumes: CLI `python -m etl.seed_raw_data` (Task 2), `python -m etl.main` (Task 5)
- Produces: módulos Terraform Aiven PostgreSQL 16 e workflow GitHub Actions

- [ ] **Step 1: Escrever teste de contrato de Infra e CI/CD em `tests/test_infra_and_ci.py`**

```python
from pathlib import Path

import yaml


def test_terraform_files_exist_and_mark_secrets_sensitive():
    for filename in ("versions.tf", "variables.tf", "main.tf", "outputs.tf"):
        assert (Path("infra") / filename).exists()

    variables_tf = Path("infra/variables.tf").read_text(encoding="utf-8")
    assert 'variable "aiven_api_token"' in variables_tf
    assert "sensitive   = true" in variables_tf or "sensitive = true" in variables_tf

    outputs_tf = Path("infra/outputs.tf").read_text(encoding="utf-8")
    assert 'output "pg_password"' in outputs_tf
    assert 'output "service_uri"' in outputs_tf
    assert outputs_tf.count("sensitive") >= 2

    main_tf = Path("infra/main.tf").read_text(encoding="utf-8")
    assert 'resource "aiven_pg"' in main_tf
    assert "pg_version" in main_tf


def test_github_workflow_is_valid_yaml_and_uses_secrets_with_ssl():
    workflow_path = Path(".github/workflows/etl-pipeline.yml")
    content = workflow_path.read_text(encoding="utf-8")
    parsed = yaml.safe_load(content)
    assert "jobs" in parsed
    assert "secrets.PGHOST" in content
    assert "secrets.PGPASSWORD" in content
    assert "PGSSLMODE: require" in content
```

- [ ] **Step 2: Rodar teste para confirmar falha**

Run: `.venv/bin/pytest tests/test_infra_and_ci.py -v`
Expected: FAIL (`AssertionError`)

- [ ] **Step 3: Criar `infra/*.tf` e `.github/workflows/etl-pipeline.yml`**

`infra/versions.tf`:
```hcl
terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aiven = {
      source  = "aiven/aiven"
      version = "~> 4.0"
    }
  }
}
```

`infra/variables.tf`:
```hcl
variable "aiven_api_token" {
  description = "Token de API da conta Aiven (injetar via TF_VAR_aiven_api_token ou terraform.tfvars)."
  type        = string
  sensitive   = true
}

variable "aiven_project_name" {
  description = "Nome do projeto na Aiven onde o serviço PostgreSQL será provisionado."
  type        = string
}

variable "cloud_name" {
  description = "Região/nuvem da Aiven compatível com o plano selecionado."
  type        = string
  default     = "do-nyc"
}

variable "service_name" {
  description = "Nome do serviço PostgreSQL na Aiven."
  type        = string
  default     = "prismavarejo-pg"
}

variable "pg_plan" {
  description = "Plano do serviço PostgreSQL na Aiven (Free Tier)."
  type        = string
  default     = "free-1-5gb"
}

variable "pg_version" {
  description = "Versão principal do PostgreSQL."
  type        = string
  default     = "16"
}
```

`infra/main.tf`:
```hcl
provider "aiven" {
  api_token = var.aiven_api_token
}

resource "aiven_pg" "prismavarejo" {
  project      = var.aiven_project_name
  cloud_name   = var.cloud_name
  plan         = var.pg_plan
  service_name = var.service_name

  pg_user_config {
    pg_version = var.pg_version

    public_access {
      pg = true
    }
  }
}
```

`infra/outputs.tf`:
```hcl
output "pg_host" {
  description = "Hostname do PostgreSQL na Aiven."
  value       = aiven_pg.prismavarejo.service_host
}

output "pg_port" {
  description = "Porta do PostgreSQL na Aiven."
  value       = aiven_pg.prismavarejo.service_port
}

output "pg_user" {
  description = "Usuário padrão do PostgreSQL na Aiven."
  value       = aiven_pg.prismavarejo.service_username
}

output "pg_dbname" {
  description = "Nome do banco de dados padrão."
  value       = aiven_pg.prismavarejo.pg[0].dbname
}

output "pg_password" {
  description = "Senha do PostgreSQL na Aiven."
  value       = aiven_pg.prismavarejo.service_password
  sensitive   = true
}

output "service_uri" {
  description = "URI completa de conexão PostgreSQL."
  value       = aiven_pg.prismavarejo.service_uri
  sensitive   = true
}
```

`.github/workflows/etl-pipeline.yml`:
```yaml
name: PrismaVarejo ETL Pipeline

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]
  schedule:
    - cron: "0 6 * * 1"
  workflow_dispatch:

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Install dependencies
        run: pip install -r requirements.txt
      - name: Run unit tests
        run: pytest -v -k "not integration"

  run-etl:
    needs: test
    if: github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'
    runs-on: ubuntu-latest
    env:
      PGHOST: ${{ secrets.PGHOST }}
      PGPORT: ${{ secrets.PGPORT }}
      PGDATABASE: ${{ secrets.PGDATABASE }}
      PGUSER: ${{ secrets.PGUSER }}
      PGPASSWORD: ${{ secrets.PGPASSWORD }}
      PGSSLMODE: require
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - name: Install dependencies
        run: pip install -r requirements.txt
      - name: Generate reproducible raw data
        run: python -m etl.seed_raw_data
      - name: Execute ETL pipeline to Aiven PostgreSQL
        run: python -m etl.main
```

- [ ] **Step 4: Rodar testes para verificar que passam**

Run: `.venv/bin/pytest tests/test_infra_and_ci.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add infra/ .github/workflows/etl-pipeline.yml tests/test_infra_and_ci.py
git commit -m "feat: add Aiven PostgreSQL 16 Terraform IaC and GitHub Actions ETL workflow"
```

---

### Task 7: Documentation (`README.md`) & End-to-End Verification

**Files:**
- Create: `README.md`

**Interfaces:**
- Consumes: todo o repositório (Tasks 1–6)
- Produces: documentação completa do PrismaVarejo e evidência real de carga + volumetria (< 1 GB) no PostgreSQL 16.

- [ ] **Step 1: Criar `README.md` completo com base na Parte 1 do PDF e guia local (Docker) + nuvem (Aiven)**

Incluir:
- Visão Geral e Objetivo Central
- Dados Utilizados e Variedade (tabela dos 5 arquivos + recorte de 24 meses + rastreabilidade)
- Tratamento de Dados, Tipagem e Otimização para o Limite de 1 GB (4 decisões técnicas)
- Conformidade Legal (LGPD — Lei nº 13.709/2018)
- Diagrama ER em Mermaid + estrutura das 5 tabelas e 4 índices
- Métricas Interseccionais Implementadas (`sql/analytics_queries.sql`)
- Infraestrutura como Código (`infra/`) e Segurança
- Guia de Execução (Opção 1: Local com Docker Compose; Opção 2: Nuvem Aiven via Terraform)

- [ ] **Step 2: Executar validação ponta a ponta completa (full dataset + pytest)**

Run:
```bash
.venv/bin/pytest -v && .venv/bin/python -m etl.seed_raw_data && PGHOST=localhost PGPORT=5432 PGDATABASE=prismavarejo PGUSER=prisma_user PGPASSWORD=prisma_local_password PGSSLMODE=disable .venv/bin/python -m etl.main
```
Expected: todos os testes passando (12 passed) + carga completa das 5 tabelas com volumetria real bem abaixo de 1 GB.

- [ ] **Step 3: Commit final**

```bash
git add README.md
git commit -m "docs: add complete PrismaVarejo documentation and execution guide"
```
