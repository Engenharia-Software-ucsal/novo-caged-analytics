"""Dashboard Dinâmico Interseccional — Novo CAGED (PDET/MTE | ODS 5 & ODS 18)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.queries import fetch_dashboard_data, fetch_drilldown_data, load_filter_options

st.set_page_config(
    page_title="Novo CAGED Analytics — ODS 5 & 18",
    page_icon="📊",
    layout="wide",
)

METRIC_OPTIONS: dict[str, tuple[str, str]] = {
    "Média Salarial (R$)": ("media_salarial", "R$"),
    "Mediana Salarial (R$)": ("mediana_salarial", "R$"),
    "Salário/Hora Médio (R$/h)": ("salario_hora_medio", "R$/h"),
    "Taxa de Rotatividade / Desligamento (%)": ("taxa_desligamento_pct", "%"),
    "Saldo Líquido (Admissões - Desligamentos)": ("saldo_liquido", "vagas"),
}


@st.cache_data(ttl=300)
def _cached_filters() -> dict:
    return load_filter_options()


@st.cache_data(ttl=120)
def _cached_data(anos, regioes, ufs, sexos, racas, faixas_etarias, escolaridades, macrossetores) -> dict:
    return fetch_dashboard_data(
        anos=list(anos),
        regioes=list(regioes),
        ufs=list(ufs),
        sexos=list(sexos),
        racas=list(racas),
        faixas_etarias=list(faixas_etarias),
        escolaridades=list(escolaridades),
        macrossetores=list(macrossetores),
    )


@st.cache_data(ttl=120)
def _cached_drilldown(
    level, anos, regioes, ufs, sexos, racas, faixas_etarias, selected_regiao, selected_uf, selected_setor
) -> pd.DataFrame:
    return fetch_drilldown_data(
        level=level,
        anos=list(anos),
        regioes=list(regioes),
        ufs=list(ufs),
        sexos=list(sexos),
        racas=list(racas),
        faixas_etarias=list(faixas_etarias),
        selected_regiao=selected_regiao,
        selected_uf=selected_uf,
        selected_setor=selected_setor,
    )


def _format_brl(value: float) -> str:
    return "R$ " + f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


st.title("Novo CAGED Analytics — GAP Salarial, Funil de Liderança & Turnover (ODS 5 & 18)")
st.caption(
    "Fonte pública oficial: PDET / Ministério do Trabalho e Emprego (`ftp.mtps.gov.br/pdet/microdados/NOVO CAGED/`) · "
    "Star Schema no PostgreSQL 16 (Aiven Free Tier) · LGPD (`HAVING COUNT(*) >= 5`)"
)

opts = _cached_filters()

with st.sidebar:
    st.header("Filtros Dinâmicos Cruzados")
    anos = st.multiselect("Ano", opts["anos"], default=opts["anos"])
    regioes = st.multiselect("Região", opts["regioes"], default=opts["regioes"])
    available_ufs = [u for u in opts["ufs"] if not regioes or opts["uf_to_regiao"].get(u) in regioes]
    ufs = st.multiselect("Estado (UF)", available_ufs, default=available_ufs)
    sexos = st.multiselect("Sexo (ODS 5)", opts["sexos"], default=opts["sexos"])
    racas = st.multiselect("Raça/Cor (ODS 18)", opts["racas"], default=opts["racas"])
    faixas_etarias = st.multiselect("Faixa Etária", opts["faixas_etarias"], default=opts["faixas_etarias"])
    escolaridades = st.multiselect("Escolaridade", opts["escolaridades"], default=opts["escolaridades"])
    macrossetores = st.multiselect("Macrossetor (CNAE)", opts["macrossetores"], default=opts["macrossetores"])

    st.divider()
    st.header("Seletor Dinâmico de Métrica")
    selected_metric_label = st.radio(
        "Métrica exibida nos gráficos:",
        options=list(METRIC_OPTIONS.keys()),
        index=0,
    )
    metric_col, metric_unit = METRIC_OPTIONS[selected_metric_label]

    st.divider()
    st.info("LGPD ativa: microdados não identificados e supressão automática de grupos com menos de 5 registros.")

data = _cached_data(
    tuple(anos),
    tuple(regioes),
    tuple(ufs),
    tuple(sexos),
    tuple(racas),
    tuple(faixas_etarias),
    tuple(escolaridades),
    tuple(macrossetores),
)
kpis = data["kpis"]
vol = data["volumetry"]
gr_df = data["genero_raca"]

# Cálculo do GAP Salarial Interseccional: Mulheres Negras (Preta/Parda) vs. Homens Brancos
gap_text = "N/D"
if not gr_df.empty:
    ref_row = gr_df[(gr_df["sexo"] == "MASCULINO") & (gr_df["raca_cor"] == "BRANCA")]
    mn_rows = gr_df[(gr_df["sexo"] == "FEMININO") & (gr_df["raca_cor"].isin(["PRETA", "PARDA"]))]
    if not ref_row.empty and not mn_rows.empty:
        ref_sal = float(ref_row["media_salarial"].iloc[0])
        mn_sal = float(
            (mn_rows["media_salarial"] * mn_rows["total_movimentacoes"]).sum()
            / mn_rows["total_movimentacoes"].sum()
        )
        if ref_sal > 0:
            gap_pct = (mn_sal - ref_sal) / ref_sal * 100.0
            gap_text = f"{gap_pct:+.1f}%"

c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Movimentações", f"{kpis['total_movimentacoes']:,}".replace(",", "."))
c2.metric("Saldo Líquido", f"{kpis['saldo_liquido']:+,}".replace(",", "."))
c3.metric("Média Salarial", _format_brl(kpis["media_salarial"]))
c4.metric("Mediana Salarial", _format_brl(kpis["mediana_salarial"]))
c5.metric("Salário/Hora Médio", f"{_format_brl(kpis['salario_hora_medio'])}/h")
c6.metric("GAP Mulheres Negras vs. Homens Brancos", gap_text, f"Banco: {vol['tamanho_mb']} MB")

tab_ods, tab_funil, tab_turn, tab_drill, tab_gov = st.tabs(
    [
        "ODS 5 & 18 — GAP Salarial",
        "Funil de Liderança (CBO)",
        "Turnover Setorial (CNAE)",
        "Drill-Down Interativo",
        "Governança LGPD & Volumetria",
    ]
)

with tab_ods:
    st.subheader(f"Cruzamento Interseccional Gênero × Raça/Cor — {selected_metric_label}")
    col_a, col_b = st.columns(2)
    with col_a:
        fig_gr = px.bar(
            gr_df,
            x="raca_cor",
            y=metric_col,
            color="sexo",
            barmode="group",
            hover_data=["total_movimentacoes", "media_salarial", "mediana_salarial", "salario_hora_medio", "taxa_desligamento_pct"],
            labels={"raca_cor": "Raça/Cor (ODS 18)", metric_col: selected_metric_label, "sexo": "Sexo (ODS 5)"},
        )
        st.plotly_chart(fig_gr, width="stretch")

    with col_b:
        st.markdown("**Faixa Etária × Sexo**")
        fig_age = px.bar(
            data["faixa_etaria_intersec"],
            x="faixa_etaria",
            y=metric_col,
            color="sexo",
            barmode="group",
            hover_data=["total_movimentacoes", "media_salarial", "mediana_salarial", "salario_hora_medio"],
            labels={"faixa_etaria": "Faixa Etária", metric_col: selected_metric_label, "sexo": "Sexo"},
        )
        st.plotly_chart(fig_age, width="stretch")

    st.subheader(f"Retorno Educacional: Escolaridade × Gênero × Raça/Cor — {selected_metric_label}")
    esc_df = data["escolaridade_intersec"].copy()
    if not esc_df.empty:
        esc_df["grupo"] = esc_df["sexo"] + " / " + esc_df["raca_cor"]
        fig_esc = px.density_heatmap(
            esc_df,
            x="escolaridade",
            y="grupo",
            z=metric_col,
            histfunc="avg",
            text_auto=".2f",
            labels={"escolaridade": "Escolaridade", "grupo": "Gênero / Raça", metric_col: selected_metric_label},
        )
        st.plotly_chart(fig_esc, width="stretch")

with tab_funil:
    st.subheader("Funil de Liderança Corporativa (CBO 2002) — Participação por Gênero × Raça/Cor")
    funil_df = data["funil_lideranca"].copy()
    if not funil_df.empty:
        nivel_order = ["DIRETORIA", "GERENCIA", "ESPECIALISTA", "TECNICO", "OPERACIONAL"]
        funil_df["grupo"] = funil_df["sexo"] + " / " + funil_df["raca_cor"]
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            fig_f1 = px.bar(
                funil_df,
                x="nivel_hierarquico",
                y="participacao_nivel_pct",
                color="grupo",
                barmode="stack",
                category_orders={"nivel_hierarquico": nivel_order},
                hover_data=["total_movimentacoes", "media_salarial", "salario_hora_medio"],
                labels={
                    "nivel_hierarquico": "Nível Hierárquico (CBO)",
                    "participacao_nivel_pct": "Participação (%)",
                    "grupo": "Gênero / Raça",
                },
            )
            st.plotly_chart(fig_f1, width="stretch")
        with col_f2:
            fig_f2 = px.bar(
                funil_df,
                x="nivel_hierarquico",
                y=metric_col,
                color="sexo",
                barmode="group",
                category_orders={"nivel_hierarquico": nivel_order},
                hover_data=["raca_cor", "total_movimentacoes", "media_salarial", "salario_hora_medio"],
                labels={
                    "nivel_hierarquico": "Nível Hierárquico (CBO)",
                    metric_col: selected_metric_label,
                    "sexo": "Sexo",
                },
            )
            st.plotly_chart(fig_f2, width="stretch")

with tab_turn:
    st.subheader(f"Dinâmica de Emprego Formal e Turnover por Setor Econômico (CNAE) — {selected_metric_label}")
    turn_df = data["turnover_setor"]
    if not turn_df.empty:
        col_t1, col_t2 = st.columns(2)
        with col_t1:
            macro_df = (
                turn_df.groupby(["ano", "macrossetor"], as_index=False)
                .agg(
                    admissoes=("admissoes", "sum"),
                    desligamentos=("desligamentos", "sum"),
                    saldo_liquido=("saldo_liquido", "sum"),
                )
            )
            macro_df["ano_str"] = macro_df["ano"].astype(str)
            fig_t1 = px.bar(
                macro_df,
                x="macrossetor",
                y="saldo_liquido",
                color="ano_str",
                barmode="group",
                hover_data=["admissoes", "desligamentos"],
                labels={"macrossetor": "Macrossetor CNAE", "saldo_liquido": "Saldo Líquido", "ano_str": "Ano"},
            )
            st.plotly_chart(fig_t1, width="stretch")
        with col_t2:
            top_sec = (
                turn_df.groupby("nome_secao", as_index=False)
                .agg(
                    total_movimentacoes=("total_movimentacoes", "sum"),
                    media_salarial=("media_salarial", "mean"),
                    mediana_salarial=("mediana_salarial", "mean"),
                    salario_hora_medio=("salario_hora_medio", "mean"),
                    taxa_desligamento_pct=("taxa_desligamento_pct", "mean"),
                    saldo_liquido=("saldo_liquido", "sum"),
                )
                .nlargest(12, "total_movimentacoes")
            )
            fig_t2 = px.bar(
                top_sec.sort_values(metric_col),
                x=metric_col,
                y="nome_secao",
                orientation="h",
                hover_data=["total_movimentacoes", "saldo_liquido", "taxa_desligamento_pct"],
                labels={metric_col: selected_metric_label, "nome_secao": "Seção CNAE"},
            )
            st.plotly_chart(fig_t2, width="stretch")

with tab_drill:
    st.subheader("Drill-Down Hierárquico: Região → Estado (UF) → Setor (CNAE) → Ocupação (CBO)")
    d1, d2, d3, d4 = st.columns(4)
    drill_level = d1.selectbox("Nível de Visualização", ["Região", "Estado (UF)", "Setor (CNAE)", "Ocupação (CBO)"])
    sel_regiao = d2.selectbox("Aprofundar Região", ["Todas"] + opts["regioes"])
    uf_pool = [u for u in opts["ufs"] if sel_regiao == "Todas" or opts["uf_to_regiao"].get(u) == sel_regiao]
    sel_uf = d3.selectbox("Aprofundar Estado (UF)", ["Todos"] + uf_pool)
    setor_pool = sorted(data["turnover_setor"]["nome_secao"].unique().tolist()) if not data["turnover_setor"].empty else []
    sel_setor = d4.selectbox("Aprofundar Setor (CNAE)", ["Todos"] + setor_pool)

    drill_df = _cached_drilldown(
        level=drill_level,
        anos=tuple(anos),
        regioes=tuple(regioes),
        ufs=tuple(ufs),
        sexos=tuple(sexos),
        racas=tuple(racas),
        faixas_etarias=tuple(faixas_etarias),
        selected_regiao=None if sel_regiao == "Todas" else sel_regiao,
        selected_uf=None if sel_uf == "Todos" else sel_uf,
        selected_setor=None if sel_setor == "Todos" else sel_setor,
    )
    if not drill_df.empty:
        fig_drill = px.bar(
            drill_df.sort_values(metric_col),
            x=metric_col,
            y="segmento",
            orientation="h",
            hover_data=["total_movimentacoes", "admissoes", "desligamentos", "saldo_liquido", "media_salarial", "mediana_salarial", "salario_hora_medio"],
            labels={metric_col: selected_metric_label, "segmento": drill_level},
        )
        st.plotly_chart(fig_drill, width="stretch")
        st.dataframe(drill_df, width="stretch", hide_index=True)
    else:
        st.warning("Nenhum segmento com 5 ou mais registros para a combinação selecionada (proteção LGPD).")

with tab_gov:
    g1, g2 = st.columns(2)
    with g1:
        st.subheader("Contagem de Registros — Star Schema (6 Tabelas)")
        st.dataframe(data["table_counts"], width="stretch", hide_index=True)
    with g2:
        st.subheader("Monitoramento do Limite de 1 GB (Aiven Free Tier)")
        st.progress(min(vol["pct_1gb"] / 100.0, 1.0), text=f"{vol['tamanho_mb']} MB / 1024 MB ({vol['pct_1gb']}%)")
        st.markdown(
            "- **Base 100% pública governamental:** Microdados não identificados do Novo CAGED (`ftp.mtps.gov.br`).\n"
            "- **Minimização LGPD:** sem CPF, PIS ou nome; descarte de colunas irrelevantes no chunking.\n"
            "- **Anti-reidentificação:** `HAVING COUNT(*) >= 5` em todas as consultas interseccionais.\n"
            "- **Regras de Negócio:** `salario_hora = salario_mensal / (horas_contratuais * 4.33)` e classificação de liderança via CBO 2002.\n"
            "- **Criptografia em trânsito:** conexão obrigatória via `sslmode=require`."
        )
