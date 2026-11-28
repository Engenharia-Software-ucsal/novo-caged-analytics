import csv
import json
from pathlib import Path

from etl.seed_raw_data import generate_sample_raw_caged


def test_generate_sample_raw_caged_creates_three_big_data_varieties(tmp_path: Path):
    outputs = generate_sample_raw_caged(output_dir=tmp_path, seed=42, num_rows=300)

    assert set(outputs.keys()) == {"movimentacoes", "metadados", "cbo_descricoes", "leia_me"}
    for path in outputs.values():
        assert path.exists() and path.stat().st_size > 0

    # Estruturado: CSV ';' no layout oficial Novo CAGED
    with outputs["movimentacoes"].open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 300
    assert {"competênciamov", "uf", "seção", "sexo", "raçacor", "salário", "horascontratuais"}.issubset(
        rows[0].keys()
    )

    # Semiestruturado: JSON de metadados oficiais
    meta = json.loads(outputs["metadados"].read_text(encoding="utf-8"))
    assert "uf" in meta and "secao" in meta and "raca_cor" in meta

    # Não estruturado: TXT de descrições CBO 2002
    cbo_lines = outputs["cbo_descricoes"].read_text(encoding="utf-8").splitlines()
    assert len(cbo_lines) >= 10
    assert all("|" in line for line in cbo_lines)


def test_generate_sample_raw_caged_is_deterministic(tmp_path: Path):
    out_a = generate_sample_raw_caged(tmp_path / "a", seed=42, num_rows=100)
    out_b = generate_sample_raw_caged(tmp_path / "b", seed=42, num_rows=100)
    for key in out_a:
        assert out_a[key].read_text(encoding="utf-8") == out_b[key].read_text(encoding="utf-8")
