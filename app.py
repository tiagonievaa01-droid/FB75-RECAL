import base64
import hmac
import io
import os
import re
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime
from decimal import Decimal

import pandas as pd
import streamlit as st
from openpyxl.styles import Alignment, Font, PatternFill

st.set_page_config(
    page_title="S.I.N. Implant System | Automação SAP FB75",
    page_icon="💠",
    layout="wide",
)


def encontrar_arquivo_logo() -> str | None:
    """Procura o PNG oficial da S.I.N. em qualquer pasta do repositório."""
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
            ".sin-title { color: #005288; font-size: 25px; font-weight: 800; margin: 0; line-height: 1.2; }",
            ".sin-subtitle { color: #526377; font-size: 14px; margin: 4px 0 0 0; }",
            ".sin-login-box { background: #FFFFFF; border-radius: 14px; padding: 26px 28px 18px 28px; box-shadow: 0 8px 26px rgba(0, 82, 136, 0.12); border: 1px solid #DCE4EE; position: relative; overflow: hidden; margin-bottom: 12px; }",
            ".sin-kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(195px, 1fr)); gap: 14px; margin: 14px 0 20px 0; }",
            ".sin-kpi { background: #FFFFFF; border-radius: 12px; padding: 16px 20px; border: 1px solid #DCE4EE; border-left: 5px solid #005288; box-shadow: 0 2px 10px rgba(0, 0, 0, 0.03); }",
            ".sin-kpi.gold { border-left-color: #F39200; }",
            ".sin-kpi.red { border-left-color: #C4161C; }",
            ".sin-kpi.green { border-left-color: #1E8E3E; }",
            ".sin-kpi-label { font-size: 12px; font-weight: 700; color: #5E6E82; text-transform: uppercase; letter-spacing: 0.5px; }",
            ".sin-kpi-value { font-size: 22px; font-weight: 800; color: #005288; margin-top: 4px; }",
            "div.stDownloadButton > button, div[data-testid='stFormSubmitButton'] > button, div.stButton > button[kind='primary'] { background: linear-gradient(90deg, #005288 0%, #006BB3 100%) !important; color: #FFFFFF !important; font-weight: 700 !important; font-size: 15px !important; padding: 11px 24px !important; border-radius: 10px !important; border: none !important; border-bottom: 3px solid #F39200 !important; box-shadow: 0 4px 12px rgba(0, 82, 136, 0.25) !important; width: 100%; }",
            "div.stDownloadButton > button:hover, div[data-testid='stFormSubmitButton'] > button:hover, div.stButton > button[kind='primary']:hover { background: linear-gradient(90deg, #003E68 0%, #005288 100%) !important; }",
            'section[data-testid="stFileUploader"] { background-color: #FFFFFF; border: 2px dashed #005288; border-radius: 12px; padding: 12px; }',
            ".sin-footer { margin-top: 36px; padding-top: 14px; border-top: 1px solid #DCE4EE; text-align: center; color: #6B7B8F; font-size: 12px; }",
            "</style>",
        ]
    )
    st.markdown(css, unsafe_allow_html=True)


def _comparar_seguro(val_a: str, val_b: str) -> bool:
    if not val_a or not val_b:
        return False
    return hmac.compare_digest(val_a.encode("utf-8"), val_b.encode("utf-8"))


def obter_senha_cofre() -> str:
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


# ==============================================================================
# FUNÇÕES UTILITÁRIAS DE NORMALIZAÇÃO, PARSING E EXPORTAÇÃO
# ==============================================================================
FONTES_FUNDAMENTAIS = {"GETNET", "STONE", "PAGARME_FILIAIS"}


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
    txt = normalizar_texto(valor).upper()
    txt = re.sub(r"\s+", "", txt)
    return txt


def chave_sem_zeros(valor) -> str:
    txt = normalizar_codigo_chave(valor)
    sem_zeros = txt.lstrip("0")
    return sem_zeros if sem_zeros else txt


def normalizar_nsu_completo(valor) -> tuple[str, str]:
    """
    Retorna (nsu_limpo_completo, nsu_sem_zeros_esquerda), resolvendo notação científica
    e sufixo .0 comum em planilhas Excel/CSV.
    """
    if pd.isna(valor):
        return "", ""
    if isinstance(valor, (int, float)):
        if isinstance(valor, float) and valor.is_integer():
            txt = f"{int(valor)}"
        else:
            txt = str(valor).strip()
    else:
        txt = str(valor).strip()

    if not txt:
        return "", ""

    txt_sci = txt.replace(" ", "").replace(",", ".")
    if re.match(r"^[+-]?\d+(?:\.\d+)?[eE][+-]?\d+$", txt_sci):
        try:
            dec_val = Decimal(txt_sci)
            txt = format(dec_val.quantize(Decimal("1")), "f")
        except Exception:
            pass

    if re.match(r"^\d+\.0+$", txt):
        txt = txt.split(".")[0]

    limpo = re.sub(r"[^A-Z0-9]", "", txt.upper())
    if not limpo:
        return "", ""
    sem_zeros = limpo.lstrip("0") or "0"
    return limpo, sem_zeros


