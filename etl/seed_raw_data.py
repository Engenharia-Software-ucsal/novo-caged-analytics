"""Gerador/preparador reprodutível de microdados brutos do PrismaVarejo (data/raw/).

Quando o dataset real da Olist (`archive.zip`) está presente na raiz do projeto,
os 5 arquivos brutos heterogêneos (CSV, JSON e TXT) são construídos diretamente a
partir dos microdados reais da Olist (clientes/UF→região, produtos/categorias/preços,
pedidos/datas/itens e avaliações reais em português), enriquecidos deterministicamente
com atributos demográficos inspirados no IBGE (`idade`, `genero`, `faixa_renda`) para
viabilizar as 5 métricas interseccionais do PrismaVarejo.

Quando `archive.zip` não está disponível (ex.: execução isolada em CI), utiliza o
gerador sintético determinístico como fallback.
"""

from __future__ import annotations

import csv
import json
import random
import re
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

RAW_DIR = Path("data/raw")
ARCHIVE_PATH = Path("archive.zip")

UF_TO_REGIAO: dict[str, str] = {
    "SP": "Sudeste",
    "RJ": "Sudeste",
    "MG": "Sudeste",
    "ES": "Sudeste",
    "RS": "Sul",
    "PR": "Sul",
    "SC": "Sul",
    "BA": "Nordeste",
    "PE": "Nordeste",
    "CE": "Nordeste",
    "MA": "Nordeste",
    "PB": "Nordeste",
    "PI": "Nordeste",
    "RN": "Nordeste",
    "AL": "Nordeste",
    "SE": "Nordeste",
    "DF": "Centro-Oeste",
    "GO": "Centro-Oeste",
    "MT": "Centro-Oeste",
    "MS": "Centro-Oeste",
    "PA": "Norte",
    "TO": "Norte",
    "RO": "Norte",
    "AM": "Norte",
    "AC": "Norte",
    "AP": "Norte",
    "RR": "Norte",
}

# Distribuição regional de faixa de renda inspirada na PNAD/IBGE
REGIAO_RENDA_WEIGHTS: dict[str, list[int]] = {
    "Sudeste": [22, 32, 24, 16, 4, 2],
    "Sul": [20, 34, 25, 15, 4, 2],
    "Centro-Oeste": [23, 31, 24, 16, 4, 2],
    "Nordeste": [38, 28, 16, 8, 7, 3],
    "Norte": [36, 30, 16, 8, 7, 3],
}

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
    return (
        f"{rng.randint(0, 999):03d}.{rng.randint(0, 999):03d}."
        f"{rng.randint(0, 999):03d}-{rng.randint(0, 99):02d}"
    )


def _sanitize_review_text(title: object, message: object) -> str:
    parts: list[str] = []
    for raw_part in (title, message):
        if raw_part is not None and not (isinstance(raw_part, float) and pd.isna(raw_part)):
            text = str(raw_part).strip()
            if text:
                parts.append(text)
    combined = " - ".join(parts)
    combined = combined.replace("|", " ")
    return re.sub(r"\s+", " ", combined).strip()


