import base64
import os
import streamlit as st

LOGO_SIN = "s.i.n.-logo-rgb-colorido.png"

COR_AZUL_SIN = "#00457C"
COR_AZUL_ESCURO = "#003159"
COR_LARANJA_TOPO = "#F37021"   # Sempre em cima
COR_VERMELHO_BASE = "#C8102E"  # Sempre embaixo
COR_FUNDO = "#F4F7FA"


def _logo_base64(caminho: str = LOGO_SIN) -> str:
    if not os.path.exists(caminho):
        return ""
    with open(caminho, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def aplicar_tema_sin(*args, **kwargs) -> None:
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Montserrat:wght@600;700;800&display=swap');

        html, body, [class*="css"] {{
            font-family: 'Inter', sans-serif;
            color: #1B2A38;
        }}

        h1, h2, h3, h4, .sin-titulo, [data-testid="stMetricValue"] {{
            font-family: 'Montserrat', sans-serif !important;
            letter-spacing: -0.02em;
        }}

        .stApp {{
            background-color: {COR_FUNDO};
        }}

        .block-container {{
            padding-top: 3.2rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 1280px;
        }}

        /* Barra Lateral: Azul S.I.N., Laranja em cima e Vermelho embaixo */
        [data-testid="stSidebar"] {{
            background-color: {COR_AZUL_SIN} !important;
            border-top: 6px solid {COR_LARANJA_TOPO} !important;
            border-bottom: 6px solid {COR_VERMELHO_BASE} !important;
            border-right: none !important;
        }}

        [data-testid="stSidebar"] label,
        [data-testid="stSidebar"] p,
        [data-testid="stSidebar"] h1,
        [data-testid="stSidebar"] h2,
        [data-testid="stSidebar"] h3,
        [data-testid="stSidebar"] span {{
            color: #FFFFFF !important;
        }}

        /* Badge do utilizador logado legível sobre fundo branco */
        [data-testid="stSidebar"] code {{
            background-color: #FFFFFF !important;
            color: #D95D13 !important;
            font-family: 'Montserrat', sans-serif !important;
            font-weight: 700 !important;
            padding: 2px 8px !important;
            border-radius: 6px !important;
            border-top: 2px solid {COR_LARANJA_TOPO} !important;
            border-bottom: 2px solid {COR_VERMELHO_BASE} !important;
        }}

        /* Campos de texto e selectbox na Sidebar */
        [data-testid="stSidebar"] input,
        [data-testid="stSidebar"] [data-baseweb="select"] * {{
            background-color: #FFFFFF !important;
            color: {COR_AZUL_SIN} !important;
            font-family: 'Montserrat', sans-serif !important;
            font-weight: 700 !important;
        }}

        /* Expander "Alterar minha senha" na Sidebar */
        [data-testid="stSidebar"] [data-testid="stExpander"] {{
            background-color: #FFFFFF !important;
            border-top: 3px solid {COR_LARANJA_TOPO} !important;
            border-bottom: 3px solid {COR_VERMELHO_BASE} !important;
            border-radius: 10px !important;
        }}

        [data-testid="stSidebar"] [data-testid="stExpander"] summary p,
        [data-testid="stSidebar"] [data-testid="stExpander"] summary svg {{
            color: {COR_AZUL_SIN} !important;
            fill: {COR_AZUL_SIN} !important;
            font-weight: 700 !important;
        }}

        /* Card do logo na Sidebar */
        .sin-sidebar-logo {{
            background: #FFFFFF;
            border-radius: 12px;
            padding: 14px 16px;
            text-align: center;
            border-top: 4px solid {COR_LARANJA_TOPO};
            border-bottom: 4px solid {COR_VERMELHO_BASE};
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.18);
            margin-bottom: 14px;
        }}

        /* Card Branco Principal (Laranja em cima, Vermelho embaixo) */
        .sin-hero-card {{
            background: #FFFFFF;
            border-top: 5px solid {COR_LARANJA_TOPO};
            border-bottom: 5px solid {COR_VERMELHO_BASE};
            border-radius: 14px;
            padding: 26px 32px;
            box-shadow: 0 6px 20px rgba(0, 69, 124, 0.08);
            margin-bottom: 22px;
        }}

        .sin-badge-topo {{
            display: inline-block;
            background-color: #FFF8F3;
            color: #D95D13 !important;
            border: 1.5px solid {COR_LARANJA_TOPO};
            font-family: 'Montserrat', sans-serif;
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            padding: 4px 14px;
            border-radius: 999px;
            margin-bottom: 14px;
        }}

        .sin-hero-card h1 {{
            color: #132235 !important;
            font-size: 1.95rem !important;
            font-weight: 800 !important;
            margin: 0 0 10px 0 !important;
            line-height: 1.2 !important;
        }}

        .sin-hero-card p {{
            color: #4A5B6C !important;
            font-size: 0.96rem !important;
            margin: 0 0 18px 0 !important;
            line-height: 1.45 !important;
        }}

        .sin-hero-card img {{
            height: 44px;
            width: auto;
            display: block;
        }}

        /* Expanders e Áreas de Upload */
        .main [data-testid="stExpander"] {{
            background-color: #FFFFFF !important;
            border: 1px solid #D9E2EC !important;
            border-top: 3px solid {COR_LARANJA_TOPO} !important;
            border-bottom: 3px solid {COR_VERMELHO_BASE} !important;
            border-radius: 10px !important;
        }}

        .main [data-testid="stExpander"] summary p {{
            font-family: 'Montserrat', sans-serif !important;
            font-weight: 700 !important;
            color: {COR_AZUL_SIN} !important;
        }}

        [data-testid="stFileUploader"] section {{
            background-color: #FFFFFF !important;
            border: 1.5px dashed #B8C7D9 !important;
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
        }}

        /* Botão Sair na Sidebar */
        [data-testid="stSidebar"] .stButton > button {{
            background-color: {COR_VERMELHO_BASE} !important;
            color: #FFFFFF !important;
            font-family: 'Montserrat', sans-serif !important;
            font-weight: 700 !important;
            border: none !important;
            border-radius: 8px !important;
        }}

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


def renderizar_cabecalho_sin(
    titulo: str = "Automação SAP ECC — Conciliação & Baixa de Cartões (FB75)",
    subtitulo: str = "Cruzamento Dados_Adquirentes (.xlsm) × Extrato Operadora (.csv) com atribuição por previsão de pagamento e trava de semáforo verde",
    etiqueta: str = "S.I.N. IMPLANT SYSTEM • CONTAS A RECEBER",
    **kwargs,
) -> None:
    b64 = _logo_base64()
    img_html = f'<img src="data:image/png;base64,{b64}" alt="S.I.N. Implant System">' if b64 else ""
    st.markdown(
        f"""
        <div class="sin-hero-card">
            <span class="sin-badge-topo">{etiqueta}</span>
            <h1>{titulo}</h1>
            <p>{subtitulo}</p>
            {img_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def renderizar_logo_sidebar(*args, **kwargs) -> None:
    b64 = _logo_base64()
    if b64:
        st.markdown(
            f'<div class="sin-sidebar-logo"><img src="data:image/png;base64,{b64}" style="max-height:42px; width:auto;"></div>',
            unsafe_allow_html=True,
        )


def renderizar_rodape_sin(*args, **kwargs) -> None:
    st.markdown(
        '<div class="sin-footer">S.I.N. Implant System • Contas a Receber • Automação SAP ECC (FB75)</div>',
        unsafe_allow_html=True,
    )