def normalizar_documento_cpf_cnpj(valor) -> str:
    """Sanitiza CPF (11 dígitos) ou CNPJ (14 dígitos), preservando zeros à esquerda."""
    if pd.isna(valor):
        return ""
    txt = str(valor).strip()
    if re.match(r"^\d+\.0+$", txt):
        txt = txt.split(".")[0]
    dig = re.sub(r"\D", "", txt)
    if not dig:
        return ""
    if len(dig) <= 11:
        return dig.zfill(11)
    if len(dig) <= 14:
        return dig.zfill(14)
    return dig


def separar_cliente_documento_controlpay(valor) -> tuple[str, str]:
    """
    Separa o campo Cliente da ControlPay (ex.: '(267.682.163-68) ROSANGELA FRANCO MULLER'
    ou '(55.123.560/0001-25) Clear Odontologia Ltda') em (nome_cliente_limpo, cpf_cnpj_digits).
    """
    txt = normalizar_texto(valor)
    if not txt:
        return "", ""

    m_cnpj = re.search(r"(\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2})", txt)
    if m_cnpj:
        doc_limpo = normalizar_documento_cpf_cnpj(m_cnpj.group(1))
        nome = (txt[: m_cnpj.start()] + " " + txt[m_cnpj.end() :]).strip()
        nome = re.sub(r"^[\s\-|/():;.,]+|[\s\-|/():;.,]+$", "", nome)
        return re.sub(r"\s+", " ", nome), doc_limpo

    m_cpf = re.search(r"(\d{3}\.?\d{3}\.?\d{3}-?\d{2})", txt)
    if m_cpf:
        doc_limpo = normalizar_documento_cpf_cnpj(m_cpf.group(1))
        nome = (txt[: m_cpf.start()] + " " + txt[m_cpf.end() :]).strip()
        nome = re.sub(r"^[\s\-|/():;.,]+|[\s\-|/():;.,]+$", "", nome)
        return re.sub(r"\s+", " ", nome), doc_limpo

    return txt, ""


def normalizar_modalidade(valor) -> str:
    txt = remover_acentos(normalizar_texto(valor)).upper()
    if not txt:
        return ""
    if "DEB" in txt or "ELECTRON" in txt or "MAESTRO" in txt:
        return "DEBITO"
    if "CRED" in txt or "PARC" in txt or "A VISTA" in txt or "AVISTA" in txt:
        return "CREDITO"
    return txt


def interpretar_comprovante_10(valor) -> dict:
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
    if "PAYGO" in txt:
        return "PAYGO"
    return txt[:50]


def normalizar_bandeira(valor) -> str:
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


def extrair_qtd_parcelas_generica(valor) -> int:
    txt = remover_acentos(normalizar_texto(valor)).upper()
    if not txt or "VISTA" in txt or "ELECTRON" in txt:
        return 1
    if "/" in txt:
        partes = txt.split("/")
        dig = re.sub(r"\D", "", partes[-1])
        return max(1, int(dig)) if dig else 1
    dig = re.sub(r"\D", "", txt)
    return max(1, int(dig)) if dig else 1


def extrair_total_parcelas_csv(serie_parcelas: pd.Series) -> int | None:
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
    if not texto or texto == "-":
        return 0.0
    negativo = False
    if texto.endswith("-"):
        negativo = True
        texto = texto[:-1].strip()
    elif texto.startswith("-"):
        negativo = True
        texto = texto[1:].strip()

    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        num = round(float(texto), 2)
        return -num if negativo else num
    except ValueError:
        return 0.0


def formatar_valor_brl(valor: float) -> str:
    return f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def converter_data_segura(valor):
    if pd.isna(valor):
        return pd.NaT
    if isinstance(valor, (datetime, pd.Timestamp)):
        return pd.Timestamp(valor)
    txt = str(valor).strip()
    if not txt:
        return pd.NaT
    # ControlPAY exporta ocasionalmente sem espaco entre data e hora: '01/12/202618:01'
    m_colado = re.match(r"^(\d{2}/\d{2}/\d{4})\d{2}:\d{2}", txt)
    if m_colado:
        txt = m_colado.group(1)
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


