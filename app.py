import base64
import hmac
import io
import os
import re
import unicodedata
from datetime import datetime
from decimal import Decimal

import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="S.I.N. Implant System | Automação SAP FB75",
    page_icon="💠",
    layout="wide",
)


def encontrar_arquivo_logo() -> str | None:
    """Procura o PNG oficial da S.I.N. em qualquer pasta do repositorio."""
    prioridade = ("s.i.n.-logo-rgb-colorido.png", "s.i.n.-logo-rgb-azul.png")
    for raiz, pastas, arquivos in os.walk("."):
        pastas[:] = [p for p in pastas if not p.startswith(".")]
        mapa_arq = {a.lower(): os.path.join(raiz, a) for a in arquivos}
        for alvo in prioridade:
            if alvo in mapa_arq:
                return mapa_arq[alvo]
        for nome_lower, caminho in mapa_arq.items():
            if ("s.i.n" in nome_lower or "sin-logo" in nome_lower) and nome_lower.endswith(
                (".png", ".jpg", ".jpeg", ".svg")
            ):
                return caminho
    return None


def obter_logo_html(altura_px: int = 58) -> str:
    """Retorna HTML sem recuo da logo oficial S.I.N. (PNG do repo ou SVG vetorial fiel)."""
    caminho_logo = encontrar_arquivo_logo()
    if caminho_logo:
        ext = os.path.splitext(caminho_logo)[1].lower().replace(".", "")
        mime = "svg+xml" if ext == "svg" else ("jpeg" if ext in ("jpg", "jpeg") else "png")
        with open(caminho_logo, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        return (
            f'<img src="data:image/{mime};base64,{b64}" '
            f'alt="S.I.N. Implant System" '
            f'style="height:{altura_px}px; width:auto; object-fit:contain; display:block;">'
        )

    largura_px = int(altura_px * 3.1)
    return (
        f'<svg width="{largura_px}" height="{altura_px}" viewBox="0 0 280 90" xmlns="http://www.w3.org/2000/svg" style="display:block;">'
        '<path d="M50 8 L66 24 C72 30 72 40 66 46 L38 74 C26 74 16 64 16 52 C16 45 19 39 24 34 L50 8 Z" fill="#F39200"/>'
        '<path d="M23 54 L38 69 L52 55 L64 67 C52 79 33 79 21 67 C18 63 20 57 23 54 Z" fill="#B86B0E"/>'
        '<path d="M50 82 L34 66 C28 60 28 50 34 44 L62 16 C74 16 84 26 84 38 C84 45 81 51 76 56 L50 82 Z" fill="#C4161C"/>'
        '<path d="M77 36 L62 21 L48 35 L36 23 C48 11 67 11 79 23 C82 27 80 33 77 36 Z" fill="#8B1116"/>'
        '<rect x="41" y="36" width="18" height="18" transform="rotate(45 50 45)" fill="#FFFFFF"/>'
        '<text x="102" y="61" font-family="Segoe UI, Arial, sans-serif" font-size="46" font-weight="800" fill="#005288" letter-spacing="1.5">S.I.N.</text>'
        "</svg>"
    )


def injetar_css_base():
    css = "\n".join(
        [
            "<style>",
            ".stApp { background-color: #F4F6F9; }",
            'section[data-testid="stSidebar"] { background: linear-gradient(180deg, #005288 0%, #003B63 65%, #002945 100%); border-right: 3px solid #F39200; }',
            'section[data-testid="stSidebar"] * { color: #FFFFFF !important; }',
            'section[data-testid="stSidebar"] div[data-baseweb="input"], section[data-testid="stSidebar"] div[data-baseweb="base-input"] { background-color: #FFFFFF !important; border: 1.5px solid #F39200 !important; border-radius: 8px !important; }',
            'section[data-testid="stSidebar"] input { background-color: #FFFFFF !important; color: #003B63 !important; -webkit-text-fill-color: #003B63 !important; font-weight: 700 !important; }',
            'section[data-testid="stSidebar"] code { background-color: #FFF4E5 !important; color: #005288 !important; font-weight: 800 !important; padding: 2px 8px !important; border-radius: 6px !important; border: 1px solid #F39200 !important; }',
            'section[data-testid="stSidebar"] div[data-baseweb="radio"] label { background-color: rgba(255, 255, 255, 0.08); padding: 8px 12px; border-radius: 8px; margin-bottom: 6px; border: 1px solid rgba(255, 255, 255, 0.14); }',
            'section[data-testid="stSidebar"] button { background-color: #C4161C !important; color: #FFFFFF !important; border: none !important; border-radius: 8px !important; font-weight: 700 !important; }',
            ".sin-header-card { background: #FFFFFF; border-radius: 14px; padding: 22px 28px; margin-bottom: 20px; box-shadow: 0 4px 18px rgba(0, 82, 136, 0.08); border: 1px solid #DCE4EE; position: relative; overflow: hidden; }",
            ".sin-tricolor-bar { position: absolute; top: 0; left: 0; right: 0; height: 6px; background: linear-gradient(90deg, #005288 0%, #005288 55%, #F39200 55%, #F39200 82%, #C4161C 82%, #C4161C 100%); }",
            ".sin-header-flex { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 16px; }",
            ".sin-badge { display: inline-block; background-color: #FFF4E5; color: #B86B00; border: 1px solid #F39200; font-size: 11px; font-weight: 700; letter-spacing: 0.8px; padding: 4px 10px; border-radius: 20px; text-transform: uppercase; margin-bottom: 6px; }",
            ".sin-title { color: #005288; font-size: 26px; font-weight: 800; margin: 0; line-height: 1.2; }",
            ".sin-subtitle { color: #526377; font-size: 14px; margin: 4px 0 0 0; }",
            ".sin-login-box { background: #FFFFFF; border-radius: 14px; padding: 26px 28px 18px 28px; box-shadow: 0 8px 26px rgba(0, 82, 136, 0.12); border: 1px solid #DCE4EE; position: relative; overflow: hidden; margin-bottom: 12px; }",
            ".sin-kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; margin: 14px 0 20px 0; }",
            ".sin-kpi { background: #FFFFFF; border-radius: 12px; padding: 16px 20px; border: 1px solid #DCE4EE; border-left: 5px solid #005288; box-shadow: 0 2px 10px rgba(0, 0, 0, 0.03); }",
            ".sin-kpi.gold { border-left-color: #F39200; }",
            ".sin-kpi.red { border-left-color: #C4161C; }",
            ".sin-kpi.green { border-left-color: #1E8E3E; }",
            ".sin-kpi-label { font-size: 12px; font-weight: 700; color: #5E6E82; text-transform: uppercase; letter-spacing: 0.5px; }",
            ".sin-kpi-value { font-size: 22px; font-weight: 800; color: #005288; margin-top: 4px; }",
            "div.stDownloadButton > button, div[data-testid='stFormSubmitButton'] > button { background: linear-gradient(90deg, #005288 0%, #006BB3 100%) !important; color: #FFFFFF !important; font-weight: 700 !important; font-size: 15px !important; padding: 11px 24px !important; border-radius: 10px !important; border: none !important; border-bottom: 3px solid #F39200 !important; box-shadow: 0 4px 12px rgba(0, 82, 136, 0.25) !important; width: 100%; }",
            "div.stDownloadButton > button:hover, div[data-testid='stFormSubmitButton'] > button:hover { background: linear-gradient(90deg, #003E68 0%, #005288 100%) !important; }",
            'section[data-testid="stFileUploader"] { background-color: #FFFFFF; border: 2px dashed #005288; border-radius: 12px; padding: 12px; }',
            ".sin-footer { margin-top: 36px; padding-top: 14px; border-top: 1px solid #DCE4EE; text-align: center; color: #6B7B8F; font-size: 12px; }",
            "</style>",
        ]
    )
    st.markdown(css, unsafe_allow_html=True)


def _comparar_seguro(val_a: str, val_b: str) -> bool:
    """Compara strings em tempo constante com suporte completo a UTF-8."""
    if not val_a or not val_b:
        return False
    return hmac.compare_digest(val_a.encode("utf-8"), val_b.encode("utf-8"))


def obter_senha_cofre() -> str:
    """
    Lê a senha exclusivamente de st.secrets (ou variável de ambiente),
    sem nenhuma credencial armazenada no código-fonte.
    Aceita [auth] -> password/senha ou chave na raiz de st.secrets.
    """
    chaves_pass = ("password", "senha", "pass", "pwd")
    try:
        secrets_dict = dict(st.secrets)
    except Exception:
        secrets_dict = {}

    secao_auth = None
    for k, v in secrets_dict.items():
        if str(k).strip().lower() == "auth" and hasattr(v, "items"):
            secao_auth = dict(v)
            break

    fontes = [secao_auth, secrets_dict] if secao_auth is not None else [secrets_dict]
    for fonte in fontes:
        fonte_lower = {str(k).strip().lower(): v for k, v in fonte.items()}
        for chave in chaves_pass:
            val = fonte_lower.get(chave)
            if isinstance(val, (str, int, float)) and str(val):
                return str(val)

    return os.getenv("APP_PASSWORD", "")


def verificar_autenticacao():
    """Permite qualquer usuário identificado e valida a senha configurada em st.secrets."""
    if st.session_state.get("autenticado", False):
        return

    st.markdown(
        "<style>section[data-testid='stSidebar'] { display: none; }</style>",
        unsafe_allow_html=True,
    )

    logo_login = obter_logo_html(altura_px=52)
    _, col_centro, _ = st.columns([1, 1.35, 1])

    with col_centro:
        st.markdown("<div style='height: 36px;'></div>", unsafe_allow_html=True)
        card_login = "\n".join(
            [
                '<div class="sin-login-box">',
                '<div class="sin-tricolor-bar"></div>',
                f'<div style="display:flex; justify-content:center; margin-bottom:14px;">{logo_login}</div>',
                '<div style="text-align:center;">',
                '<span class="sin-badge">Acesso Restrito • Contas a Receber</span>',
                '<h2 style="color:#005288; margin:4px 0 4px 0; font-size:22px; font-weight:800;">Automação SAP ECC (FB75)</h2>',
                '<p style="color:#526377; font-size:13px; margin-bottom:0;">Informe seu usuário e a senha de acesso para liberar o painel</p>',
                "</div>",
                "</div>",
            ]
        )
        st.markdown(card_login, unsafe_allow_html=True)

        with st.form("form_login_sin", clear_on_submit=False):
            usuario_inp = st.text_input("Usuário", placeholder="Digite seu usuário (ex.: tnieva)")
            senha_inp = st.text_input("Senha", type="password", placeholder="Digite a senha de acesso")
            entrar = st.form_submit_button("🔐 Acessar Painel SAP FB75")

        if entrar:
            u_dig = usuario_inp.strip().lower()
            senha_cofre = obter_senha_cofre()

            if not u_dig:
                st.warning("Informe seu usuário para identificar a sessão.")
            elif not senha_cofre:
                st.error(
                    "Nenhuma senha configurada em `st.secrets`. No Streamlit Cloud, acesse "
                    "Settings → Secrets e cadastre `[auth]` com `password = \"...\"`."
                )
            elif _comparar_seguro(senha_inp, senha_cofre) or _comparar_seguro(
                senha_inp.strip(), senha_cofre.strip()
            ):
                st.session_state["autenticado"] = True
                st.session_state["usuario_logado"] = u_dig
                st.session_state["hora_login"] = datetime.now().strftime("%d/%m/%Y %H:%M")
                st.rerun()
            else:
                st.error("Senha inválida. Verifique a senha e tente novamente.")

        st.markdown(
            '<div style="text-align:center; color:#6B7B8F; font-size:12px; margin-top:10px;">'
            "🔒 Sessão protegida • Nenhum arquivo fica armazenado no servidor"
            "</div>",
            unsafe_allow_html=True,
        )

    st.stop()


injetar_css_base()
verificar_autenticacao()


def renderizar_cabecalho_executivo():
    logo_header = obter_logo_html(altura_px=60)
    header_html = "\n".join(
        [
            '<div class="sin-header-card">',
            '<div class="sin-tricolor-bar"></div>',
            '<div class="sin-header-flex">',
            "<div>",
            '<span class="sin-badge">S.I.N. Implant System • Contas a Receber</span>',
            '<h1 class="sin-title">Automação SAP ECC — Conciliação & Baixa de Cartões (FB75)</h1>',
            '<p class="sin-subtitle">Cruzamento <strong>Dados_Adquirentes (.xlsm) × Extrato Operadora (.csv)</strong> com atribuição por previsão de pagamento e trava de semáforo verde</p>',
            "</div>",
            f'<div style="background:#FFFFFF; padding:6px 10px; border-radius:10px;">{logo_header}</div>',
            "</div>",
            "</div>",
        ]
    )
    st.markdown(header_html, unsafe_allow_html=True)


renderizar_cabecalho_executivo()


def remover_acentos(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def normalizar_chave_coluna(valor) -> str:
    txt = remover_acentos(str(valor)).strip().upper()
    return re.sub(r"\s+", " ", txt)


def normalizar_id_cliente(valor) -> str:
    if pd.isna(valor):
        return ""
    txt = str(valor).strip()
    if txt.endswith(".0"):
        txt = txt[:-2]
    return re.sub(r"\D", "", txt)


def normalizar_texto(valor) -> str:
    if pd.isna(valor):
        return ""
    txt = str(valor).strip()
    return txt[:-2] if txt.endswith(".0") else txt


def normalizar_codigo_chave(valor) -> str:
    """Normaliza códigos como Pedido e Número de Autorização."""
    txt = normalizar_texto(valor).upper()
    txt = re.sub(r"\s+", "", txt)
    return txt


def chave_sem_zeros(valor) -> str:
    txt = normalizar_codigo_chave(valor)
    sem_zeros = txt.lstrip("0")
    return sem_zeros if sem_zeros else txt


def interpretar_comprovante_10(valor) -> dict:
    """
    Lê REF. HOST2 (XLSM) ou N° DO COMPROVANTE DE VENDAS (CSV), mesmo em notação
    científica (ex.: 4,35E+13), extraindo até os 10 primeiros caracteres da esquerda para a direita.
    """
    if pd.isna(valor):
        return {"raw": "", "prefixo_10": "", "sig_digits": "", "total_len": 0, "is_sci_trunc": False}

    if isinstance(valor, (int, float)):
        if isinstance(valor, float) and valor.is_integer():
            txt = f"{int(valor)}"
        else:
            txt = str(valor).strip()
    else:
        txt = str(valor).strip()

    if not txt:
        return {"raw": "", "prefixo_10": "", "sig_digits": "", "total_len": 0, "is_sci_trunc": False}

    txt_sci = txt.replace(" ", "").replace(",", ".")
    match_sci = re.match(r"^([+-]?\d+(?:\.\d+)?)[eE]([+-]?\d+)$", txt_sci)
    if match_sci:
        try:
            mantissa_str = match_sci.group(1).lstrip("+")
            exp_val = int(match_sci.group(2))
            dec_val = Decimal(txt_sci)
            inteiro_str = format(dec_val.quantize(Decimal("1")), "f")
            digitos_reais = re.sub(r"\D", "", inteiro_str)
            sig_digits = re.sub(r"\D", "", mantissa_str)
            total_len = len(digitos_reais)
            prefixo_10 = digitos_reais[:10]
            is_sci_trunc = (exp_val >= 0) and (len(sig_digits) < min(10, total_len))
            return {
                "raw": txt,
                "prefixo_10": prefixo_10,
                "sig_digits": sig_digits[:10],
                "total_len": total_len,
                "is_sci_trunc": is_sci_trunc,
            }
        except Exception:
            pass

    if re.match(r"^\d+\.0+$", txt):
        txt = txt.split(".")[0]

    limpo = re.sub(r"\s+", "", txt).upper()
    return {
        "raw": txt,
        "prefixo_10": limpo[:10],
        "sig_digits": limpo[:10],
        "total_len": len(limpo),
        "is_sci_trunc": False,
    }


def comprovantes_batem(info_xlsm: dict, info_csv: dict) -> bool:
    """Compara os 10 primeiros caracteres da esquerda para a direita entre REF. HOST2 e Comprovante CSV."""
    p_xlsm = info_xlsm["prefixo_10"]
    p_csv = info_csv["prefixo_10"]
    if not p_xlsm or not p_csv:
        return False

    if p_xlsm == p_csv:
        return True

    if info_csv["is_sci_trunc"] and info_csv["sig_digits"]:
        if info_xlsm["total_len"] == info_csv["total_len"] and p_xlsm.startswith(info_csv["sig_digits"]):
            return True

    if info_xlsm["is_sci_trunc"] and info_xlsm["sig_digits"]:
        if info_xlsm["total_len"] == info_csv["total_len"] and p_csv.startswith(info_xlsm["sig_digits"]):
            return True

    return False


def normalizar_adquirente(valor) -> str:
    """Normaliza operadora/adquirente em maiúsculo sem pontos ou traços (ex.: GETNET, PAGARME, STONE)."""
    txt = remover_acentos(normalizar_texto(valor)).upper()
    txt = re.sub(r"[^A-Z0-9]", "", txt)
    if "GETNET" in txt:
        return "GETNET"
    if "STONE" in txt:
        return "STONE"
    if "PAGARME" in txt:
        return "PAGARME"
    if "REDE" in txt:
        return "REDE"
    if "CIELO" in txt:
        return "CIELO"
    return txt[:50]


def normalizar_bandeira(valor) -> str:
    """Normaliza BANDEIRA (XLSM) e PRODUTO (CSV) para o padrão contábil."""
    b = remover_acentos(normalizar_texto(valor)).upper()
    if "AMEX" in b or "AMERICAN" in b:
        return "AMEX"
    if "VISA" in b:
        return "VISA"
    if "MASTER" in b:
        return "MASTER"
    if "ELO" in b:
        return "ELO"
    if "HIPER" in b:
        return "HIPERCARD"
    return b


def extrair_total_parcelas_csv(serie_parcelas: pd.Series) -> int | None:
    """Interpreta coluna PARCELA do CSV (ex.: '1/3, 2/3, 3/3', '1, 2, 3' ou '3')."""
    valores = [normalizar_texto(v) for v in serie_parcelas if normalizar_texto(v)]
    if not valores:
        return None
    totais_barra = []
    numeros_simples = []
    for v in valores:
        if "/" in v:
            partes = v.split("/")
            dig = re.sub(r"\D", "", partes[-1])
            if dig:
                totais_barra.append(int(dig))
        else:
            dig = re.sub(r"\D", "", v)
            if dig:
                numeros_simples.append(int(dig))
    if totais_barra:
        return max(totais_barra)
    if numeros_simples:
        return max(numeros_simples)
    return None


def limpar_valor_brl(valor) -> float:
    if pd.isna(valor):
        return 0.0
    if isinstance(valor, (int, float)):
        return round(float(valor), 2)
    texto = str(valor).replace("R$", "").strip()
    if not texto:
        return 0.0
    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        return round(float(texto), 2)
    except ValueError:
        return 0.0


def formatar_valor_brl(valor: float) -> str:
    """Formata no padrão brasileiro com milhar e 2 casas decimais: ex. 1.000,00."""
    return f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def converter_data_segura(valor):
    if pd.isna(valor):
        return pd.NaT
    if isinstance(valor, (datetime, pd.Timestamp)):
        return pd.Timestamp(valor)
    txt = str(valor).strip()
    if not txt:
        return pd.NaT
    if re.match(r"^\d{4}-\d{2}-\d{2}", txt):
        return pd.to_datetime(txt, errors="coerce")
    return pd.to_datetime(txt, dayfirst=True, errors="coerce")


def resumir_parcelas_brl(parcelas_lista: list[float]) -> str:
    qtd = len(parcelas_lista)
    if qtd == 1:
        return f"1x de {formatar_valor_brl(parcelas_lista[0])}"
    if len(set(parcelas_lista)) == 1:
        return f"{qtd}x de {formatar_valor_brl(parcelas_lista[0])}"
    valores_fmt = " | ".join(formatar_valor_brl(v) for v in parcelas_lista)
    return f"{qtd}x ({valores_fmt})"


def carregar_aba_com_cabecalho(arquivo, nome_aba: str) -> pd.DataFrame:
    """Detecta automaticamente em qual linha está o cabeçalho real da tabela no Excel."""
    df_bruto = pd.read_excel(arquivo, sheet_name=nome_aba, header=None)
    linha_cabecalho = 0
    for i in range(min(30, len(df_bruto))):
        valores_linha = {normalizar_chave_coluna(v) for v in df_bruto.iloc[i].tolist() if pd.notna(v)}
        if {"STATUS", "PEDIDOS", "VALOR"}.issubset(valores_linha):
            linha_cabecalho = i
            break

    colunas = []
    vistas = set()
    for idx, c in enumerate(df_bruto.iloc[linha_cabecalho]):
        nome = normalizar_chave_coluna(c) if pd.notna(c) else f"COL_{idx}"
        if nome in vistas:
            nome = f"{nome}_{idx}"
        vistas.add(nome)
        colunas.append(nome)

    df_dados = df_bruto.iloc[linha_cabecalho + 1 :].copy()
    df_dados.columns = colunas
    df_dados = df_dados.dropna(how="all")
    return df_dados


def carregar_csv_inteligente(arquivo_csv) -> pd.DataFrame:
    """Lê CSV detectando automaticamente codificação (UTF-8 / Latin-1) e separador (; ou ,)."""
    raw_bytes = arquivo_csv.getvalue()
    texto_decodificado = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
        try:
            texto_decodificado = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue

    if texto_decodificado is None:
        texto_decodificado = raw_bytes.decode("latin1", errors="replace")

    primeiras_linhas = [ln for ln in texto_decodificado.splitlines()[:10] if ln.strip()]
    amostra = "\n".join(primeiras_linhas)
    sep = ";" if amostra.count(";") >= amostra.count(",") else ","

    df_csv = pd.read_csv(io.StringIO(texto_decodificado), sep=sep, dtype=str)
    colunas = []
    vistas = set()
    for idx, c in enumerate(df_csv.columns):
        nome = normalizar_chave_coluna(c) if str(c).strip() else f"COL_{idx}"
        if nome in vistas:
            nome = f"{nome}_{idx}"
        vistas.add(nome)
        colunas.append(nome)

    df_csv.columns = colunas
    df_csv = df_csv.dropna(how="all")
    return df_csv


def localizar_coluna_padrao(colunas_disponiveis: list[str], candidatos: list[str]) -> int:
    for cand in candidatos:
        cand_norm = normalizar_chave_coluna(cand)
        if cand_norm in colunas_disponiveis:
            return colunas_disponiveis.index(cand_norm)
    for cand in candidatos:
        cand_norm = normalizar_chave_coluna(cand)
        for i, col in enumerate(colunas_disponiveis):
            if cand_norm in col:
                return i
    return 0


def encontrar_coluna_xlsm(colunas_xlsm: list[str], candidatos: list[str]) -> str | None:
    for cand in candidatos:
        cand_norm = normalizar_chave_coluna(cand)
        if cand_norm in colunas_xlsm:
            return cand_norm
    for cand in candidatos:
        cand_norm = normalizar_chave_coluna(cand)
        for col in colunas_xlsm:
            if cand_norm in col:
                return col
    return None


def gerar_excel_divergencias(df_div: pd.DataFrame) -> bytes:
    """Gera planilha Excel formatada com os lançamentos que não bateram para investigação."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df_div.to_excel(writer, index=False, sheet_name="Divergencias_Conciliacao")
        ws = writer.sheets["Divergencias_Conciliacao"]
        for col_cells in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col_cells)
            ws.column_dimensions[col_cells[0].column_letter].width = min(max_len + 4, 52)
    return buffer.getvalue()


def esc_vbs(texto: str) -> str:
    return str(texto).replace('"', '""')


def gerar_script_vbs(itens_prontos: list[dict], pre_editar: bool, usuario_painel: str) -> bytes:
    modo_str = "True" if pre_editar else "False"
    linhas = [
        "Option Explicit",
        "",
        "Dim SapGuiAuto, application, connection, session",
        "Dim fso, logFile, scriptDir, totalOk, totalErro, listaDocsMsg",
        "Dim dtAgora, stampArq, nomeRelatorio, usuarioSapAtivo, ambienteSap",
        f"Dim preEditar : preEditar = {modo_str}",
        f'Dim usuarioPainel : usuarioPainel = "{esc_vbs(usuario_painel.upper())}"',
        'totalOk = 0 : totalErro = 0 : listaDocsMsg = ""',
        "",
        "On Error Resume Next",
        'Set SapGuiAuto = GetObject("SAPGUI")',
        "If Err.Number <> 0 Or SapGuiAuto Is Nothing Then",
        '    MsgBox "SAP Logon nao encontrado. Abra o SAP e faca login antes de rodar.", vbCritical, "Erro SAP"',
        "    WScript.Quit",
        "End If",
        "Set application = SapGuiAuto.GetScriptingEngine",
        "Set connection = application.Children(0)",
        "Set session = connection.Children(0)",
        'usuarioSapAtivo = "" : ambienteSap = ""',
        "usuarioSapAtivo = UCase(Trim(session.Info.User))",
        'ambienteSap = session.Info.SystemName & "-" & session.Info.Client',
        'If usuarioSapAtivo = "" Then usuarioSapAtivo = usuarioPainel',
        "Err.Clear",
        "On Error GoTo 0",
        "",
        'Set fso = CreateObject("Scripting.FileSystemObject")',
        "scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)",
        "dtAgora = Now()",
        'stampArq = Year(dtAgora) & Right("0" & Month(dtAgora), 2) & Right("0" & Day(dtAgora), 2) & "_" & Right("0" & Hour(dtAgora), 2) & Right("0" & Minute(dtAgora), 2) & Right("0" & Second(dtAgora), 2)',
        'nomeRelatorio = "resultado_fb75_" & stampArq & ".txt"',
        'Set logFile = fso.CreateTextFile(scriptDir & "\\" & nomeRelatorio, True, False)',
        'logFile.WriteLine "Usuario_SAP;Ambiente_SAP;Linha_Excel;Cliente;Referencia_Pedido;Valor_Total;Parcelas;Numero_Documento_SAP;Status;Detalhe_SAP"',
        "",
        "Function ExtrairNumDocumento(textoMsg)",
        "    Dim regex, matches",
        '    ExtrairNumDocumento = ""',
        "    On Error Resume Next",
        '    Set regex = CreateObject("VBScript.RegExp")',
        '    regex.Pattern = "\\b\\d{7,12}\\b"',
        "    regex.Global = False",
        "    Set matches = regex.Execute(textoMsg)",
        "    If matches.Count > 0 Then",
        "        ExtrairNumDocumento = matches(0).Value",
        "    End If",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Sub ConfirmarAvisos()",
        "    Dim k, mType",
        "    On Error Resume Next",
        "    For k = 1 To 3",
        '        If session.ActiveWindow.Name = "wnd[1]" Then',
        '            session.findById("wnd[1]").sendVKey 0',
        "        End If",
        '        mType = UCase(session.findById("wnd[0]/sbar").MessageType)',
        '        If mType = "W" Or mType = "I" Then',
        '            session.findById("wnd[0]").sendVKey 0',
        "        Else",
        "            Exit For",
        "        End If",
        "    Next",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Sub",
        "",
        "Function FindControlByName(container, partName)",
        "    Dim i, cnt, cName, found",
        "    Set FindControlByName = Nothing",
        "    If container Is Nothing Then Exit Function",
        "    On Error Resume Next",
        "    Err.Clear",
        "    cName = container.Name",
        "    If Err.Number = 0 Then",
        "        If InStr(1, cName, partName, vbTextCompare) > 0 Then",
        "            Set FindControlByName = container",
        "            On Error GoTo 0",
        "            Exit Function",
        "        End If",
        "    End If",
        "    Err.Clear",
        "    cnt = -1",
        "    cnt = container.Children.Count",
        "    If Err.Number = 0 And cnt > 0 Then",
        "        For i = 0 To cnt - 1",
        "            Set found = FindControlByName(container.Children.ElementAt(i), partName)",
        "            If Not found Is Nothing Then",
        "                Set FindControlByName = found",
        "                On Error GoTo 0",
        "                Exit Function",
        "            End If",
        "        Next",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Function SelectTabByText(container, titlePart)",
        "    Dim i, cnt, cType, cText",
        "    SelectTabByText = False",
        "    If container Is Nothing Then Exit Function",
        "    On Error Resume Next",
        "    Err.Clear",
        "    cType = container.Type",
        "    cText = container.Text",
        '    If Err.Number = 0 And cType = "GuiTab" Then',
        "        If InStr(1, cText, titlePart, vbTextCompare) > 0 Then",
        "            container.select",
        "            SelectTabByText = (Err.Number = 0)",
        "            Err.Clear",
        "            On Error GoTo 0",
        "            Exit Function",
        "        End If",
        "    End If",
        "    Err.Clear",
        "    cnt = -1",
        "    cnt = container.Children.Count",
        "    If Err.Number = 0 And cnt > 0 Then",
        "        For i = 0 To cnt - 1",
        "            If SelectTabByText(container.Children.ElementAt(i), titlePart) Then",
        "                SelectTabByText = True",
        "                On Error GoTo 0",
        "                Exit Function",
        "            End If",
        "        Next",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Function OpenTab(tabCode, titlePart)",
        "    Dim usrObj, tabCtrl",
        '    Set usrObj = session.findById("wnd[0]/usr")',
        "    Set tabCtrl = FindControlByName(usrObj, tabCode)",
        "    If Not tabCtrl Is Nothing Then",
        "        On Error Resume Next",
        "        Err.Clear",
        "        tabCtrl.select",
        "        If Err.Number = 0 Then",
        "            OpenTab = True",
        "            On Error GoTo 0",
        "            Exit Function",
        "        End If",
        "        Err.Clear",
        "        On Error GoTo 0",
        "    End If",
        "    OpenTab = SelectTabByText(usrObj, titlePart)",
        "End Function",
        "",
        "Function FindEditableField(container, partName)",
        "    Dim i, cnt, cName, cId, isChangeable, found",
        "    Set FindEditableField = Nothing",
        "    If container Is Nothing Then Exit Function",
        "    On Error Resume Next",
        "    Err.Clear",
        "    cName = container.Name",
        "    cId = container.Id",
        "    isChangeable = False",
        "    isChangeable = container.Changeable",
        "    If Err.Number = 0 And isChangeable Then",
        "        If InStr(1, cName, partName, vbTextCompare) > 0 Or InStr(1, cId, partName, vbTextCompare) > 0 Then",
        "            Set FindEditableField = container",
        "            On Error GoTo 0",
        "            Exit Function",
        "        End If",
        "    End If",
        "    Err.Clear",
        "    cnt = -1",
        "    cnt = container.Children.Count",
        "    If Err.Number = 0 And cnt > 0 Then",
        "        For i = 0 To cnt - 1",
        "            Set found = FindEditableField(container.Children.ElementAt(i), partName)",
        "            If Not found Is Nothing Then",
        "                Set FindEditableField = found",
        "                On Error GoTo 0",
        "                Exit Function",
        "            End If",
        "        Next",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Function SetFieldText(container, partName, valText)",
        "    Dim ctrl",
        "    Set ctrl = FindEditableField(container, partName)",
        "    If Not ctrl Is Nothing Then",
        "        On Error Resume Next",
        "        Err.Clear",
        "        ctrl.text = valText",
        "        SetFieldText = (Err.Number = 0)",
        "        Err.Clear",
        "        On Error GoTo 0",
        "    Else",
        "        SetFieldText = False",
        "    End If",
        "End Function",
        "",
        "Function DumpVisibleCols(tbl, rowIdx)",
        "    Dim c, cellObj, colObj, cTitle, cName, res",
        '    res = ""',
        "    On Error Resume Next",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Err.Clear",
        '        cTitle = "" : cName = ""',
        "        Set colObj = tbl.Columns.ElementAt(c)",
        "        If Err.Number = 0 And Not colObj Is Nothing Then cTitle = Trim(colObj.Title)",
        "        Err.Clear",
        "        Set cellObj = tbl.GetCell(rowIdx, c)",
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        "            cName = cellObj.Name",
        '            res = res & "[" & c & ":" & cTitle & "=" & cName & "]"',
        "        End If",
        "    Next",
        "    On Error GoTo 0",
        "    DumpVisibleCols = res",
        "End Function",
        "",
        "Function SetCellDirect(tbl, techName, rowIdx, valText)",
        "    Dim cellObj, c, cName, cId, canEdit",
        "    On Error Resume Next",
        "    ' 1. Busca em todas as colunas visiveis pelo ID tecnico exato (prefixo txt ou ctxt)",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Err.Clear",
        '        Set cellObj = session.findById(tbl.Id & "/txt" & techName & "[" & c & "," & rowIdx & "]")',
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        "            cellObj.text = valText",
        "            If Err.Number = 0 Then",
        "                SetCellDirect = True",
        "                On Error GoTo 0",
        "                Exit Function",
        "            End If",
        "        End If",
        "        Err.Clear",
        '        Set cellObj = session.findById(tbl.Id & "/ctxt" & techName & "[" & c & "," & rowIdx & "]")',
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        "            cellObj.text = valText",
        "            If Err.Number = 0 Then",
        "                SetCellDirect = True",
        "                On Error GoTo 0",
        "                Exit Function",
        "            End If",
        "        End If",
        "    Next",
        "    ' 2. Busca via GetCell(rowIdx, c) inspecionando Name/Id do controle editavel",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Err.Clear",
        "        Set cellObj = tbl.GetCell(rowIdx, c)",
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        "            canEdit = False : cName = \"\" : cId = \"\"",
        "            canEdit = cellObj.Changeable",
        "            cName = cellObj.Name",
        "            cId = cellObj.Id",
        "            If canEdit And (InStr(1, cName, techName, vbTextCompare) > 0 Or InStr(1, cId, techName, vbTextCompare) > 0) Then",
        "                cellObj.text = valText",
        "                If Err.Number = 0 Then",
        "                    SetCellDirect = True",
        "                    On Error GoTo 0",
        "                    Exit Function",
        "                End If",
        "            End If",
        "        End If",
        "    Next",
        "    SetCellDirect = False",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Function SetTextoItemCell(tbl, rowIdx, valText)",
        "    Dim c, cellObj, colObj, cTitle, cName, cId, canEdit, colDtEfetiva, nextCell, nName, nCanEdit",
        "    ' NUNCA preenche Dt. efetiva (VALUT) nem Domicilio fiscal (TXJCD) - apenas Texto (SGTXT) ao lado de Dt. efetiva",
        "    If SetCellDirect(tbl, \"ACGL_ITEM-SGTXT\", rowIdx, valText) Then",
        "        SetTextoItemCell = True",
        "        Exit Function",
        "    End If",
        "    On Error Resume Next",
        "    ' Busca pelo titulo exato da coluna 'Texto' (ignorando 'Texto breve') ou pelo sufixo SGTXT",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Err.Clear",
        "        Set cellObj = tbl.GetCell(rowIdx, c)",
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        "            canEdit = False : cName = \"\" : cId = \"\" : cTitle = \"\"",
        "            canEdit = cellObj.Changeable",
        "            cName = cellObj.Name",
        "            cId = cellObj.Id",
        "            Set colObj = tbl.Columns.ElementAt(c)",
        "            If Not colObj Is Nothing Then cTitle = Trim(colObj.Title)",
        "            If canEdit And InStr(1, cName, \"TXJCD\", vbTextCompare) = 0 And InStr(1, cName, \"VALUT\", vbTextCompare) = 0 Then",
        "                If InStr(1, cName, \"SGTXT\", vbTextCompare) > 0 Or InStr(1, cId, \"SGTXT\", vbTextCompare) > 0 Or LCase(cTitle) = \"texto\" Then",
        "                    cellObj.text = valText",
        "                    If Err.Number = 0 Then",
        "                        SetTextoItemCell = True",
        "                        On Error GoTo 0",
        "                        Exit Function",
        "                    End If",
        "                End If",
        "            End If",
        "        End If",
        "    Next",
        "    ' Busca pela posicao imediatamente a direita de Dt. efetiva (VALUT), pulando Dt. efetiva sem preencher",
        "    colDtEfetiva = -1",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Err.Clear",
        "        Set cellObj = tbl.GetCell(rowIdx, c)",
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        "            cName = cellObj.Name : cTitle = \"\"",
        "            Set colObj = tbl.Columns.ElementAt(c)",
        "            If Not colObj Is Nothing Then cTitle = Trim(colObj.Title)",
        "            If InStr(1, cName, \"VALUT\", vbTextCompare) > 0 Or InStr(1, LCase(cTitle), \"efetiva\") > 0 Then",
        "                colDtEfetiva = c",
        "                Exit For",
        "            End If",
        "        End If",
        "    Next",
        "    If colDtEfetiva >= 0 And (colDtEfetiva + 1) < tbl.Columns.Count Then",
        "        Err.Clear",
        "        Set nextCell = tbl.GetCell(rowIdx, colDtEfetiva + 1)",
        "        If Err.Number = 0 And Not nextCell Is Nothing Then",
        "            nCanEdit = False : nName = \"\"",
        "            nCanEdit = nextCell.Changeable",
        "            nName = nextCell.Name",
        "            If nCanEdit And InStr(1, nName, \"TXJCD\", vbTextCompare) = 0 And InStr(1, nName, \"VALUT\", vbTextCompare) = 0 Then",
        "                nextCell.text = valText",
        "                If Err.Number = 0 Then",
        "                    SetTextoItemCell = True",
        "                    On Error GoTo 0",
        "                    Exit Function",
        "                End If",
        "            End If",
        "        End If",
        "    End If",
        "    SetTextoItemCell = False",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Sub SetComboDebito(tbl, rowIdx)",
        "    Dim fullId, cmbObj, c",
        "    On Error Resume Next",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Err.Clear",
        '        fullId = tbl.Id & "/cmbACGL_ITEM-SHKZG[" & c & "," & rowIdx & "]"',
        "        Set cmbObj = session.findById(fullId)",
        "        If Err.Number = 0 And Not cmbObj Is Nothing Then",
        '            cmbObj.key = "S"',
        "            Err.Clear",
        "            On Error GoTo 0",
        "            Exit Sub",
        "        End If",
        "    Next",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Sub",
        "",
        "Sub ProcessarFB75(linhaEx, empresa, cliente, dd, mm, aaaa, refPed, valTotStr, txtCab, ctaRazao, parcelasLista, atribuicoesLista, textosItensLista)",
        "    On Error Resume Next",
        "    Err.Clear",
        '    session.findById("wnd[0]/tbar[0]/okcd").text = "/nFB75"',
        '    session.findById("wnd[0]").sendVKey 0',
        "",
        '    If session.ActiveWindow.Name = "wnd[1]" Then',
        "        Dim campoEmp",
        '        Set campoEmp = FindEditableField(session.findById("wnd[1]"), "BUKRS")',
        "        If campoEmp Is Nothing Then",
        '            session.findById("wnd[1]/usr/btnSPOP-OPTION1").press',
        "            If Err.Number <> 0 Then",
        "                Err.Clear",
        '                session.findById("wnd[1]").sendVKey 0',
        "            End If",
        "        End If",
        "    End If",
        "",
        '    If session.ActiveWindow.Name = "wnd[1]" Then',
        '        session.findById("wnd[1]/usr/ctxtBKPF-BUKRS").text = empresa',
        '        session.findById("wnd[1]").sendVKey 0',
        "    End If",
        "",
        "    Dim usr, ctrlBudat, dataTela, sep, dataSap",
        "    Dim okCli, okRef, okValCab, okTxt",
        '    Set usr = session.findById("wnd[0]/usr")',
        '    Set ctrlBudat = FindEditableField(usr, "INVFO-BUDAT")',
        '    dataTela = ""',
        "    If Not ctrlBudat Is Nothing Then dataTela = Trim(ctrlBudat.text)",
        '    If InStr(dataTela, "/") > 0 Then sep = "/" Else sep = "."',
        "    dataSap = dd & sep & mm & sep & aaaa",
        "",
        "    ' 1. Aba Dados Basicos (Cabecalho -> Texto = CREDITO <BANDEIRA>)",
        '    okCli = SetFieldText(usr, "INVFO-ACCNT", cliente)',
        '    Call SetFieldText(usr, "INVFO-BLDAT", dataSap)',
        '    okRef = SetFieldText(usr, "INVFO-XBLNR", refPed)',
        '    Call SetFieldText(usr, "INVFO-BUDAT", dataSap)',
        '    okValCab = SetFieldText(usr, "INVFO-WRBTR", valTotStr)',
        '    Call SetFieldText(usr, "INVFO-WAERS", "BRL")',
        '    okTxt = SetFieldText(usr, "INVFO-SGTXT", txtCab)',
        "",
        "    If (Not okCli) Or (Not okRef) Or (Not okValCab) Or (Not okTxt) Then",
        '        logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";0;;ERRO_CABECALHO;CliOk=" & okCli & " | RefOk=" & okRef & " | MontanteOk=" & okValCab & " | TextoOk=" & okTxt',
        "        totalErro = totalErro + 1",
        "        On Error GoTo 0",
        "        Exit Sub",
        "    End If",
        "",
        "    Dim chkIva",
        '    Set chkIva = FindEditableField(usr, "INVFO-XMWST")',
        "    If Not chkIva Is Nothing Then",
        "        If chkIva.Selected Then chkIva.Selected = False",
        "    End If",
        "",
        "    ' 2. Grade de Itens (SAPLFSKBTABLE): Atribuicao = Bandeira + Previsao Pagto | Pula Dt. efetiva | Texto = Operadora CSV",
        "    Dim tbl, visRows, idx, linVis, arrParc, arrAtrib, arrTxtItem, hPosOrig",
        "    Dim okCta, okVal, okAtrib, okTxtItem",
        '    Set tbl = FindControlByName(usr, "SAPLFSKBTABLE")',
        "    If tbl Is Nothing Then",
        '        logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";0;;ERRO_GRADE;Tabela SAPLFSKBTABLE nao localizada"',
        "        totalErro = totalErro + 1",
        "        On Error GoTo 0",
        "        Exit Sub",
        "    End If",
        "",
        "    visRows = tbl.VisibleRowCount",
        "    If visRows <= 0 Then visRows = 4",
        '    arrParc = Split(parcelasLista, "|")',
        '    arrAtrib = Split(atribuicoesLista, "|")',
        '    arrTxtItem = Split(textosItensLista, "|")',
        "",
        "    For idx = 0 To UBound(arrParc)",
        "        If idx > 0 And (idx Mod visRows = 0) Then",
        '            session.findById("wnd[0]").sendVKey 0',
        '            Set usr = session.findById("wnd[0]/usr")',
        '            Set tbl = FindControlByName(usr, "SAPLFSKBTABLE")',
        "            tbl.verticalScrollbar.Position = idx",
        '            Set tbl = FindControlByName(usr, "SAPLFSKBTABLE")',
        "        End If",
        "        linVis = idx - tbl.verticalScrollbar.Position",
        "",
        '        okCta = SetCellDirect(tbl, "ACGL_ITEM-HKONT", linVis, ctaRazao)',
        "        Call SetComboDebito(tbl, linVis)",
        '        okVal = SetCellDirect(tbl, "ACGL_ITEM-WRBTR", linVis, arrParc(idx))',
        '        okAtrib = SetCellDirect(tbl, "ACGL_ITEM-ZUONR", linVis, arrAtrib(idx))',
        "        ' Pula Dt. efetiva (VALUT) e preenche Texto (ACGL_ITEM-SGTXT) com a operadora do CSV",
        "        okTxtItem = SetTextoItemCell(tbl, linVis, arrTxtItem(idx))",
        "        If Not okTxtItem Then",
        "            Err.Clear",
        "            hPosOrig = tbl.horizontalScrollbar.Position",
        "            tbl.horizontalScrollbar.Position = hPosOrig + 3",
        '            Set usr = session.findById("wnd[0]/usr")',
        '            Set tbl = FindControlByName(usr, "SAPLFSKBTABLE")',
        "            okTxtItem = SetTextoItemCell(tbl, linVis, arrTxtItem(idx))",
        "            tbl.horizontalScrollbar.Position = hPosOrig",
        '            Set usr = session.findById("wnd[0]/usr")',
        '            Set tbl = FindControlByName(usr, "SAPLFSKBTABLE")',
        "        End If",
        "",
        "        If (Not okCta) Or (Not okVal) Or (Not okAtrib) Or (Not okTxtItem) Then",
        '            logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";" & (UBound(arrParc) + 1) & ";;ERRO_CELULA;Parcela=" & (idx + 1) & " | CtaOk=" & okCta & " | ValOk=" & okVal & " | AtribOk=" & okAtrib & " | TextoItemOk=" & okTxtItem & " | Cols=" & DumpVisibleCols(tbl, linVis)',
        "            totalErro = totalErro + 1",
        "            On Error GoTo 0",
        "            Exit Sub",
        "        End If",
        "    Next",
        "",
        "    ' 3. Valida no SAP (Enter) e confirma avisos amarelos (W/I)",
        '    session.findById("wnd[0]").sendVKey 0',
        "    Call ConfirmarAvisos()",
        "",
        "    ' 4. Verifica semaforo verde (S_TL_G)",
        '    Set usr = session.findById("wnd[0]/usr")',
        "    Dim ctrlAmpel, iconTxt, tipTxt, msgSap, msgType, verdeOk, numDoc",
        '    Set ctrlAmpel = FindControlByName(usr, "AMPEL")',
        '    iconTxt = "" : tipTxt = ""',
        "    If Not ctrlAmpel Is Nothing Then",
        "        iconTxt = UCase(ctrlAmpel.IconName)",
        "        tipTxt = LCase(ctrlAmpel.Tooltip)",
        "    End If",
        "",
        '    If InStr(iconTxt, "S_TL_G") = 0 And InStr(iconTxt, "GREEN") = 0 Then',
        '        session.findById("wnd[0]").sendVKey 0',
        "        Call ConfirmarAvisos()",
        '        Set usr = session.findById("wnd[0]/usr")',
        '        Set ctrlAmpel = FindControlByName(usr, "AMPEL")',
        "        If Not ctrlAmpel Is Nothing Then",
        "            iconTxt = UCase(ctrlAmpel.IconName)",
        "            tipTxt = LCase(ctrlAmpel.Tooltip)",
        "        End If",
        "    End If",
        "",
        '    msgSap = session.findById("wnd[0]/sbar").Text',
        '    msgType = UCase(session.findById("wnd[0]/sbar").MessageType)',
        '    verdeOk = (InStr(iconTxt, "S_TL_G") > 0 Or InStr(iconTxt, "GREEN") > 0 Or InStr(iconTxt, "08") > 0 Or InStr(tipTxt, "verde") > 0 Or InStr(tipTxt, "green") > 0)',
        "",
        '    If verdeOk And (msgType <> "E") Then',
        "        ' 5. Aba Pagamentos -> FrmPgto = 8 (habilita somente apos semaforo verde)",
        "        Dim okAbaPag, okFrmPgto",
        '        okAbaPag = OpenTab("tabpPAYM", "Pagament")',
        "        Call ConfirmarAvisos()",
        '        Set usr = session.findById("wnd[0]/usr")',
        '        okFrmPgto = SetFieldText(usr, "INVFO-ZLSCH", "8")',
        "",
        "        If (Not okAbaPag) Or (Not okFrmPgto) Then",
        '            msgSap = session.findById("wnd[0]/sbar").Text',
        '            logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";" & (UBound(arrParc) + 1) & ";;ERRO_ABA_PAGAMENTOS;AbaPagOk=" & okAbaPag & " | FrmPgtoOk=" & okFrmPgto & " | Msg=" & msgSap',
        "            totalErro = totalErro + 1",
        "            On Error GoTo 0",
        "            Exit Sub",
        "        End If",
        "",
        "        ' 6. Aba Detalhe -> Atribuicao = CONCILIACAO CAR",
        "        Dim okAbaDet, okAtribDet",
        '        okAbaDet = OpenTab("tabpDETAIL", "Detalh")',
        "        Call ConfirmarAvisos()",
        '        Set usr = session.findById("wnd[0]/usr")',
        '        okAtribDet = SetFieldText(usr, "INVFO-ZUONR", "CONCILIAÇÃO CAR")',
        "",
        "        If (Not okAbaDet) Or (Not okAtribDet) Then",
        '            msgSap = session.findById("wnd[0]/sbar").Text',
        '            logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";" & (UBound(arrParc) + 1) & ";;ERRO_ABA_DETALHE;AbaDetOk=" & okAbaDet & " | AtribDetOk=" & okAtribDet & " | Msg=" & msgSap',
        "            totalErro = totalErro + 1",
        "            On Error GoTo 0",
        "            Exit Sub",
        "        End If",
        "",
        "        ' 7. Salva com Ctrl+S (sendVKey 11) ou Pre-editar",
        "        If preEditar Then",
        '            session.findById("wnd[0]/tbar[1]/btn[13]").press',
        "        Else",
        '            session.findById("wnd[0]").sendVKey 11',
        "        End If",
        "",
        "        Call ConfirmarAvisos()",
        '        msgSap = session.findById("wnd[0]/sbar").Text',
        '        msgType = UCase(session.findById("wnd[0]/sbar").MessageType)',
        "        numDoc = ExtrairNumDocumento(msgSap)",
        "",
        '        If msgType <> "E" And (numDoc <> "" Or InStr(LCase(msgSap), "gravado") > 0 Or InStr(LCase(msgSap), "posted") > 0) Then',
        '            logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";" & (UBound(arrParc) + 1) & ";" & numDoc & ";SUCESSO;" & msgSap',
        "            totalOk = totalOk + 1",
        "            If totalOk <= 15 Then",
        '                listaDocsMsg = listaDocsMsg & vbCrLf & "Cliente " & cliente & " | Pedido " & refPed & " -> Doc: " & numDoc',
        "            End If",
        "        Else",
        '            logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";" & (UBound(arrParc) + 1) & ";;ERRO_AO_SALVAR;Icone=" & iconTxt & " | Msg=" & msgSap',
        "            totalErro = totalErro + 1",
        "        End If",
        "    Else",
        '        logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";" & (UBound(arrParc) + 1) & ";;BLOQUEADO_SEMAFORO;Icone=" & iconTxt & " | Msg=" & msgSap',
        "        totalErro = totalErro + 1",
        "    End If",
        "    On Error GoTo 0",
        "End Sub",
        "",
        "' === INICIO DO LOTE ===",
    ]

    for item in itens_prontos:
        dt = item["data_venda_dt"]
        parcelas_str = "|".join(formatar_valor_brl(v) for v in item["parcelas_lista"])
        atribuicoes_str = "|".join(esc_vbs(a) for a in item["atribuicoes_lista"])
        textos_itens_str = "|".join(esc_vbs(t) for t in item["textos_itens_lista"])
        chamada = (
            f'ProcessarFB75 "{item["Linha_Excel"]}", '
            f'"{esc_vbs(item["empresa"])}", '
            f'"{esc_vbs(item["cliente_sap"])}", '
            f'"{dt.strftime("%d")}", "{dt.strftime("%m")}", "{dt.strftime("%Y")}", '
            f'"{esc_vbs(item["referencia"][:16])}", '
            f'"{formatar_valor_brl(item["valor_total_num"])}", '
            f'"{esc_vbs(item["texto"][:50])}", '
            f'"{esc_vbs(item["conta_razao"])}", '
            f'"{parcelas_str}", '
            f'"{atribuicoes_str}", '
            f'"{textos_itens_str}"'
        )
        linhas.append(chamada)

    linhas.extend(
        [
            "",
            "logFile.Close",
            'MsgBox "Processamento concluido!" & vbCrLf & "Usuario SAP: " & usuarioSapAtivo & " (" & ambienteSap & ")" & vbCrLf & "Sucesso: " & totalOk & vbCrLf & "Bloqueados/Erros: " & totalErro & listaDocsMsg & vbCrLf & vbCrLf & "Relatorio salvo em: " & nomeRelatorio, vbInformation, "Automacao FB75"',
        ]
    )

    return "\r\n".join(linhas).encode("cp1252", errors="replace")


# --- BARRA LATERAL ---
with st.sidebar:
    st.markdown(
        '<div style="background:#FFFFFF; padding:10px 14px; border-radius:10px; margin-bottom:14px; display:flex; justify-content:center;">'
        f"{obter_logo_html(altura_px=38)}"
        "</div>",
        unsafe_allow_html=True,
    )
    usuario_atual = st.session_state.get("usuario_logado", "tnieva").upper()
    st.markdown(f"👤 **Sessão ativa:** `{usuario_atual}`")
    if st.button("🔒 Sair / Limpar Sessão", use_container_width=True):
        st.session_state.clear()
        st.rerun()

    st.markdown("---")
    st.markdown("### ⚙️ Parâmetros SAP ECC")
    empresa = st.text_input("Empresa", value="1000")
    filtro_status = st.text_input("Filtrar coluna STATUS por", value="Creditar")
    apenas_confirmadas = st.checkbox("Exigir STATUS TRANSACAO = Confirmada", value=True)
    modo_acao = st.radio(
        "Ação após Bola Verde",
        ["Gravar definitivo (Ctrl+S)", "Pré-editar (conferência)"],
    )
    st.markdown("---")
    st.caption("S.I.N. Implant System\nAutomação Contas a Receber")

# --- DE-PARA FBL3N ---
with st.expander("🏦 Contas do Razão (FBL3N) por Bandeira", expanded=False):
    df_de_para = st.data_editor(
        pd.DataFrame(
            [
                {"BANDEIRA": "AMEX", "CONTA_RAZAO": "112023"},
                {"BANDEIRA": "VISA", "CONTA_RAZAO": "112025"},
                {"BANDEIRA": "MASTER", "CONTA_RAZAO": "112026"},
                {"BANDEIRA": "ELO", "CONTA_RAZAO": "112028"},
            ]
        ),
        num_rows="dynamic",
        use_container_width=True,
    )

mapa_contas = {
    normalizar_bandeira(r["BANDEIRA"]): normalizar_id_cliente(r["CONTA_RAZAO"])
    for _, r in df_de_para.iterrows()
    if normalizar_bandeira(r["BANDEIRA"])
}

# --- CARREGAMENTO DOS DOIS ARQUIVOS ---
col_up1, col_up2 = st.columns(2)
with col_up1:
    arquivo_xlsm = st.file_uploader(
        "📂 1. Planilha Excel Adquirentes (.xlsm / .xlsx)",
        type=["xlsx", "xls", "xlsm"],
    )
with col_up2:
    arquivo_csv = st.file_uploader(
        "📄 2. Arquivo CSV da Operadora (.csv)",
        type=["csv"],
    )

if arquivo_xlsm and not arquivo_csv:
    st.info("Carregue também o **Arquivo CSV da Operadora (.csv)** ao lado para iniciar o batimento e liberar a baixa.")

if arquivo_xlsm and arquivo_csv:
    excel = pd.ExcelFile(arquivo_xlsm)

    idx_padrao = 0
    for i, nome_aba in enumerate(excel.sheet_names):
        nome_limpo = nome_aba.strip().lower().replace("_", " ")
        if "dados" in nome_limpo and "adquirente" in nome_limpo:
            idx_padrao = i
            break
        if "adquirente" in nome_limpo:
            idx_padrao = i

    aba_selecionada = st.selectbox("Aba de origem no Excel", excel.sheet_names, index=idx_padrao)
    df_adq = carregar_aba_com_cabecalho(arquivo_xlsm, aba_selecionada)
    df_csv_raw = carregar_csv_inteligente(arquivo_csv)

    colunas_obrigatorias_xlsm = {"STATUS", "SAP", "VALOR", "PEDIDOS", "BANDEIRA", "PARCELAS", "TRANSACAO"}
    faltantes_xlsm = colunas_obrigatorias_xlsm - set(df_adq.columns)
    if faltantes_xlsm:
        st.error(
            f"A aba '{aba_selecionada}' não contém as colunas esperadas: {', '.join(sorted(faltantes_xlsm))}. "
            f"Selecione a aba 'Dados_Adquirentes' acima."
        )
        st.stop()

    cols_xlsm_list = list(df_adq.columns)
    col_xlsm_adquirente = encontrar_coluna_xlsm(cols_xlsm_list, ["ADQUIRENTE"])
    col_xlsm_ref_host2 = encontrar_coluna_xlsm(cols_xlsm_list, ["REF. HOST2", "REF HOST2", "REF.HOST2"])

    # Mapeamento automatico das 8 colunas do CSV conforme De-Para oficial
    cols_csv = list(df_csv_raw.columns)
    with st.expander("🔗 Mapeamento de Colunas do CSV (Automático — ajuste apenas se necessário)", expanded=False):
        r1c1, r1c2, r1c3, r1c4 = st.columns(4)
        col_csv_data_venda = r1c1.selectbox(
            "DATA DA VENDA ↔ TRANSACAO",
            cols_csv,
            index=localizar_coluna_padrao(cols_csv, ["DATA DA VENDA", "DATA VENDA"]),
        )
        col_csv_operadora = r1c2.selectbox(
            "OPERADORA DO CARTÃO ↔ ADQUIRENTE",
            cols_csv,
            index=localizar_coluna_padrao(cols_csv, ["OPERADORA DO CARTAO", "OPERADORA"]),
        )
        col_csv_autorizacao = r1c3.selectbox(
            "NÚMERO DE AUTORIZAÇÃO ↔ PEDIDOS",
            cols_csv,
            index=localizar_coluna_padrao(cols_csv, ["NUMERO DE AUTORIZACAO", "NUMERO AUTORIZACAO", "AUTORIZACAO"]),
        )
        col_csv_comprovante = r1c4.selectbox(
            "Nº COMPROVANTE DE VENDAS ↔ REF. HOST2",
            cols_csv,
            index=localizar_coluna_padrao(
                cols_csv,
                [
                    "NO DO COMPROVANTE DE VENDAS",
                    "N DO COMPROVANTE DE VENDAS",
                    "NUMERO DO COMPROVANTE DE VENDAS",
                    "COMPROVANTE DE VENDAS",
                    "COMPROVANTE",
                ],
            ),
        )

        r2c1, r2c2, r2c3, r2c4 = st.columns(4)
        col_csv_parcela = r2c1.selectbox(
            "PARCELA ↔ PARCELAS",
            cols_csv,
            index=localizar_coluna_padrao(cols_csv, ["PARCELA", "PARCELAS"]),
        )
        col_csv_produto = r2c2.selectbox(
            "PRODUTO ↔ BANDEIRA",
            cols_csv,
            index=localizar_coluna_padrao(cols_csv, ["PRODUTO", "BANDEIRA"]),
        )
        col_csv_valor_bruto = r2c3.selectbox(
            "VALOR BRUTO ↔ VALOR",
            cols_csv,
            index=localizar_coluna_padrao(cols_csv, ["VALOR BRUTO", "VALOR"]),
        )
        col_csv_prev_pagto = r2c4.selectbox(
            "PREVISÃO DE PAGAMENTO → Atribuição FB75",
            cols_csv,
            index=localizar_coluna_padrao(cols_csv, ["PREVISAO DE PAGAMENTO", "PREVISAO PAGAMENTO"]),
        )

    # Pre-processamento e indexacao do CSV
    df_csv_proc = df_csv_raw.copy()
    df_csv_proc["_AUTH_EXATA"] = df_csv_proc[col_csv_autorizacao].apply(normalizar_codigo_chave)
    df_csv_proc["_AUTH_SEM_ZERO"] = df_csv_proc[col_csv_autorizacao].apply(chave_sem_zeros)
    df_csv_proc["_COMP_INFO"] = df_csv_proc[col_csv_comprovante].apply(interpretar_comprovante_10)
    df_csv_proc["_COMP_10"] = df_csv_proc["_COMP_INFO"].apply(lambda d: d["prefixo_10"])
    df_csv_proc["_DT_VENDA"] = df_csv_proc[col_csv_data_venda].apply(converter_data_segura)
    df_csv_proc["_DT_PREV"] = df_csv_proc[col_csv_prev_pagto].apply(converter_data_segura)
    df_csv_proc["_VALOR_NUM"] = df_csv_proc[col_csv_valor_bruto].apply(limpar_valor_brl)
    df_csv_proc["_OPERADORA_NORM"] = df_csv_proc[col_csv_operadora].apply(normalizar_adquirente)
    df_csv_proc["_OPERADORA_RAW"] = df_csv_proc[col_csv_operadora].apply(normalizar_texto)
    df_csv_proc["_PRODUTO_NORM"] = df_csv_proc[col_csv_produto].apply(normalizar_bandeira)
    df_csv_proc["_PRODUTO_RAW"] = df_csv_proc[col_csv_produto].apply(normalizar_texto)

    # Filtra linhas elegiveis no XLSM
    mask = df_adq["STATUS"].apply(normalizar_chave_coluna) == normalizar_chave_coluna(filtro_status)
    if apenas_confirmadas and "STATUS TRANSACAO" in df_adq.columns:
        mask = mask & (df_adq["STATUS TRANSACAO"].apply(normalizar_chave_coluna) == "CONFIRMADA")

    df_filtrado = df_adq[mask].copy()

    lote_conciliado = []
    lote_divergente = []

    for idx, row in df_filtrado.iterrows():
        linha_excel = idx + 1
        cliente = normalizar_id_cliente(row["SAP"])
        valor_xlsm = limpar_valor_brl(row["VALOR"])
        band_xlsm_raw = normalizar_texto(row["BANDEIRA"])
        band_norm = normalizar_bandeira(band_xlsm_raw)
        qtd_parcelas = max(1, int(normalizar_id_cliente(row["PARCELAS"]) or "1"))

        pedido_raw = normalizar_texto(row["PEDIDOS"])
        auth_exata = normalizar_codigo_chave(row["PEDIDOS"])
        auth_sem_zero = chave_sem_zeros(row["PEDIDOS"])

        info_host2 = (
            interpretar_comprovante_10(row[col_xlsm_ref_host2])
            if col_xlsm_ref_host2
            else {"raw": "", "prefixo_10": "", "sig_digits": "", "total_len": 0, "is_sci_trunc": False}
        )
        ref_host2_10 = info_host2["prefixo_10"]

        dt_venda_xlsm = converter_data_segura(row["TRANSACAO"])
        data_venda_xlsm_br = dt_venda_xlsm.strftime("%d/%m/%Y") if pd.notna(dt_venda_xlsm) else ""

        adq_xlsm_raw = normalizar_texto(row[col_xlsm_adquirente]) if col_xlsm_adquirente else ""
        adq_xlsm_norm = normalizar_adquirente(adq_xlsm_raw) if col_xlsm_adquirente else ""
        conta_razao = mapa_contas.get(band_norm, "")

        # 1. Busca no CSV por NUMERO DE AUTORIZACAO == PEDIDOS
        grupo_auth = df_csv_proc[df_csv_proc["_AUTH_EXATA"] == auth_exata].copy() if auth_exata else pd.DataFrame()
        if grupo_auth.empty and auth_sem_zero:
            grupo_auth = df_csv_proc[df_csv_proc["_AUTH_SEM_ZERO"] == auth_sem_zero].copy()

        motivos = []

        if not cliente:
            motivos.append("Código do cliente SAP ausente no XLSM")
        if not conta_razao:
            motivos.append(f"Bandeira '{band_norm}' sem Conta do Razão mapeada")
        if not auth_exata:
            motivos.append("Número do pedido/autorização vazio no XLSM")
        if valor_xlsm <= 0:
            motivos.append("Valor inválido ou zerado no XLSM")

        if grupo_auth.empty:
            motivos.append("PEDIDOS / Nº de autorização não encontrado no CSV")
            lote_divergente.append(
                {
                    "Linha_Excel": linha_excel,
                    "Cliente_SAP": cliente,
                    "Pedido_Autorizacao": pedido_raw,
                    "Ref_Host2_XLSM_10": ref_host2_10,
                    "Comprovante_CSV_10": "Não encontrado",
                    "Adquirente_XLSM": adq_xlsm_raw,
                    "Operadora_CSV": "Não encontrado",
                    "Bandeira_XLSM": band_xlsm_raw,
                    "Produto_CSV": "Não encontrado",
                    "Data_Venda_XLSM": data_venda_xlsm_br,
                    "Data_Venda_CSV": "Não encontrado",
                    "Valor_XLSM": valor_xlsm,
                    "Valor_Somado_CSV": 0.0,
                    "Diferenca_Valor": round(valor_xlsm, 2),
                    "Parcelas_XLSM": qtd_parcelas,
                    "Parcelas_CSV": 0,
                    "Datas_Previsao_CSV": "",
                    "Motivo_Divergencia": " | ".join(motivos),
                }
            )
            continue

        # 2. Conferencia Nº DO COMPROVANTE DE VENDAS (CSV) == REF. HOST2 (XLSM) (10 primeiros caracteres)
        grupo_csv = grupo_auth.copy()
        if col_xlsm_ref_host2 and ref_host2_10:
            mask_comp = grupo_auth["_COMP_INFO"].apply(lambda d: comprovantes_batem(info_host2, d))
            sub_comp = grupo_auth[mask_comp].copy()
            if not sub_comp.empty:
                grupo_csv = sub_comp
            else:
                comp_csv_encontrados = ", ".join(sorted({c for c in grupo_auth["_COMP_10"] if c}))
                motivos.append(
                    f"Comprovante divergente nos 10 primeiros caracteres (REF. HOST2 XLSM: '{ref_host2_10}' vs CSV: '{comp_csv_encontrados or 'Vazio'}')"
                )

        comp_csv_10_str = ", ".join(sorted({c for c in grupo_csv["_COMP_10"] if c}))

        # 3. Conferencia DATA DA VENDA (CSV) == TRANSACAO (XLSM)
        datas_csv_validas = grupo_csv["_DT_VENDA"].dropna()
        datas_csv_unicas = sorted({d.strftime("%d/%m/%Y") for d in datas_csv_validas})
        data_venda_csv_str = ", ".join(datas_csv_unicas) if datas_csv_unicas else "Inválida"

        if pd.isna(dt_venda_xlsm) or datas_csv_validas.empty:
            motivos.append(f"Data da venda ausente ou inválida (XLSM: {data_venda_xlsm_br} | CSV: {data_venda_csv_str})")
        elif len(datas_csv_unicas) > 1 or datas_csv_validas.iloc[0].date() != dt_venda_xlsm.date():
            motivos.append(f"Data da venda divergente (TRANSACAO XLSM: {data_venda_xlsm_br} vs CSV: {data_venda_csv_str})")

        # 4. Conferencia OPERADORA DO CARTÃO (CSV) == ADQUIRENTE (XLSM)
        operadoras_csv_norm = sorted({op for op in grupo_csv["_OPERADORA_NORM"] if op})
        operadoras_csv_raw = ", ".join(sorted({op for op in grupo_csv["_OPERADORA_RAW"] if op}))
        if col_xlsm_adquirente and adq_xlsm_norm:
            if not operadoras_csv_norm or any(op != adq_xlsm_norm for op in operadoras_csv_norm):
                motivos.append(
                    f"Adquirente divergente (XLSM: {adq_xlsm_raw} vs CSV: {operadoras_csv_raw or 'Vazio'})"
                )

        # 5. Conferencia PRODUTO (CSV) == BANDEIRA (XLSM)
        produtos_csv_norm = sorted({pr for pr in grupo_csv["_PRODUTO_NORM"] if pr})
        produtos_csv_raw = ", ".join(sorted({pr for pr in grupo_csv["_PRODUTO_RAW"] if pr}))
        if band_norm:
            if not produtos_csv_norm or any(pr != band_norm for pr in produtos_csv_norm):
                motivos.append(
                    f"Produto/Bandeira divergente (BANDEIRA XLSM: {band_xlsm_raw} vs PRODUTO CSV: {produtos_csv_raw or 'Vazio'})"
                )

        # 6. Conferencia VALOR BRUTO somado (CSV) == VALOR (XLSM)
        soma_csv = round(float(grupo_csv["_VALOR_NUM"].sum()), 2)
        diferenca_val = round(valor_xlsm - soma_csv, 2)
        if abs(diferenca_val) > 0.01:
            motivos.append(
                f"Valor divergente (XLSM: R$ {formatar_valor_brl(valor_xlsm)} vs Soma CSV: R$ {formatar_valor_brl(soma_csv)})"
            )

        # 7. Conferencia PARCELA (CSV) == PARCELAS (XLSM) e ordenacao pela PREVISÃO DE PAGAMENTO
        grupo_csv = grupo_csv.sort_values(by=["_DT_PREV"], na_position="last")
        datas_prev_dt = list(grupo_csv["_DT_PREV"])
        datas_prev_br = [d.strftime("%d/%m/%Y") if pd.notna(d) else "" for d in datas_prev_dt]

        if any(not d for d in datas_prev_br):
            motivos.append("Existe parcela sem data de PREVISÃO DE PAGAMENTO válida no CSV")

        total_parc_col_csv = extrair_total_parcelas_csv(grupo_csv[col_csv_parcela])
        if len(grupo_csv) != qtd_parcelas:
            motivos.append(
                f"Quantidade de parcelas divergente (PARCELAS XLSM: {qtd_parcelas}x vs linhas CSV: {len(grupo_csv)}x)"
            )
        elif total_parc_col_csv is not None and total_parc_col_csv != qtd_parcelas:
            motivos.append(
                f"Coluna PARCELA do CSV ({total_parc_col_csv}x) diverge de PARCELAS do XLSM ({qtd_parcelas}x)"
            )

        if motivos:
            lote_divergente.append(
                {
                    "Linha_Excel": linha_excel,
                    "Cliente_SAP": cliente,
                    "Pedido_Autorizacao": pedido_raw,
                    "Ref_Host2_XLSM_10": ref_host2_10,
                    "Comprovante_CSV_10": comp_csv_10_str,
                    "Adquirente_XLSM": adq_xlsm_raw,
                    "Operadora_CSV": operadoras_csv_raw,
                    "Bandeira_XLSM": band_xlsm_raw,
                    "Produto_CSV": produtos_csv_raw,
                    "Data_Venda_XLSM": data_venda_xlsm_br,
                    "Data_Venda_CSV": data_venda_csv_str,
                    "Valor_XLSM": valor_xlsm,
                    "Valor_Somado_CSV": soma_csv,
                    "Diferenca_Valor": diferenca_val,
                    "Parcelas_XLSM": qtd_parcelas,
                    "Parcelas_CSV": len(grupo_csv),
                    "Datas_Previsao_CSV": " | ".join(d for d in datas_prev_br if d),
                    "Motivo_Divergencia": " | ".join(motivos),
                }
            )
            continue

        # Define valores das parcelas usando os valores do CSV ordenados pela Previsao de Pagamento
        parcelas_csv_vals = [round(float(v), 2) for v in grupo_csv["_VALOR_NUM"].tolist()]
        if round(sum(parcelas_csv_vals), 2) != valor_xlsm:
            ajuste_centavos = round(valor_xlsm - sum(parcelas_csv_vals), 2)
            parcelas_csv_vals[-1] = round(parcelas_csv_vals[-1] + ajuste_centavos, 2)

        # Operadora CSV em maiusculas, sem pontos ou tracos (ex.: GETNET, PAGARME, STONE) para coluna Texto das parcelas
        operadoras_itens_lista = [
            op if op else adq_xlsm_norm for op in grupo_csv["_OPERADORA_NORM"].tolist()
        ]
        operadora_exibicao = ", ".join(sorted(set(operadoras_itens_lista)))
        texto_cabecalho = f"CRÉDITO {band_norm}"[:50]

        # Atribuicao da grade inferior do SAP FB75: BANDEIRA + DATA (dd/mm/aaaa) (max 18 chars do campo ZUONR)
        atribuicoes_itens_lista = [
            f"{band_norm} {d}"[:18] for d in datas_prev_br
        ]

        lote_conciliado.append(
            {
                "Linha_Excel": linha_excel,
                "empresa": empresa,
                "cliente_sap": cliente,
                "adquirente": operadora_exibicao,
                "comprovante_10_chars": ref_host2_10 or comp_csv_10_str,
                "data_venda_dt": dt_venda_xlsm,
                "data_doc_e_lcto": data_venda_xlsm_br,
                "referencia": pedido_raw,
                "valor_total": formatar_valor_brl(valor_xlsm),
                "valor_total_num": valor_xlsm,
                "texto_cabecalho": texto_cabecalho,
                "texto": texto_cabecalho,
                "conta_razao": conta_razao,
                "dc": "Débito",
                "qtd_parcelas": qtd_parcelas,
                "valores_parcelas": resumir_parcelas_brl(parcelas_csv_vals),
                "parcelas_lista": parcelas_csv_vals,
                "atribuicao_parcelas": " | ".join(atribuicoes_itens_lista),
                "atribuicoes_lista": atribuicoes_itens_lista,
                "texto_parcelas_csv": operadora_exibicao,
                "textos_itens_lista": operadoras_itens_lista,
                "frm_pgto": "8",
                "atrib_detalhe": "CONCILIAÇÃO CAR",
                "Status_Conciliacao": "OK - Batido",
            }
        )

    df_ok = pd.DataFrame(lote_conciliado)
    df_div = pd.DataFrame(lote_divergente)

    total_avaliados = len(df_ok) + len(df_div)
    if total_avaliados == 0:
        st.info(f"Nenhuma linha encontrada com STATUS = '{filtro_status}' na aba '{aba_selecionada}'.")
    else:
        soma_ok = float(df_ok["valor_total_num"].sum()) if not df_ok.empty else 0.0
        total_linhas_sap = int(df_ok["qtd_parcelas"].sum()) if not df_ok.empty else 0

        cards_html = "\n".join(
            [
                '<div class="sin-kpi-grid">',
                '<div class="sin-kpi green">',
                '<div class="sin-kpi-label">Conciliados (Batem 100%)</div>',
                f'<div class="sin-kpi-value">{len(df_ok)} de {total_avaliados}</div>',
                "</div>",
                '<div class="sin-kpi red">',
                '<div class="sin-kpi-label">Divergências (Não Batem)</div>',
                f'<div class="sin-kpi-value">{len(df_div)}</div>',
                "</div>",
                '<div class="sin-kpi gold">',
                '<div class="sin-kpi-label">Valor Total Aprovado p/ SAP</div>',
                f'<div class="sin-kpi-value">R$ {formatar_valor_brl(soma_ok)}</div>',
                "</div>",
                '<div class="sin-kpi">',
                '<div class="sin-kpi-label">Parcelas (Linhas SAP)</div>',
                f'<div class="sin-kpi-value">{total_linhas_sap}</div>',
                "</div>",
                "</div>",
            ]
        )
        st.markdown(cards_html, unsafe_allow_html=True)

        aba_aprovados, aba_divergencias = st.tabs(
            [
                f"✅ Conciliados — Prontos para SAP FB75 ({len(df_ok)})",
                f"⚠️ Divergências — Não Batem ({len(df_div)})",
            ]
        )

        with aba_aprovados:
            if df_ok.empty:
                st.warning("Nenhum lançamento bateu 100% entre o Excel e o CSV. Verifique a aba de Divergências ao lado.")
            else:
                cols_ocultar = {
                    "data_venda_dt",
                    "parcelas_lista",
                    "atribuicoes_lista",
                    "textos_itens_lista",
                    "valor_total_num",
                    "texto",
                }
                cols_exibir_ok = [c for c in df_ok.columns if c not in cols_ocultar]
                st.dataframe(df_ok[cols_exibir_ok], use_container_width=True)

                itens_validos = [r.to_dict() for _, r in df_ok.iterrows()]
                vbs_bytes = gerar_script_vbs(
                    itens_validos,
                    pre_editar=modo_acao.startswith("Pré-editar"),
                    usuario_painel=st.session_state.get("usuario_logado", "tnieva"),
                )
                st.download_button(
                    label=f"⬇️ Baixar Robô SAP Pronto ({len(itens_validos)} lançamentos conciliados) — executar_fb75.vbs",
                    data=vbs_bytes,
                    file_name=f"executar_fb75_{datetime.now().strftime('%Y%m%d_%H%M')}.vbs",
                    mime="application/octet-stream",
                )

        with aba_divergencias:
            if df_div.empty:
                st.success("Nenhuma divergência encontrada! Todos os registros avaliados bateram entre o XLSM e o CSV.")
            else:
                st.warning(
                    f"Foram encontrados **{len(df_div)}** registro(s) com divergência. "
                    "Esses itens foram bloqueados do robô SAP. Exporte a planilha abaixo para investigar os motivos."
                )
                st.dataframe(df_div, use_container_width=True)

                excel_div_bytes = gerar_excel_divergencias(df_div)
                st.download_button(
                    label=f"📊 Exportar Divergências em Excel ({len(df_div)} registros) — divergencias_conciliacao.xlsx",
                    data=excel_div_bytes,
                    file_name=f"divergencias_conciliacao_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )

st.markdown(
    '<div class="sin-footer">S.I.N. Implant System • Contas a Receber • Automação SAP ECC (FB75)</div>',
    unsafe_allow_html=True,
)