from pathlib import Path

from dashboard.queries import fetch_dashboard_data, fetch_drilldown_data, load_filter_options


def test_dashboard_queries_enforce_lgpd_having_threshold():
    source = Path("dashboard/queries.py").read_text(encoding="utf-8")
    assert source.count("HAVING COUNT(*) >= 5") >= 6


def test_dashboard_queries_integration_against_database():
    opts = load_filter_options()
    assert len(opts["anos"]) >= 2
    assert len(opts["regioes"]) >= 5
    assert {"MASCULINO", "FEMININO"}.issubset(set(opts["sexos"]))
    assert {"BRANCA", "PRETA", "PARDA"}.issubset(set(opts["racas"]))

    data = fetch_dashboard_data(
        anos=opts["anos"],
        regioes=opts["regioes"],
        ufs=opts["ufs"],
        sexos=opts["sexos"],
        racas=opts["racas"],
        faixas_etarias=opts["faixas_etarias"],
        escolaridades=opts["escolaridades"],
        macrossetores=opts["macrossetores"],
    )
    assert data["kpis"]["total_movimentacoes"] > 0
    for key in (
        "genero_raca",
        "funil_lideranca",
        "turnover_setor",
        "regiao_uf",
        "escolaridade_intersec",
        "faixa_etaria_intersec",
    ):
        df = data[key]
        assert not df.empty
        assert (df["total_movimentacoes"] >= 5).all()

    drill = fetch_drilldown_data(
        level="Região",
        anos=opts["anos"],
        regioes=opts["regioes"],
        ufs=opts["ufs"],
        sexos=opts["sexos"],
        racas=opts["racas"],
        faixas_etarias=opts["faixas_etarias"],
    )
    assert not drill.empty
    assert (drill["total_movimentacoes"] >= 5).all()
    assert data["volumetry"]["tamanho_mb"] < 1024.0