def _ler_xlsx_via_xml_streaming(raw_bytes: bytes, aba_preferida: str | None = None) -> pd.DataFrame:
    """
    Lê qualquer .xlsx/.xlsm via zipfile + ET.iterparse (sem openpyxl), suportando
    arquivos gigantes do SAP GUI (ex.: Base ID SAP.XLSX com >130 mil clientes)
    e relatórios GetNet com múltiplas abas (selecionando 'CARTÕES' automaticamente).
    """
    with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as z:
        wb_root = ET.fromstring(z.read("xl/workbook.xml"))
        rels_root = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rid_to_target = {}
        for rel in rels_root:
            t = rel.attrib["Target"].lstrip("/")
            if not t.startswith("xl/"):
                t = "xl/" + t
            rid_to_target[rel.attrib["Id"]] = t

        sheets_info = []
        for sh in wb_root.iter():
            if sh.tag.endswith("}sheet"):
                nm = sh.attrib.get("name", "Sheet")
                rid = next((v for k, v in sh.attrib.items() if k.endswith("}id")), None)
                tgt = rid_to_target.get(rid, "")
                if tgt in z.namelist():
                    sheets_info.append((nm, tgt))

        if not sheets_info:
            return pd.DataFrame()

        alvo_tgt = sheets_info[0][1]
        if aba_preferida:
            alvo_norm = normalizar_chave_coluna(aba_preferida)
            for nm, tgt in sheets_info:
                if alvo_norm in normalizar_chave_coluna(nm):
                    alvo_tgt = tgt
                    break
        else:
            for nm, tgt in sheets_info:
                if "CARTOES" in normalizar_chave_coluna(nm):
                    alvo_tgt = tgt
                    break

        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            with z.open("xl/sharedStrings.xml") as fp:
                for _, elem in ET.iterparse(fp, events=("end",)):
                    if elem.tag.endswith("}si"):
                        shared.append("".join(t.text or "" for t in elem.iter() if t.tag.endswith("}t")))
                        elem.clear()

        rows = []
        with z.open(alvo_tgt) as fp:
            for _, elem in ET.iterparse(fp, events=("end",)):
                if elem.tag.endswith("}row"):
                    row_vals = {}
                    for c_el in elem:
                        if c_el.tag.endswith("}c"):
                            ref = c_el.attrib.get("r", "")
                            col_letters = "".join(ch for ch in ref if ch.isalpha())
                            col_idx = 0
                            for ch in col_letters:
                                col_idx = col_idx * 26 + (ord(ch.upper()) - ord("A") + 1)
                            col_idx = max(0, col_idx - 1)
                            t_type = c_el.attrib.get("t", "")
                            v_el = next((ch for ch in c_el if ch.tag.endswith("}v")), None)
                            is_el = next((ch for ch in c_el if ch.tag.endswith("}is")), None)
                            val = ""
                            if t_type == "s" and v_el is not None and v_el.text is not None:
                                idx = int(v_el.text)
                                val = shared[idx] if idx < len(shared) else ""
                            elif t_type == "inlineStr" and is_el is not None:
                                val = "".join(t.text or "" for t in is_el.iter() if t.tag.endswith("}t"))
                            elif v_el is not None and v_el.text is not None:
                                val = v_el.text
                            row_vals[col_idx] = val
                    if row_vals:
                        max_c = max(row_vals.keys())
                        rows.append([row_vals.get(i, "") for i in range(max_c + 1)])
                    elem.clear()

    if not rows:
        return pd.DataFrame()

    palavras_chave = {
        "NSU",
        "AUTORIZACAO",
        "VALOR",
        "BANDEIRA",
        "PARCELA",
        "PARCELAS",
        "CLIENTE",
        "CPF",
        "CNPJ",
        "ADQUIRENTE",
        "DATA",
        "SAP",
        "PREVISAO",
        "CONTA",
        "DOCUMENTO",
        "REFERENCIA",
        "MONTANTE",
        "ATRIBUICAO",
        "TIPO",
        "STONE ID",
        "COMPROVANTE",
        "STATUS",
        "PEDIDOS",
    }
    linha_cab = 0
    melhor_score = -1
    for i in range(min(25, len(rows))):
        vals = [normalizar_chave_coluna(v) for v in rows[i] if str(v).strip()]
        if len(vals) < 2:
            continue
        score = sum(1 for v in vals if any(pk in v for pk in palavras_chave))
        if score > melhor_score:
            melhor_score = score
            linha_cab = i

    max_cols = max(len(r) for r in rows[linha_cab:])
    cab_raw = rows[linha_cab] + [""] * (max_cols - len(rows[linha_cab]))
    colunas = []
    vistas = set()
    for idx, c in enumerate(cab_raw):
        nome = normalizar_chave_coluna(c) if str(c).strip() else f"COL_{idx}"
        if nome in vistas:
            nome = f"{nome}_{idx}"
        vistas.add(nome)
        colunas.append(nome)

    dados_pad = [r + [""] * (max_cols - len(r)) for r in rows[linha_cab + 1 :]]
    df_out = pd.DataFrame(dados_pad, columns=colunas)
    return df_out.replace("", pd.NA).dropna(how="all").fillna("").reset_index(drop=True)


def carregar_aba_com_cabecalho(arquivo, nome_aba: str) -> pd.DataFrame:
    raw_bytes = arquivo.getvalue()
    if zipfile.is_zipfile(io.BytesIO(raw_bytes)):
        return _ler_xlsx_via_xml_streaming(raw_bytes, aba_preferida=nome_aba)
    df_bruto = pd.read_excel(io.BytesIO(raw_bytes), sheet_name=nome_aba, header=None, dtype=str)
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
    return df_dados.dropna(how="all").fillna("").reset_index(drop=True)


