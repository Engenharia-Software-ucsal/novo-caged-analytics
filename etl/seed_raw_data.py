"""Preparador de camada bruta Novo CAGED (`data/raw/`) com modo offline para testes/CI.

Em produção/execução normal (`python -m etl.seed_raw_data`), chama `fetch_caged_raw_dataset()`
para baixar os microdados oficiais do Novo CAGED diretamente de `ftp://ftp.mtps.gov.br/`.
Para testes unitários isolados e CI sem acesso FTP, fornece `generate_sample_raw_caged()`,
que cria uma amostra determinística no mesmo contrato oficial do Novo CAGED (CSV `;`, JSON e TXT).
"""

from __future__ import annotations

import csv
import json
import random
from pathlib import Path

from etl.caged_source import (
    DEFAULT_METADATA,
    IBGE_UF_SIGLAS,
    RAW_DIR,
    SELECTED_CAGED_COLUMNS,
    fetch_caged_raw_dataset,
)

SAMPLE_CBO_TITLES: list[tuple[str, str]] = [
    ("123105", "Diretor Administrativo"),
    ("123205", "Diretor de Recursos Humanos"),
    ("142105", "Gerente Administrativo"),
    ("142315", "Gerente de Marketing"),
    ("212405", "Analista de Desenvolvimento de Sistemas"),
    ("252105", "Administrador"),
    ("354125", "Assistente de Vendas"),
    ("411010", "Assistente Administrativo"),
    ("521110", "Vendedor de Comércio Varejista"),
    ("715210", "Pedreiro"),
]


def generate_sample_raw_caged(
    output_dir: Path = RAW_DIR,
    seed: int = 42,
    num_rows: int = 1200,
    competencias: tuple[str, ...] = ("202509", "202609"),
) -> dict[str, Path]:
    """Gera amostra determinística no layout oficial do Novo CAGED para testes unitários/CI."""
    rng = random.Random(seed)
    output_dir.mkdir(parents=True, exist_ok=True)

    metadata = {k: dict(v) for k, v in DEFAULT_METADATA.items()}
    metadata["uf"] = {
        code: {"sigla": sigla, "nome": nome, "codigo_regiao": cod_reg, "regiao": reg}
        for code, (sigla, nome, cod_reg, reg) in IBGE_UF_SIGLAS.items()
    }
    metadata["fonte"] = {
        "orgao": "PDET / Ministério do Trabalho e Emprego (MTE) — Amostra de Teste",
        "competencias": list(competencias),
    }

    metadados_path = output_dir / "metadados_caged.json"
    metadados_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

    cbo_path = output_dir / "cbo_descricoes.txt"
    cbo_path.write_text(
        "\n".join(f"{code}|{title}" for code, title in SAMPLE_CBO_TITLES) + "\n",
        encoding="utf-8",
    )

    readme_path = output_dir / "leia_me_caged.txt"
    readme_path.write_text(
        "Microdados não identificados do Novo CAGED (PDET/MTE) — competências mensais.\n",
        encoding="utf-8",
    )

    uf_codes = list(IBGE_UF_SIGLAS.keys())
    secoes = ["G", "C", "F", "I", "J", "M", "N", "Q", "H", "A"]
    racas = ["1", "2", "3", "4", "5", "6"]
    sexos = ["1", "3"]
    escolaridades = ["5", "7", "8", "9", "80"]
    portes = ["2", "4", "5", "7", "9", "10"]

    mov_path = output_dir / "caged_movimentacoes.csv"
    with mov_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(SELECTED_CAGED_COLUMNS)
        for i in range(num_rows):
            comp = competencias[i % len(competencias)]
            uf_code = rng.choice(uf_codes)
            _, _, cod_reg, _ = IBGE_UF_SIGLAS[uf_code]
            secao = rng.choice(secoes)
            saldo = rng.choices(["1", "-1"], weights=[53, 47], k=1)[0]
            tipo_mov = "20" if saldo == "1" else rng.choice(["31", "40", "90"])
            cbo_code, _ = rng.choice(SAMPLE_CBO_TITLES)
            esc = rng.choice(escolaridades)
            raca = rng.choices(racas, weights=[42, 12, 36, 3, 2, 5], k=1)[0]
            sexo = rng.choice(sexos)

            # Injetar ~2% de inconsistências reais (idade vazia/inválida, salário zerado) para validar limpeza
            roll = rng.random()
            if roll < 0.01:
                idade = ""
            elif roll < 0.015:
                idade = "999"
            else:
                idade = str(rng.randint(18, 65))

            horas = rng.choice(["44,00", "40,00", "36,00", "30,00"])
            if roll >= 0.015 and roll < 0.025:
                salario = "0,00"
            else:
                base = 1800.0
                if cbo_code.startswith("12"):
                    base = 11500.0
                elif cbo_code.startswith("14"):
                    base = 6500.0
                elif cbo_code.startswith("2"):
                    base = 4800.0
                if sexo == "3":
                    base *= 0.86
                if raca in ("2", "3", "5"):
                    base *= 0.84
                salario = f"{round(rng.uniform(base * 0.8, base * 1.25), 2):.2f}".replace(".", ",")

            porte = rng.choice(portes)
            writer.writerow(
                [comp, str(cod_reg), uf_code, secao, saldo, cbo_code, esc, idade, horas, raca, sexo, tipo_mov, salario, porte]
            )

    return {
        "movimentacoes": mov_path,
        "metadados": metadados_path,
        "cbo_descricoes": cbo_path,
        "leia_me": readme_path,
    }


def main() -> None:
    try:
        outputs = fetch_caged_raw_dataset()
        source = "FTP oficial Novo CAGED (ftp.mtps.gov.br)"
    except Exception as exc:
        print(f"Aviso: falha ao acessar FTP ({exc}); usando amostra offline determinística.")
        outputs = generate_sample_raw_caged()
        source = "amostra offline determinística no layout Novo CAGED"
    print(f"Camada bruta preparada em data/raw/ ({source}):")
    for name, path in outputs.items():
        print(f"  - {name}: {path} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
