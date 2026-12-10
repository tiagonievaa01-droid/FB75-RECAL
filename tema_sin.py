import base64
import os
import streamlit as st


def _encontrar_logo(preferencia: tuple[str, ...]) -> str | None:
    """Localiza o arquivo oficial de logo ou padronagem da S.I.N. no repositório."""
    for raiz, pastas, arquivos in os.walk("."):
        pastas[:] = [p for p in pastas if not p.startswith(".")]
        mapa = {a.lower(): os.path.join(raiz, a) for a in arquivos}
        for alvo in preferencia:
            if alvo in mapa:
                return mapa[alvo]
    return None


def obter_fundo_sin_css() -> str:
    """
    Retorna a URL CSS (data URI) da padronagem 'fundo sin.png' do repositório,
    conforme o Brandbook S.I.N. (p. 53-54: Padronagem em formato horizontal na última coluna).
    """
    caminho = _encontrar_logo(
        (
            "fundo sin.png",
            "fundo_sin.png",
            "fundo-sin.png",
            "fundosin.png",
            "fundo sin.jpg",
            "fundo sin.jpeg",
            "fundo sin.webp",
            "fundo sin.svg",
        )
    )
    if caminho:
        ext = os.path.splitext(caminho)[1].lower().replace(".", "")
        mime = (
            "svg+xml"
            if ext == "svg"
            else ("jpeg" if ext in ("jpg", "jpeg") else ("webp" if ext == "webp" else "png"))
        )
        with open(caminho, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        return f'url("data:image/{mime};base64,{b64}")'

    # Fallback vetorial geométrico fiel ao Shield S.I.N. em Laranja (#ED8C00)
    return (
        'url("data:image/svg+xml,%3Csvg width=\'72\' height=\'72\' viewBox=\'0 0 72 72\' '
        'xmlns=\'http://www.w3.org/2000/svg\'%3E%3Cpath d=\'M36 8 L50 22 C55 27 55 35 50 40 '
        'L26 64 C16 64 8 56 8 46 C8 40 11 35 16 30 L36 8 Z\' fill=\'none\' stroke=\'%23ED8C00\' '
        'stroke-width=\'2.4\'/%3E%3Cpath d=\'M36 64 L22 50 C17 45 17 37 22 32 L46 8 C56 8 64 16 '
        '64 26 C64 32 61 37 56 42 L36 64 Z\' fill=\'none\' stroke=\'%23ED8C00\' '
        'stroke-width=\'2.4\'/%3E%3C/svg%3E")'
    )


def obter_logo_sin_html(altura_px: int = 48, variante: str = "colorido") -> str:
    """
    Retorna o HTML do logotipo S.I.N. conforme o Brandbook (p. 25, 27 e 44):
    - 'colorido': versão Prioritária horizontal (sobre fundos claros/brancos)
    - 'branco': versão Auxiliar 1 horizontal (sobre fundos escuros/coloridos, como o Azul S.I.N.)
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
            '<rect x="41" y="36" width="18" height="18" transform="rotate(45 50 45)" fill="#00629D"/>'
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
       ========================================================================= */

    /* Tipografia Oficial sem afetar os ícones Material Symbols do Streamlit */
    html, body, .stApp, .stMarkdown, .stText, p, label, input, textarea, button,
    h1, h2, h3, h4, h5, h6 {
        font-family: 'Aller', 'Trebuchet MS', 'Segoe UI', sans-serif !important;
    }

    /* Preserva 100% os ícones nativos do Streamlit (olho da senha, setas, upload, sidebar) */
    html body [data-testid="stIconMaterial"],
    html body [data-testid="stExpanderToggleIcon"],
    html body [data-testid="stExpanderToggleIcon"] span,
    html body details[data-testid="stExpander"] summary span[aria-hidden="true"],
    html body details[data-testid="stExpander"] summary > span:first-child:not(:last-child),
    html body details[data-testid="stExpander"] summary > span:first-child:not(:last-child) span,
    html body [data-baseweb="input"] button span,
    html body [data-baseweb="input"] [role="button"] span,
    html body section[data-testid="stFileUploader"] button span[aria-hidden="true"],
    html body section[data-testid="stFileUploader"] button > span:first-child:not(:last-child),
    html body [data-testid="stFileUploaderDropzone"] button span[aria-hidden="true"],
    html body button span[aria-hidden="true"],
    html body span[aria-hidden="true"],
    html body [data-testid="stSidebarCollapseButton"] span,
    html body [data-testid="collapsedControl"] span,
    html body [data-testid="stSidebarCollapsedControl"] span,
    html body .material-symbols-rounded,
    html body .material-symbols-outlined,
    html body .material-icons,
    html body span[translate="no"] {
        font-family: "Material Symbols Rounded", "Material Symbols Outlined", "Material Icons", sans-serif !important;
        font-weight: normal !important;
        font-style: normal !important;
        font-feature-settings: "liga" 1 !important;
        -webkit-font-feature-settings: "liga" 1 !important;
        letter-spacing: normal !important;
        text-transform: none !important;
        white-space: nowrap !important;
        word-wrap: normal !important;
        direction: ltr !important;
        -webkit-font-smoothing: antialiased !important;
    }

    /* Fundo principal claro e limpo (estilo S.I.N. Portal) */
    html body .stApp,
    html body [data-testid="stAppViewContainer"],
    html body [data-testid="stMain"] {
        background: radial-gradient(circle at 92% 8%, rgba(237, 140, 0, 0.06) 0%, transparent 38%),
                    radial-gradient(circle at 8% 92%, rgba(0, 98, 157, 0.05) 0%, transparent 40%),
                    #F3F5F8 !important;
        color: #545860 !important;
    }

    /* Barra superior com filete Laranja S.I.N. (#ED8C00) */
    html body header[data-testid="stHeader"] {
        background-color: rgba(243, 245, 248, 0.88) !important;
        backdrop-filter: blur(8px) !important;
        border-top: 4px solid #ED8C00 !important;
    }

    /* =========================================================================
       SIDEBAR UNIFICADA (ESTILO PAINEL ESQUERDO DO S.I.N. PORTAL)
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

    html body section[data-testid="stSidebar"] p,
    html body section[data-testid="stSidebar"] label,
    html body section[data-testid="stSidebar"] span:not([data-testid="stIconMaterial"]):not([aria-hidden="true"]):not(.material-symbols-rounded),
    html body section[data-testid="stSidebar"] div:not([data-baseweb="input"]):not([data-baseweb="base-input"]) {
        color: #D8D4D7 !important;
    }
    html body section[data-testid="stSidebar"] [data-testid="stIconMaterial"],
    html body section[data-testid="stSidebar"] details[data-testid="stExpander"] summary span[aria-hidden="true"] {
        color: #ED8C00 !important;
    }
    html body section[data-testid="stSidebar"] h1,
    html body section[data-testid="stSidebar"] h2,
    html body section[data-testid="stSidebar"] h3,
    html body section[data-testid="stSidebar"] strong {
        color: #FFFFFF !important;
    }

    /* =========================================================================
       MENU HIERÁRQUICO NA SIDEBAR (2 MENUS PRINCIPAIS + SUBITENS / SUBTÓPICOS)
       ========================================================================= */
    html body section[data-testid="stSidebar"] [data-testid="stSidebarNav"] {
        padding-top: 0.45rem !important;
        padding-bottom: 0.35rem !important;
    }

    /* Cabeçalhos dos Menus Principais (Baixas de Vendas / Conciliação Recebíveis) */
    html body section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] {
        background: linear-gradient(90deg, rgba(255, 255, 255, 0.08) 0%, rgba(255, 255, 255, 0.03) 100%) !important;
        border: 1px solid rgba(216, 212, 215, 0.20) !important;
        border-left: 3.5px solid #ED8C00 !important;
        border-radius: 11px !important;
        padding: 10px 14px !important;
        margin: 10px 0 6px 0 !important;
        box-shadow: 0 3px 10px rgba(0, 0, 0, 0.16) !important;
        transition: all 0.2s ease !important;
        cursor: pointer !important;
    }
    html body section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"]:hover {
        background: linear-gradient(90deg, rgba(237, 140, 0, 0.18) 0%, rgba(255, 255, 255, 0.04) 100%) !important;
        border-color: rgba(237, 140, 0, 0.65) !important;
    }
    html body section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] span:not([data-testid="stIconMaterial"]):not([aria-hidden="true"]):not(.material-symbols-rounded),
    html body section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] p {
        color: #FFFFFF !important;
        font-size: 12px !important;
        font-weight: 800 !important;
        letter-spacing: 0.85px !important;
        text-transform: uppercase !important;
    }

    /* Subitens em estilo Subtópicos (indentados com trilha vertical e marcador) */
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] {
        position: relative !important;
        background-color: rgba(255, 255, 255, 0.035) !important;
        border: 1px solid rgba(216, 212, 215, 0.13) !important;
        border-radius: 10px !important;
        padding: 8px 12px 8px 25px !important;
        margin: 0 0 6px 14px !important;
        transition: all 0.2s ease !important;
    }
    /* Linha vertical conectora dos subtópicos */
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]::after {
        content: "";
        position: absolute;
        left: -9px;
        top: -4px;
        bottom: -4px;
        width: 1.5px;
        background-color: rgba(237, 140, 0, 0.34);
        pointer-events: none;
    }
    /* Marcador circular de subtópico */
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]::before {
        content: "";
        position: absolute;
        left: 11px;
        top: 50%;
        transform: translateY(-50%);
        width: 5.5px;
        height: 5.5px;
        border-radius: 50%;
        background-color: rgba(216, 212, 215, 0.55);
        transition: all 0.2s ease;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] span {
        color: #D8D4D7 !important;
        font-size: 13.5px !important;
        font-weight: 500 !important;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]:hover {
        background-color: rgba(237, 140, 0, 0.13) !important;
        border-color: rgba(237, 140, 0, 0.55) !important;
        transform: translateX(2px);
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]:hover::before {
        background-color: #ED8C00 !important;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]:hover span {
        color: #FFFFFF !important;
    }

    /* Subitem Ativo (Destaque Oficial Laranja S.I.N. #ED8C00) */
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] {
        background: linear-gradient(90deg, rgba(237, 140, 0, 0.24) 0%, rgba(237, 140, 0, 0.08) 100%) !important;
        border: 1px solid #ED8C00 !important;
        border-left: 4px solid #ED8C00 !important;
        box-shadow: 0 4px 12px rgba(237, 140, 0, 0.16) !important;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"]::before {
        background-color: #ED8C00 !important;
        box-shadow: 0 0 6px #ED8C00;
        width: 6.5px;
        height: 6.5px;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] span {
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }

    /* Expanders na Sidebar (sem sobreposição de texto) */
    html body section[data-testid="stSidebar"] details[data-testid="stExpander"] {
        background-color: rgba(255, 255, 255, 0.05) !important;
        border: 1px solid rgba(216, 212, 215, 0.18) !important;
        border-radius: 10px !important;
        margin-bottom: 10px !important;
    }
    html body section[data-testid="stSidebar"] details[data-testid="stExpander"] summary {
        display: flex !important;
        align-items: center !important;
        gap: 8px !important;
        padding: 8px 12px !important;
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
       FAIXA INSTITUCIONAL DE TÍTULO (AZUL S.I.N. #00629D + LOGO BRANCO + FUNDO SIN)
       ========================================================================= */
    .sin-brand-banner {
        position: relative;
        background: linear-gradient(90deg, #00558C 0%, #00629D 100%) !important;
        color: #FFFFFF !important;
        border-radius: 14px 14px 0 0 !important;
        overflow: hidden;
        box-shadow: 0 8px 26px rgba(0, 85, 140, 0.16) !important;
    }
    .sin-brand-pattern {
        position: absolute;
        top: 6px;
        right: 0;
        bottom: 6px;
        width: 24%;
        min-width: 150px;
        max-width: 280px;
        background-size: auto 100%;
        background-repeat: repeat-x;
        background-position: right center;
        opacity: 0.95;
        pointer-events: none;
        -webkit-mask-image: linear-gradient(90deg, transparent 0%, #000 58%);
        mask-image: linear-gradient(90deg, transparent 0%, #000 58%);
    }
    .sin-brand-inner {
        position: relative;
        z-index: 1;
        padding: 24px 32px 26px 32px;
        display: flex;
        align-items: center;
        gap: 28px;
        flex-wrap: wrap;
        padding-right: clamp(140px, 22%, 260px);
    }
    .sin-brand-logo {
        flex: 0 0 auto;
        display: flex;
        align-items: center;
    }
    .sin-brand-sep {
        width: 1px;
        align-self: stretch;
        min-height: 46px;
        background-color: rgba(255, 255, 255, 0.35);
        flex: 0 0 auto;
    }
    .sin-brand-text {
        flex: 1 1 auto;
        min-width: 0;
    }
    .sin-brand-badge {
        display: inline-block;
        font-size: 10.5px;
        font-weight: 700;
        letter-spacing: 0.9px;
        text-transform: uppercase;
        color: #FFFFFF !important;
        background-color: rgba(255, 255, 255, 0.13);
        border: 1px solid rgba(255, 255, 255, 0.26);
        padding: 3px 10px;
        border-radius: 999px;
        margin-bottom: 8px;
    }
    .sin-title {
        color: #FFFFFF !important;
        font-size: clamp(23px, 2.6vw, 32px) !important;
        font-weight: 800 !important;
        margin: 0 !important;
        line-height: 1.15 !important;
        letter-spacing: -0.2px;
    }
    .sin-subtitle {
        color: rgba(255, 255, 255, 0.86) !important;
        font-size: 14.5px !important;
        font-weight: 400 !important;
        margin: 6px 0 0 0 !important;
        line-height: 1.45 !important;
    }
    .sin-brand-stripe {
        height: 6px;
        width: 100%;
        border-radius: 0 0 14px 14px !important;
        margin-bottom: 18px !important;
        background: linear-gradient(90deg, #ED8C00 0% 62%, #C20019 62% 100%) !important;
        box-shadow: 0 4px 14px rgba(84, 88, 96, 0.08);
    }
    @media (max-width: 768px) {
        .sin-brand-inner {
            padding: 20px 20px 22px 20px;
            gap: 16px;
        }
        .sin-brand-sep {
            display: none;
        }
        .sin-brand-pattern {
            width: 110px;
            opacity: 0.45;
        }
    }

    /* =========================================================================
       STEPPER HORIZONTAL (AZUL S.I.N. #00629D / LARANJA #ED8C00)
       ========================================================================= */
    .sin-stepper-card {
        background: #FFFFFF;
        border: 1px solid #D8D4D7;
        border-radius: 14px;
        padding: 13px 22px;
        margin-bottom: 18px;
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
        width: 28px;
        height: 28px;
        border-radius: 50%;
        background-color: #00629D;
        color: #FFFFFF !important;
        font-weight: 800;
        font-size: 12px;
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
        min-width: 20px;
        height: 2px;
        background-color: #D8D4D7;
    }

    /* =========================================================================
       FORMULÁRIOS, INPUTS, EXPANDERS E UPLOADERS SEM SOBREPOSIÇÃO
       ========================================================================= */
    html body div[data-testid="stForm"],
    html body .sin-login-box {
        background: #FFFFFF !important;
        border-radius: 16px !important;
        padding: 26px 28px 22px 28px !important;
        box-shadow: 0 10px 30px rgba(84, 88, 96, 0.09) !important;
        border: 1px solid #D8D4D7 !important;
        border-top: 4px solid #ED8C00 !important;
        margin-bottom: 16px !important;
    }

    html body details[data-testid="stExpander"] {
        background-color: #FFFFFF !important;
        border: 1px solid #D8D4D7 !important;
        border-radius: 12px !important;
        box-shadow: 0 3px 12px rgba(84, 88, 96, 0.04) !important;
    }
    html body details[data-testid="stExpander"] summary {
        display: flex !important;
        align-items: center !important;
        gap: 10px !important;
        padding: 10px 14px !important;
    }

    /* Inputs e botão de visualizar senha (olho) */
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
    html body div[data-baseweb="input"] button {
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
        color: #545860 !important;
        padding: 0 8px !important;
        min-width: 34px !important;
    }
    html body div[data-baseweb="input"] button:hover {
        color: #ED8C00 !important;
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
       BOTÕES PRINCIPAIS EM LARANJA S.I.N. (#ED8C00)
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
    }

    /* Dropzone de Upload (sem texto duplicado) */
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

    /* Abas (Tabs) */
    html body button[data-baseweb="tab"][aria-selected="true"] {
        color: #545860 !important;
        font-weight: 800 !important;
    }
    html body div[data-baseweb="tab-highlight"] {
        background-color: #ED8C00 !important;
        height: 3px !important;
    }

    /* Tabelas */
    html body div[data-testid="stDataFrame"] {
        border: 1px solid #D8D4D7 !important;
        border-radius: 12px !important;
        overflow: hidden !important;
        background-color: #FFFFFF !important;
    }

    /* Corrige quebra de linha nos labels dos uploaders e checkboxes em colunas */
    html body [data-testid="column"],
    html body [data-testid="stColumn"] {
        min-width: 0 !important;
    }
    html body [data-testid="stWidgetLabel"],
    html body [data-testid="stWidgetLabel"] p,
    html body [data-testid="stWidgetLabel"] label,
    html body section[data-testid="stFileUploader"] label {
        white-space: normal !important;
        overflow-wrap: break-word !important;
        word-break: break-word !important;
        max-width: 100% !important;
        min-width: 0 !important;
        line-height: 1.35 !important;
    }

    /* Mantém os quadros de Upload alinhados mesmo quando um rótulo tem 2 linhas e o vizinho 1 */
    html body section[data-testid="stFileUploader"] [data-testid="stWidgetLabel"] {
        min-height: 2.9em;
        display: flex;
        align-items: flex-end;
    }

    /* Evita corte com "..." no checkbox da Coluna 3 */
    html body [data-testid="stCheckbox"] label p {
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: unset !important;
        line-height: 1.35 !important;
    }

    /* Rodapé Institucional e Base das Páginas em Vermelho S.I.N. (#C20019) */
    html body .stApp,
    html body [data-testid="stAppViewContainer"] {
        border-bottom: 5px solid #C20019 !important;
    }

    .sin-footer {
        margin-top: 40px !important;
        padding: 14px 22px !important;
        background: linear-gradient(90deg, #C20019 0%, #9E0014 100%) !important;
        border-top: 3px solid #8E0012 !important;
        border-radius: 12px !important;
        text-align: center !important;
        color: #FFFFFF !important;
        font-size: 12.5px !important;
        font-weight: 700 !important;
        letter-spacing: 0.4px !important;
        box-shadow: 0 6px 18px rgba(194, 0, 25, 0.22) !important;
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
    badge: str = "",
    mostrar_stepper: bool = True,
):
    logo_branco = obter_logo_sin_html(altura_px=52, variante="branco")
    fundo_pattern_css = obter_fundo_sin_css()
    badge_html = f'<span class="sin-brand-badge">{badge}</span>' if badge else ""

    html = "\n".join(
        [
            '<div class="sin-brand-banner">',
            f'<div class="sin-brand-pattern" aria-hidden="true" style="background-image: {fundo_pattern_css};"></div>',
            '<div class="sin-brand-inner">',
            f'<div class="sin-brand-logo">{logo_branco}</div>',
            '<div class="sin-brand-sep" aria-hidden="true"></div>',
            '<div class="sin-brand-text">',
            badge_html,
            f'<h1 class="sin-title">{titulo}</h1>',
            f'<p class="sin-subtitle">{subtitulo}</p>',
            "</div>",
            "</div>",
            "</div>",
            '<div class="sin-brand-stripe"></div>',
        ]
    )
    st.markdown(html, unsafe_allow_html=True)
    if mostrar_stepper:
        renderizar_stepper_sin()


def renderizar_rodape_sin(
    texto: str = "S.I.N. Implant System • Soluções • Inovações • Novos Sorrisos",
):
    st.markdown(f'<div class="sin-footer">{texto}</div>', unsafe_allow_html=True)