def ler_arquivo_tabular_generico(arquivo, sheet_name=None) -> pd.DataFrame:
    """
    Lê qualquer arquivo CSV/TXT (auto-encoding + auto-separador) ou Excel (.xlsx/.xls/.xlsm),
    usando streaming XML para .xlsx/.xlsm (imune a erros de estilo do SAP GUI).
    """
    raw_bytes = arquivo.getvalue()
    nome_lower = arquivo.name.lower()

    if nome_lower.endswith((".xlsx", ".xlsm")) or zipfile.is_zipfile(io.BytesIO(raw_bytes)):
        aba_pref = sheet_name if isinstance(sheet_name, str) else None
        return _ler_xlsx_via_xml_streaming(raw_bytes, aba_preferida=aba_pref)

    if nome_lower.endswith(".xls"):
        df_bruto = pd.read_excel(io.BytesIO(raw_bytes), sheet_name=sheet_name or 0, header=None, dtype=str)
        colunas = [normalizar_chave_coluna(c) if pd.notna(c) else f"COL_{i}" for i, c in enumerate(df_bruto.iloc[0])]
        df_out = df_bruto.iloc[1:].copy()
        df_out.columns = colunas
        return df_out.dropna(how="all").fillna("").reset_index(drop=True)

    texto_decodificado = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
        try:
            texto_decodificado = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue

    if texto_decodificado is None:
        texto_decodificado = raw_bytes.decode("latin1", errors="replace")

    primeiras_linhas = [ln for ln in texto_decodificado.splitlines()[:15] if ln.strip()]
    amostra = "\n".join(primeiras_linhas)
    if amostra.count("\t") > max(amostra.count(";"), amostra.count(",")):
        sep = "\t"
    elif amostra.count(";") >= amostra.count(","):
        sep = ";"
    else:
        sep = ","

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
    return df_csv.dropna(how="all").fillna("").reset_index(drop=True)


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


def encontrar_coluna_opcional(colunas: list[str], candidatos: list[str]) -> str | None:
    for cand in candidatos:
        cand_norm = normalizar_chave_coluna(cand)
        if cand_norm in colunas:
            return cand_norm
    for cand in candidatos:
        cand_norm = normalizar_chave_coluna(cand)
        for col in colunas:
            if cand_norm in col:
                return col
    return None


def detectar_origem_relatorio(nome_arquivo: str, colunas: list[str], df_amostra: pd.DataFrame | None = None) -> str:
    """
    Identifica automaticamente qual dos 7 layouts reais é o arquivo enviado:
    - PAGARME_FILIAIS vs PAGARME_MATRIZ_CRM (diferenciando pelo conteúdo: Acquirer='pagarme' / 'codigos_pos')
    - STONE (STONECODE / STONE ID)
    - GETNET (NUMERO DE AUTORIZACAO (AUT) / NUMERO DO COMPROVANTE DE VENDAS (CV))
    - CONTROLPAY (NSU/TID / TOKEN/ REFERENCIA)
    - PAYGO (REF. HOST / COD RESPOSTA)
    - EQUALS (PREVISAO DE PAGAMENTO / OPERADORA DO CARTAO)
    """
    nome_norm = remover_acentos(nome_arquivo).upper()
    cols_set = set(colunas)
    cols_join = " | ".join(colunas)

    # 1. Pagar.me (CSV API com Charge_Id / Amount_In_Cents / Acquirer)
    if "CHARGE_ID" in cols_set or "AMOUNT_IN_CENTS" in cols_set or "ACQUIRER_AUTHORIZATION_CODE" in cols_set:
        if "MATRIZ" in nome_norm or "CRM" in nome_norm:
            return "PAGARME_MATRIZ_CRM"
        if "FILIA" in nome_norm:
            return "PAGARME_FILIAIS"
        if df_amostra is not None and not df_amostra.empty:
            if "ACQUIRER" in df_amostra.columns:
                adqs = {normalizar_adquirente(v) for v in df_amostra["ACQUIRER"].head(30) if str(v).strip()}
                if "PAGARME" in adqs:
                    return "PAGARME_FILIAIS"
            if "METADATA" in df_amostra.columns:
                meta_txt = " ".join(str(v) for v in df_amostra["METADATA"].head(15))
                if "codigos_pos" in meta_txt:
                    return "PAGARME_FILIAIS"
        return "PAGARME_MATRIZ_CRM"

    # 2. Stone (vendas_...xlsx com STONECODE e STONE ID)
    if "STONE ID" in cols_set or "STONECODE" in cols_set or "STONE" in nome_norm:
        return "STONE"

    # 3. GetNet (Vendas_Detalhado_...xlsx com NUMERO DE AUTORIZACAO (AUT) e (CV))
    if (
        "NUMERO DE AUTORIZACAO (AUT)" in cols_set
        or "NUMERO DO COMPROVANTE DE VENDAS (CV)" in cols_set
        or "GETNET" in nome_norm
    ):
        return "GETNET"

    # 4. ControlPAY (NSU/TID + TOKEN/ REFERENCIA)
    if "NSU/TID" in cols_set or "CONTROLPAY" in nome_norm or "CONTROL PAY" in nome_norm:
        return "CONTROLPAY"

    # 5. PayGo (export-vendas.csv com REF. HOST + COD RESPOSTA)
    if ("REF. HOST" in cols_set and "COD RESPOSTA" in cols_set) or "PAYGO" in nome_norm:
        return "PAYGO"

    # 6. Equals (PREVISAO DE PAGAMENTO + OPERADORA DO CARTAO)
    if ("PREVISAO DE PAGAMENTO" in cols_join and "OPERADORA DO CARTAO" in cols_join) or "EQUALS" in nome_norm:
        return "EQUALS"

    return "STONE"


