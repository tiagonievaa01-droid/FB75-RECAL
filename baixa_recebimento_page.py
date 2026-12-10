import streamlit as st
from auth_supabase import renderizar_controle_usuario_sidebar, verificar_autenticacao
from tema_sin import (
    aplicar_tema_sin,
    renderizar_cabecalho_sin,
    renderizar_logo_sidebar,
    renderizar_rodape_sin,
    renderizar_stepper_sin,
)

try:
    st.set_page_config(
        page_title="S.I.N. Implant System | Baixa de Recebimento",
        page_icon="💠",
        layout="wide",
    )
except Exception:
    pass

aplicar_tema_sin()
if not verificar_autenticacao():
    aplicar_tema_sin()
    st.stop()
aplicar_tema_sin()

renderizar_cabecalho_sin(
    titulo="Conciliação Recebíveis — Baixa de Recebimento",
    subtitulo="Conferência das liquidações financeiras das adquirentes × contas transitórias e partidas no SAP ECC",
    badge="S.I.N. Implant System • Conciliação Recebíveis",
    mostrar_stepper=False,
)

renderizar_stepper_sin(
    etapas=[
        "1. Importar Liquidações",
        "2. Cruzar SAP × Adquirente",
        "3. Conferir Partidas",
        "4. Gerar Baixa / .VBS",
    ],
    etapa_ativa=1,
)

# ==============================================================================
# ÁREA DE AUTOMACÃO — BAIXA DE RECEBIMENTO
# (Módulo separado no mesmo padrão estrutural de fb75_page.py)
# ==============================================================================
c1, c2 = st.columns(2, gap="medium")
with c1:
    f_liq_adq = st.file_uploader(
        "Extrato de Liquidações / Pagamentos Adquirente (.xlsx / .csv)",
        type=["xlsx", "xls", "csv"],
        key="br_liq_adq",
    )
with c2:
    f_sap_rec = st.file_uploader(
        "Relatório SAP ECC — Partidas em Aberto (FBL5N / FBL3N)",
        type=["xlsx", "xls", "csv"],
        key="br_sap_rec",
    )

st.info(
    "Módulo **Baixa de Recebimento** estruturado em arquivo independente (`baixa_recebimento_page.py`). "
    "Pronto para acoplar as regras de cruzamento de liquidações e geração do script de baixa SAP."
)

with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()

renderizar_rodape_sin("S.I.N. Implant System • Conciliação Recebíveis • Baixa de Recebimento")
