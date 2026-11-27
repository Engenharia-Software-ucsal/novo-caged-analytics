import csv
import json
from datetime import date
from pathlib import Path

from etl.seed_raw_data import ARCHIVE_PATH, generate_raw_data, generate_raw_data_from_olist


def test_generate_raw_data_from_olist_when_archive_present(tmp_path: Path):
    if not ARCHIVE_PATH.exists():
        return

    outputs = generate_raw_data_from_olist(
        archive_path=ARCHIVE_PATH,
        output_dir=tmp_path,
        seed=42,
        max_orders=300,
    )
    assert set(outputs.keys()) == {"clientes", "produtos", "vendas_pdv", "vendas_ecommerce", "avaliacoes"}
    for path in outputs.values():
        assert path.exists() and path.stat().st_size > 0

    with outputs["clientes"].open("r", encoding="utf-8") as f:
        clientes_rows = list(csv.DictReader(f, delimiter=";"))
    assert len(clientes_rows) > 0
    assert set(r["regiao"] for r in clientes_rows).intersection({"Sudeste", "Sul", "Nordeste", "Centro-Oeste", "Norte"})

    with outputs["produtos"].open("r", encoding="utf-8") as f:
        produtos_rows = list(csv.DictReader(f, delimiter=";"))
    assert len(produtos_rows) > 0
    assert all(r["preco"].startswith("R$ ") for r in produtos_rows)

    ecom_orders = json.loads(outputs["vendas_ecommerce"].read_text(encoding="utf-8"))
    assert len(ecom_orders) > 0
    assert ecom_orders[0]["data_venda"].startswith("201")

    review_lines = outputs["avaliacoes"].read_text(encoding="utf-8").splitlines()
    assert len(review_lines) > 0
    assert all(len(line.split("|", 2)) == 3 for line in review_lines)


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
