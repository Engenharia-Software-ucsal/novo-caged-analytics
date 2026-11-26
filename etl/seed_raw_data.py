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
