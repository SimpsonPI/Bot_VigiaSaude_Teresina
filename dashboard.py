import streamlit as st
import pandas as pd
from supabase import create_client
import plotly.express as px
from datetime import datetime

# ⚙️ CONFIGURAÇÃO DA PÁGINA (Otimizada para Mobile)
st.set_page_config(
    page_title="Dashboard VigiaSaúde",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="collapsed",  # Barra lateral começa fechada no celular
)

# 🎨 ESTILIZAÇÃO CUSTOMIZADA
hide_st_style = """
            <style>
            #MainMenu {visibility: hidden;}
            footer {visibility: hidden;}
            header {visibility: hidden;}
            </style>
            """
st.markdown(hide_st_style, unsafe_allow_html=True)

# 🔐 CONEXÃO COM O SUPABASE (Com debug para achar o erro)
try:
    SUPABASE_URL = st.secrets["SUPABASE_URL"]
    SUPABASE_KEY = st.secrets["SUPABASE_KEY"]
    st.sidebar.success("✅ Segredos carregados com sucesso!")
except Exception as e:
    st.sidebar.error(f"❌ Erro ao ler os segredos: {e}")
    SUPABASE_URL = "SUA_URL_AQUI"
    SUPABASE_KEY = "SUA_CHAVE_ANON_AQUI"

st.sidebar.info(f"URL em uso: {SUPABASE_URL}")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)


# 📥 BUSCANDO OS DADOS
@st.cache_data(ttl=600)
def carregar_dados():
    try:
        res = supabase.table("VigiaSaude_Teresina").select("*").execute()
        df = pd.DataFrame(res.data)

        if "status_anterior" in df.columns:
            df["status_limpo"] = df["status_anterior"].fillna("Pendente").astype(str).str.title()
        else:
            df["status_limpo"] = "Pendente"

        # Cálculo exato de idade
        if "data_nascimento" in df.columns:
            df["data_nasc"] = pd.to_datetime(df["data_nascimento"], errors="coerce")
            hoje = pd.Timestamp.today()
            df["idade"] = (
                hoje.year
                - df["data_nasc"].dt.year
                - (
                    (hoje.month < df["data_nasc"].dt.month)
                    | ((hoje.month == df["data_nasc"].dt.month) & (hoje.day < df["data_nasc"].dt.day))
                )
            )

            bins = [0, 12, 17, 30, 45, 60, 120]
            labels = [
                "0-12 (Crianças)",
                "13-17 (Adolescentes)",
                "18-30 (Jovens)",
                "31-45 (Adultos)",
                "46-60 (Meia Idade)",
                "60+ (Idosos)",
            ]
            df["faixa_etaria"] = pd.cut(df["idade"], bins=bins, labels=labels, right=True)

        return df
    except Exception as e:
        st.error(f"Erro ao conectar ao banco: {e}")
        return pd.DataFrame()


df = carregar_dados()

# --- CABEÇALHO ---
st.title("🛡️ Painel VigiaSaúde Teresina")
st.markdown("Métricas e Inteligência de Dados da Regulação do SUS.")

if df.empty:
    st.warning("Nenhum dado encontrado no banco.")
    st.stop()

# --- BARRA LATERAL (FILTROS E MODO MOBILE) ---
st.sidebar.header("🔍 Filtros e Layout")
mobile_mode = st.sidebar.toggle(
    "📱 Modo Celular (Empilhar)", value=False, help="Ative para visualizar melhor em telas pequenas"
)

status_opcoes = df["status_limpo"].unique().tolist()
status_selecionados = st.sidebar.multiselect("Filtrar por Status:", status_opcoes, default=status_opcoes)

df_filtrado = df[df["status_limpo"].isin(status_selecionados)]

# --- CRIAÇÃO DAS ABAS ---
tab1, tab2, tab3 = st.tabs(["📊 Visão Geral", "👥 Público e Uso", "📋 Dados Brutos"])