def generate_raw_data_from_olist(
    archive_path: Path = ARCHIVE_PATH,
    output_dir: Path = RAW_DIR,
    seed: int = 42,
    max_orders: int | None = None,
) -> dict[str, Path]:
    """Constrói os 5 arquivos brutos (CSV, JSON e TXT) a partir do dataset real Olist."""
    rng = random.Random(seed)
    output_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(archive_path) as zf:
        customers = pd.read_csv(zf.open("olist_customers_dataset.csv"), dtype=str)
        orders = pd.read_csv(zf.open("olist_orders_dataset.csv"), dtype=str)
        items = pd.read_csv(zf.open("olist_order_items_dataset.csv"))
        products = pd.read_csv(zf.open("olist_products_dataset.csv"), dtype=str)
        payments = pd.read_csv(zf.open("olist_order_payments_dataset.csv"))
        reviews = pd.read_csv(zf.open("olist_order_reviews_dataset.csv"), dtype=str)

    # Filtrar pedidos válidos com itens
    orders = orders[orders["order_status"] != "canceled"].copy()
    orders["purchase_dt"] = pd.to_datetime(orders["order_purchase_timestamp"], errors="coerce")
    orders = orders.dropna(subset=["purchase_dt"])

    items_grouped = (
        items.groupby(["order_id", "product_id"], as_index=False)
        .agg(quantidade=("order_item_id", "count"), preco_unitario=("price", "mean"))
    )
    items_grouped["preco_unitario"] = items_grouped["preco_unitario"].round(2)

    valid_order_ids = set(items_grouped["order_id"])
    orders = orders[orders["order_id"].isin(valid_order_ids)].sort_values(
        ["purchase_dt", "order_id"]
    )

    if max_orders is not None and max_orders < len(orders):
        # Mantém os pedidos mais recentes + pequena fatia antiga para exercitar o filtro de 24 meses
        old_slice = max(1, int(max_orders * 0.05))
        recent_slice = max_orders - old_slice
        orders = pd.concat([orders.head(old_slice), orders.tail(recent_slice)], ignore_index=True)
        orders = orders.drop_duplicates(subset=["order_id"]).sort_values(["purchase_dt", "order_id"])

    selected_order_ids = set(orders["order_id"])
    items_grouped = items_grouped[items_grouped["order_id"].isin(selected_order_ids)].copy()

    # Mapear pedidos -> customer_unique_id real
    order_customers = orders.merge(
        customers[["customer_id", "customer_unique_id", "customer_state"]],
        on="customer_id",
        how="inner",
    )

    # 1. clientes.csv (clientes únicos reais da Olist com região real via UF + enriquecimento IBGE)
    unique_customers = (
        order_customers[["customer_unique_id", "customer_state"]]
        .drop_duplicates(subset=["customer_unique_id"])
        .sort_values("customer_unique_id")
        .reset_index(drop=True)
    )
    customer_id_map: dict[str, int] = {
        uid: idx for idx, uid in enumerate(unique_customers["customer_unique_id"], start=1)
    }

    clientes_path = output_dir / "clientes.csv"
    with clientes_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["id_cliente", "cpf", "email", "idade", "genero", "regiao", "faixa_renda"])
        for row in unique_customers.itertuples(index=False):
            cid = customer_id_map[row.customer_unique_id]
            regiao_real = UF_TO_REGIAO.get(str(row.customer_state).strip().upper(), "")
            roll = rng.random()
            if roll < 0.005:
                idade = ""
            elif roll < 0.01:
                idade = str(rng.randint(10, 15))
            elif roll < 0.015:
                idade = str(rng.randint(111, 125))
            else:
                idade = str(rng.randint(18, 78))

            genero = rng.choices(GENEROS_RAW, weights=[30, 18, 22, 22, 5, 3], k=1)[0]
            renda_weights = REGIAO_RENDA_WEIGHTS.get(regiao_real, [28, 30, 20, 12, 7, 3])
            faixa_renda = rng.choices(FAIXAS_RENDA_RAW, weights=renda_weights, k=1)[0]
            writer.writerow(
                [
                    cid,
                    _random_cpf(rng),
                    f"cliente{cid}@olist.prisma.br",
                    idade,
                    genero,
                    regiao_real,
                    faixa_renda,
                ]
            )

    # 2. produtos.csv (catálogo real da Olist com categorias e preços medianos reais)
    product_prices = items_grouped.groupby("product_id")["preco_unitario"].median().round(2)
    used_product_ids = sorted(product_prices.index.tolist())
    product_id_map: dict[str, int] = {pid: idx for idx, pid in enumerate(used_product_ids, start=1)}

    products_indexed = products.drop_duplicates(subset=["product_id"]).set_index("product_id")
    produtos_path = output_dir / "produtos.csv"
    with produtos_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["id_produto", "nome_produto", "categoria", "preco"])
        for prod_hash in used_product_ids:
            pid = product_id_map[prod_hash]
            cat_raw = ""
            if prod_hash in products_indexed.index:
                val = products_indexed.at[prod_hash, "product_category_name"]
                if pd.notna(val):
                    cat_raw = str(val).strip()
            cat_label = cat_raw.replace("_", " ").title() if cat_raw else "Sem Categoria"
            nome_produto = f"{cat_label} ({prod_hash[:8]})"
            preco = float(product_prices.at[prod_hash])
            writer.writerow([pid, nome_produto, cat_raw, _format_brl(preco)])

    # Determinar canal determinístico a partir do método de pagamento principal real da Olist:
    # credit_card -> E_COMMERCE (JSON), boleto/debit_card/voucher -> LOJA_FISICA (CSV PDV)
    first_payment = (
        payments.sort_values(["order_id", "payment_sequential"])
        .drop_duplicates(subset=["order_id"])
        .set_index("order_id")["payment_type"]
        .to_dict()
    )

    # Agrupar itens por order_id para escrita rápida
    items_by_order: dict[str, list[tuple[int, int, float]]] = {}
    for row in items_grouped.itertuples(index=False):
        items_by_order.setdefault(row.order_id, []).append(
            (product_id_map[row.product_id], int(row.quantidade), float(row.preco_unitario))
        )

    order_id_map: dict[str, int] = {}
    vendas_pdv_path = output_dir / "vendas_pdv.csv"
    vendas_ecom_path = output_dir / "vendas_ecommerce.json"
    ecom_orders: list[dict] = []

    with vendas_pdv_path.open("w", encoding="utf-8", newline="") as f_pdv:
        writer = csv.writer(f_pdv, delimiter=";")
        writer.writerow(
            ["id_venda", "id_cliente", "data_venda", "id_produto", "quantidade", "preco_unitario", "valor_total"]
        )
        for vid, row in enumerate(order_customers.itertuples(index=False), start=1):
            order_hash = row.order_id
            order_items = items_by_order.get(order_hash)
            if not order_items:
                continue
            order_id_map[order_hash] = vid
            cid = customer_id_map[row.customer_unique_id]
            total = round(sum(qty * price for _, qty, price in order_items), 2)
            pay_type = first_payment.get(order_hash, "credit_card")

            if pay_type == "credit_card":
                ecom_orders.append(
                    {
                        "id_venda": vid,
                        "id_cliente": cid,
                        "data_venda": row.purchase_dt.strftime("%Y-%m-%d"),
                        "valor_total": _format_brl(total),
                        "itens": [
                            {
                                "id_produto": pid,
                                "quantidade": qty,
                                "preco_unitario": _format_brl(price),
                            }
                            for pid, qty, price in order_items
                        ],
                    }
                )
            else:
                sale_date_br = row.purchase_dt.strftime("%d/%m/%Y")
                total_brl = _format_brl(total)
                for pid, qty, price in order_items:
                    writer.writerow([vid, cid, sale_date_br, pid, qty, _format_brl(price), total_brl])

    vendas_ecom_path.write_text(
        json.dumps(ecom_orders, ensure_ascii=False),
        encoding="utf-8",
    )

    # 5. avaliacoes.txt (comentários reais em português da Olist)
    avaliacoes_path = output_dir / "avaliacoes.txt"
    reviews_valid = reviews[reviews["order_id"].isin(order_id_map)].copy()
    reviews_valid = reviews_valid.drop_duplicates(subset=["order_id"])
    lines: list[str] = []
    eval_idx = 0
    for row in reviews_valid.itertuples(index=False):
        comment = _sanitize_review_text(row.review_comment_title, row.review_comment_message)
        if not comment:
            continue
        eval_idx += 1
        vid = order_id_map[row.order_id]
        lines.append(f"{eval_idx}|{vid}|{comment}")

    avaliacoes_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    return {
        "clientes": clientes_path,
        "produtos": produtos_path,
        "vendas_pdv": vendas_pdv_path,
        "vendas_ecommerce": vendas_ecom_path,
        "avaliacoes": avaliacoes_path,
    }


