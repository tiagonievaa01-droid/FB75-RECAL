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
        page_title="S.I.N. Implant System | Provisão de Tarifas de Cartão",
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
    titulo="Conciliação Recebíveis — Provisão de Tarifas de Cartão",
    subtitulo="Apuração de taxas MDR, antecipações, encargos de adquirentes e geração de lançamentos contábeis SAP ECC",
    badge="S.I.N. Implant System • Conciliação Recebíveis",
    mostrar_stepper=False,
)

renderizar_stepper_sin(
    etapas=[
        "1. Importar Extrato & Taxas",
        "2. Apurar MDR / Tarifas",
        "3. Conferir Contas Contábeis",
        "4. Exportar Provisão / .VBS",
    ],
    etapa_ativa=1,
)

# ==============================================================================
# ÁREA DE AUTOMAÇÃO — PROVISÃO DE TARIFAS DE CARTÃO
# (Módulo separado no mesmo padrão estrutural de fb75_page.py)
# ==============================================================================
c1, c2 = st.columns(2, gap="medium")
with c1:
    f_tarifas_adq = st.file_uploader(
        "Extrato de Tarifas / MDR das Adquirentes (.xlsx / .csv)",
        type=["xlsx", "xls", "csv"],
        accept_multiple_files=True,
        key="pt_tarifas_adq",
    )
with c2:
    f_razao_sap = st.file_uploader(
        "Razão Contábil SAP ECC — FBL3N (Despesas / Tarifas)",
        type=["xlsx", "xls", "csv"],
        key="pt_razao_sap",
    )

st.info(
    "Módulo **Provisão de Tarifas de Cartão** estruturado em arquivo independente (`provisao_tarifas_cartao_page.py`). "
    "Pronto para receber a automação de cálculo de tarifas e contabilização no SAP."
)

with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()

renderizar_rodape_sin("S.I.N. Implant System • Conciliação Recebíveis • Provisão de Tarifas de Cartão")
