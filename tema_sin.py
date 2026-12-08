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
    Retorna o HTML do logotipo S.I.N. conforme o Brandbook (p. 25 e p. 44):
    - 'colorido': versão Prioritária horizontal (sobre fundos claros/brancos)
    - 'branco': versão Auxiliar 1 horizontal (sobre fundos escuros/coloridos)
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
            '<rect x="41" y="36" width="18" height="18" transform="rotate(45 50 45)" fill="#22262F"/>'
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
    /* =========================================================================
       IDENTIDADE VISUAL OFICIAL S.I.N. IMPLANT SYSTEM (BRANDBOOK + S.I.N. PORTAL)
       Paleta Oficial:
       - Laranja S.I.N.:      #ED8C00 (Comunicação Interna & Ações Principais)
       - Azul S.I.N.:         #00629D (Científico, Stepper & Indicadores)
       - Vermelho S.I.N.:     #C20019 (Relacionamento & Alertas)
       - Cinza Chumbo S.I.N.: #545860 (Tipografia & Estrutura Escura)
       - Cinza Claro S.I.N.:  #D8D4D7 (Bordas, Divisores & Texto sobre Escuro)
       ========================================================================= */

    html, body, [class*="css"], .stMarkdown, .stText, p, label, span, div {
        font-family: 'Aller', 'Trebuchet MS', 'Segoe UI', sans-serif !important;
    }

    /* Fundo principal claro e limpo (estilo painel direito do S.I.N. Portal) */
    html body .stApp,
    html body [data-testid="stAppViewContainer"],
    html body [data-testid="stMain"] {
        background: radial-gradient(circle at 92% 8%, rgba(237, 140, 0, 0.06) 0%, transparent 38%),
                    radial-gradient(circle at 8% 92%, rgba(0, 98, 157, 0.05) 0%, transparent 40%),
                    #F3F5F8 !important;
        color: #545860 !important;
    }

    /* Barra superior transparente com filete Laranja S.I.N. (#ED8C00) */
    html body header[data-testid="stHeader"] {
        background-color: rgba(243, 245, 248, 0.85) !important;
        backdrop-filter: blur(8px) !important;
        border-top: 4px solid #ED8C00 !important;
    }

    /* =========================================================================
       SIDEBAR (ESTILO PAINEL ESQUERDO DO S.I.N. PORTAL)
       ========================================================================= */
    html body section[data-testid="stSidebar"],
    html body section[data-testid="stSidebar"] > div:first-child,
    html body [data-testid="stSidebarContent"] {
        background: radial-gradient(circle at 22% 90%, rgba(237, 140, 0, 0.16) 0%, transparent 48%),
                    radial-gradient(circle at 85% 15%, rgba(0, 98, 157, 0.14) 0%, transparent 45%),
                    linear-gradient(180deg, #232730 0%, #191C23 100%) !important;
        border-right: 1px solid rgba(216, 212, 215, 0.14) !important;
        border-top: 4px solid #ED8C00 !important;
    }

    html body section[data-testid="stSidebar"] * {
        color: #D8D4D7 !important;
    }
    html body section[data-testid="stSidebar"] h1,
    html body section[data-testid="stSidebar"] h2,
    html body section[data-testid="stSidebar"] h3,
    html body section[data-testid="stSidebar"] strong {
        color: #FFFFFF !important;
    }

    /* Links de navegação na Sidebar (cards translúcidos estilo S.I.N. Portal) */
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] {
        background-color: rgba(255, 255, 255, 0.04) !important;
        border: 1px solid rgba(216, 212, 215, 0.14) !important;
        border-radius: 12px !important;
        padding: 9px 14px !important;
        margin-bottom: 8px !important;
        transition: all 0.2s ease !important;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]:hover {
        background-color: rgba(237, 140, 0, 0.14) !important;
        border-color: rgba(237, 140, 0, 0.55) !important;
        transform: translateX(2px);
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] {
        background: linear-gradient(90deg, rgba(237, 140, 0, 0.22) 0%, rgba(237, 140, 0, 0.08) 100%) !important;
        border: 1px solid #ED8C00 !important;
        border-left: 4px solid #ED8C00 !important;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] span {
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }

    /* Inputs e Radios na Sidebar */
    html body section[data-testid="stSidebar"] div[data-baseweb="input"],
    html body section[data-testid="stSidebar"] div[data-baseweb="base-input"] {
        background-color: #FFFFFF !important;
        border: 1px solid #D8D4D7 !important;
        border-radius: 10px !important;
    }
    html body section[data-testid="stSidebar"] input {
        background-color: #FFFFFF !important;
        color: #545860 !important;
        -webkit-text-fill-color: #545860 !important;
        font-weight: 700 !important;
    }
    html body section[data-testid="stSidebar"] code {
        background-color: rgba(237, 140, 0, 0.20) !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
        padding: 3px 9px !important;
        border-radius: 8px !important;
        border: 1px solid #ED8C00 !important;
    }
    html body section[data-testid="stSidebar"] div[data-baseweb="radio"] label {
        background-color: rgba(255, 255, 255, 0.05) !important;
        padding: 9px 12px !important;
        border-radius: 10px !important;
        margin-bottom: 6px !important;
        border: 1px solid rgba(216, 212, 215, 0.14) !important;
    }

    /* Botão Sair / Secundário na Sidebar em Vermelho S.I.N. (#C20019) */
    html body section[data-testid="stSidebar"] button {
        background-color: #C20019 !important;
        color: #FFFFFF !important;
        border: none !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
        box-shadow: 0 3px 10px rgba(194, 0, 25, 0.28) !important;
    }
    html body section[data-testid="stSidebar"] button:hover {
        background-color: #9E0014 !important;
    }

    /* =========================================================================
       CABEÇALHO EXECUTIVO COM PADRONAGEM GEOMÉTRICA S.I.N. (BRANDBOOK P. 54)
       ========================================================================= */
    .sin-header-card {
        background: #FFFFFF;
        border-radius: 16px;
        padding: 24px 30px;
        margin-bottom: 18px;
        box-shadow: 0 8px 28px rgba(84, 88, 96, 0.07);
        border: 1px solid #D8D4D7;
        border-top: 4px solid #ED8C00;
        position: relative;
        overflow: hidden;
    }
    .sin-header-pattern {
        position: absolute;
        top: 0;
        right: 0;
        bottom: 0;
        width: 240px;
        opacity: 0.07;
        pointer-events: none;
        background-image: url("data:image/svg+xml,%3Csvg width='60' height='60' viewBox='0 0 60 60' xmlns='http://www.w3.org/2000/svg'%3E%3Cpath d='M30 6 L42 18 C46 22 46 28 42 32 L22 52 C14 52 8 46 8 38 C8 33 10 29 14 25 L30 6 Z' fill='none' stroke='%23ED8C00' stroke-width='2'/%3E%3Cpath d='M30 54 L18 42 C14 38 14 32 18 28 L38 8 C46 8 52 14 52 22 C52 27 50 31 46 35 L30 54 Z' fill='none' stroke='%2300629D' stroke-width='2'/%3E%3C/svg%3E");
    }
    .sin-header-flex {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 18px;
        position: relative;
        z-index: 1;
    }
    .sin-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background-color: rgba(237, 140, 0, 0.10);
        color: #B86B00;
        border: 1px solid rgba(237, 140, 0, 0.45);
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 0.8px;
        padding: 4px 12px;
        border-radius: 999px;
        text-transform: uppercase;
        margin-bottom: 10px;
    }
    .sin-title {
        color: #545860;
        font-size: 25px;
        font-weight: 800;
        margin: 0;
        line-height: 1.25;
        letter-spacing: -0.2px;
    }
    .sin-subtitle {
        color: #6E737D;
        font-size: 14px;
        margin: 6px 0 0 0;
        line-height: 1.45;
    }

    /* =========================================================================
       STEPPER HORIZONTAL (ESTILO S.I.N. PORTAL — AZUL S.I.N. #00629D)
       ========================================================================= */
    .sin-stepper-card {
        background: #FFFFFF;
        border: 1px solid #D8D4D7;
        border-radius: 14px;
        padding: 14px 24px;
        margin-bottom: 20px;
        box-shadow: 0 3px 12px rgba(84, 88, 96, 0.04);
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 10px;
    }
    .sin-step-item {
        display: flex;
        align-items: center;
        gap: 10px;
    }
    .sin-step-circle {
        width: 30px;
        height: 30px;
        border-radius: 50%;
        background-color: #00629D;
        color: #FFFFFF;
        font-weight: 800;
        font-size: 13px;
        display: flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 0 0 4px rgba(0, 98, 157, 0.14);
    }
    .sin-step-circle.orange {
        background-color: #ED8C00;
        box-shadow: 0 0 0 4px rgba(237, 140, 0, 0.16);
    }
    .sin-step-label {
        font-size: 12px;
        font-weight: 700;
        color: #00629D;
    }
    .sin-step-label.orange {
        color: #B86B00;
    }
    .sin-step-line {
        flex: 1;
        min-width: 24px;
        height: 2px;
        background-color: #D8D4D7;
    }

    /* =========================================================================
       CARDS DE LOGIN, FORMULÁRIOS E EXPANDERS (ESTILO S.I.N. PORTAL / CONECTA)
       ========================================================================= */
    html body div[data-testid="stForm"],
    html body .sin-login-box {
        background: #FFFFFF !important;
        border-radius: 16px !important;
        padding: 28px 30px 24px 30px !important;
        box-shadow: 0 10px 30px rgba(84, 88, 96, 0.09) !important;
        border: 1px solid #D8D4D7 !important;
        border-top: 4px solid #ED8C00 !important;
        margin-bottom: 16px !important;
    }

    html body details[data-testid="stExpander"] {
        background-color: #FFFFFF !important;
        border: 1px solid #D8D4D7 !important;
        border-radius: 14px !important;
        box-shadow: 0 3px 12px rgba(84, 88, 96, 0.04) !important;
    }

    /* Inputs da Área Principal */
    html body div[data-baseweb="input"],
    html body div[data-baseweb="base-input"],
    html body div[data-baseweb="select"] > div {
        background-color: #F7F8FA !important;
        border: 1px solid #D8D4D7 !important;
        border-radius: 10px !important;
    }
    html body div[data-baseweb="input"]:focus-within,
    html body div[data-baseweb="base-input"]:focus-within {
        border-color: #ED8C00 !important;
        background-color: #FFFFFF !important;
        box-shadow: 0 0 0 3px rgba(237, 140, 0, 0.16) !important;
    }

    /* =========================================================================
       CARDS DE KPIs EXECUTIVOS
       ========================================================================= */
    .sin-kpi-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
        gap: 16px;
        margin: 16px 0 22px 0;
    }
    .sin-kpi {
        background: #FFFFFF;
        border-radius: 14px;
        padding: 18px 22px;
        border: 1px solid #D8D4D7;
        border-top: 4px solid #00629D;
        box-shadow: 0 4px 16px rgba(84, 88, 96, 0.05);
        transition: transform 0.15s ease;
    }
    .sin-kpi:hover {
        transform: translateY(-2px);
    }
    .sin-kpi.gold  { border-top-color: #ED8C00; }
    .sin-kpi.red   { border-top-color: #C20019; }
    .sin-kpi.blue  { border-top-color: #00629D; }
    .sin-kpi.green { border-top-color: #1E8E3E; }
    .sin-kpi-label {
        font-size: 11px;
        font-weight: 700;
        color: #6E737D;
        text-transform: uppercase;
        letter-spacing: 0.6px;
    }
    .sin-kpi-value {
        font-size: 23px;
        font-weight: 800;
        color: #545860;
        margin-top: 6px;
    }

    /* =========================================================================
       BOTÕES PRINCIPAIS EM LARANJA S.I.N. (#ED8C00) — ESTILO S.I.N. PORTAL
       ========================================================================= */
    html body div.stDownloadButton > button,
    html body div[data-testid="stFormSubmitButton"] > button,
    html body div.stButton > button[kind="primary"] {
        background: linear-gradient(180deg, #F5960A 0%, #ED8C00 100%) !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
        font-size: 15px !important;
        padding: 12px 24px !important;
        border-radius: 12px !important;
        border: none !important;
        box-shadow: 0 5px 15px rgba(237, 140, 0, 0.30) !important;
        transition: all 0.2s ease !important;
        width: 100% !important;
    }
    html body div.stDownloadButton > button:hover,
    html body div[data-testid="stFormSubmitButton"] > button:hover,
    html body div.stButton > button[kind="primary"]:hover {
        background: linear-gradient(180deg, #ED8C00 0%, #D47B00 100%) !important;
        box-shadow: 0 7px 20px rgba(237, 140, 0, 0.38) !important;
        transform: translateY(-1px);
    }

    /* Dropzone de Upload */
    html body section[data-testid="stFileUploader"] {
        background-color: #FFFFFF !important;
        border: 1.5px dashed #D8D4D7 !important;
        border-top: 4px solid #00629D !important;
        border-radius: 14px !important;
        padding: 16px !important;
        box-shadow: 0 4px 14px rgba(84, 88, 96, 0.04) !important;
    }
    html body section[data-testid="stFileUploader"] button {
        background-color: #F3F5F8 !important;
        color: #00629D !important;
        border: 1px solid #00629D !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
    }

    /* Abas (Tabs) com destaque Laranja S.I.N. (#ED8C00) */
    html body button[data-baseweb="tab"][aria-selected="true"] {
        color: #545860 !important;
        font-weight: 800 !important;
    }
    html body div[data-baseweb="tab-highlight"] {
        background-color: #ED8C00 !important;
        height: 3px !important;
    }

    /* Tabelas (DataFrames) */
    html body div[data-testid="stDataFrame"] {
        border: 1px solid #D8D4D7 !important;
        border-radius: 12px !important;
        overflow: hidden !important;
        background-color: #FFFFFF !important;
    }

    /* Rodapé Institucional */
    .sin-footer {
        margin-top: 38px;
        padding-top: 16px;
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
        '<div style="padding: 10px 6px 16px 6px; margin-bottom: 12px; border-bottom: 1px solid rgba(216, 212, 215, 0.16);">'
        f"{logo_branco}"
        '<div style="margin-top: 12px; font-size: 10px; font-weight: 700; letter-spacing: 1.3px; color: #D8D4D7; text-transform: uppercase;">'
        'SOLUÇÕES <span style="color:#ED8C00;">•</span> INOVAÇÕES <span style="color:#ED8C00;">•</span> NOVOS SORRISOS'
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )


def renderizar_stepper_sin(etapas: list[str] | None = None, etapa_ativa: int = 1):
    """Renderiza barra de etapas no estilo S.I.N. Portal (Azul S.I.N. #00629D / Laranja #ED8C00)."""
    if not etapas:
        etapas = [
            "1. Upload das Bases",
            "2. Cruzamento & Trava",
            "3. Conferência",
            "4. Gerar Robô SAP (.VBS)",
        ]
    partes = ['<div class="sin-stepper-card">']
    for i, nome in enumerate(etapas, start=1):
        cls_extra = " orange" if i == etapa_ativa else ""
        partes.append(
            f'<div class="sin-step-item">'
            f'<div class="sin-step-circle{cls_extra}">{i}</div>'
            f'<div class="sin-step-label{cls_extra}">{nome}</div>'
            f"</div>"
        )
        if i < len(etapas):
            partes.append('<div class="sin-step-line"></div>')
    partes.append("</div>")
    st.markdown("".join(partes), unsafe_allow_html=True)


def renderizar_cabecalho_sin(
    titulo: str = "S.I.N. Portal • Automação Contas a Receber",
    subtitulo: str = "Conciliação e conferência financeira corporativa",
    badge: str = "S.I.N. Implant System • Contas a Receber",
    mostrar_stepper: bool = True,
):
    logo_colorido = obter_logo_sin_html(altura_px=56, variante="colorido")
    html = "\n".join(
        [
            '<div class="sin-header-card">',
            '<div class="sin-header-pattern"></div>',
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
    if mostrar_stepper:
        renderizar_stepper_sin()


def renderizar_rodape_sin(
    texto: str = "S.I.N. Implant System • Soluções • Inovações • Novos Sorrisos",
):
    st.markdown(f'<div class="sin-footer">{texto}</div>', unsafe_allow_html=True)