def extrair_registros_relatorio(df: pd.DataFrame, tipo_relatorio: str, nome_arquivo: str) -> pd.DataFrame:
    """Padroniza qualquer um dos 7 layouts reais para o esquema comum baseado em NSU e Cod. Autorização."""
    cols = list(df.columns)

    # ------------------------------------------------------------------
    # EQUALS (agrupa por NSU e preserva todas as previsões de pagamento)
    # ------------------------------------------------------------------
    if tipo_relatorio == "EQUALS":
        col_nsu = encontrar_coluna_opcional(
            cols, ["N° DO COMPROVANTE DE VENDAS", "NO DO COMPROVANTE DE VENDAS", "COMPROVANTE", "NSU"]
        )
        if not col_nsu:
            return pd.DataFrame()
        col_auth = encontrar_coluna_opcional(cols, ["NUMERO DE AUTORIZACAO", "AUTORIZACAO"])
        col_valor = encontrar_coluna_opcional(cols, ["VALOR BRUTO", "VALOR"])
        col_parcelas = encontrar_coluna_opcional(cols, ["PARCELAS", "PARCELA"])
        col_data = encontrar_coluna_opcional(cols, ["DATA DA VENDA", "DATA"])
        col_bandeira = encontrar_coluna_opcional(cols, ["PRODUTO", "BANDEIRA"])
        col_adq = encontrar_coluna_opcional(cols, ["OPERADORA DO CARTAO", "ADQUIRENTE"])
        col_prev = encontrar_coluna_opcional(cols, ["PREVISAO DE PAGAMENTO", "PREVISAO"])

        linhas_eq = []
        for _, r in df.iterrows():
            nsu_full, nsu_key = normalizar_nsu_completo(r[col_nsu])
            if not nsu_key:
                continue
            dt_v = converter_data_segura(r[col_data]) if col_data else pd.NaT
            dt_p = converter_data_segura(r[col_prev]) if col_prev else pd.NaT
            linhas_eq.append(
                {
                    "nsu_key": nsu_key,
                    "nsu_raw": nsu_full,
                    "auth": normalizar_codigo_chave(r[col_auth]) if col_auth else "",
                    "valor": limpar_valor_brl(r[col_valor]) if col_valor else 0.0,
                    "parcelas_col": extrair_qtd_parcelas_generica(r[col_parcelas]) if col_parcelas else 1,
                    "bandeira": normalizar_bandeira(r[col_bandeira]) if col_bandeira else "",
                    "adquirente": normalizar_adquirente(r[col_adq]) if col_adq else "",
                    "dt_venda": dt_v,
                    "dt_prev": dt_p,
                }
            )
        if not linhas_eq:
            return pd.DataFrame()

        df_eq = pd.DataFrame(linhas_eq)
        agrupados = []
        for nsu_key, grp in df_eq.groupby("nsu_key", sort=False):
            grp_ord = grp.sort_values(by=["dt_prev"], na_position="last")
            valor_somado = round(float(grp_ord["valor"].sum()), 2)
            qtd_parc = max(len(grp_ord), int(grp_ord["parcelas_col"].max()))
            nsu_raw = next((x for x in grp_ord["nsu_raw"] if x), nsu_key)
            auth = next((x for x in grp_ord["auth"] if x), "")
            band = next((x for x in grp_ord["bandeira"] if x), "")
            adq = next((x for x in grp_ord["adquirente"] if x), "")
            dt_v_valid = grp_ord["dt_venda"].dropna()
            dt_venda = dt_v_valid.iloc[0] if not dt_v_valid.empty else pd.NaT
            prevs = [d.strftime("%d/%m/%Y") for d in grp_ord["dt_prev"].dropna()]
            valores_parc_list = [round(float(v), 2) for v in grp_ord["valor"].tolist()]
            agrupados.append(
                {
                    "origem": "EQUALS",
                    "eh_fundamental": False,
                    "arquivo": nome_arquivo,
                    "nsu_key": nsu_key,
                    "nsu_raw": nsu_raw,
                    "auth": auth,
                    "valor": valor_somado,
                    "parcelas": qtd_parc,
                    "valores_parcelas_lista": valores_parc_list,
                    "data_venda_dt": dt_venda,
                    "bandeira": band,
                    "adquirente": adq,
                    "modalidade": "",
                    "cartao": "",
                    "cliente_nome": "",
                    "cpf_cnpj": "",
                    "previsoes_pagto": " | ".join(prevs),
                }
            )
        return pd.DataFrame(agrupados)

    # ------------------------------------------------------------------
    # PAGAR.ME (FILIAIS & MATRIZ CRM — API CSV com Amount_In_Cents)
    # ------------------------------------------------------------------
    if tipo_relatorio in ("PAGARME_FILIAIS", "PAGARME_MATRIZ_CRM"):
        col_nsu = encontrar_coluna_opcional(cols, ["NSU", "TID"])
        if not col_nsu:
            return pd.DataFrame()
        col_status = encontrar_coluna_opcional(cols, ["STATUS"])
        col_cents = encontrar_coluna_opcional(cols, ["PAID_AMOUNT_IN_CENTS", "AMOUNT_IN_CENTS"])
        col_valor = encontrar_coluna_opcional(cols, ["VALOR BRUTO", "VALOR"])
        col_parc = encontrar_coluna_opcional(cols, ["INSTALLMENTS", "PARCELAS"])
        col_data = encontrar_coluna_opcional(cols, ["CREATED_DATE", "PAID_DATE", "DATA"])
        col_auth = encontrar_coluna_opcional(cols, ["ACQUIRER_AUTHORIZATION_CODE", "AUTORIZACAO"])
        col_adq = encontrar_coluna_opcional(cols, ["ACQUIRER", "ADQUIRENTE"])
        col_band = encontrar_coluna_opcional(cols, ["CARD_BRAND", "BANDEIRA"])
        col_mod = encontrar_coluna_opcional(cols, ["PAYMENT_METHOD", "MODALIDADE"])
        col_cartao = encontrar_coluna_opcional(cols, ["MASKED_CARD", "CARTAO"])
        col_cli = encontrar_coluna_opcional(cols, ["CUSTOMER_NAME", "HOLDER_NAME", "CLIENTE"])
        col_doc = encontrar_coluna_opcional(cols, ["CUSTOMER_DOCUMENT", "CPF/CNPJ", "DOCUMENTO"])

        eh_fund = tipo_relatorio in FONTES_FUNDAMENTAIS
        registros = []
        for _, r in df.iterrows():
            if col_status:
                st_val = normalizar_chave_coluna(r[col_status])
                if st_val and st_val not in ("PAID", "APROVADA", "CONFIRMADA", "CONCILIADO"):
                    continue

            nsu_full, nsu_key = normalizar_nsu_completo(r[col_nsu])
            if not nsu_key:
                continue

            if col_cents:
                cents_num = limpar_valor_brl(r[col_cents])
                valor = round(cents_num / 100.0, 2)
            else:
                valor = limpar_valor_brl(r[col_valor]) if col_valor else 0.0

            parcelas = extrair_qtd_parcelas_generica(r[col_parc]) if col_parc else 1
            dt_venda = converter_data_segura(r[col_data]) if col_data else pd.NaT
            auth = normalizar_codigo_chave(r[col_auth]) if col_auth else ""
            adq_lida = normalizar_adquirente(r[col_adq]) if col_adq else ""
            adquirente = adq_lida if adq_lida else "PAGARME"
            bandeira = normalizar_bandeira(r[col_band]) if col_band else ""
            modalidade = normalizar_modalidade(r[col_mod]) if col_mod else "CREDITO"
            cartao = normalizar_texto(r[col_cartao]) if col_cartao else ""
            cliente_nome = normalizar_texto(r[col_cli]) if col_cli else ""
            cpf_cnpj = normalizar_documento_cpf_cnpj(r[col_doc]) if col_doc else ""

            val_parc_est = round(valor / max(1, parcelas), 2) if valor > 0 else 0.0
            registros.append(
                {
                    "origem": tipo_relatorio,
                    "eh_fundamental": eh_fund,
                    "arquivo": nome_arquivo,
                    "nsu_key": nsu_key,
                    "nsu_raw": nsu_full,
                    "auth": auth,
                    "valor": valor,
                    "parcelas": parcelas,
                    "valores_parcelas_lista": [val_parc_est] * max(1, parcelas),
                    "data_venda_dt": dt_venda,
                    "bandeira": bandeira,
                    "adquirente": adquirente,
                    "modalidade": modalidade,
                    "cartao": cartao,
                    "cliente_nome": cliente_nome,
                    "cpf_cnpj": cpf_cnpj,
                    "previsoes_pagto": "",
                }
            )
        return pd.DataFrame(registros)

    # ------------------------------------------------------------------
    # STONE, GETNET, CONTROLPAY E PAYGO
    # ------------------------------------------------------------------
    col_nsu = encontrar_coluna_opcional(
        cols,
        [
            "STONE ID",
            "NUMERO DO COMPROVANTE DE VENDAS (CV)",
            "NSU/TID",
            "REF. HOST",
            "NSU",
            "COMPROVANTE",
        ],
    )
    if not col_nsu:
        return pd.DataFrame()

    col_status = encontrar_coluna_opcional(
        cols, ["ULTIMO STATUS", "STATUS DA TRANSACAO", "STATUS TRANSACAO", "STATUS"]
    )
    col_auth = encontrar_coluna_opcional(
        cols,
        [
            "CODIGO DE AUTORIZACAO",
            "NUMERO DE AUTORIZACAO (AUT)",
            "NUMERO DE AUTORIZACAO",
            "COD. AUTORIZACAO",
            "AUTORIZACAO",
        ],
    )
    col_valor = encontrar_coluna_opcional(cols, ["VALOR BRUTO", "VALOR DA VENDA", "VALOR"])
    col_parcelas = encontrar_coluna_opcional(cols, ["N DE PARCELAS", "QTD. PARCELAS", "PARCELAS", "PARCELA"])
    col_data = encontrar_coluna_opcional(
        cols, ["DATA/HORA DA VENDA", "DATA DA VENDA", "DATA TRANSACAO", "DATA", "TRANSACAO"]
    )
    col_bandeira = encontrar_coluna_opcional(cols, ["BANDEIRA", "PRODUTO"])
    col_adq = encontrar_coluna_opcional(cols, ["ADQUIRENTE", "OPERADORA"])
    col_mod = encontrar_coluna_opcional(cols, ["MODALIDADE", "FORMA DE PAGAMENTO", "PRODUTO", "TIPO"])
    col_cartao = encontrar_coluna_opcional(cols, ["NUMERO DO CARTAO", "N DO CARTAO", "CARTAO"])
    col_prev = encontrar_coluna_opcional(
        cols, ["DATA PREVISTA DO 1O PAGAMENTO", "PREVISAO DE PAGAMENTO", "PREVISAO"]
    )
    col_cliente = encontrar_coluna_opcional(cols, ["CLIENTE", "NOME CLIENTE", "NOME DO CLIENTE"])
    col_doc = encontrar_coluna_opcional(cols, ["CPF/CNPJ", "CPF / CNPJ", "DOCUMENTO"])

    eh_fund = tipo_relatorio in FONTES_FUNDAMENTAIS
    registros = []
    for _, r in df.iterrows():
        if col_status:
            st_val = normalizar_chave_coluna(r[col_status])
            if st_val and any(neg in st_val for neg in ("NEGAD", "CANCEL", "FAIL", "ESTORN", "RECUS")):
                continue

        nsu_full, nsu_key = normalizar_nsu_completo(r[col_nsu])
        if not nsu_key:
            continue

        auth = normalizar_codigo_chave(r[col_auth]) if col_auth else ""
        if auth and set(auth) == {"0"}:
            auth = ""

        valor = limpar_valor_brl(r[col_valor]) if col_valor else 0.0
        parcelas = extrair_qtd_parcelas_generica(r[col_parcelas]) if col_parcelas else 1
        dt_venda = converter_data_segura(r[col_data]) if col_data else pd.NaT
        bandeira = normalizar_bandeira(r[col_bandeira]) if col_bandeira else ""
        cartao = normalizar_texto(r[col_cartao]) if col_cartao else ""

        prev_str = ""
        if col_prev:
            dt_p = converter_data_segura(r[col_prev])
            prev_str = dt_p.strftime("%d/%m/%Y") if pd.notna(dt_p) else ""

        if tipo_relatorio in ("STONE", "GETNET"):
            adquirente = tipo_relatorio
        else:
            adquirente = normalizar_adquirente(r[col_adq]) if col_adq else ""

        modalidade = normalizar_modalidade(r[col_mod]) if col_mod else ""
        if not modalidade and col_bandeira:
            modalidade = normalizar_modalidade(r[col_bandeira])

        cliente_nome = ""
        cpf_cnpj = ""
        if tipo_relatorio == "CONTROLPAY":
            if col_cliente:
                cliente_nome, cpf_cnpj = separar_cliente_documento_controlpay(r[col_cliente])
            if not cpf_cnpj and col_doc:
                cpf_cnpj = normalizar_documento_cpf_cnpj(r[col_doc])

        val_parc_est = round(valor / max(1, parcelas), 2) if valor > 0 else 0.0
        registros.append(
            {
                "origem": tipo_relatorio,
                "eh_fundamental": eh_fund,
                "arquivo": nome_arquivo,
                "nsu_key": nsu_key,
                "nsu_raw": nsu_full,
                "auth": auth,
                "valor": valor,
                "parcelas": parcelas,
                "valores_parcelas_lista": [val_parc_est] * max(1, parcelas),
                "data_venda_dt": dt_venda,
                "bandeira": bandeira,
                "adquirente": adquirente,
                "modalidade": modalidade,
                "cartao": cartao,
                "cliente_nome": cliente_nome,
                "cpf_cnpj": cpf_cnpj,
                "previsoes_pagto": prev_str,
            }
        )

    return pd.DataFrame(registros)


