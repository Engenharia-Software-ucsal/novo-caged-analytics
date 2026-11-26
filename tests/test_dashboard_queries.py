from pathlib import Path

from dashboard.queries import fetch_dashboard_data, load_filter_options


def test_dashboard_queries_enforce_lgpd_having_threshold():
    source = Path("dashboard/queries.py").read_text(encoding="utf-8")
    assert source.count("HAVING COUNT(DISTINCT c.id_cliente) >= 5") >= 5


def test_dashboard_queries_integration_against_database():
    opts = load_filter_options()
    assert opts["min_date"] <= opts["max_date"]
    assert len(opts["regioes"]) > 0

    data = fetch_dashboard_data(
        start_date=opts["min_date"],
        end_date=opts["max_date"],
        regioes=opts["regioes"],
        generos=opts["generos"],
        faixas_renda=opts["faixas_renda"],
        canais=opts["canais"],
    )
    assert data["kpis"]["total_vendas"] > 0
    for key in (
        "genero_faixa_etaria",
        "regiao_faixa_renda",
        "genero_regiao",
        "faixa_etaria_canal",
        "renda_categoria",
    ):
        df = data[key]
        assert not df.empty
        assert (df["clientes_unicos"] >= 5).all()
    assert data["volumetry"]["tamanho_mb"] < 1024.0
