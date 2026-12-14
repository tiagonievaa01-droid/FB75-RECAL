from pathlib import Path
import streamlit as st
from instrucoes_uso import renderizar_botao_instrucoes
import streamlit.components.v1 as components
from auth_supabase import renderizar_controle_usuario_sidebar, verificar_autenticacao
from tema_sin import (
    aplicar_tema_sin,
    renderizar_cabecalho_sin,
    renderizar_logo_sidebar,
    renderizar_rodape_sin,
)

try:
    st.set_page_config(
        page_title="S.I.N. Implant System | Provisão de Tarifas de Cartão",
        page_icon="favicon_sin.png",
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
    titulo="Provisão de Tarifas de Cartão",
    subtitulo="Getnet · Stone · PagarMe — lançamentos de provisão para o SAP.",
    badge="S.I.N. Implant System • Contas a Receber",
    mostrar_stepper=False,
)

st.markdown(
    """
    <style>
        .block-container {
            padding-top: 0.85rem !important;
            padding-bottom: 0.5rem !important;
            max-width: 100% !important;
        }
        iframe {
            border: none !important;
            border-radius: 12px !important;
            width: 100% !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# AUTOMAÇÃO — PROVISÃO DE TARIFAS DE CARTÃO (100% INTACTA DO HTML ORIGINAL)
# ==============================================================================
_BASE_DIR = Path(__file__).resolve().parent
_CANDIDATOS_HTML = (
    _BASE_DIR / "Provisao_Tarifas_SIN.html",
    _BASE_DIR / "Provisao_Tarifas_SIN_2.html",
)


def _carregar_html_automacao() -> str:
    for caminho in _CANDIDATOS_HTML:
        if caminho.is_file():
            return caminho.read_text(encoding="utf-8")
    raise FileNotFoundError(
        "Arquivo 'Provisao_Tarifas_SIN.html' (ou versão alternativa _2) não encontrado na raiz do projeto."
    )


components.html(_carregar_html_automacao(), height=1750, scrolling=True)

renderizar_rodape_sin("S.I.N. Implant System • Contas a Receber • Provisão de Tarifas")

with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_botao_instrucoes("provisao_tarifas")
    renderizar_controle_usuario_sidebar()