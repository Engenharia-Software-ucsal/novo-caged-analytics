from pathlib import Path

from etl.caged_source import SELECTED_CAGED_COLUMNS, sample_caged_txt_chunks


def test_sample_caged_txt_chunks_respects_max_rows_and_columns(tmp_path: Path):
    sample_txt = tmp_path / "CAGEDMOV_SAMPLE.txt"
    header = ";".join(SELECTED_CAGED_COLUMNS + ["município", "tipodedeficiência"])
    rows = [header]
    for i in range(50):
        rows.append(
            f"202609;3;35;G;1;142105;9;{25 + (i % 20)};44,00;1;3;20;4500,00;7;355030;0"
        )
    sample_txt.write_text("\n".join(rows) + "\n", encoding="utf-8")

    df = sample_caged_txt_chunks(sample_txt, max_rows=20, chunksize=15, seed=42)
    assert len(df) == 20
    assert list(df.columns) == SELECTED_CAGED_COLUMNS
    assert "tipodedeficiência" not in df.columns
    assert "município" not in df.columns
