import base64
import os
import streamlit as st

LOGO_SIN = "s.i.n.-logo-rgb-colorido.png"

# Paleta oficial extraída do logotipo S.I.N. Implant System
COR_AZUL_SIN = "#00457C"       # Azul tipografia S.I.N.
COR_AZUL_ESCURO = "#003159"    # Hover / contraste profundo
COR_LARANJA_TOPO = "#F37021"   # Onda superior do símbolo (SEMPRE EM CIMA)
COR_VERMELHO_BASE = "#C8102E"  # Onda inferior do símbolo (SEMPRE EMBAIXO)
COR_FUNDO = "#F4F7FA"


def _logo_base64(caminho: str = LOGO_SIN) -> str:
    if not os.path.exists(caminho):
        return ""
    with open(caminho, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def aplicar_tema_sin() -> None:
    """Aplica tipografia geométrica e paleta S.I.N. (Laranja em cima, Vermelho embaixo)."""
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Montserrat:wght@600;700;800&display=swap');

        /* Tipografia global alinhada às letras geométricas do logo S.I.N. */
        html, body, [class*="css"] {{
            font-family: 'Inter', sans-serif;
            color: #1B2A38;
        }}

        h1, h2, h3, h4, .sin-titulo, [data-testid="stMetricValue"] {{
            font-family: 'Montserrat', sans-serif !important;
            letter-spacing: -0.02em;
        }}

        /* Fundo geral e espaçamento superior para NÃO cortar o cabeçalho */
        .stApp {{
            background-color: {COR_FUNDO};
        }}

        .block-container {{
            padding-top: 3.4rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 1280px;
        }}

        /* Barra Lateral: Azul S.I.N., Laranja EM CIMA e Vermelho EMBAIXO */
        [data-testid="stSidebar"] {{
            background-color: {COR_AZUL_SIN} !important;
            border-top: 6px solid {COR_LARANJA_TOPO} !important;
            border-bottom: 6px solid {COR_VERMELHO_BASE} !important;
            border-right: none !important;
        }}

        [data-testid="stSidebar"] * {{
            color: #FFFFFF !important;
        }}

        [data-testid="stSidebar"] input {{
            background-color: #FFFFFF !important;
            color: {COR_AZUL_SIN} !important;
            font-family: 'Montserrat', sans-serif !important;
            font-weight: 700 !important;
            border-radius: 8px !important;
        }}

        /* Card do logo na Sidebar com laranja em cima e vermelho embaixo */
        .sin-sidebar-logo {{
            background: #FFFFFF;
            border-radius: 10px;
            padding: 12px 16px;
            text-align: center;
            border-top: 4px solid {COR_LARANJA_TOPO};
            border-bottom: 4px solid {COR_VERMELHO_BASE};
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.18);
            margin-bottom: 14px;
        }}

        /* Cabeçalho Principal Institucional */
        .sin-hero {{
            background: linear-gradient(135deg, {COR_AZUL_SIN} 0%, {COR_AZUL_ESCURO} 100%);
            border-top: 5px solid {COR_LARANJA_TOPO};
            border-bottom: 5px solid {COR_VERMELHO_BASE};
            border-radius: 12px;
            padding: 20px 26px;
            display: flex;
            align-items: center;
            gap: 22px;
            box-shadow: 0 6px 18px rgba(0, 69, 124, 0.14);
            margin-bottom: 20px;
        }}

        .sin-hero-logo-box {{
            background: #FFFFFF;
            padding: 12px 18px;
            border-radius: 10px;
            border-top: 3px solid {COR_LARANJA_TOPO};
            border-bottom: 3px solid {COR_VERMELHO_BASE};
            display: flex;
            align-items: center;
            justify-content: center;
            min-width: 145px;
        }}

        .sin-hero-logo-box img {{
            height: 44px;
            width: auto;
            display: block;
        }}

        .sin-hero-texto h1 {{
            color: #FFFFFF !important;
            font-size: 1.48rem !important;
            font-weight: 800 !important;
            margin: 0 0 6px 0 !important;
            line-height: 1.25 !important;
        }}

        .sin-hero-texto p {{
            color: #E3EEF8 !important;
            font-size: 0.92rem !important;
            margin: 0 !important;
            line-height: 1.45 !important;
        }}

        .sin-badge-topo {{
            display: inline-block;
            background-color: {COR_LARANJA_TOPO};
            color: #FFFFFF !important;
            font-family: 'Montserrat', sans-serif;
            font-size: 0.70rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            padding: 3px 10px;
            border-radius: 4px;
            margin-bottom: 8px;
        }}

        /* Expanders e Áreas de Upload com padrão Laranja em cima / Vermelho embaixo */
        [data-testid="stExpander"] {{
            background-color: #FFFFFF !important;
            border: 1px solid #D9E2EC !important;
            border-top: 3px solid {COR_LARANJA_TOPO} !important;
            border-bottom: 3px solid {COR_VERMELHO_BASE} !important;
            border-radius: 10px !important;
        }}

        [data-testid="stExpander"] summary p {{
            font-family: 'Montserrat', sans-serif !important;
            font-weight: 700 !important;
            color: {COR_AZUL_SIN} !important;
        }}

        [data-testid="stFileUploader"] section {{
            background-color: #FFFFFF !important;
            border: 1.5px dashed {COR_AZUL_SIN} !important;
            border-top: 4px solid {COR_LARANJA_TOPO} !important;
            border-bottom: 4px solid {COR_VERMELHO_BASE} !important;
            border-radius: 10px !important;
        }}

        /* Botões Principais */
        .stButton > button[kind="primary"],
        [data-testid="stFormSubmitButton"] > button {{
            background-color: {COR_AZUL_SIN} !important;
            color: #FFFFFF !important;
            font-family: 'Montserrat', sans-serif !important;
            font-weight: 700 !important;
            border: none !important;
            border-top: 3px solid {COR_LARANJA_TOPO} !important;
            border-bottom: 3px solid {COR_VERMELHO_BASE} !important;
            border-radius: 8px !important;
            padding: 0.55rem 1.2rem !important;
        }}

        .stButton > button[kind="primary"]:hover,
        [data-testid="stFormSubmitButton"] > button:hover {{
            background-color: {COR_AZUL_ESCURO} !important;
        }}

        /* Botão Sair na Sidebar em Vermelho Institucional */
        [data-testid="stSidebar"] .stButton > button {{
            background-color: {COR_VERMELHO_BASE} !important;
            color: #FFFFFF !important;
            font-family: 'Montserrat', sans-serif !important;
            font-weight: 700 !important;
            border: none !important;
            border-radius: 8px !important;
        }}

        /* Rodapé institucional */
        .sin-footer {{
            margin-top: 28px;
            padding: 12px 16px;
            background: #FFFFFF;
            border-top: 3px solid {COR_LARANJA_TOPO};
            border-bottom: 3px solid {COR_VERMELHO_BASE};
            border-radius: 8px;
            text-align: center;
            font-family: 'Montserrat', sans-serif;
            font-size: 0.80rem;
            font-weight: 600;
            color: {COR_AZUL_SIN};
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def renderizar_cabecalho_sin(titulo: str, subtitulo: str, etiqueta: str = "Departamento Financeiro • Contas a Receber") -> None:
    b64 = _logo_base64()
    img_html = (
        f'<div class="sin-hero-logo-box"><img src="data:image/png;base64,{b64}" alt="S.I.N. Implant System"></div>'
        if b64
        else ""
    )
    st.markdown(
        f"""
        <div class="sin-hero">
            {img_html}
            <div class="sin-hero-texto">
                <span class="sin-badge-topo">{etiqueta}</span>
                <h1>{titulo}</h1>
                <p>{subtitulo}</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def renderizar_logo_sidebar() -> None:
    b64 = _logo_base64()
    if b64:
        st.markdown(
            f'<div class="sin-sidebar-logo"><img src="data:image/png;base64,{b64}" style="max-height:42px; width:auto;"></div>',
            unsafe_allow_html=True,
        )


def renderizar_rodape_sin() -> None:
    st.markdown(
        '<div class="sin-footer">S.I.N. Implant System • Contas a Receber • Automação SAP ECC (FB75)</div>',
        unsafe_allow_html=True,
    )