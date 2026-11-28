"""Orquestrador principal do pipeline ETL Novo CAGED (PDET/MTE — ODS 5 & 18)."""

from __future__ import annotations

from pathlib import Path

from etl.extract import RAW_DIR, extract_raw_data
from etl.load import SCHEMA_PATH, load_to_postgres
from etl.transform import PROCESSED_DIR, export_processed_data, transform_all


def run_pipeline(
    raw_dir: Path = RAW_DIR,
    processed_dir: Path = PROCESSED_DIR,
    schema_path: Path = SCHEMA_PATH,
    conninfo: str | None = None,
) -> dict:
    """Executa Extract -> Transform (Star Schema) -> Export CSV -> Load PostgreSQL."""
    raw = extract_raw_data(raw_dir)
    transformed = transform_all(raw)
    export_processed_data(transformed, processed_dir)
    return load_to_postgres(processed_dir=processed_dir, schema_path=schema_path, conninfo=conninfo)


def main() -> None:
    summary = run_pipeline()
    print("Pipeline Novo CAGED (ODS 5 & 18) concluído com sucesso!")
    for table, count in summary["counts"].items():
        print(f"  - {table}: {count:,} registros")
    print(
        f"Volumetria do banco: {summary['db_size_pretty']} "
        f"({summary['db_size_mb']} MB — {summary['pct_limit_1gb']}% do limite de 1 GB)"
    )


if __name__ == "__main__":
    main()
