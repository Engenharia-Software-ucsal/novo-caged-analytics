"""Dashboard interativo PrismaVarejo (Streamlit + Plotly conectado ao PostgreSQL Aiven)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import plotly.express as px
import streamlit as st

from dashboard.queries import fetch_dashboard_data, load_filter_options

st.set_page_config(
    page_title="PrismaVarejo — Análise Interseccional",
    page_icon="📊",
    layout="wide",
)


@st.cache_data(ttl=300)
def _cached_filters() -> dict:
    return load_filter_options()


@st.cache_data(ttl=120)
def _cached_data(start_date, end_date, regioes, generos, faixas_renda, canais) -> dict:
    return fetch_dashboard_data(
        start_date=start_date,
        end_date=end_date,
        regioes=list(regioes),
        generos=list(generos),
        faixas_renda=list(faixas_renda),
        canais=list(canais),
    )


def _format_brl(value: float) -> str:
    return "R$ " + f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


st.title("PrismaVarejo — Dashboard Interseccional Omnichannel")
st.caption(
    "Camada analítica em nuvem (PostgreSQL 16 — Aiven) · "
    "Conformidade LGPD (`HAVING COUNT(DISTINCT id_cliente) >= 5`, sem PII)"
)

opts = _cached_filters()

with st.sidebar:
    st.header("Filtros Analíticos")
    date_range = st.date_input(
        "Período (últimos 24 meses)",
        value=(opts["min_date"], opts["max_date"]),
        min_value=opts["min_date"],
        max_value=opts["max_date"],
    )
    start_date, end_date = (
        date_range if isinstance(date_range, tuple) and len(date_range) == 2 else (opts["min_date"], opts["max_date"])
    )
    regioes = st.multiselect("Região", opts["regioes"], default=opts["regioes"])
    generos = st.multiselect("Gênero", opts["generos"], default=opts["generos"])
    faixas_renda = st.multiselect("Faixa de Renda", opts["faixas_renda"], default=opts["faixas_renda"])
    canais = st.multiselect("Canal de Venda", opts["canais"], default=opts["canais"])
    st.divider()
    st.info("LGPD ativa: grupos com menos de 5 clientes únicos são suprimidos automaticamente.")

data = _cached_data(start_date, end_date, tuple(regioes), tuple(generos), tuple(faixas_renda), tuple(canais))
kpis = data["kpis"]
vol = data["volumetry"]

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Faturamento Total", _format_brl(kpis["faturamento_total"]))
c2.metric("Total de Vendas", f"{kpis['total_vendas']:,}".replace(",", "."))
c3.metric("Ticket Médio", _format_brl(kpis["ticket_medio"]))
c4.metric("Clientes Únicos", f"{kpis['clientes_unicos']:,}".replace(",", "."))
c5.metric("Uso do Banco (1 GB)", f"{vol['tamanho_mb']} MB", f"{vol['pct_1gb']}% do teto")

tab_inter, tab_reviews, tab_gov = st.tabs(
    ["Métricas Interseccionais (5)", "Avaliações (Texto Livre)", "Governança LGPD & Volumetria"]
)

with tab_inter:
    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("1. Gênero × Faixa Etária (Frequência Média de Compras)")
        fig1 = px.bar(
            data["genero_faixa_etaria"],
            x="faixa_etaria",
            y="frequencia_media_compras",
            color="genero",
            barmode="group",
            labels={"faixa_etaria": "Faixa Etária", "frequencia_media_compras": "Compras / Cliente", "genero": "Gênero"},
        )
        st.plotly_chart(fig1, width="stretch")

    with col_b:
        st.subheader("2. Região × Faixa de Renda (Faturamento e Ticket Médio)")
        fig2 = px.bar(
            data["regiao_faixa_renda"],
            x="regiao",
            y="faturamento_total",
            color="faixa_renda",
            hover_data=["ticket_medio", "clientes_unicos"],
            labels={"regiao": "Região", "faturamento_total": "Faturamento (R$)", "faixa_renda": "Faixa de Renda"},
        )
        st.plotly_chart(fig2, width="stretch")

    col_c, col_d = st.columns(2)
    with col_c:
        st.subheader("3. Gênero × Região (Volume de Vendas e Participação %)")
        fig3 = px.bar(
            data["genero_regiao"],
            x="regiao",
            y="volume_vendas",
            color="genero",
            hover_data=["participacao_regional_pct", "clientes_unicos"],
            labels={"regiao": "Região", "volume_vendas": "Volume de Vendas", "genero": "Gênero"},
        )
        st.plotly_chart(fig3, width="stretch")

    with col_d:
        st.subheader("4. Faixa Etária × Canal de Venda (Loja Física vs. E-commerce)")
        fig4 = px.bar(
            data["faixa_etaria_canal"],
            x="faixa_etaria",
            y="participacao_canal_pct",
            color="canal_venda",
            barmode="group",
            hover_data=["total_pedidos", "clientes_unicos"],
            labels={"faixa_etaria": "Faixa Etária", "participacao_canal_pct": "Participação (%)", "canal_venda": "Canal"},
        )
        st.plotly_chart(fig4, width="stretch")

    st.subheader("5. Faixa de Renda × Categoria de Produto (Top 15 Categorias por Faturamento)")
    rc_df = data["renda_categoria"]
    if not rc_df.empty:
        top_cats = (
            rc_df.groupby("categoria")["faturamento_categoria"]
            .sum()
            .nlargest(15)
            .index.tolist()
        )
        rc_df = rc_df[rc_df["categoria"].isin(top_cats)]
    fig5 = px.density_heatmap(
        rc_df,
        x="categoria",
        y="faixa_renda",
        z="faturamento_categoria",
        histfunc="sum",
        text_auto=".2s",
        labels={"categoria": "Categoria", "faixa_renda": "Faixa de Renda", "faturamento_categoria": "Faturamento (R$)"},
    )
    st.plotly_chart(fig5, width="stretch")

with tab_reviews:
    r1, r2 = st.columns(2)
    with r1:
        st.subheader("Distribuição de Sentimento")
        sent_df = data["reviews_agg"].groupby("sentimento", as_index=False)["total_avaliacoes"].sum()
        fig_sent = px.pie(sent_df, names="sentimento", values="total_avaliacoes", hole=0.45)
        st.plotly_chart(fig_sent, width="stretch")
    with r2:
        st.subheader("Temas de Reclamação / Elogio")
        tema_df = data["reviews_agg"].groupby(["tema_reclamacao", "sentimento"], as_index=False)["total_avaliacoes"].sum()
        fig_tema = px.bar(
            tema_df,
            x="tema_reclamacao",
            y="total_avaliacoes",
            color="sentimento",
            barmode="stack",
            labels={"tema_reclamacao": "Tema", "total_avaliacoes": "Avaliações", "sentimento": "Sentimento"},
        )
        st.plotly_chart(fig_tema, width="stretch")

    st.subheader("Amostra de Avaliações Destiladas (máx. 280 caracteres)")
    st.dataframe(data["reviews_sample"], width="stretch", hide_index=True)

with tab_gov:
    g1, g2 = st.columns(2)
    with g1:
        st.subheader("Contagem de Registros por Tabela")
        st.dataframe(data["table_counts"], width="stretch", hide_index=True)
    with g2:
        st.subheader("Monitoramento do Limite de 1 GB (Aiven Free Tier)")
        st.progress(min(vol["pct_1gb"] / 100.0, 1.0), text=f"{vol['tamanho_mb']} MB / 1024 MB ({vol['pct_1gb']}%)")
        st.markdown(
            "- **Minimização LGPD:** `cpf` e `email` descartados no ETL antes da persistência.\n"
            "- **Dados sensíveis:** nenhuma inferência de raça/etnia.\n"
            "- **Anti-reidentificação:** `HAVING COUNT(DISTINCT c.id_cliente) >= 5` em todas as 5 métricas.\n"
            "- **Criptografia em trânsito:** conexão obrigatória via `sslmode=require`."
        )