def consolidar_fundamentais_por_auth(df_fund_raw: pd.DataFrame) -> pd.DataFrame:
    """
    Agrupa os relatórios fundamentais (Stone, GetNet, Pagar.me Filiais) por Código de Autorização
    (com fallback pelo NSU quando não houver autorização), preservando valor total, valor por parcela,
    bandeira, adquirente e data da venda.
    """
    if df_fund_raw.empty:
        return pd.DataFrame()

    df = df_fund_raw.copy()
    df["_chave_agrup"] = df.apply(
        lambda r: r["auth"] if normalizar_codigo_chave(r["auth"]) else f"NSU_{r['nsu_key']}",
        axis=1,
    )

    linhas = []
    for chave, grp in df.groupby("_chave_agrup", sort=False):
        auth = next((x for x in grp["auth"] if x), "")
        nsu_raw = next((x for x in grp["nsu_raw"] if x), "")
        adq = ", ".join(sorted({x for x in grp["adquirente"] if x}))
        band = next((x for x in grp["bandeira"] if x), "")
        mod = next((x for x in grp["modalidade"] if x), "CREDITO")
        dts = grp["data_venda_dt"].dropna()
        dt_venda = dts.iloc[0] if not dts.empty else pd.NaT
        dt_str = dt_venda.strftime("%d/%m/%Y") if pd.notna(dt_venda) else ""

        if len(grp) > 1 and grp["parcelas"].max() == len(grp):
            valor_total = round(float(grp["valor"].sum()), 2)
            qtd_parcelas = len(grp)
            valores_parcelas = [round(float(v), 2) for v in grp["valor"].tolist()]
        else:
            vals_unicos = sorted({round(float(v), 2) for v in grp["valor"].tolist() if v > 0})
            valor_total = vals_unicos[0] if vals_unicos else 0.0
            qtd_parcelas = max(1, int(grp["parcelas"].max()))
            base_p = round(valor_total / qtd_parcelas, 2)
            valores_parcelas = [base_p] * qtd_parcelas
            if qtd_parcelas > 0 and round(sum(valores_parcelas), 2) != valor_total:
                valores_parcelas[-1] = round(valores_parcelas[-1] + (valor_total - sum(valores_parcelas)), 2)

        linhas.append(
            {
                "chave_agrup": chave,
                "auth": auth,
                "auth_sem_zero": chave_sem_zeros(auth),
                "nsu_raw": nsu_raw,
                "adquirente": adq,
                "bandeira": band,
                "modalidade": mod,
                "data_venda_dt": dt_venda,
                "data_venda_str": dt_str,
                "valor_total": valor_total,
                "qtd_parcelas": qtd_parcelas,
                "valores_parcelas": valores_parcelas,
                "valor_parcela_medio": round(valor_total / max(1, qtd_parcelas), 2),
                "origens": ", ".join(sorted(grp["origem"].unique().tolist())),
            }
        )

    return pd.DataFrame(linhas)