# ═══════════════════════════════════════════════════════════
# ABA 1: VISÃO GERAL
# ═══════════════════════════════════════════════════════════
with tab1:
    total_reg = len(df_filtrado)
    usuarios_unicos = df_filtrado["chat_id"].nunique()
    vencidas = len(df_filtrado[df_filtrado["status_limpo"].str.contains("Venc", case=False, na=False)])
    canceladas = len(df_filtrado[df_filtrado["status_limpo"].str.contains("Cancel", case=False, na=False)])

    # Lógica responsiva para os Cards
    if mobile_mode:
        st.metric("Total de Regulações", total_reg)
        st.metric("Usuários Únicos (Telegram)", usuarios_unicos)
        st.metric("Vencidas", vencidas, delta="Atenção", delta_color="inverse")
        st.metric("Canceladas", canceladas, delta="Atenção", delta_color="inverse")
    else:
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Total de Regulações", total_reg)
        col2.metric("Usuários Únicos", usuarios_unicos)
        col3.metric("Vencidas", vencidas, delta="Atenção", delta_color="inverse")
        col4.metric("Canceladas", canceladas, delta="Atenção", delta_color="inverse")

    st.divider()

    # Preparação dos Gráficos
    fig_pizza = px.pie(df_filtrado, names="status_limpo", hole=0.4, color_discrete_sequence=px.colors.sequential.Teal)
    fig_pizza.update_layout(margin=dict(t=0, b=0, l=0, r=0))

    top_cbo = df_filtrado["cbo"].fillna("Não Informado").value_counts().head(5).reset_index()
    top_cbo.columns = ["Especialidade", "Quantidade"]
    fig_bar = px.bar(
        top_cbo, x="Quantidade", y="Especialidade", orientation="h", color="Quantidade", color_continuous_scale="Teal"
    )
    fig_bar.update_layout(yaxis={"categoryorder": "total ascending"}, margin=dict(t=0, b=0, l=0, r=0))

    # Lógica responsiva para os Gráficos
    if mobile_mode:
        st.subheader("Distribuição de Status")
        st.plotly_chart(fig_pizza, width="stretch")
        st.subheader("Top 5 Especialidades")
        st.plotly_chart(fig_bar, width="stretch")
    else:
        col_graf1, col_graf2 = st.columns(2)
        with col_graf1:
            st.subheader("Distribuição de Status")
            st.plotly_chart(fig_pizza, width="stretch")
        with col_graf2:
            st.subheader("Top 5 Especialidades (CBO)")
            st.plotly_chart(fig_bar, width="stretch")

# ═══════════════════════════════════════════════════════════
# ABA 2: PÚBLICO E USO
# ═══════════════════════════════════════════════════════════
with tab2:
    # Preparação dos Gráficos
    fig_idade = None
    if "faixa_etaria" in df_filtrado.columns:
        idade_counts = df_filtrado["faixa_etaria"].value_counts().sort_index().reset_index()
        idade_counts.columns = ["Faixa Etária", "Quantidade"]
        fig_idade = px.bar(
            idade_counts, x="Faixa Etária", y="Quantidade", color="Quantidade", color_continuous_scale="Blues"
        )
        fig_idade.update_layout(margin=dict(t=0, b=0, l=0, r=0))

    reg_por_user = df_filtrado.groupby("chat_id").size().reset_index(name="qtd")
    engajamento_counts = reg_por_user["qtd"].value_counts().reset_index()
    engajamento_counts.columns = ["Qtd de Regulações", "Qtd de Usuários"]
    engajamento_counts["Label"] = engajamento_counts["Qtd de Regulações"].astype(str) + " Regulação(ões)"
    fig_engajamento = px.pie(
        engajamento_counts,
        names="Label",
        values="Qtd de Usuários",
        hole=0.4,
        color_discrete_sequence=px.colors.sequential.Purples,
    )
    fig_engajamento.update_layout(margin=dict(t=0, b=0, l=0, r=0))

    # Lógica responsiva
    if mobile_mode:
        if fig_idade:
            st.subheader("Público por Faixa Etária")
            st.plotly_chart(fig_idade, width="stretch")
        st.subheader("Engajamento: Regulações por Usuário")
        st.plotly_chart(fig_engajamento, width="stretch")
    else:
        col_idade, col_engajamento = st.columns(2)
        with col_idade:
            if fig_idade:
                st.subheader("Público por Faixa Etária")
                st.plotly_chart(fig_idade, width="stretch")
            else:
                st.info("ℹ️ Coluna de data de nascimento não encontrada.")
        with col_engajamento:
            st.subheader("Engajamento: Regulações por Usuário")
            st.plotly_chart(fig_engajamento, width="stretch")

# ═══════════════════════════════════════════════════════════
# ABA 3: BASE DE DADOS
# ═══════════════════════════════════════════════════════════
with tab3:
    st.subheader("Explorador de Dados Brutos")
    colunas_importantes = [
        "numero_reg",
        "nome_paciente",
        "chat_id",
        "idade",
        "cbo",
        "procedimento",
        "status_anterior",
        "posicao_anterior",
    ]
    colunas_existentes = [col for col in colunas_importantes if col in df_filtrado.columns]

    st.dataframe(df_filtrado[colunas_existentes], width="stretch", hide_index=True)