def generate_raw_data(
    output_dir: Path = RAW_DIR,
    seed: int = 42,
    reference_date: date | None = None,
    num_clientes: int = 5000,
    num_produtos: int = 150,
    num_vendas_pdv: int = 12500,
    num_vendas_ecommerce: int = 12500,
    num_avaliacoes: int = 8000,
    archive_path: Path | None = None,
    max_orders: int | None = None,
) -> dict[str, Path]:
    """Gera os 5 arquivos brutos (CSV, JSON e TXT) em output_dir de forma determinística.

    Se `archive_path` for informado (e existir), carrega diretamente o dataset real Olist.
    Caso contrário, gera microdados sintéticos determinísticos (usado em testes unitários e CI).
    """
    if archive_path is not None and archive_path.exists():
        return generate_raw_data_from_olist(
            archive_path=archive_path,
            output_dir=output_dir,
            seed=seed,
            max_orders=max_orders,
        )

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
    if ARCHIVE_PATH.exists():
        outputs = generate_raw_data_from_olist(archive_path=ARCHIVE_PATH, output_dir=RAW_DIR)
        source_label = f"dataset real Olist ({ARCHIVE_PATH})"
    else:
        outputs = generate_raw_data(output_dir=RAW_DIR)
        source_label = "gerador sintético determinístico (fallback sem archive.zip)"
    print(f"Dados brutos gerados com sucesso em data/raw/ a partir de {source_label}:")
    for name, path in outputs.items():
        print(f"  - {name}: {path} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