def gerar_excel_multi_abas(abas_dict: dict[str, pd.DataFrame]) -> bytes:
    buffer = io.BytesIO()
    header_fill = PatternFill(start_color="005288", end_color="005288", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)

    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for nome_aba, df in abas_dict.items():
            if df is None or df.empty:
                continue
            aba_limpa = nome_aba[:31]
            df.to_excel(writer, index=False, sheet_name=aba_limpa)
            ws = writer.sheets[aba_limpa]
            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center")

            for col_cells in ws.columns:
                col_title = str(col_cells[0].value or "").upper()
                max_len = max(len(str(cell.value or "")) for cell in col_cells)
                ws.column_dimensions[col_cells[0].column_letter].width = min(max_len + 4, 52)
                if any(k in col_title for k in ("VALOR", "TOTAL", "DIFERENCA", "MONTANTE", "PARCELA_R")):
                    for c in col_cells[1:]:
                        if isinstance(c.value, (int, float)):
                            c.number_format = "#,##0.00"

    return buffer.getvalue()


def gerar_excel_generico(df: pd.DataFrame, nome_aba: str) -> bytes:
    return gerar_excel_multi_abas({nome_aba: df})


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
        "    If SetCellDirect(tbl, \"ACGL_ITEM-SGTXT\", rowIdx, valText) Then",
        "        SetTextoItemCell = True",
        "        Exit Function",
        "    End If",
        "    On Error Resume Next",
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
        "