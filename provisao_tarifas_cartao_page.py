from pathlib import Path
from typing import Optional

import streamlit as st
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

# ==============================================================================
# ÁREA DE AUTOMAÇÃO — PROVISÃO DE TARIFAS DE CARTÃO
# Carrega Provisao_Tarifas_SIN.html 100% intacto, sem alterar uma única linha
# ==============================================================================
NOME_ARQUIVO_HTML = "Provisao_Tarifas_SIN.html"


def _carregar_html_intacto(nome_arquivo: str) -> Optional[str]:
    base_dir = Path(__file__).resolve().parent
    caminhos_possiveis = [
        base_dir / nome_arquivo,
        base_dir.parent / nome_arquivo,
        Path.cwd() / nome_arquivo,
    ]
    for caminho in caminhos_possiveis:
        if caminho.is_file():
            return caminho.read_text(encoding="utf-8")
    return None


st.markdown(
    """
    <style>
    iframe[title="streamlit_components_v1.html"] {
        width: 100% !important;
        border: none !important;
        border-radius: 14px !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

html_intacto = _carregar_html_intacto(NOME_ARQUIVO_HTML)

if html_intacto is not None:
    components.html(html_intacto, height=1650, scrolling=True)
else:
    st.error(
        f"Arquivo `{NOME_ARQUIVO_HTML}` não encontrado. "
        "Salve o arquivo HTML original intacto na mesma pasta de "
        "`provisao_tarifas_cartao_page.py` ou na raiz do repositório."
    )

with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()

renderizar_rodape_sin("S.I.N. Implant System • Conciliação Recebíveis • Provisão de Tarifas de Cartão")