import base64
import os
import streamlit as st


def _encontrar_logo(preferencia: tuple[str, ...]) -> str | None:
    """Localiza o arquivo oficial de logo da S.I.N. no repositório."""
    for raiz, pastas, arquivos in os.walk("."):
        pastas[:] = [p for p in pastas if not p.startswith(".")]
        mapa = {a.lower(): os.path.join(raiz, a) for a in arquivos}
        for alvo in preferencia:
            if alvo in mapa:
                return mapa[alvo]
    return None


def obter_logo_sin_html(altura_px: int = 48, variante: str = "colorido") -> str:
    """
    Retorna o HTML do logotipo S.I.N. conforme o Brandbook:
    - 'colorido': versão Prioritária (fundos claros/brancos)
    - 'branco': versão Auxiliar 1 (fundos escuros/grafite)
    """
    if variante == "branco":
        preferencia = ("s.i.n.-logo-rgb-branco.png", "s.i.n.-logo-rgb-colorido.png")
    else:
        preferencia = ("s.i.n.-logo-rgb-colorido.png", "s.i.n.-logo-rgb-azul.png")

    caminho = _encontrar_logo(preferencia)
    if caminho:
        ext = os.path.splitext(caminho)[1].lower().replace(".", "")
        mime = "svg+xml" if ext == "svg" else ("jpeg" if ext in ("jpg", "jpeg") else "png")
        with open(caminho, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        return (
            f'<img src="data:image/{mime};base64,{b64}" '
            f'alt="S.I.N. Implant System" '
            f'style="height:{altura_px}px; min-width:85px; width:auto; object-fit:contain; display:block;">'
        )

    largura_px = max(85, int(altura_px * 3.1))
    if variante == "branco":
        return (
            f'<svg width="{largura_px}" height="{altura_px}" viewBox="0 0 280 90" xmlns="http://www.w3.org/2000/svg" style="display:block;">'
            '<path d="M50 8 L66 24 C72 30 72 40 66 46 L38 74 C26 74 16 64 16 52 C16 45 19 39 24 34 L50 8 Z" fill="#FFFFFF"/>'
            '<path d="M23 54 L38 69 L52 55 L64 67 C52 79 33 79 21 67 C18 63 20 57 23 54 Z" fill="#D8D4D7"/>'
            '<path d="M50 82 L34 66 C28 60 28 50 34 44 L62 16 C74 16 84 26 84 38 C84 45 81 51 76 56 L50 82 Z" fill="#FFFFFF"/>'
            '<rect x="41" y="36" width="18" height="18" transform="rotate(45 50 45)" fill="#232730"/>'
            '<text x="102" y="61" font-family="Aller, Trebuchet MS, sans-serif" font-size="46" font-weight="800" fill="#FFFFFF" letter-spacing="1.5">S.I.N.</text>'
            "</svg>"
        )

    return (
        f'<svg width="{largura_px}" height="{altura_px}" viewBox="0 0 280 90" xmlns="http://www.w3.org/2000/svg" style="display:block;">'
        '<path d="M50 8 L66 24 C72 30 72 40 66 46 L38 74 C26 74 16 64 16 52 C16 45 19 39 24 34 L50 8 Z" fill="#ED8C00"/>'
        '<path d="M23 54 L38 69 L52 55 L64 67 C52 79 33 79 21 67 C18 63 20 57 23 54 Z" fill="#B86B0E"/>'
        '<path d="M50 82 L34 66 C28 60 28 50 34 44 L62 16 C74 16 84 26 84 38 C84 45 81 51 76 56 L50 82 Z" fill="#C20019"/>'
        '<path d="M77 36 L62 21 L48 35 L36 23 C48 11 67 11 79 23 C82 27 80 33 77 36 Z" fill="#8E0012"/>'
        '<rect x="41" y="36" width="18" height="18" transform="rotate(45 50 45)" fill="#FFFFFF"/>'
        '<text x="102" y="61" font-family="Aller, Trebuchet MS, sans-serif" font-size="46" font-weight="800" fill="#00629D" letter-spacing="1.5">S.I.N.</text>'
        "</svg>"
    )


SIN_CSS = """
<style>
    /* Tipografia Oficial S.I.N. (Aller / Trebuchet MS) */
    html, body, [class*="css"] {
        font-family: 'Aller', 'Trebuchet MS', 'Segoe UI', sans-serif !important;
    }

    /* Fundo claro limpo inspirado no painel direito do S.I.N. Portal */
    .stApp {
        background-color: #F4F5F7;
        color: #545860;
    }

    /* Sidebar em Cinza Chumbo profundo com filete Laranja S.I.N. (#ED8C00) */
    section[data-testid="stSidebar"] {
        background: radial-gradient(circle at 18% 88%, rgba(237, 140, 0, 0.14) 0%, transparent 45%),
                    linear-gradient(180deg, #2A2F38 0%, #1F232A 100%);
        border-right: 1px solid rgba(216, 212, 215, 0.18);
        border-top: 4px solid #ED8C00;
    }
    section[data-testid="stSidebar"] * {
        color: #D8D4D7 !important;
    }
    section[data-testid="stSidebar"] h1,
    section[data-testid="stSidebar"] h2,
    section[data-testid="stSidebar"] h3,
    section[data-testid="stSidebar"] strong {
        color: #FFFFFF !important;
    }

    /* Links de navegação na Sidebar (estilo cards translúcidos do S.I.N. Portal) */
    section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] {
        background-color: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(216, 212, 215, 0.14);
        border-radius: 10px;
        padding: 8px 12px;
        margin-bottom: 6px;
        transition: all 0.2s ease;
    }
    section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]:hover {
        background-color: rgba(237, 140, 0, 0.14);
        border-color: rgba(237, 140, 0, 0.55);
    }
    section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] {
        background-color: rgba(237, 140, 0, 0.20);
        border: 1px solid #ED8C00;
        border-left: 4px solid #ED8C00;
    }
    section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] span {
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }

    /* Inputs e Radios dentro da Sidebar */
    section[data-testid="stSidebar"] div[data-baseweb="input"],
    section[data-testid="stSidebar"] div[data-baseweb="base-input"] {
        background-color: #FFFFFF !important;
        border: 1px solid #D8D4D7 !important;
        border-radius: 8px !important;
    }
    section[data-testid="stSidebar"] input {
        background-color: #FFFFFF !important;
        color: #545860 !important;
        -webkit-text-fill-color: #545860 !important;
        font-weight: 700 !important;
    }
    section[data-testid="stSidebar"] code {
        background-color: rgba(237, 140, 0, 0.18) !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
        padding: 3px 8px !important;
        border-radius: 6px !important;
        border: 1px solid #ED8C00 !important;
    }
    section[data-testid="stSidebar"] div[data-baseweb="radio"] label {
        background-color: rgba(255, 255, 255, 0.05);
        padding: 8px 12px;
        border-radius: 10px;
        margin-bottom: 6px;
        border: 1px solid rgba(216, 212, 215, 0.15);
    }

    /* Botão Sair na Sidebar em Vermelho S.I.N. (#C20019) */
    section[data-testid="stSidebar"] button {
        background-color: #C20019 !important;
        color: #FFFFFF !important;
        border: none !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
    }
    section[data-testid="stSidebar"] button:hover {
        background-color: #9E0014 !important;
    }

    /* Card de Cabeçalho Institucional (branco + filete superior Laranja S.I.N. #ED8C00) */
    .sin-header-card {
        background: #FFFFFF;
        border-radius: 14px;
        padding: 22px 28px;
        margin-bottom: 20px;
        box-shadow: 0 6px 22px rgba(84, 88, 96, 0.07);
        border: 1px solid #D8D4D7;
        border-top: 4px solid #ED8C00;
        position: relative;
        overflow: hidden;
    }
    .sin-header-flex {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 16px;
    }
    .sin-badge {
        display: inline-block;
        background-color: rgba(237, 140, 0, 0.10);
        color: #B86B00;
        border: 1px solid rgba(237, 140, 0, 0.45);
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 0.7px;
        padding: 4px 12px;
        border-radius: 20px;
        text-transform: uppercase;
        margin-bottom: 8px;
    }
    .sin-title {
        color: #545860;
        font-size: 25px;
        font-weight: 800;
        margin: 0;
        line-height: 1.25;
    }
    .sin-subtitle {
        color: #6E737D;
        font-size: 14px;
        margin: 4px 0 0 0;
    }

    /* Cards de Login e Formulários (estilo S.I.N. Portal) */
    div[data-testid="stForm"], .sin-login-box {
        background: #FFFFFF;
        border-radius: 14px;
        padding: 26px 28px 22px 28px;
        box-shadow: 0 8px 26px rgba(84, 88, 96, 0.09);
        border: 1px solid #D8D4D7;
        border-top: 4px solid #ED8C00;
        margin-bottom: 14px;
    }

    /* Inputs da Área Principal */
    div[data-baseweb="input"], div[data-baseweb="base-input"], div[data-baseweb="select"] > div {
        background-color: #F7F8FA !important;
        border: 1px solid #D8D4D7 !important;
        border-radius: 10px !important;
    }
    div[data-baseweb="input"]:focus-within, div[data-baseweb="base-input"]:focus-within {
        border-color: #ED8C00 !important;
        background-color: #FFFFFF !important;
        box-shadow: 0 0 0 2px rgba(237, 140, 0, 0.18) !important;
    }

    /* Grid e Cards de KPIs */
    .sin-kpi-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
        gap: 14px;
        margin: 14px 0 20px 0;
    }
    .sin-kpi {
        background: #FFFFFF;
        border-radius: 14px;
        padding: 16px 20px;
        border: 1px solid #D8D4D7;
        border-top: 4px solid #545860;
        box-shadow: 0 4px 14px rgba(84, 88, 96, 0.05);
    }
    .sin-kpi.gold { border-top-color: #ED8C00; }
    .sin-kpi.red  { border-top-color: #C20019; }
    .sin-kpi.blue { border-top-color: #00629D; }
    .sin-kpi.green { border-top-color: #1E8E3E; }
    .sin-kpi-label {
        font-size: 11px;
        font-weight: 700;
        color: #6E737D;
        text-transform: uppercase;
        letter-spacing: 0.6px;
    }
    .sin-kpi-value {
        font-size: 22px;
        font-weight: 800;
        color: #545860;
        margin-top: 6px;
    }

    /* Botões Principais em Laranja S.I.N. (#ED8C00) como no S.I.N. Portal */
    div.stDownloadButton > button,
    div[data-testid="stFormSubmitButton"] > button,
    div.stButton > button[kind="primary"] {
        background: #ED8C00 !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
        font-size: 15px !important;
        padding: 11px 24px !important;
        border-radius: 10px !important;
        border: none !important;
        box-shadow: 0 4px 12px rgba(237, 140, 0, 0.28) !important;
        transition: all 0.2s ease !important;
        width: 100%;
    }
    div.stDownloadButton > button:hover,
    div[data-testid="stFormSubmitButton"] > button:hover,
    div.stButton > button[kind="primary"]:hover {
        background: #D67E00 !important;
        box-shadow: 0 6px 16px rgba(237, 140, 0, 0.36) !important;
    }

    /* Área de Upload */
    section[data-testid="stFileUploader"] {
        background-color: #FFFFFF;
        border: 1.5px dashed #D8D4D7;
        border-top: 3px solid #ED8C00;
        border-radius: 14px;
        padding: 14px;
    }

    /* Abas (Tabs) com destaque Laranja S.I.N. (#ED8C00) */
    button[data-baseweb="tab"][aria-selected="true"] {
        color: #545860 !important;
        font-weight: 800 !important;
    }
    div[data-baseweb="tab-highlight"] {
        background-color: #ED8C00 !important;
    }

    /* Rodapé Institucional */
    .sin-footer {
        margin-top: 36px;
        padding-top: 14px;
        border-top: 1px solid #D8D4D7;
        text-align: center;
        color: #6E737D;
        font-size: 12px;
    }
</style>
"""


def aplicar_tema_sin():
    st.markdown(SIN_CSS, unsafe_allow_html=True)


def renderizar_logo_sidebar(altura_px: int = 44):
    logo_branco = obter_logo_sin_html(altura_px=altura_px, variante="branco")
    st.markdown(
        '<div style="padding: 10px 6px 14px 6px; margin-bottom: 10px; border-bottom: 1px solid rgba(216, 212, 215, 0.16);">'
        f"{logo_branco}"
        '<div style="margin-top: 10px; font-size: 10px; font-weight: 700; letter-spacing: 1.2px; color: #D8D4D7; text-transform: uppercase;">'
        'SOLUÇÕES <span style="color:#ED8C00;">•</span> INOVAÇÕES <span style="color:#ED8C00;">•</span> NOVOS SORRISOS'
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )


def renderizar_cabecalho_sin(
    titulo: str = "S.I.N. Portal • Automação Contas a Receber",
    subtitulo: str = "Conciliação e conferência financeira corporativa",
    badge: str = "S.I.N. Implant System • Contas a Receber",
):
    logo_colorido = obter_logo_sin_html(altura_px=56, variante="colorido")
    html = "\n".join(
        [
            '<div class="sin-header-card">',
            '<div class="sin-header-flex">',
            "<div>",
            f'<span class="sin-badge">{badge}</span>',
            f'<h1 class="sin-title">{titulo}</h1>',
            f'<p class="sin-subtitle">{subtitulo}</p>',
            "</div>",
            f'<div style="padding: 4px 8px;">{logo_colorido}</div>',
            "</div>",
            "</div>",
        ]
    )
    st.markdown(html, unsafe_allow_html=True)


def renderizar_rodape_sin(
    texto: str = "S.I.N. Implant System • Soluções • Inovações • Novos Sorrisos",
):
    st.markdown(f'<div class="sin-footer">{texto}</div>', unsafe_allow_html=True)