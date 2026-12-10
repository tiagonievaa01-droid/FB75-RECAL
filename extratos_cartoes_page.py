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
        page_title="S.I.N. Implant System | Extratos de Cartões",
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
    titulo="Conciliação Recebíveis — Extratos de Cartões",
    subtitulo="Padronização, leitura analítica e consolidação dos extratos financeiros das adquirentes (Stone, GetNet, Pagar.me, PayGo)",
    badge="S.I.N. Implant System • Conciliação Recebíveis",
    mostrar_stepper=False,
)

renderizar_stepper_sin(
    etapas=[
        "1. Carregar Extratos",
        "2. Normalizar Bandeiras/EC",
        "3. Validar Agenda & Líquido",
        "4. Exportar Base Consolidada",
    ],
    etapa_ativa=1,
)

# ==============================================================================
# ÁREA DE AUTOMAÇÃO — EXTRATOS DE CARTÕES
# (Módulo separado no mesmo padrão estrutural de fb75_page.py)
# ==============================================================================
c1, c2 = st.columns(2, gap="medium")
with c1:
    f_extratos = st.file_uploader(
        "Extratos Financeiros das Adquirentes (.xlsx / .csv)",
        type=["xlsx", "xls", "csv"],
        accept_multiple_files=True,
        key="ec_extratos",
    )
with c2:
    f_ref_base = st.file_uploader(
        "Base Auxiliar / Equals / Controle Interno (.xlsx / .xlsm)",
        type=["xlsx", "xlsm", "csv"],
        key="ec_base_aux",
    )

st.info(
    "Módulo **Extratos de Cartões** estruturado em arquivo independente (`extratos_cartoes_page.py`). "
    "Pronto para receber a rotina de leitura, normalização e conferência dos extratos de cartões."
)

with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()

renderizar_rodape_sin("S.I.N. Implant System • Conciliação Recebíveis • Extratos de Cartões")
