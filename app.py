import os
import sys
import io
import re
import math
import base64
import hashlib
import zipfile
import unicodedata
import datetime
import html
from decimal import Decimal, ROUND_HALF_UP
import xml.etree.ElementTree as ET
import pandas as pd
import streamlit as st
from instrucoes_uso import renderizar_botao_instrucoes
from tratamento_divergencias import (
    renderizar_resumo_operacional, renderizar_painel_tratamento,
    obter_correcoes, obter_campos_correcao, consumir_reprocessamento, criar_id_divergencia,
)
from fluxo_sequencial import (
    exigir_etapa, registrar_etapa, gerar_token_execucao, invalidar_fluxo_desde,
    titulo_menu_fluxo,
)
from historico_relatorio_semanal import (
    hoje_sao_paulo, data_ultimo_domingo_concluido, periodo_semanal_mes,
    renderizar_historico_relatorios, callback_registrar_historico_montagem,
)
from recuperacao_execucao import (
    inicializar_recuperacao, registrar_upload, iniciar_etapa,
    salvar_artefato, recuperar_artefato, recuperar_upload_artefato,
    renderizar_aviso_recuperacao,
    contexto_execucao, salvar_contexto_execucao, botao_retomar_etapa, salvar_estado_interativo,
)

# O componente da Recalendarização é registrado uma única vez no contexto
# principal. O monitor global usa st.fragment para não interromper processos.
from componentes_portal import RECALENDARIZACAO_COMPARTILHADA as _RECALENDARIZACAO_COMPARTILHADA
from sincronizacao_global import renderizar_monitor_sincronizacao_global
from montagem_incremental import resumir_base_semana, separar_diferenca_incremental
from evidencias_fbl5n import renderizar_evidencias_fbl5n

# Garante que o módulo de autenticação carregado seja o arquivo ao lado deste app.py.
# Isso evita conflitos com cópias de auth_supabase.py em outros diretórios do ambiente.
_APP_DIR = os.path.dirname(os.path.abspath(__file__))
if _APP_DIR in sys.path:
    sys.path.remove(_APP_DIR)
sys.path.insert(0, _APP_DIR)
from auth_supabase import verificar_autenticacao, renderizar_controle_usuario_sidebar
from tema_sin import aplicar_tema_sin, renderizar_cabecalho_sin, renderizar_logo_sidebar, renderizar_rodape_sin

st.set_page_config(
    page_title="S.I.N. Portal CAR — Automação de Cartões",
    page_icon="favicon_sin.png",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Callback OAuth Microsoft: processar no root antes do roteamento e da autenticação
# local. O estado e o token cache ficam no Supabase, não dependem da Session State.
try:
    from sharepoint_oauth_delegado import processar_retorno_oauth_microsoft
    processar_retorno_oauth_microsoft()
except Exception as exc_oauth_callback:
    # A integração SharePoint é complementar; uma falha OAuth não interrompe o portal CAR.
    st.warning(f"Não foi possível processar o retorno da autenticação Microsoft: {exc_oauth_callback}")

# ==============================================================================
# IDENTIDADE VISUAL OFICIAL — BRANDBOOK S.I.N. IMPLANT SYSTEM (UNIFICADA)
# ==============================================================================
SIN_COLORS = {
    "azul": "#00629D",
    "azul_hover": "#004D7A",
    "laranja": "#ED8C00",
    "vermelho": "#C20019",
    "cinza_claro": "#D8D4D7",
    "cinza_chumbo": "#545860",
    "texto_escuro": "#23272D",
    "fundo_app": "#F3F5F8",
    "branco": "#FFFFFF",
}

SIN_EXTRA_CSS = f"""
<style>
.sin-col-heading {{
    color: {SIN_COLORS["azul"]} !important;
    font-size: 18px;
    font-weight: 700;
    margin: 4px 0 12px 0;
    line-height: 1.25;
}}
.sin-upload-heading {{ display: flex; align-items: center; gap: 8px; overflow: visible; }}
.sin-info-wrap {{ display: inline-flex; position: relative; align-items: center; cursor: help; z-index: 30; }}
.sin-info-dot {{ display: inline-flex; align-items: center; justify-content: center; width: 17px; height: 17px;
    border: 1px solid {SIN_COLORS["azul"]}; border-radius: 50%; color: {SIN_COLORS["azul"]};
    font-size: 11px; font-weight: 800; line-height: 1; background: #fff; }}
.sin-info-pop {{ display: none; position: absolute; top: calc(100% + 8px); left: 50%; transform: translateX(-50%);
    width: 270px; max-width: 65vw; padding: 10px 12px; border: 1px solid #D8DDE5; border-radius: 9px;
    background: #FFFFFF; color: #23272D; box-shadow: 0 8px 22px rgba(25, 45, 65, .18);
    font-size: 12px; font-weight: 400; line-height: 1.4; white-space: normal; z-index: 99999; }}
.sin-info-wrap:hover .sin-info-pop, .sin-info-wrap:focus-within .sin-info-pop {{ display: block; }}
</style>
"""


def render_sin_header(titulo: str, subtitulo: str):
    renderizar_cabecalho_sin(
        titulo=titulo,
        subtitulo=subtitulo,
        mostrar_stepper=False,
    )


# ==============================================================================
# MOTOR DE CONCILIAÇÃO MULTI-BASE, VÍNCULO ID SAP E PÓS-PROCESSAMENTO FBL5N
# ==============================================================================
UF_MAP = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia",
    "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás",
    "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul", "MG": "Minas Gerais",
    "PA": "Pará", "PB": "Paraíba", "PR": "Paraná", "PE": "Pernambuco", "PI": "Piauí",
    "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte", "RS": "Rio Grande do Sul",
    "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina", "SP": "São Paulo",
    "SE": "Sergipe", "TO": "Tocantins",
}

MESES_PT = {
    1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
    5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
    9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro",
}

CONTAS_BANDEIRAS_FBL5N = {"123321", "123324", "123326", "123323"}  # Master, Visa, Elo, Amex

# Estabelecimentos Comerciais (EC) e Terminais conhecidos da GetNet.
# EC final 773 (1426773): a transação é validada diretamente pelo extrato GetNet.
# EC final 899 (9529899): o EC identifica a rota, mas a fonte oficial de dados é Stone.
EC_GETNET_PAYGO = "1426773"
EC_GETNET_BAURU_FILIAIS = "4374425"
EC_GETNET_BELO_HORIZONTE_FILIAIS = "4374468"
EC_GETNET_GATEWAY_9529899 = "9529899"  # EC final 899 -> validar pela Stone
KNOWN_GETNET_ECS = (
    EC_GETNET_PAYGO,
    EC_GETNET_BAURU_FILIAIS,
    EC_GETNET_BELO_HORIZONTE_FILIAIS,
    EC_GETNET_GATEWAY_9529899,
)
TERMINAL_GETNET_TESTE_16292261 = "16292261"


def safe_str(v) -> str:
    """Retorna string limpa e nunca converte NaN/None do Pandas em 'Nan' ou 'None'."""
    if v is None:
        return ""
    try:
        if pd.isna(v):
            return ""
    except Exception:
        pass
    s = str(v).strip()
    if s.lower() in ("nan", "none", "null", "<na>", "nat"):
        return ""
    return s


def norm_text(s) -> str:
    raw = safe_str(s)
    if not raw:
        return ""
    txt = unicodedata.normalize("NFKD", raw).encode("ASCII", "ignore").decode("ASCII")
    return re.sub(r"\s+", " ", txt).strip().upper()


def classify_transaction_status(raw_status) -> str:
    """Aceita exclusivamente os quatro estados operacionais autorizados pela regra CAR."""
    st_norm = norm_text(raw_status).strip(" .;:-")
    if st_norm in {
        "CONFIRMADA", "CONFIRMADO", "APROVADA", "APROVADO",
        "TRANSACAO APROVADA COM SUCESSO", "TRANSACAO EXECUTADA COM SUCESSO",
    }:
        return "Confirmada"
    if st_norm in {"CANCELADA", "CANCELADO"}:
        return "Cancelada"
    # Não aceitar estados parciais/pendentes por conterem palavras como CONFIRM ou APPROVED.
    return ""


def classify_pagarme_matriz_status(row):
    """Classifica o status do CSV Pagar.me usando também o retorno da adquirente.

    No relatório Pagar.me, Status='paid' é o estado da plataforma, enquanto
    Acquirer_Message contém o retorno efetivo (Aprovado / Transação executada
    com sucesso). Status failed/pendente/negado nunca entra no cruzamento.
    Cancelamentos são elegíveis para identificação, mas geram aviso operacional.
    """
    status_raw = norm_text(get_row_val(row, "Status")).strip(" .;:-")
    mensagem = norm_text(
        get_row_val(
            row,
            "Acquirer_Message",
            "Mensagem da Adquirente",
            "Mensagem Adquirente",
            contains_keywords=["ACQUIRER", "MESSAGE"],
        )
    ).strip(" .;:-")
    data_cancelamento = safe_str(get_row_val(row, "Canceled_Date", "Data de Cancelamento"))

    if status_raw in {"CANCELED", "CANCELLED", "CANCELADA", "CANCELADO"} or data_cancelamento:
        return (
            "Cancelada",
            "A Pagar.me informa cancelamento. A venda será identificada pelos campos obrigatórios e exibida com aviso de cancelamento.",
        )

    if status_raw in {"PAID", "PAGO", "PAGA"}:
        mensagens_aprovadas = {
            "APROVADO",
            "APROVADA",
            "CONFIRMADO",
            "CONFIRMADA",
            "TRANSACAO APROVADA COM SUCESSO",
            "TRANSACAO EXECUTADA COM SUCESSO",
        }
        if mensagem in mensagens_aprovadas:
            return "Confirmada", ""
        return "", ""

    status_classificado = classify_transaction_status(status_raw)
    if status_classificado == "Cancelada":
        return (
            "Cancelada",
            "A Pagar.me informa cancelamento. A venda será identificada pelos campos obrigatórios e exibida com aviso de cancelamento.",
        )
    if status_classificado == "Confirmada":
        return "Confirmada", ""
    return "", ""


def paygo_status_exato(raw_status) -> str:
    """PayGo: mesma lista estrita de status autorizados, sem aceitar estados intermediários."""
    return classify_transaction_status(raw_status)


def get_row_val(row, *candidates, contains_keywords=None):
    """Busca coluna de forma tolerante a acentos, quebras de linha, espaços e maiúsculas."""
    for c in candidates:
        if c in row.index:
            val = safe_str(row.get(c))
            if val != "":
                return val
    norm_map = {norm_text(col): col for col in row.index}
    for c in candidates:
        nc = norm_text(c)
        if nc in norm_map:
            val = safe_str(row.get(norm_map[nc]))
            if val != "":
                return val
    if contains_keywords:
        for norm_col, orig_col in norm_map.items():
            if all(kw in norm_col for kw in contains_keywords):
                val = safe_str(row.get(orig_col))
                if val != "":
                    return val
    return ""


def clean_digits(v) -> str:
    s = safe_str(v)
    if not s:
        return ""
    s_sci = s.replace(",", ".")
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[eE][+-]?\d+", s_sci):
        try:
            s = f"{int(Decimal(s_sci))}"
        except Exception:
            pass
    elif s.endswith(".0") or s.endswith(",0"):
        s = s[:-2]
    return re.sub(r"\D", "", s)


def clean_nsu10(v) -> str:
    """Normaliza NSU para comparação usando somente os 10 primeiros dígitos."""
    return clean_digits(v)[:10]


def parse_scientific_id_parts(v) -> tuple:
    """
    Decodifica identificadores longos em notação científica (ex.: '4,38...+13' ou '6,12...+17')
    retornando (exact_digits, significant_prefix, expected_total_len).
    """
    s = safe_str(v)
    if not s:
        return "", "", 0
    s_sci = s.replace(",", ".")
    m = re.fullmatch(r"[+-]?(\d+)(?:\.(\d+))?[eE]\+?(\d+)", s_sci)
    if m:
        int_part = m.group(1)
        frac_part = m.group(2) or ""
        exp_val = int(m.group(3))
        sig_prefix = int_part + frac_part
        total_len = len(int_part) + exp_val
        try:
            exact_digits = f"{int(Decimal(s_sci))}"
        except Exception:
            exact_digits = sig_prefix.ljust(total_len, "0") if total_len >= len(sig_prefix) else sig_prefix
        return exact_digits, sig_prefix, total_len
    digits = clean_digits(s)
    return digits, digits, len(digits)


def clean_auth(v) -> str:
    s = safe_str(v)
    if not s:
        return ""
    if s.endswith(".0"):
        s = s[:-2]
    return re.sub(r"\s+", "", s).upper()


def extract_pagarme_card(r) -> str:
    """Extrai e formata o número do cartão nos relatórios CSV da Pagar.me (Matriz e Filiais)."""
    direct_card = get_row_val(
        r,
        "Card_Number",
        "Card Number",
        "Masked_Card_Number",
        "Card_Masked_Number",
        "Número do cartão",
        "Numero do cartao",
        "Nº do cartão",
        "N° do cartão",
        "N do cartao",
        "Cartão",
        "Cartao",
        "Card",
        contains_keywords=["CARTAO"],
    )
    if not direct_card:
        direct_card = get_row_val(r, contains_keywords=["CARD", "NUMBER"])
    if not direct_card:
        direct_card = get_row_val(r, contains_keywords=["MASKED"])

    p6 = clean_digits(
        get_row_val(
            r,
            "Card_First_Six_Digits",
            "Card First Six Digits",
            "First_Six_Digits",
            "First Six Digits",
            "Card_Bin",
            "Bin",
            "Primeiros 6 dígitos",
            "Primeiros 6 digitos",
            contains_keywords=["FIRST", "SIX"],
        )
    )
    if not p6:
        p6 = clean_digits(get_row_val(r, contains_keywords=["PRIMEIROS"]))

    p4 = clean_digits(
        get_row_val(
            r,
            "Card_Last_Four_Digits",
            "Card Last Four Digits",
            "Last_Four_Digits",
            "Last Four Digits",
            "Card_Last4",
            "Last4",
            "Últimos 4 dígitos",
            "Ultimos 4 digitos",
            "Final do cartão",
            "Final do cartao",
            contains_keywords=["LAST", "FOUR"],
        )
    )
    if not p4:
        p4 = clean_digits(get_row_val(r, contains_keywords=["ULTIMOS"]))
    if not p4:
        p4 = clean_digits(get_row_val(r, contains_keywords=["FINAL", "CARTAO"]))

    if p6 and p4:
        return f"{p6}******{p4}"

    if direct_card:
        dc_clean = safe_str(direct_card)
        digits_only = clean_digits(dc_clean)
        if "*" in dc_clean or "X" in dc_clean.upper():
            return dc_clean
        if len(digits_only) == 4:
            return f"{p6}******{digits_only}" if p6 else f"******{digits_only}"
        if len(digits_only) >= 10:
            return f"{digits_only[:6]}******{digits_only[-4:]}"
        return dc_clean

    if p4:
        return f"******{p4}"
    if p6:
        return f"{p6}******"
    return ""


def _comparar_atributos_cruzados(
    auth_origem, auth_adquirente, nsu_origem, nsu_adquirente,
    cartao_origem, cartao_adquirente, data_origem, data_adquirente,
    valor_origem, valor_adquirente, bandeira_origem, bandeira_adquirente,
    parcelas_origem, parcelas_adquirente,
) -> list[str]:
    """Retorna diferenças visíveis entre duas fontes já associadas à mesma venda."""
    motivos = []

    a_auth, b_auth = clean_auth(auth_origem), clean_auth(auth_adquirente)
    if a_auth and b_auth and a_auth.lstrip("0") != b_auth.lstrip("0"):
        motivos.append("Código de autorização divergente")

    def nsu_chaves(valores):
        if not isinstance(valores, (list, tuple, set)):
            valores = [valores]
        chaves = set()
        for valor in valores:
            dig = clean_nsu10(valor)
            if not dig:
                continue
            chaves.add(dig)
            if dig.lstrip("0"):
                chaves.add(dig.lstrip("0"))
        return chaves

    nsu_a = nsu_chaves(nsu_origem)
    nsu_b = nsu_chaves(nsu_adquirente)
    if nsu_a and nsu_b and not (nsu_a & nsu_b):
        motivos.append("NSU divergente")

    card_a, card_b = clean_digits(cartao_origem), clean_digits(cartao_adquirente)
    if card_a and card_b:
        if min(len(card_a), len(card_b)) >= 10:
            card_igual = (card_a[:6], card_a[-4:]) == (card_b[:6], card_b[-4:])
        elif min(len(card_a), len(card_b)) >= 8:
            card_igual = (card_a[:4], card_a[-4:]) == (card_b[:4], card_b[-4:])
        else:
            card_igual = card_a[-4:] == card_b[-4:]
        if not card_igual:
            motivos.append("Número do cartão divergente")

    data_a = format_date_br(data_origem, "")
    data_b = format_date_br(data_adquirente, "")
    if data_a and data_b and data_a != data_b:
        motivos.append("Data da venda divergente")

    try:
        valor_a = abs(parse_brl_float(valor_origem))
        valor_b = abs(parse_brl_float(valor_adquirente))
        if valor_a > 0 and valor_b > 0 and abs(valor_a - valor_b) > 0.05:
            motivos.append("Valor divergente")
    except Exception:
        pass

    brand_a = norm_brand(bandeira_origem)
    brand_b = norm_brand(bandeira_adquirente)
    if is_supported_brand(brand_a) and is_supported_brand(brand_b) and brand_a != brand_b:
        motivos.append("Bandeira divergente")

    parc_a = parse_int_safe(parcelas_origem, default=0)
    parc_b = parse_int_safe(parcelas_adquirente, default=0)
    if parc_a > 0 and parc_b > 0 and parc_a != parc_b:
        motivos.append("Quantidade de parcelas divergente")

    return motivos


def card_match_score(card_a: str, card_b: str) -> int:
    """
    Compara dois números de cartão mascarados:
      - 100: sequência completa de dígitos visíveis idêntica (BIN + últimos 4 dígitos)
      - 80: primeiros 4 dígitos + últimos 4 dígitos idênticos
      - 60: últimos 4 dígitos idênticos
      - 0: incompatível ou vazio
    """
    da = clean_digits(card_a)
    db = clean_digits(card_b)
    if not da or not db:
        return 0
    if da == db and len(da) >= 6:
        return 100
    if len(da) >= 8 and len(db) >= 8 and da[:4] == db[:4] and da[-4:] == db[-4:]:
        return 80
    if len(da) >= 4 and len(db) >= 4 and da[-4:] == db[-4:]:
        return 60
    return 0


def card_match_operational(card_a: str, card_b: str) -> bool:
    """Validação operacional do cartão: BIN visível e últimos 4 dígitos quando disponíveis."""
    da, db = clean_digits(card_a), clean_digits(card_b)
    if not da or not db:
        return False
    if min(len(da), len(db)) >= 10:
        return da[:6] == db[:6] and da[-4:] == db[-4:]
    if min(len(da), len(db)) >= 8:
        return da[:4] == db[:4] and da[-4:] == db[-4:]
    return da[-4:] == db[-4:]


def format_date_br(v, default_str: str = "") -> str:
    """Padroniza qualquer data (ISO, serial Excel, DD-MM-YYYY, datetime) para dd/mm/aaaa."""
    if v is None:
        return default_str
    if isinstance(v, (datetime.datetime, datetime.date, pd.Timestamp)):
        return v.strftime("%d/%m/%Y")

    s = safe_str(v)
    if not s:
        return default_str

    if re.fullmatch(r"\d{5}(?:\.\d+)?", s):
        try:
            serial_days = float(s)
            if 30000 <= serial_days <= 80000:
                dt = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=serial_days)
                return dt.strftime("%d/%m/%Y")
        except Exception:
            pass

    m_iso = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m_iso:
        ano, mes, dia = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        if 1 <= mes <= 12 and 1 <= dia <= 31:
            return f"{dia:02d}/{mes:02d}/{ano:04d}"

    m_br = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", s)
    if m_br:
        dia, mes, ano = int(m_br.group(1)), int(m_br.group(2)), int(m_br.group(3))
        if 1 <= mes <= 12 and 1 <= dia <= 31:
            return f"{dia:02d}/{mes:02d}/{ano:04d}"

    m_short = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2})(?:\s|T|$)", s)
    if m_short:
        dia, mes, ano2 = int(m_short.group(1)), int(m_short.group(2)), int(m_short.group(3))
        if 1 <= mes <= 12 and 1 <= dia <= 31:
            return f"{dia:02d}/{mes:02d}/{2000 + ano2:04d}"

    try:
        dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
        if pd.notna(dt):
            return dt.strftime("%d/%m/%Y")
    except Exception:
        pass

    return default_str


def parse_brl_float(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        val = float(v)
        return 0.0 if (math.isnan(val) or math.isinf(val)) else val
    s = safe_str(v).replace("R$", "").replace(" ", "")
    if not s or s == "-":
        return 0.0
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        val = float(s)
        return 0.0 if (math.isnan(val) or math.isinf(val)) else val
    except Exception:
        return 0.0


def parse_int_safe(v, default: int = 1) -> int:
    """Converte parcelas ou inteiros de forma segura, imune a NaN, vazios ou textos como '1x'."""
    if v is None:
        return default
    if isinstance(v, (int, float)):
        val = float(v)
        if math.isnan(val) or math.isinf(val):
            return default
        return int(val)
    s = safe_str(v)
    if not s or s == "-":
        return default
    try:
        val = float(s.replace(",", "."))
        if math.isnan(val) or math.isinf(val):
            return default
        return int(val)
    except Exception:
        digits = re.sub(r"\D", "", s)
        return int(digits) if digits else default


def parse_installment_count(v, default: int = 0) -> int:
    """Lê a quantidade total de parcelas sem transformar '01/03' em 103."""
    raw = safe_str(v)
    if not raw or raw == "-":
        return default
    txt = norm_text(raw)
    # Formatos de parcela atual/total: 01/03, 1 de 3, parcela 1/3.
    m = re.search(r"\b(\d{1,2})\s*(?:/|DE)\s*(\d{1,2})\b", txt)
    if m:
        total = int(m.group(2))
        return total if total > 0 else default
    # Formatos como 3X, 3 PARCELAS.
    m = re.search(r"\b(\d{1,2})\s*(?:X|PARCELAS?)\b", txt)
    if m:
        total = int(m.group(1))
        return total if total > 0 else default
    return parse_int_safe(raw, default=default)


def norm_adquirente(acq) -> str:
    raw = safe_str(acq)
    if not raw:
        return ""
    an = norm_text(raw)
    if "GET" in an:
        return "GetNet"
    if "STONE" in an:
        return "Stone"
    if "PAGAR" in an:
        return "Pagarme"
    if "PAYGO" in an:
        return "PayGo"
    if "REDE" in an:
        return "Rede"
    if "CIELO" in an:
        return "Cielo"
    return raw.title()


def norm_brand(b) -> str:
    bn = norm_text(b)
    if "MASTER" in bn:
        return "Master"
    if "VISA" in bn:
        return "Visa"
    if "ELO" in bn:
        return "Elo"
    if "AMEX" in bn or "AMERICAN" in bn:
        return "Amex"
    if "HIPER" in bn:
        return "Hiper"
    if "DINERS" in bn:
        return "Diners"
    raw = safe_str(b)
    return raw.title() if raw else "Outro"


def is_supported_brand(value) -> bool:
    """Somente as quatro bandeiras aceitas pelo processo de adquirentes."""
    return norm_brand(value) in {"Amex", "Elo", "Master", "Visa"}


def norm_method(m) -> str:
    mn = norm_text(m)
    if "DEBIT" in mn or "DÉBIT" in mn:
        return "Débito"
    return "Crédito"


def extract_known_ec(text: str) -> str:
    digits = clean_digits(text)
    for ec in KNOWN_GETNET_ECS:
        if ec in digits:
            return ec
    return ""


def fast_read_excel_xml(
    file_bytes: bytes,
    sheet_name: str = None,
    sheet_idx: int = 1,
    header_row: int = 1,
    auto_header_keywords: list = None,
    track_section_ec: bool = False,
):
    with zipfile.ZipFile(io.BytesIO(file_bytes), "r") as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            with z.open("xl/sharedStrings.xml") as f:
                ctx = ET.iterparse(f, events=("start", "end"))
                _, root = next(ctx)
                for ev, el in ctx:
                    if ev == "end" and el.tag.endswith("}si"):
                        shared.append("".join(t.text or "" for t in el.iter() if t.tag.endswith("}t")))
                        root.clear()

        sheet_target = f"xl/worksheets/sheet{sheet_idx}.xml"
        if sheet_name:
            wb_xml = ET.fromstring(z.read("xl/workbook.xml"))
            rels_xml = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
            rid_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels_xml}
            for el in wb_xml.iter():
                if el.tag.endswith("}sheet") and norm_text(el.attrib.get("name")) == norm_text(sheet_name):
                    rid = el.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                    t = rid_map[rid].lstrip("/")
                    sheet_target = t if t.startswith("xl/") else "xl/" + t
                    break

        all_rows = []
        max_col = 0
        with z.open(sheet_target) as f:
            ctx = ET.iterparse(f, events=("start", "end"))
            _, root = next(ctx)
            cur_row = {}
            seq_idx = 0
            for ev, el in ctx:
                if ev == "end" and el.tag.endswith("}c"):
                    seq_idx += 1
                    ref = el.attrib.get("r", "")
                    col_str = "".join(ch for ch in ref if ch.isalpha())
                    if col_str:
                        col_idx = 0
                        for ch in col_str:
                            col_idx = col_idx * 26 + (ord(ch) - 64)
                    else:
                        col_idx = seq_idx
                    if col_idx > max_col:
                        max_col = col_idx
                    t = el.attrib.get("t", "")
                    v_el = next((ch for ch in el if ch.tag.endswith("}v")), None)
                    is_el = next((ch for ch in el if ch.tag.endswith("}is")), None)
                    val = None
                    if t == "s" and v_el is not None and v_el.text is not None:
                        val = shared[int(v_el.text)]
                    elif t == "inlineStr" and is_el is not None:
                        val = "".join(x.text or "" for x in is_el.iter() if x.tag.endswith("}t"))
                    elif v_el is not None and v_el.text is not None:
                        val = v_el.text
                    elif is_el is not None:
                        val = "".join(x.text or "" for x in is_el.iter() if x.tag.endswith("}t"))
                    cur_row[col_idx] = val
                elif ev == "end" and el.tag.endswith("}row"):
                    r_num = parse_int_safe(el.attrib.get("r"), len(all_rows) + 1)
                    if cur_row:
                        all_rows.append((r_num, dict(cur_row)))
                    cur_row = {}
                    seq_idx = 0
                    root.clear()

    if not all_rows:
        return pd.DataFrame()

    resolved_header_row = header_row
    if auto_header_keywords:
        for r_num, r_dict in all_rows[:35]:
            row_joined = " | ".join(norm_text(v) for v in r_dict.values() if safe_str(v))
            if any(kw in row_joined for kw in auto_header_keywords):
                resolved_header_row = r_num
                break

    current_section_ec = ""
    header_vals = None
    records = []

    for r_num, r_dict in all_rows:
        row_joined = " ".join(safe_str(v) for v in r_dict.values() if safe_str(v))
        if track_section_ec and row_joined:
            found_ec = extract_known_ec(row_joined)
            if found_ec and r_num <= resolved_header_row:
                current_section_ec = found_ec
            elif found_ec and any(k in norm_text(row_joined) for k in ("ESTABELECIMENTO", "EC", "FILIAL", "TOTAL", "BAURU", "BELO HORIZONTE")):
                current_section_ec = found_ec

        if r_num < resolved_header_row:
            continue
        if r_num == resolved_header_row:
            header_vals = [safe_str(r_dict.get(c, None)) or f"col_{c - 1}" for c in range(1, max_col + 1)]
            continue

        if header_vals is not None:
            row_list = [r_dict.get(c, None) for c in range(1, max_col + 1)]
            if track_section_ec:
                row_list.append(current_section_ec)
            records.append(row_list)

    if header_vals is None or not records:
        return pd.DataFrame()

    cols = list(header_vals) + (["__SECTION_EC__"] if track_section_ec else [])
    return pd.DataFrame(records, columns=cols)


def read_csv_smart(file_bytes: bytes, preserve_identifiers: bool = False) -> pd.DataFrame:
    """Lê CSV com detecção de separador/encoding.

    preserve_identifiers=True mantém códigos, NSUs e autorizações como texto para
    impedir perda de precisão por conversão automática do Pandas para float/notação
    científica. O padrão antigo permanece para todos os demais módulos.
    """
    for enc in ("utf-8-sig", "cp1252", "latin1"):
        try:
            read_kwargs = {"dtype": str, "keep_default_na": False} if preserve_identifiers else {}
            df = pd.read_csv(
                io.BytesIO(file_bytes), sep=None, engine="python", encoding=enc,
                **read_kwargs,
            )
            df.columns = [safe_str(c).replace("\ufeff", "").strip() for c in df.columns]
            return df
        except Exception:
            continue
    return pd.DataFrame()


def read_sap_dataframe(sap_bytes: bytes) -> pd.DataFrame:
    """Lê a Base ID SAP em XLSX ou CSV sem alterar as regras de indexação."""
    try:
        is_xlsx = zipfile.is_zipfile(io.BytesIO(sap_bytes))
    except Exception:
        is_xlsx = False
    if is_xlsx:
        df = fast_read_excel_xml(sap_bytes, sheet_idx=1, header_row=1)
    else:
        df = pd.DataFrame()
        for enc in ("utf-8-sig", "cp1252", "latin1"):
            try:
                df = pd.read_csv(
                    io.BytesIO(sap_bytes), sep=None, engine="python",
                    encoding=enc, dtype=str, keep_default_na=False,
                )
                break
            except Exception:
                continue
    if df is None:
        return pd.DataFrame()
    df.columns = [safe_str(c).replace("\ufeff", "").strip() for c in df.columns]
    return df


def renderizar_titulo_upload_com_info(titulo: str, explicacao: str) -> None:
    titulo_html = html.escape(titulo)
    explicacao_html = html.escape(explicacao)
    st.markdown(
        f'<div class="sin-col-heading sin-upload-heading">{titulo_html}'
        f'<span class="sin-info-wrap" tabindex="0" aria-label="Informações">'
        f'<span class="sin-info-dot">i</span>'
        f'<span class="sin-info-pop">{explicacao_html}</span></span></div>',
        unsafe_allow_html=True,
    )


def _data_em_intervalo(valor, inicio: datetime.date, fim: datetime.date) -> bool | None:
    texto = format_date_br(valor, "")
    if not texto:
        return None
    try:
        data = datetime.datetime.strptime(texto, "%d/%m/%Y").date()
        return inicio <= data <= fim
    except Exception:
        return None


def filtrar_registros_periodo(df: pd.DataFrame, inicio: datetime.date, fim: datetime.date):
    if df is None or df.empty:
        return (df.copy() if df is not None else pd.DataFrame()), 0
    coluna_data = next((c for c in df.columns if norm_text(c) in {"TRANSACAO", "DATA VENDA", "DATA DA VENDA"}), None)
    if not coluna_data:
        return df.copy(), 0
    manter = []
    fora = 0
    for valor in df[coluna_data].tolist():
        pertence = _data_em_intervalo(valor, inicio, fim)
        if pertence is False:
            manter.append(False)
            fora += 1
        else:
            # Datas vazias/ininterpretáveis não são descartadas silenciosamente.
            manter.append(True)
    return df.loc[manter].copy(), fora


def filtrar_divergencias_periodo(divergencias: list[dict], inicio: datetime.date, fim: datetime.date) -> list[dict]:
    campos_data = ("Data_Venda", "Data_PayGo", "Data_Pagarme", "Data_Adquirente")
    resultado = []
    for item in divergencias or []:
        datas = [_data_em_intervalo(item.get(c), inicio, fim) for c in campos_data if safe_str(item.get(c))]
        validas = [v for v in datas if v is not None]
        if not validas or any(validas):
            resultado.append(item)
    return resultado


def resumir_status_relatorio_periodo(xlsm_bytes: bytes, inicio: datetime.date, fim: datetime.date) -> dict:
    """Resume somente os registros do período semanal selecionado no XLSM exportado."""
    status_labels = (
        "Crédito Manual", "Baixa Automática", "Crédito Internacional",
        "Estorno Parcial", "Estorno Total", "Creditar",
    )
    contagens = {label: 0 for label in status_labels}
    qtd = 0
    valor_total = 0.0
    try:
        df = fast_read_excel_xml(xlsm_bytes, sheet_name="Dados_Adquirentes", sheet_idx=1, header_row=4)
    except Exception:
        df = pd.DataFrame()
    if df is not None and not df.empty:
        coluna_status = next((c for c in df.columns if norm_text(c) == "STATUS"), None)
        coluna_data = next((c for c in df.columns if norm_text(c) in {"TRANSACAO", "DATA VENDA", "DATA DA VENDA"}), None)
        coluna_valor = next((c for c in df.columns if norm_text(c) in {"VALOR", "VALOR BRUTO"}), None)
        for _, row in df.iterrows():
            if coluna_data:
                pertence = _data_em_intervalo(row.get(coluna_data), inicio, fim)
                if pertence is not True:
                    continue
            qtd += 1
            if coluna_valor:
                valor_total += abs(parse_brl_float(row.get(coluna_valor)))
            status_norm = norm_text(row.get(coluna_status)) if coluna_status else ""
            mapa = {
                "CREDITO MANUAL": "Crédito Manual",
                "BAIXA AUTOMATICA": "Baixa Automática",
                "CREDITO INTERNACIONAL": "Crédito Internacional",
                "ESTORNO PARCIAL": "Estorno Parcial",
                "ESTORNO TOTAL": "Estorno Total",
                "CREDITAR": "Creditar",
            }
            label = mapa.get(status_norm)
            if label:
                contagens[label] += 1
    return {"quantidade_registros": qtd, "valor_total": round(valor_total, 2), "status": contagens}


# Regras corporativas de classificação do ID Cliente SAP.
# 1/2/8 = cliente nacional; 3 = cliente internacional;
# 4/5/6/7 (e prefixos não reconhecidos) devem ser tratados como alerta 800921.
SAP_PREFIXOS_NACIONAIS = frozenset({"1", "2", "8"})
SAP_PREFIXO_INTERNACIONAL = "3"
SAP_PREFIXOS_NAO_PERMITIDOS = frozenset({"4", "5", "6", "7"})


def classificar_id_cliente_sap(valor) -> str:
    """Classifica o ID Cliente SAP conforme a regra corporativa de prefixos."""
    id_cliente = parse_int_safe(valor, 0)
    if id_cliente <= 0:
        return "SEM_ID"
    if id_cliente == 800921:
        return "ALERTA_800921"
    prefixo = str(abs(id_cliente))[0]
    if prefixo in SAP_PREFIXOS_NACIONAIS:
        return "CLIENTE_NACIONAL"
    if prefixo == SAP_PREFIXO_INTERNACIONAL:
        return "CLIENTE_INTERNACIONAL"
    if prefixo in SAP_PREFIXOS_NAO_PERMITIDOS:
        return "PREFIXO_NAO_PERMITIDO"
    return "PREFIXO_NAO_CLASSIFICADO"


def _id_cliente_sap_eh_valido(valor) -> bool:
    return classificar_id_cliente_sap(valor) in {
        "CLIENTE_NACIONAL",
        "CLIENTE_INTERNACIONAL",
    }


def _indexar_sap_priorizando_id_valido(indice: dict, chave: str, info: tuple) -> None:
    """Prefere um ID válido se houver CPF/nome/e-mail duplicado na Base ID SAP."""
    if not chave:
        return
    atual = indice.get(chave)
    if atual is None or (
        not _id_cliente_sap_eh_valido(atual[0])
        and _id_cliente_sap_eh_valido(info[0])
    ):
        indice[chave] = info


def _converter_info_sap_em_alerta(info: tuple, metodo: str):
    """Converte IDs fora dos prefixos permitidos em 800921, preservando cadastro."""
    try:
        id_original = parse_int_safe(info[0], 0)
    except Exception:
        id_original = 0
    classificacao = classificar_id_cliente_sap(id_original)
    if classificacao in {"CLIENTE_NACIONAL", "CLIENTE_INTERNACIONAL"}:
        return info, metodo
    if id_original == 800921:
        return (800921, *tuple(info[1:5])), "ALERTA_800921"
    prefixo = str(abs(id_original))[0] if id_original > 0 else "NAO_IDENTIFICADO"
    info_alerta = (
        800921,
        safe_str(info[1]) or "CLIENTE PARA REVISÃO",
        safe_str(info[2]),
        safe_str(info[3]) or "-",
        safe_str(info[4]) or "-",
    )
    return info_alerta, f"ALERTA_800921_PREFIXO_{prefixo}"


@st.cache_data(show_spinner=False)
def build_sap_index(sap_bytes: bytes):
    df_sap = read_sap_dataframe(sap_bytes)
    s_doc, s_nom, s_n35, s_em = {}, {}, {}, {}
    for _, r in df_sap.iterrows():
        cli = r.get("Cliente")
        if not safe_str(cli):
            continue
        cli_int = parse_int_safe(cli, 0)
        if cli_int <= 0:
            continue
        dc = clean_digits(r.get("CPF/CNPJ")) or clean_digits(r.get("CNPJ"))
        dp = dc.zfill(11) if 0 < len(dc) <= 11 else (dc.zfill(14) if 11 < len(dc) <= 14 else dc)
        nn = norm_text(r.get("Nome 1"))
        em = safe_str(r.get("Endereço de e-mail")).upper()
        info = (
            cli_int,
            safe_str(r.get("Nome 1")),
            dp,
            safe_str(r.get("Local")) or "-",
            UF_MAP.get(safe_str(r.get("Rg")).upper(), "-"),
        )
        _indexar_sap_priorizando_id_valido(s_doc, dp, info)
        _indexar_sap_priorizando_id_valido(s_nom, nn, info)
        if len(nn) >= 12:
            _indexar_sap_priorizando_id_valido(s_n35, nn[:35], info)
        if "@" in em:
            _indexar_sap_priorizando_id_valido(s_em, em, info)
    return s_doc, s_nom, s_n35, s_em


@st.cache_data(show_spinner=False)
def build_sap_lookup_by_id(sap_bytes: bytes) -> dict:
    """Índice explícito Cliente SAP -> dados cadastrais para corrigir IDs 800921."""
    df_sap = read_sap_dataframe(sap_bytes)
    lookup = {}
    if df_sap is None or df_sap.empty:
        return lookup
    for _, row in df_sap.iterrows():
        cliente = parse_int_safe(row.get("Cliente"), 0)
        if not _id_cliente_sap_eh_valido(cliente):
            # IDs 4/5/6/7 não podem ser aplicados manualmente como clientes válidos.
            continue
        cpf_cnpj = clean_digits(row.get("CPF/CNPJ")) or clean_digits(row.get("CNPJ"))
        doc_pad = cpf_cnpj.zfill(11) if 0 < len(cpf_cnpj) <= 11 else (cpf_cnpj.zfill(14) if 11 < len(cpf_cnpj) <= 14 else cpf_cnpj)
        lookup[str(cliente)] = (
            cliente,
            safe_str(row.get("Nome 1")),
            doc_pad,
            safe_str(row.get("Local")) or "-",
            UF_MAP.get(safe_str(row.get("Rg")).upper(), "-"),
        )
    return lookup


def gerar_alertas_id_800921(df_novos: pd.DataFrame) -> list[dict]:
    """Lista todas as linhas geradas com SAP 800921, inclusive exceções forçadas."""
    alertas = []
    if df_novos is None or df_novos.empty or "SAP" not in df_novos.columns:
        return alertas
    for idx, row in df_novos.iterrows():
        if parse_int_safe(row.get("SAP"), 0) != 800921:
            continue
        alertas.append({
            "__row_idx": int(idx),
            "Plataforma": safe_str(row.get("PLATAFORMA")),
            "Adquirente": safe_str(row.get("ADQUIRENTE")),
            "Status_Transacao": safe_str(row.get("STATUS TRANSACAO")),
            "Cod_Autorizacao": safe_str(row.get("PEDIDOS")),
            "NSU": safe_str(row.get("REF. HOST")),
            "Cliente_Extrato": safe_str(row.get("NOME CLIENTE")),
            "CPF_CNPJ": safe_str(row.get("CPF/CNPJ")),
            "Bandeira": safe_str(row.get("BANDEIRA")),
            "Valor": round(abs(parse_brl_float(row.get("VALOR"))), 2),
            "ID_Atribuido": 800921,
            "Motivo": safe_str(row.get("DESCRIÇÃO")) or "ID SAP 800921 para revisão.",
        })
    return alertas


def listar_linhas_sap_800921_xlsm(
    xlsm_bytes: bytes,
    periodo_inicio=None,
    periodo_fim=None,
) -> pd.DataFrame:
    """Retorna as linhas do período que permaneceram com SAP 800921 para revisão."""
    try:
        df = fast_read_excel_xml(
            xlsm_bytes,
            sheet_name="Dados_Adquirentes",
            sheet_idx=1,
            header_row=4,
        )
    except Exception:
        return pd.DataFrame()
    if df is None or df.empty or "SAP" not in df.columns:
        return pd.DataFrame()

    ids = df["SAP"].map(lambda v: parse_int_safe(v, 0))
    saida = df.loc[ids.eq(800921)].copy()
    if saida.empty:
        return saida

    if periodo_inicio is not None and periodo_fim is not None and "TRANSACAO" in saida.columns:
        def _dentro_periodo(valor):
            data_br = format_date_br(valor, "")
            if not data_br:
                return True  # Data inválida permanece visível para revisão.
            try:
                data_obj = datetime.datetime.strptime(data_br, "%d/%m/%Y").date()
                return periodo_inicio <= data_obj <= periodo_fim
            except Exception:
                return True
        saida = saida.loc[saida["TRANSACAO"].map(_dentro_periodo)].copy()

    colunas = [
        c for c in [
            "TRANSACAO", "ADQUIRENTE", "PEDIDOS", "NOME CLIENTE",
            "CPF/CNPJ", "SAP", "STATUS", "VALOR", "BANDEIRA",
            "PARCELAS", "DESCRIÇÃO",
        ] if c in saida.columns
    ]
    return saida[colunas].reset_index(drop=True)


def _nome_identifica_sin_sistema_implante(nome) -> bool:
    """Reconhece o cliente institucional SIN quando o documento não foi localizado."""
    nome_norm = norm_text(nome)
    if not nome_norm:
        return False
    aliases = {
        "SIN",
        "S I N",
        "SISTEMA DE IMPLANTE NACIONAL",
        "SIN SISTEMA DE IMPLANTE NACIONAL",
    }
    return (
        nome_norm in aliases
        or "SISTEMA DE IMPLANTE NACIONAL" in nome_norm
        or (nome_norm.startswith("SIN ") and "IMPLANTE" in nome_norm)
    )


def resolve_sap_id(sap_index, doc="", nome="", email=""):
    s_doc, s_nom, s_n35, s_em = sap_index
    dc = clean_digits(doc)
    dp = dc.zfill(11) if 0 < len(dc) <= 11 else (dc.zfill(14) if 11 < len(dc) <= 14 else dc)

    def _validar_resultado(info, metodo):
        return _converter_info_sap_em_alerta(info, metodo)

    if dp and dp in s_doc:
        return _validar_resultado(s_doc[dp], "CPF/CNPJ Exato")
    nn = norm_text(nome)
    # Regra SIN: se o cliente é identificado como SIN, mas CPF/CNPJ não
    # localizou uma correspondência exata na Base ID SAP, nunca assumir
    # um cliente pela semelhança do nome ou e-mail. Disparar 800921.
    if _nome_identifica_sin_sistema_implante(nome):
        return (
            800921,
            safe_str(nome) or "SIN - SISTEMA DE IMPLANTE NACIONAL",
            dp,
            "-",
            "-",
        ), "ALERTA_800921_SIN_SEM_DOCUMENTO"
    if nn and nn in s_nom:
        return _validar_resultado(s_nom[nn], "Nome Exato")
    if len(nn) >= 12 and nn[:35] in s_n35:
        return _validar_resultado(s_n35[nn[:35]], "Nome SAP (35 chars)")
    em = safe_str(email).upper()
    if "@" in em and em in s_em:
        return _validar_resultado(s_em[em], "E-mail")
    return (
        800921,
        safe_str(nome) or "CLIENTE NÃO LOCALIZADO",
        dp,
        "-",
        "-",
    ), "ALERTA_800921_SEM_CORRESPONDENCIA"



def index_controlpay(cp_bytes: bytes):
    """
    Retorna (by_auth, by_nsu, entries_list) para compatibilidade com as rotinas auxiliares.
    No fluxo atual de PayGo, a identificação operacional do ControlPay prioriza Data,
    Valor, Parcelas, Cartão e Bandeira; NSU/REF.HOST do PayGo não são chave de associação.
    """
    df_cp = fast_read_excel_xml(cp_bytes, sheet_idx=1, header_row=1)
    by_auth, by_nsu, entries = {}, {}, []
    if df_cp is None or df_cp.empty:
        return by_auth, by_nsu, entries

    for idx, r in df_cp.iterrows():
        au = clean_auth(get_row_val(r, "Token/ Referência", "Token/Referência", "Autorização"))
        nsu = clean_digits(get_row_val(r, "NSU/TID", "NSU", contains_keywords=["NSU"]))
        cli_raw = get_row_val(r, "Cliente")
        m_doc = re.search(r"\(([\d\.\-\/]+)\)\s*(.*)", cli_raw)
        doc_cp = clean_digits(m_doc.group(1)) if m_doc else clean_digits(get_row_val(r, "CPF/CNPJ", "Documento"))
        nom_cp = m_doc.group(2).strip() if m_doc else cli_raw.strip()
        card_cp = extract_pagarme_card(r)

        val_cp = round(abs(parse_brl_float(get_row_val(r, "Valor", "Valor Bruto", "Valor Total", contains_keywords=["VALOR"]))), 2)
        brand_cp = norm_brand(get_row_val(r, "Bandeira", "Produto", "Forma de Pagamento", contains_keywords=["BANDEIRA"]))
        # Sem parcelas informadas, o ControlPay não pode validar por presunção de parcela única.
        parc_cp = parse_installment_count(get_row_val(r, "Parcelas", "Qtd. Parcelas", "Nº Parcelas", "Quantidade de Parcelas", contains_keywords=["PARCELA"]), default=0)
        dt_cp = format_date_br(get_row_val(r, "Data", "Data da Venda", "Data Transação", contains_keywords=["DATA"]), "")
        ec_cp = extract_known_ec(get_row_val(r, "Estabelecimento", "EC", contains_keywords=["ESTABELECIMENTO"]))

        ent = {
            "idx": idx,
            "doc": doc_cp,
            "nome": nom_cp,
            "card": card_cp,
            "auth": au,
            "nsu": nsu,
            "val": val_cp,
            "brand": brand_cp,
            "parcelas": parc_cp,
            "dt_br": dt_cp,
            "ec": ec_cp,
            "used_ec1426773": False,
            "used_paygo": False,
        }
        entries.append(ent)
        if au:
            by_auth[au] = ent
            by_auth[au.lstrip("0")] = ent
        if nsu:
            by_nsu[nsu] = ent
            by_nsu[nsu.lstrip("0")] = ent
            nsu10 = clean_nsu10(nsu)
            if nsu10:
                by_nsu.setdefault(nsu10, ent)
                by_nsu.setdefault(nsu10.lstrip("0"), ent)
    return by_auth, by_nsu, entries


def match_controlpay_by_paygo_refhost(
    ref_host_raw: str,
    cp_nsu: dict,
    cp_entries: list,
    val: float = None,
    dt_br: str = "",
):
    """
    Cruza a coluna REF.HOST da PayGo (ex.: 4,38...+13 ou 6,12...+17) com NSU/TID do ControlPay:
      1) Match exato dos dígitos completos decodificados;
      2) Match por prefixo significativo + mesmo comprimento total caso o CSV tenha
         sido salvo com arredondamento de exibição científica do Excel.
    """
    exact_digits, sig_prefix, total_len = parse_scientific_id_parts(ref_host_raw)
    if not exact_digits:
        return None

    hit = cp_nsu.get(exact_digits) or cp_nsu.get(exact_digits.lstrip("0"))
    if hit:
        return hit

    if len(sig_prefix) >= 3 and len(sig_prefix) < total_len and cp_entries:
        cands = []
        val_abs = round(abs(val), 2) if val is not None else None
        for ent in cp_entries:
            ent_nsu = ent.get("nsu", "")
            if not ent_nsu or len(ent_nsu) != total_len:
                continue
            if not ent_nsu.startswith(sig_prefix):
                continue
            val_rank = 0 if (val_abs is not None and abs(ent["val"] - val_abs) <= 0.05) else 1
            dt_rank = 0 if (dt_br and ent["dt_br"] == dt_br) else 1
            cands.append((val_rank, dt_rank, ent["idx"], ent))
        if cands:
            cands.sort(key=lambda x: x[:3])
            return cands[0][3]

    return None


def match_controlpay_by_paygo_operational_fields(
    cp_entries: list,
    dt_br: str,
    val: float,
    parcelas,
    card: str,
    brand: str,
):
    """Localiza o cliente no ControlPay pelo conjunto operacional completo do PayGo.

    NSU/REF.HOST do PayGo não são usados como chave, pois podem vir incorretos
    ou em notação científica. Exige Data + Valor + Parcelas + Cartão + Bandeira.
    Só retorna um registro inequívoco para evitar atribuição errada de cliente.
    """
    data_ref = format_date_br(dt_br, "")
    valor_ref = round(abs(parse_brl_float(val)), 2)
    parcelas_ref = parse_installment_count(parcelas, default=0)
    cartao_ref = safe_str(card)
    bandeira_ref = norm_brand(brand)

    if (
        not data_ref
        or valor_ref <= 0
        or parcelas_ref <= 0
        or not clean_digits(cartao_ref)
        or not is_supported_brand(bandeira_ref)
    ):
        return None

    candidatos = []
    for ent in cp_entries or []:
        if ent.get("used_paygo") or not (ent.get("doc") or ent.get("nome")):
            continue
        if format_date_br(ent.get("dt_br"), "") != data_ref:
            continue
        diferenca_valor = abs(float(ent.get("val", 0) or 0) - valor_ref)
        if diferenca_valor > 0.05:
            continue
        if parse_int_safe(ent.get("parcelas"), default=0) != parcelas_ref:
            continue
        bandeira_cp = norm_brand(ent.get("brand", ""))
        if not is_supported_brand(bandeira_cp) or bandeira_cp != bandeira_ref:
            continue
        if not card_match_operational(cartao_ref, ent.get("card", "")):
            continue
        qualidade = (0 if diferenca_valor <= 0.01 else 1,)
        candidatos.append((qualidade, ent))

    if not candidatos:
        return None
    candidatos.sort(key=lambda x: x[0])
    melhor_qualidade = candidatos[0][0]
    melhores = [ent for qualidade, ent in candidatos if qualidade == melhor_qualidade]
    if len(melhores) != 1:
        return None
    melhor = melhores[0]
    melhor["used_paygo"] = True
    return melhor


def match_controlpay_ec1426773(cp_entries: list, val: float, brand: str, parcelas, dt_br: str = ""):
    """
    Regra legada de apoio para EC 1426773. O fluxo atual de PayGo utiliza
    match_controlpay_by_paygo_operational_fields, que exige Data + Valor +
    Parcelas + Cartão + Bandeira antes de resolver o cliente na Base ID SAP.
    """
    if not cp_entries:
        return None
    val_abs = round(abs(val), 2)
    if val_abs <= 0:
        return None
    brand_target = norm_brand(brand)
    parc_target = max(1, parse_int_safe(parcelas, default=1))

    cands = []
    for ent in cp_entries:
        if not (ent["doc"] or ent["nome"]):
            continue
        val_diff = abs(ent["val"] - val_abs)
        if val_diff > 0.05:
            continue
        if brand_target != "Outro" and ent["brand"] != "Outro" and ent["brand"] != brand_target:
            continue
        if ent["parcelas"] != parc_target:
            continue

        used_rank = 1 if ent["used_ec1426773"] else 0
        ec_rank = 0 if ent["ec"] == EC_GETNET_PAYGO else 1
        date_rank = 0 if (dt_br and ent["dt_br"] == dt_br) else 1
        exact_val_rank = 0 if val_diff <= 0.01 else 1
        cands.append((used_rank, ec_rank, exact_val_rank, date_rank, ent["idx"], ent))

    if not cands:
        return None
    cands.sort(key=lambda x: x[:5])
    best = cands[0][5]
    best["used_ec1426773"] = True
    return best


class AcquirerReconciler:
    """
    Indexa registros Stone/GetNet com bandeiras válidas (Amex, Elo, Master, Visa).
    Respeita os ECs e Terminais GetNet:
      - 1426773 (final 773) -> validação PayGo pela própria GetNet
      - 9529899 (final 899) -> rota PayGo cuja fonte oficial é Stone
      - 4374425 -> Filiais Bauru (SAP 800921)
      - 4374468 -> Filiais Belo Horizonte (SAP 800921)
      - Terminal 16292261 -> transação de teste (SAP 800921)
    """

    def __init__(self, df_stone: pd.DataFrame, df_getnet: pd.DataFrame, default_date: str = ""):
        self.items = []
        self.by_acq_auth_nsu = {}
        self.by_acq_auth_dt_val = {}
        self.by_acq_nsu_dt_val = {}
        self.by_acq_auth = {}
        self.by_acq_nsu = {}

        if df_stone is not None and not df_stone.empty:
            for _, r in df_stone.iterrows():
                st_class = classify_transaction_status(get_row_val(r, "ULTIMO STATUS", "STATUS"))
                if not st_class:
                    continue
                auth = clean_auth(get_row_val(r, "CÓDIGO DE AUTORIZAÇÃO", "CODIGO DE AUTORIZACAO", "AUTORIZACAO"))
                nsu = clean_digits(get_row_val(r, "STONE ID", "NSU"))
                card = get_row_val(r, "N DO CARTAO", "Nº DO CARTÃO", "NUMERO DO CARTAO", "CARTAO", contains_keywords=["CARTAO"])
                doc = clean_digits(get_row_val(r, "DOCUMENTO", "CPF/CNPJ"))
                dt_br = format_date_br(get_row_val(r, "DATA DA VENDA", "DATA VENDA", "DATA/HORA DA VENDA", "DATA"), "")
                val = round(abs(parse_brl_float(get_row_val(r, "VALOR BRUTO", "VALOR"))), 2)
                if not auth and not nsu and val <= 0:
                    continue
                bandeira_raw = get_row_val(r, "BANDEIRA")
                parcelas_raw = get_row_val(
                    r, "N DE PARCELAS", "Nº DE PARCELAS", "NUMERO DE PARCELAS",
                    "QTD DE PARCELAS", "QUANTIDADE DE PARCELAS", "PARCELAS",
                    contains_keywords=["PARCELA"],
                )
                parcelas_num = parse_installment_count(parcelas_raw, default=0)
                # Somente transações aprovadas/confirmadas/canceladas e com os dados completos
                # podem servir de fonte oficial de autorização/cartão para os cruzamentos.
                if (
                    not is_supported_brand(bandeira_raw)
                    or not st_class
                    or not auth
                    or not dt_br
                    or val <= 0
                    or parcelas_num <= 0
                    or not clean_digits(card)
                ):
                    continue
                item = {
                    "idx": len(self.items),
                    "acq": "Stone",
                    "ec": "",
                    "terminal": "",
                    "is_bauru_4374425": False,
                    "is_terminal_teste_16292261": False,
                    "auth": auth,
                    "nsu": nsu,
                    "cv": nsu,
                    "card": card,
                    "doc": doc,
                    "dt_br": dt_br,
                    "val": val,
                    "bandeira": bandeira_raw,
                    "brand_norm": norm_brand(bandeira_raw),
                    "modalidade": get_row_val(r, "PRODUTO", "MODALIDADE"),
                    "parcelas": parcelas_num,
                    "status": st_class,
                    "matched": False,
                }
                self._add_item(item)

        if df_getnet is not None and not df_getnet.empty:
            for _, r in df_getnet.iterrows():
                st_class = classify_transaction_status(
                    get_row_val(
                        r,
                        "STATUS DA TRANSAÇÃO",
                        "STATUS DA TRANSACAO",
                        "STATUS",
                        contains_keywords=["STATUS"],
                    )
                )
                if not st_class:
                    continue

                ec_col_raw = get_row_val(
                    r,
                    "ESTABELECIMENTO",
                    "ESTABELECIMENTO COMERCIAL",
                    "CÓDIGO DO ESTABELECIMENTO",
                    "CODIGO DO ESTABELECIMENTO",
                    "NÚMERO DO ESTABELECIMENTO",
                    "NUMERO DO ESTABELECIMENTO",
                    "EC",
                    "FILIAL",
                    contains_keywords=["ESTABELECIMENTO"],
                )
                ec_sec_raw = safe_str(r.get("__SECTION_EC__")) if "__SECTION_EC__" in r.index else ""
                row_context = " ".join(safe_str(r.get(col_name)) for col_name in r.index if col_name != "__SECTION_EC__")
                # Priorizar os ECs conhecidos em qualquer campo e no cabeçalho de seção.
                # Não deixar um código numérico genérico de estabelecimento bloquear o EC da seção.
                ec_val = (
                    extract_known_ec(ec_col_raw)
                    or extract_known_ec(ec_sec_raw)
                    or extract_known_ec(row_context)
                )
                if not ec_val:
                    ec_val = clean_digits(ec_col_raw)

                terminal_raw = get_row_val(
                    r,
                    "NÚMERO DO TERMINAL",
                    "NUMERO DO TERMINAL",
                    "Nº DO TERMINAL",
                    "N° DO TERMINAL",
                    "N DO TERMINAL",
                    "TERMINAL",
                    "CÓDIGO DO TERMINAL",
                    "CODIGO DO TERMINAL",
                    contains_keywords=["TERMINAL"],
                )
                terminal_val = clean_digits(terminal_raw)
                is_terminal_teste_16292261 = (terminal_val.lstrip("0") == TERMINAL_GETNET_TESTE_16292261)

                is_bauru_4374425 = (EC_GETNET_BAURU_FILIAIS in ec_val)
                is_bh_4374468 = (EC_GETNET_BELO_HORIZONTE_FILIAIS in ec_val)

                auth = clean_auth(
                    get_row_val(
                        r,
                        "NÚMERO DE AUTORIZAÇÃO (AUT)",
                        "NUMERO DE AUTORIZACAO (AUT)",
                        "Nº DE AUTORIZAÇÃO (AUT)",
                        "AUTORIZAÇÃO (AUT)",
                        "AUTORIZACAO (AUT)",
                        "NÚMERO DE AUTORIZAÇÃO",
                        "NUMERO DE AUTORIZACAO",
                        "AUTORIZAÇÃO",
                        "AUTORIZACAO",
                        contains_keywords=["AUTORIZACAO"],
                    )
                )
                cv = clean_digits(
                    get_row_val(
                        r,
                        "NÚMERO DO COMPROVANTE DE VENDAS (CV)",
                        "NUMERO DO COMPROVANTE DE VENDAS (CV)",
                        "Nº DO COMPROVANTE DE VENDAS (CV)",
                        "COMPROVANTE DE VENDAS (CV)",
                        "COMPROVANTE DE VENDAS",
                        "CV",
                        "NSU",
                        contains_keywords=["COMPROVANTE"],
                    )
                )
                card = get_row_val(
                    r,
                    "NÚMERO DO CARTÃO",
                    "Nº DO CARTÃO",
                    "NUMERO DO CARTAO",
                    "CARTÃO",
                    "CARTAO",
                    contains_keywords=["CARTAO"],
                )
                dt_br = format_date_br(
                    get_row_val(
                        r,
                        "DATA/HORA DA VENDA",
                        "DATA DA VENDA",
                        "DATA VENDA",
                        contains_keywords=["DATA", "VENDA"],
                    ),
                    "",
                )
                val = round(
                    abs(
                        parse_brl_float(
                            get_row_val(
                                r,
                                "VALOR BRUTO",
                                "VALOR",
                                contains_keywords=["VALOR", "BRUTO"],
                            )
                        )
                    ),
                    2,
                )
                bandeira_raw = get_row_val(r, "BANDEIRA", contains_keywords=["BANDEIRA"])

                parcelas_raw = get_row_val(
                    r, "N DE PARCELAS", "Nº DE PARCELAS", "NUMERO DE PARCELAS",
                    "QTD DE PARCELAS", "QUANTIDADE DE PARCELAS", "PARCELAS",
                    contains_keywords=["PARCELA"],
                )
                parcelas_num = parse_installment_count(parcelas_raw, default=0)

                # Somente transações completas entram no cruzamento ou na fila de divergências.
                # Status, autorização oficial, data, valor, parcelas, cartão e bandeira são obrigatórios.
                if (
                    not is_supported_brand(bandeira_raw)
                    or not st_class
                    or not auth
                    or not dt_br
                    or val <= 0
                    or parcelas_num <= 0
                    or not clean_digits(card)
                ):
                    continue

                item = {
                    "idx": len(self.items),
                    "acq": "GetNet",
                    "ec": ec_val,
                    "terminal": terminal_val,
                    "is_bauru_4374425": is_bauru_4374425,
                    "is_bh_4374468": is_bh_4374468,
                    "is_terminal_teste_16292261": is_terminal_teste_16292261,
                    "auth": auth,
                    "nsu": cv,
                    "cv": cv,
                    "card": card,
                    "doc": "",
                    "dt_br": dt_br,
                    "val": val,
                    "bandeira": bandeira_raw,
                    "brand_norm": norm_brand(bandeira_raw),
                    "modalidade": get_row_val(r, "MODALIDADE", "PRODUTO", contains_keywords=["MODALIDADE"]),
                    "parcelas": parcelas_num,
                    "status": st_class,
                    "matched": False,
                }
                self._add_item(item)

    def _add_item(self, item: dict):
        self.items.append(item)
        if item["is_bauru_4374425"] or item.get("is_bh_4374468", False):
            return

        acq = item["acq"]
        auth = item["auth"]
        auth_nz = auth.lstrip("0")
        nsu = clean_nsu10(item.get("nsu", ""))
        nsu_nz = nsu.lstrip("0")
        dt_br = item["dt_br"]
        val = item["val"]

        if auth and nsu:
            self.by_acq_auth_nsu.setdefault((acq, auth, nsu), []).append(item)
            self.by_acq_auth_nsu.setdefault((acq, auth_nz, nsu_nz), []).append(item)

        if auth and dt_br:
            self.by_acq_auth_dt_val.setdefault((acq, auth, dt_br, val), []).append(item)
            self.by_acq_auth_dt_val.setdefault((acq, auth_nz, dt_br, val), []).append(item)

        if nsu and dt_br:
            self.by_acq_nsu_dt_val.setdefault((acq, nsu, dt_br, val), []).append(item)
            self.by_acq_nsu_dt_val.setdefault((acq, nsu_nz, dt_br, val), []).append(item)

        if auth:
            self.by_acq_auth.setdefault((acq, auth), []).append(item)
            self.by_acq_auth.setdefault((acq, auth_nz), []).append(item)

        if nsu:
            self.by_acq_nsu.setdefault((acq, nsu), []).append(item)
            self.by_acq_nsu.setdefault((acq, nsu_nz), []).append(item)

    def rebuild_indexes(self):
        """Reconstrói os índices após uma correção manual aplicada aos itens em memória."""
        itens_originais = list(self.items)
        self.items = []
        self.by_acq_auth_nsu = {}
        self.by_acq_auth_dt_val = {}
        self.by_acq_nsu_dt_val = {}
        self.by_acq_auth = {}
        self.by_acq_nsu = {}
        for item in itens_originais:
            self._add_item(item)

    @staticmethod
    def _pick_unmatched(cands, source_platform: str, st_class: str = "", val: float = None, allow_ec_1426773_for_pagarme: bool = False):
        if not cands:
            return None

        valid = []
        for c in cands:
            if c["matched"] or c["is_bauru_4374425"] or c.get("is_bh_4374468", False):
                continue
            if source_platform == "Pagar.Me" and not allow_ec_1426773_for_pagarme and c["ec"] == EC_GETNET_PAYGO:
                continue
            valid.append(c)

        if not valid:
            return None

        def ec_priority(c):
            if c["acq"] != "GetNet":
                return 0
            if source_platform == "PayGo":
                return 0 if c["ec"] == EC_GETNET_PAYGO else (1 if c["ec"] == "" else 2)
            if source_platform == "Pagar.Me":
                return 0 if c["ec"] == EC_GETNET_GATEWAY_9529899 else (1 if c["ec"] == "" else 2)
            return 1

        valid.sort(key=ec_priority)

        for c in valid:
            if st_class and c["status"] != st_class:
                continue
            if val is not None and abs(c["val"] - abs(val)) > 0.05:
                continue
            return c
        for c in valid:
            if val is not None and abs(c["val"] - abs(val)) > 0.05:
                continue
            return c
        for c in valid:
            if st_class and c["status"] != st_class:
                continue
            return c
        return valid[0]

    def match(
        self,
        acq_required: str,
        source_platform: str,
        auth_candidates: list,
        nsu_candidates: list,
        dt_br: str = "",
        val: float = None,
        st_class: str = "",
        strict_only: bool = False,
        auth_only_mode: bool = False,
    ):
        acqs_to_check = [acq_required] if acq_required in ("Stone", "GetNet") else (
            ["GetNet", "Stone"] if source_platform == "Pagar.Me" else []
        )
        if not acqs_to_check:
            return None

        auths = []
        for a in auth_candidates:
            ca = clean_auth(a)
            if ca and ca not in ("0", "00", "000000") and ca not in auths:
                auths.append(ca)
                if ca.lstrip("0") and ca.lstrip("0") not in auths:
                    auths.append(ca.lstrip("0"))

        nsus = []
        for n in nsu_candidates:
            cn = clean_nsu10(n)
            if cn and cn not in nsus:
                nsus.append(cn)
                if cn.lstrip("0") and cn.lstrip("0") not in nsus:
                    nsus.append(cn.lstrip("0"))

        val_abs = round(abs(val), 2) if val is not None else None
        hit = None

        for acq_curr in acqs_to_check:
            if auth_only_mode:
                for a in auths:
                    hit = self._pick_unmatched(
                        self.by_acq_auth.get((acq_curr, a)),
                        source_platform,
                        st_class,
                        val_abs,
                        allow_ec_1426773_for_pagarme=True,
                    )
                    if hit:
                        break
                if hit:
                    break
                continue

            for a in auths:
                for n in nsus:
                    hit = self._pick_unmatched(
                        self.by_acq_auth_nsu.get((acq_curr, a, n)),
                        source_platform,
                        st_class,
                        val_abs,
                    )
                    if hit:
                        break
                if hit:
                    break

            if not hit and dt_br and val_abs is not None:
                for a in auths:
                    hit = self._pick_unmatched(
                        self.by_acq_auth_dt_val.get((acq_curr, a, dt_br, val_abs)),
                        source_platform,
                        st_class,
                        val_abs,
                    )
                    if hit:
                        break

            if not hit and dt_br and val_abs is not None:
                for n in nsus:
                    hit = self._pick_unmatched(
                        self.by_acq_nsu_dt_val.get((acq_curr, n, dt_br, val_abs)),
                        source_platform,
                        st_class,
                        val_abs,
                    )
                    if hit:
                        break

            if not hit and not strict_only:
                for a in auths:
                    hit = self._pick_unmatched(
                        self.by_acq_auth.get((acq_curr, a)),
                        source_platform,
                        st_class,
                        val_abs,
                        allow_ec_1426773_for_pagarme=(source_platform == "Pagar.Me"),
                    )
                    if hit:
                        break

            if not hit and not strict_only:
                for n in nsus:
                    hit = self._pick_unmatched(
                        self.by_acq_nsu.get((acq_curr, n)),
                        source_platform,
                        st_class,
                        val_abs,
                    )
                    if hit:
                        break

            if hit:
                break

        if hit:
            hit["matched"] = True
        return hit

    def match_paygo_by_operational_fields(
        self,
        acq_required: str,
        dt_br: str,
        val: float,
        parcelas,
        card: str,
        brand: str,
        st_class: str = "",
        nsu_candidates: list = None,
    ):
        """PayGo: critérios operacionais são primários; NSU é apenas desempate final.

        Data + Valor + Parcelas + Cartão + Bandeira identificam a transação.
        O EC GetNet define a fonte oficial: final 773 -> GetNet; final 899 -> Stone.
        O NSU/REF.HOST do PayGo é notoriamente instável e nunca substitui esses
        critérios. Só é consultado quando mais de uma venda já passou por todos
        os critérios operacionais, para desempatar uma única candidata.
        A autorização gravada no XLSM vem sempre da adquirente oficial.
        """
        data_ref = format_date_br(dt_br, "")
        valor_ref = round(abs(parse_brl_float(val)), 2)
        parcelas_ref = parse_installment_count(parcelas, default=0)
        cartao_ref = safe_str(card)
        bandeira_ref = norm_brand(brand)

        if (
            not data_ref
            or valor_ref <= 0
            or parcelas_ref <= 0
            or not clean_digits(cartao_ref)
            or not is_supported_brand(bandeira_ref)
        ):
            return None

        # Normaliza NSUs somente para uso eventual de desempate. Não são chave primária.
        nsus_ref = []
        for raw_nsu in (nsu_candidates or []):
            nsu = clean_nsu10(raw_nsu)
            if nsu and nsu not in nsus_ref:
                nsus_ref.append(nsu)

        def bate_operacional(it, exigir_autorizacao=True):
            if it.get("matched"):
                return False
            if it.get("is_bauru_4374425") or it.get("is_bh_4374468", False) or it.get("is_terminal_teste_16292261", False):
                return False
            if exigir_autorizacao and not clean_auth(it.get("auth")):
                return False
            if format_date_br(it.get("dt_br"), "") != data_ref:
                return False
            diferenca_valor = abs(float(it.get("val", 0) or 0) - valor_ref)
            if diferenca_valor > 0.05:
                return False
            parcelas_cand = parse_int_safe(it.get("parcelas"), default=0)
            if parcelas_cand <= 0 or parcelas_cand != parcelas_ref:
                return False
            if not card_match_operational(cartao_ref, it.get("card", "")):
                return False
            bandeira_cand = norm_brand(it.get("bandeira", ""))
            if not is_supported_brand(bandeira_cand) or bandeira_cand != bandeira_ref:
                return False
            if st_class and it.get("status") and it.get("status") != st_class:
                return False
            return True

        marcadores_899 = [
            it for it in self.items
            if it.get("acq") == "GetNet"
            and it.get("ec") == EC_GETNET_GATEWAY_9529899
            and not it.get("matched")
            and bate_operacional(it, exigir_autorizacao=False)
        ]
        marcadores_773 = [
            it for it in self.items
            if it.get("acq") == "GetNet"
            and it.get("ec") == EC_GETNET_PAYGO
            and not it.get("matched")
            and bate_operacional(it)
        ]

        stone_candidatos = [
            it for it in self.items
            if it.get("acq") == "Stone" and bate_operacional(it)
        ]
        getnet_773_candidatos = [
            it for it in self.items
            if it.get("acq") == "GetNet"
            and it.get("ec") in (EC_GETNET_PAYGO, "")
            and bate_operacional(it)
        ]

        def desempatar_por_nsu(candidatos):
            if len(candidatos) <= 1 or not nsus_ref:
                return candidatos
            nsu_hits = [
                it for it in candidatos
                if clean_nsu10(it.get("nsu") or it.get("cv", "")) in nsus_ref
            ]
            return nsu_hits if nsu_hits else candidatos

        if marcadores_899:
            if len(marcadores_899) != 1:
                return None
            candidatos = desempatar_por_nsu(stone_candidatos)
            if len(candidatos) != 1:
                return None
            marcadores_899[0]["matched"] = True
            melhor = candidatos[0]
            melhor["matched"] = True
            melhor["_match_method"] = "operacional_com_nsu_desempate" if len(stone_candidatos) > 1 else "operacional"
            return melhor

        if marcadores_773:
            candidatos = desempatar_por_nsu(marcadores_773)
            if len(candidatos) != 1:
                return None
            melhor = candidatos[0]
            melhor["matched"] = True
            melhor["_match_method"] = "operacional_com_nsu_desempate" if len(marcadores_773) > 1 else "operacional"
            return melhor

        candidatos = getnet_773_candidatos + stone_candidatos
        acq_hint = norm_adquirente(acq_required) if safe_str(acq_required) else ""
        if acq_hint in ("GetNet", "Stone"):
            preferidos = [it for it in candidatos if it.get("acq") == acq_hint]
            if preferidos:
                candidatos = preferidos
        candidatos = desempatar_por_nsu(candidatos)
        if len(candidatos) != 1:
            return None
        melhor = candidatos[0]
        melhor["matched"] = True
        melhor["_match_method"] = "operacional_com_nsu_desempate" if nsus_ref else "operacional"
        return melhor

    def match_pagarme_matriz_by_authorization(
        self,
        auth_candidates: list,
        dt_br: str,
        val: float,
        parcelas,
        brand: str,
        st_class: str = "",
        nsu_candidate: str = "",
        acquirer_hint: str = "",
    ):
        """Pagar.me Matriz: autorização primeiro; Stone como rota padrão e GetNet quando a origem for GetNet/EC 9529899.

        A Matriz pode apresentar máscara de cartão: seu cartão nunca participa do batimento.
        O XLSM sempre recebe o cartão da adquirente efetivamente escolhida.
        NSU10 é apenas último desempate/fallback, mantendo data, valor, parcelas, bandeira,
        status e autorização disponível como critérios de segurança.
        """
        auths = []
        for raw_auth in auth_candidates or []:
            auth = clean_auth(raw_auth)
            if auth and auth not in ("0", "00", "000000"):
                for variante in (auth, auth.lstrip("0")):
                    if variante and variante not in auths:
                        auths.append(variante)

        data_ref = format_date_br(dt_br, "")
        valor_ref = round(abs(parse_brl_float(val)), 2)
        parcelas_ref = parse_installment_count(parcelas, default=0)
        bandeira_ref = norm_brand(brand)
        nsu_ref = clean_nsu10(nsu_candidate)
        hint = norm_adquirente(acquirer_hint) if safe_str(acquirer_hint) else ""

        if (
            not data_ref or valor_ref <= 0 or parcelas_ref <= 0
            or not is_supported_brand(bandeira_ref) or not auths
        ):
            return None

        # A coluna Acquirer do CSV Pagar.me determina a adquirente que processou
        # aquela venda. Quando preenchida, não se deve procurar primeiro na fonte
        # errada nem trocar Stone por GetNet (ou vice-versa).
        # EC 9529899 continua identificando a rota Pagar.me/GetNet quando o CSV
        # não informa a adquirente. O EC 1426773 também pode ser usado pela Matriz
        # quando o próprio CSV declara Acquirer=GetNet.
        tem_marcador_getnet_pagarme = any(
            it.get("acq") == "GetNet"
            and it.get("ec") == EC_GETNET_GATEWAY_9529899
            and not it.get("matched")
            and any(clean_auth(it.get("auth", "")).lstrip("0") == a.lstrip("0") for a in auths)
            for it in self.items
        )
        if hint in ("Stone", "GetNet"):
            ordem_fontes = (hint,)
        elif tem_marcador_getnet_pagarme:
            ordem_fontes = ("GetNet",)
        else:
            # Compatibilidade para CSVs legados sem a coluna Acquirer:
            # procurar Stone primeiro e GetNet apenas como rota alternativa.
            ordem_fontes = ("Stone", "GetNet")

        def candidatos_da_fonte(fonte):
            candidatos = []
            for it in self.items:
                if it.get("matched") or it.get("acq") != fonte:
                    continue
                if (
                    it.get("is_bauru_4374425") or it.get("is_bh_4374468", False)
                    or it.get("is_terminal_teste_16292261")
                ):
                    continue
                if fonte == "GetNet":
                    ec_candidato = safe_str(it.get("ec"))
                    # ECs de Bauru/Belo Horizonte e terminal de teste seguem suas
                    # rotas exclusivas e nunca são absorvidos pela Pagar.me Matriz.
                    if ec_candidato in (EC_GETNET_BAURU_FILIAIS, EC_GETNET_BELO_HORIZONTE_FILIAIS):
                        continue
                    if it.get("is_terminal_teste_16292261"):
                        continue
                    # EC 1426773 normalmente atende a rota PayGo, mas, quando o
                    # CSV da Pagar.me identifica explicitamente Acquirer=GetNet,
                    # a própria adquirente confirma que a venda pertence a essa
                    # rota. Nesse caso, validar os cinco campos e permitir o match.
                    if ec_candidato == EC_GETNET_PAYGO and hint != "GetNet":
                        continue
                    if ec_candidato not in (EC_GETNET_GATEWAY_9529899, EC_GETNET_PAYGO) and hint != "GetNet":
                        continue
                if not clean_auth(it.get("auth", "")) or not clean_digits(it.get("card", "")):
                    continue
                if format_date_br(it.get("dt_br"), "") != data_ref:
                    continue
                valor_adquirente = round(abs(float(it.get("val", 0) or 0)), 2)
                diferenca_valor = abs(valor_adquirente - valor_ref)
                # Pagar.me Matriz x Stone/GetNet exige igualdade centavo a centavo.
                if round(valor_adquirente, 2) != round(valor_ref, 2):
                    continue
                parcelas_cand = parse_installment_count(it.get("parcelas"), default=0)
                if parcelas_cand <= 0 or parcelas_cand != parcelas_ref:
                    continue
                bandeira_cand = norm_brand(it.get("bandeira", ""))
                if not is_supported_brand(bandeira_cand) or bandeira_cand != bandeira_ref:
                    continue
                # Confirmadas/Aprovadas e Canceladas são estados elegíveis para
                # identificação. Se uma das fontes indicar cancelamento, o vínculo
                # será feito pelos campos da venda e o resultado receberá aviso.
                if it.get("status") not in ("Confirmada", "Cancelada"):
                    continue
                it["_match_val_diff"] = diferenca_valor
                candidatos.append(it)
            return candidatos

        def por_nsu(candidatos):
            if not nsu_ref:
                return []
            return [
                it for it in candidatos
                if clean_nsu10(it.get("nsu") or it.get("cv", "")) == nsu_ref
            ]

        def marcar(hit, metodo):
            hit["matched"] = True
            hit["_match_method"] = metodo
            return hit

        # Tentar a fonte indicada pela rota, mantendo a segunda fonte como fallback permitido.
        for fonte in ordem_fontes:
            base = candidatos_da_fonte(fonte)
            if not base:
                continue

            candidatos_auth = [
                it for it in base
                if any(clean_auth(it.get("auth", "")).lstrip("0") == a.lstrip("0") for a in auths)
            ]
            if len(candidatos_auth) == 1:
                return marcar(candidatos_auth[0], f"autorizacao_operacional_{fonte.lower()}")
            if len(candidatos_auth) > 1:
                desempate = por_nsu(candidatos_auth)
                if len(desempate) == 1:
                    return marcar(desempate[0], f"autorizacao_operacional_nsu_desempate_{fonte.lower()}")
                # Ambiguidade na rota mais provável não deve ser resolvida escolhendo outra adquirente.
                return None

            # Último recurso dentro da mesma rota: NSU10, sem dispensar os demais critérios.
            candidatos_nsu = por_nsu(base)
            if len(candidatos_nsu) == 1:
                return marcar(candidatos_nsu[0], f"nsu_fallback_operacional_{fonte.lower()}")
            if len(candidatos_nsu) > 1:
                return None

        return None

    def match_getnet_by_val_brand_card(
        self,
        val: float,
        brand: str,
        card: str,
        dt_br: str = "",
        st_class: str = "",
        prefer_ec_1426773: bool = True,
    ):
        """
        Regra específica EC 1426773 (GetNet) x PayGo:
        Cruza sempre por Valor + Bandeira + Número do Cartão.
        """
        val_abs = round(abs(val), 2)
        brand_target = norm_brand(brand)
        scored_candidates = []

        for it in self.items:
            if (
                it["matched"]
                or it["acq"] != "GetNet"
                or it["is_bauru_4374425"]
                or it.get("is_bh_4374468", False)
                or it.get("is_terminal_teste_16292261", False)
            ):
                continue
            if prefer_ec_1426773 and it["ec"] not in (EC_GETNET_PAYGO, ""):
                continue

            val_diff = abs(it["val"] - val_abs)
            if val_diff > 0.05:
                continue

            if brand_target != "Outro" and it["brand_norm"] != "Outro":
                if it["brand_norm"] != brand_target:
                    continue

            c_score = card_match_score(card, it["card"])
            if c_score <= 0:
                continue

            ec_rank = 0 if it["ec"] == EC_GETNET_PAYGO else 1
            date_rank = 0 if (dt_br and it["dt_br"] == dt_br) else 1
            status_rank = 0 if (st_class and it["status"] == st_class) else 1
            exact_val_rank = 0 if val_diff <= 0.01 else 1
            scored_candidates.append(
                (ec_rank, -c_score, exact_val_rank, date_rank, status_rank, it["idx"], it)
            )

        if not scored_candidates:
            return None

        scored_candidates.sort(key=lambda x: x[:6])
        best = scored_candidates[0][6]
        best["matched"] = True
        return best

    def match_getnet_by_paygo_composite(
        self,
        val: float,
        dt_br: str,
        parcelas,
        card: str = "",
        brand: str = "",
    ):
        """
        Segunda tentativa para PayGo quando autorização/NSU não identificarem a venda.
        Exige mesma data e valor; confirma também parcelas ou cartão. Se ambos os
        identificadores estiverem disponíveis, ambos precisam ser compatíveis. Só
        aceita um candidato inequívoco para impedir associação de outra venda.
        """
        data_ref = format_date_br(dt_br, "")
        valor_ref = round(abs(parse_brl_float(val)), 2)
        parcelas_ref = parse_int_safe(parcelas, default=0)
        cartao_ref = safe_str(card)
        bandeira_ref = norm_brand(brand)

        if not data_ref or valor_ref <= 0 or (parcelas_ref <= 0 and not clean_digits(cartao_ref)):
            return None

        candidatos = []
        for it in self.items:
            if it["matched"] or it["acq"] != "GetNet":
                continue
            if it["is_bauru_4374425"] or it.get("is_bh_4374468", False) or it.get("is_terminal_teste_16292261", False):
                continue
            # Este fallback atende a origem PayGo: prioriza o EC PayGo e não absorve
            # estabelecimentos de filiais ou do gateway Pagar.me.
            if it.get("ec") not in (EC_GETNET_PAYGO, ""):
                continue
            if it["dt_br"] != data_ref:
                continue

            diferenca_valor = abs(it["val"] - valor_ref)
            if diferenca_valor > 0.05:
                continue

            parcelas_cand = parse_int_safe(it.get("parcelas"), default=0)
            parcelas_disponiveis = parcelas_ref > 0 and parcelas_cand > 0
            parcelas_iguais = parcelas_disponiveis and parcelas_ref == parcelas_cand
            if parcelas_disponiveis and not parcelas_iguais:
                continue

            card_cand = safe_str(it.get("card"))
            cartao_disponivel = bool(clean_digits(cartao_ref) and clean_digits(card_cand))
            card_score = card_match_score(cartao_ref, card_cand) if cartao_disponivel else 0
            if cartao_disponivel and card_score <= 0:
                continue

            # Pelo menos parcelas ou cartão precisa confirmar a combinação Data+Valor.
            if not parcelas_iguais and card_score <= 0:
                continue

            bandeira_cand = norm_brand(it.get("bandeira"))
            if is_supported_brand(bandeira_ref) and is_supported_brand(bandeira_cand) and bandeira_ref != bandeira_cand:
                continue
            if not is_supported_brand(bandeira_cand):
                continue

            qualidade = (
                0 if diferenca_valor <= 0.01 else 1,
                0 if it.get("ec") == EC_GETNET_PAYGO else 1,
                -card_score,
                0 if parcelas_iguais else 1,
            )
            candidatos.append((qualidade, it))

        if not candidatos:
            return None

        candidatos.sort(key=lambda x: x[0])
        melhor_qualidade = candidatos[0][0]
        melhores = [it for qualidade, it in candidatos if qualidade == melhor_qualidade]
        if len(melhores) != 1:
            return None

        melhor = melhores[0]
        melhor["matched"] = True
        return melhor

    def get_unmatched_getnet_bauru(self):
        res = []
        for it in self.items:
            if not it["matched"] and it["acq"] == "GetNet" and it["is_bauru_4374425"]:
                it["matched"] = True
                res.append(it)
        return res

    def get_unmatched_getnet_belo_horizonte(self):
        res = []
        for it in self.items:
            if not it["matched"] and it["acq"] == "GetNet" and it.get("is_bh_4374468", False):
                it["matched"] = True
                res.append(it)
        return res

    def get_unmatched_getnet_teste_16292261(self):
        res = []
        for it in self.items:
            if not it["matched"] and it["acq"] == "GetNet" and it["is_terminal_teste_16292261"]:
                it["matched"] = True
                res.append(it)
        return res

    def get_unmatched_acquirer_items(self):
        """Retorna somente sobras genéricas; filiais especiais/teste nunca viram ausência no PayGo/Pagar.me."""
        especiais = {EC_GETNET_BAURU_FILIAIS, EC_GETNET_BELO_HORIZONTE_FILIAIS}
        resultado = []
        for it in self.items:
            if it.get("matched"):
                continue
            ec_detectado = extract_known_ec(it.get("ec", ""))
            if (
                it.get("is_bauru_4374425")
                or it.get("is_bh_4374468", False)
                or it.get("is_terminal_teste_16292261")
                or ec_detectado in especiais
            ):
                continue
            resultado.append(it)
        return resultado


def _normalizar_auth_baixa_automatica(valor) -> str:
    """Normaliza autorização SAP/XLSM, incluindo numéricos com decimais e zeros à esquerda."""
    bruto = safe_str(valor)
    if not bruto:
        return ""
    bruto = re.sub(r"\s+", "", bruto).upper()
    sci = bruto.replace(",", ".")
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[E][+-]?\d+", sci, flags=re.IGNORECASE):
        try:
            bruto = str(int(Decimal(sci)))
        except Exception:
            pass
    bruto = re.sub(r"[.,]0+$", "", bruto)
    if bruto.isdigit():
        return bruto.lstrip("0") or "0"
    return bruto


def _chave_status_baixa_automatica(autorizacao, data, valor, parcelas, bandeira=""):
    """Chave composta usada igualmente no cruzamento e na gravação do STATUS no XLSM."""
    return (
        _normalizar_auth_baixa_automatica(autorizacao),
        format_date_br(data, ""),
        round(abs(parse_brl_float(valor)), 2),
        max(1, parse_int_safe(parcelas, default=1)),
        norm_brand(bandeira) if safe_str(bandeira) else "",
    )


def _serializar_xml_preservando_namespaces(root, xml_original: bytes) -> bytes:
    """Serializa XML OOXML preservando os prefixos e declarações do elemento raiz.

    O ElementTree padrão renomeia prefixos (por exemplo, mc -> ns1) e elimina
    declarações que só são referenciadas como texto em mc:Ignorable. O Excel
    exige que esses prefixos continuem declarados; caso contrário, pode abrir o
    XLSM como corrompido e tentar reparar/remover extensões do arquivo.
    """
    tag_raiz_original = re.search(
        rb'<(?![!?])(?:[A-Za-z_][A-Za-z0-9_.-]*:)?[A-Za-z_][A-Za-z0-9_.-]*(?:\s+(?:"[^"]*"|\'[^\']*\'|[^\'">])*)?>',
        xml_original,
        flags=re.DOTALL,
    )
    namespaces_originais = []
    if tag_raiz_original:
        tag_bytes = tag_raiz_original.group(0)
        for match in re.finditer(
            rb'\sxmlns(?::([A-Za-z_][A-Za-z0-9_.-]*))?\s*=\s*(?:"([^"]*)"|\'([^\']*)\')',
            tag_bytes,
        ):
            prefixo = (match.group(1) or b'').decode('utf-8')
            uri_bytes = match.group(2) if match.group(2) is not None else match.group(3)
            uri = (uri_bytes or b'').decode('utf-8')
            if (prefixo, uri) not in namespaces_originais:
                namespaces_originais.append((prefixo, uri))
            # Registra os prefixos originais para que atributos/elementos
            # conhecidos não sejam renomeados para ns0, ns1 etc.
            if prefixo != 'xml' and not re.fullmatch(r'ns\d+', prefixo or ''):
                ET.register_namespace(prefixo, uri)

    serializado = ET.tostring(root, encoding='utf-8', xml_declaration=True)
    tag_raiz_nova = re.search(
        rb'<(?![!?])(?:[A-Za-z_][A-Za-z0-9_.-]*:)?[A-Za-z_][A-Za-z0-9_.-]*(?:\s+(?:"[^"]*"|\'[^\']*\'|[^\'">])*)?>',
        serializado,
        flags=re.DOTALL,
    )
    if not tag_raiz_nova or not namespaces_originais:
        return serializado

    tag_nova = tag_raiz_nova.group(0)
    declarados = set()
    for match in re.finditer(
        rb'\sxmlns(?::([A-Za-z_][A-Za-z0-9_.-]*))?\s*=\s*(?:"([^"]*)"|\'([^\']*)\')',
        tag_nova,
    ):
        declarados.add((match.group(1) or b'').decode('utf-8'))

    faltantes = []
    for prefixo, uri in namespaces_originais:
        if prefixo not in declarados:
            nome_attr = 'xmlns' if not prefixo else f'xmlns:{prefixo}'
            valor_attr = html.escape(uri, quote=True)
            faltantes.append(f'{nome_attr}="{valor_attr}"'.encode('utf-8'))

    if faltantes:
        # Insere as declarações ausentes antes do fechamento da tag raiz.
        pos_fechamento = tag_raiz_nova.end() - 1
        injecao = b' ' + b' '.join(faltantes)
        serializado = serializado[:tag_raiz_nova.start()] + tag_nova[:-1] + injecao + b'>' + serializado[tag_raiz_nova.end():]

    return serializado


def update_xlsm_dados_adquirentes(
    xlsm_bytes: bytes,
    df_novos: pd.DataFrame = None,
    overwrite_status_map: dict = None,
    authorization_overrides: dict = None,
    status_match_keys=None,
    status_match_rows=None,
    ocultar_outras_abas: bool = False,
) -> bytes:
    ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ET.register_namespace("", ns_main)
    in_mem = io.BytesIO()
    updated_related_xml = {}

    with zipfile.ZipFile(io.BytesIO(xlsm_bytes), "r") as zin:
        workbook_xml_original = zin.read("xl/workbook.xml")
        wb_xml = ET.fromstring(workbook_xml_original)
        rels_xml = ET.fromstring(zin.read("xl/_rels/workbook.xml.rels"))
        rid_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels_xml}
        target_sheet = None
        sheets = [el for el in wb_xml.iter() if el.tag.endswith("}sheet")]
        target_index = None
        for idx_sheet, el in enumerate(sheets):
            if el.attrib.get("name") == "Dados_Adquirentes":
                rid = el.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                t = rid_map[rid].lstrip("/")
                target_sheet = t if t.startswith("xl/") else "xl/" + t
                target_index = idx_sheet
        if not target_sheet:
            raise ValueError("A planilha base não contém a aba Dados_Adquirentes.")

        updated_workbook_xml = None
        if ocultar_outras_abas:
            for idx_sheet, el in enumerate(sheets):
                if el.attrib.get("name") == "Dados_Adquirentes":
                    el.attrib.pop("state", None)
                else:
                    # Mantém abas, macros e conteúdos, ocultando somente a visualização.
                    el.attrib["state"] = "hidden"
            for view in wb_xml.iter():
                if view.tag.endswith("}workbookView") and target_index is not None:
                    view.attrib["activeTab"] = str(target_index)
                    view.attrib["firstSheet"] = str(target_index)
            updated_workbook_xml = _serializar_xml_preservando_namespaces(wb_xml, workbook_xml_original)

        shared = []
        if "xl/sharedStrings.xml" in zin.namelist():
            s_root = ET.fromstring(zin.read("xl/sharedStrings.xml"))
            for si in s_root.iter():
                if si.tag.endswith("}si"):
                    shared.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t")))

        sheet_xml_original = zin.read(target_sheet)
        sheet_root = ET.fromstring(sheet_xml_original)
        sheet_data = next(el for el in sheet_root.iter() if el.tag.endswith("}sheetData"))

        def col_letter(idx: int) -> str:
            res = ""
            while idx > 0:
                idx, rem = divmod(idx - 1, 26)
                res = chr(65 + rem) + res
            return res

        def make_inline_cell(ref: str, val):
            c = ET.Element(f"{{{ns_main}}}c", {"r": ref})
            if val is None or (isinstance(val, float) and (pd.isna(val) or math.isnan(val) or math.isinf(val))) or safe_str(val) == "":
                return c
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                v = ET.SubElement(c, f"{{{ns_main}}}v")
                v.text = str(val)
            else:
                c.attrib["t"] = "inlineStr"
                is_el = ET.SubElement(c, f"{{{ns_main}}}is")
                t_el = ET.SubElement(is_el, f"{{{ns_main}}}t")
                t_el.text = safe_str(val)
            return c

        def read_cell_text(c_el) -> str:
            t = c_el.attrib.get("t", "")
            v_el = next((x for x in c_el if x.tag.endswith("}v")), None)
            is_el = next((x for x in c_el if x.tag.endswith("}is")), None)
            if t == "s" and v_el is not None:
                return shared[int(v_el.text)]
            if t == "inlineStr" and is_el is not None:
                return "".join(x.text or "" for x in is_el.iter() if x.tag.endswith("}t"))
            if v_el is not None:
                return v_el.text or ""
            return ""

        # Normaliza IDs antigos no próprio XLSM: qualquer prefixo não permitido
        # (incluindo 4/5/6/7) vira 800921. Somente a coluna N (SAP) é alterada;
        # STATUS, fórmulas, macros e as demais colunas permanecem intactas.
        for row_el in list(sheet_data):
            r_num = parse_int_safe(row_el.attrib.get("r"), 0)
            if r_num <= 4:
                continue
            sap_cell = None
            nome_cliente_existente = ""
            documento_existente = ""
            for c_el in list(row_el):
                ref = c_el.attrib.get("r", "")
                c_letters = "".join(ch for ch in ref if ch.isalpha())
                if c_letters == "L":
                    nome_cliente_existente = read_cell_text(c_el)
                elif c_letters == "M":
                    documento_existente = read_cell_text(c_el)
                elif c_letters == "N":
                    sap_cell = c_el
            if sap_cell is None:
                continue
            sap_original = parse_int_safe(read_cell_text(sap_cell), 0)
            if sap_original == 800921:
                continue
            prefixo_invalido = sap_original > 0 and not _id_cliente_sap_eh_valido(sap_original)
            sin_sem_documento = (
                _nome_identifica_sin_sistema_implante(nome_cliente_existente)
                and clean_digits(documento_existente) in ("", "0")
            )
            if prefixo_invalido or sin_sem_documento:
                nova_c = make_inline_cell(f"N{r_num}", 800921)
                if sap_cell.attrib.get("s"):
                    nova_c.attrib["s"] = sap_cell.attrib["s"]
                pos = list(row_el).index(sap_cell)
                row_el.remove(sap_cell)
                row_el.insert(pos, nova_c)

        if overwrite_status_map is not None or status_match_keys is not None or status_match_rows is not None:
            for row_el in list(sheet_data):
                r_num = parse_int_safe(row_el.attrib.get("r"), 0)
                if r_num <= 4:
                    continue
                pedido_val = ""
                data_venda_val = ""
                valor_val = ""
                bandeira_val = ""
                parcelas_val = ""
                status_trans_val = ""
                status_atual_val = ""
                status_cell = None
                pedido_cell = None
                for c_el in list(row_el):
                    ref = c_el.attrib.get("r", "")
                    c_letters = "".join(ch for ch in ref if ch.isalpha())
                    if c_letters == "B":
                        data_venda_val = read_cell_text(c_el)
                    elif c_letters == "C":
                        pedido_val = read_cell_text(c_el)
                        pedido_cell = c_el
                    elif c_letters == "E":
                        valor_val = read_cell_text(c_el)
                    elif c_letters == "H":
                        bandeira_val = read_cell_text(c_el)
                    elif c_letters == "J":
                        status_trans_val = read_cell_text(c_el)
                    elif c_letters == "K":
                        parcelas_val = read_cell_text(c_el)
                    elif c_letters == "O":
                        status_atual_val = read_cell_text(c_el)
                        status_cell = c_el

                # Correção opcional da autorização na linha original antes de validar.
                auth_corrigida = (authorization_overrides or {}).get(str(r_num))
                if auth_corrigida:
                    nova_c = make_inline_cell(f"C{r_num}", auth_corrigida)
                    if pedido_cell is not None:
                        if pedido_cell.attrib.get("s"):
                            nova_c.attrib["s"] = pedido_cell.attrib["s"]
                        row_el.remove(pedido_cell)
                    row_el.append(nova_c)
                    pedido_val = safe_str(auth_corrigida)

                auth_key = clean_auth(pedido_val)
                if status_match_rows is not None:
                    # Modo preferencial: grava Baixa Automática apenas na linha Excel
                    # que efetivamente consumiu um grupo FBL5N único e integralmente conciliado.
                    if norm_text(status_atual_val) != "CREDITAR" or r_num not in status_match_rows or not auth_key:
                        continue
                    new_c = make_inline_cell(f"O{r_num}", "Baixa Automática")
                    if status_cell is not None:
                        if status_cell.attrib.get("s"):
                            new_c.attrib["s"] = status_cell.attrib["s"]
                        row_el.remove(status_cell)
                    row_el.append(new_c)
                    continue

                if status_match_keys is not None:
                    # Compatibilidade com execuções antigas que usam chave composta.
                    if norm_text(status_atual_val) != "CREDITAR" or not auth_key:
                        continue
                    chave_exata = _chave_status_baixa_automatica(
                        pedido_val, data_venda_val, valor_val, parcelas_val, bandeira_val
                    )
                    chave_sem_bandeira = chave_exata[:4] + ("",)
                    if chave_exata in status_match_keys or chave_sem_bandeira in status_match_keys:
                        novo_status = "Baixa Automatica"
                        new_c = make_inline_cell(f"O{r_num}", novo_status)
                        if status_cell is not None:
                            if status_cell.attrib.get("s"):
                                new_c.attrib["s"] = status_cell.attrib["s"]
                            row_el.remove(status_cell)
                        row_el.append(new_c)
                    # Não encontrado: conserva exatamente o STATUS original (Creditar).
                    continue

                # Compatibilidade com o fluxo legado de atualização, sem alteração de regra.
                if auth_key:
                    is_cancelada = (
                        norm_text(status_trans_val) == "CANCELADA"
                        or norm_text(status_atual_val) == "CANCELADA"
                    )
                    matched_fbl5n = (
                        auth_key in overwrite_status_map
                        or auth_key.lstrip("0") in overwrite_status_map
                    )
                    if matched_fbl5n:
                        novo_status = "Baixa Automatica"
                    else:
                        novo_status = "Cancelada" if is_cancelada else "Creditar"

                    new_c = make_inline_cell(f"O{r_num}", novo_status)
                    if status_cell is not None:
                        row_el.remove(status_cell)
                    row_el.append(new_c)

        if df_novos is not None and not df_novos.empty:
            df_novos = df_novos.copy()
            if "SAP" in df_novos.columns:
                for idx_novo, valor_sap_novo in df_novos["SAP"].items():
                    id_novo = parse_int_safe(valor_sap_novo, 0)
                    nome_novo = safe_str(df_novos.at[idx_novo, "NOME CLIENTE"]) if "NOME CLIENTE" in df_novos.columns else ""
                    doc_novo = clean_digits(df_novos.at[idx_novo, "CPF/CNPJ"]) if "CPF/CNPJ" in df_novos.columns else ""
                    sin_sem_documento = (
                        _nome_identifica_sin_sistema_implante(nome_novo)
                        and doc_novo in ("", "0")
                    )
                    prefixo_invalido = id_novo > 0 and id_novo != 800921 and not _id_cliente_sap_eh_valido(id_novo)
                    if prefixo_invalido or sin_sem_documento:
                        df_novos.at[idx_novo, "SAP"] = 800921
                        desc = safe_str(df_novos.at[idx_novo, "DESCRIÇÃO"]) if "DESCRIÇÃO" in df_novos.columns else ""
                        if prefixo_invalido:
                            prefixo = str(abs(id_novo))[0]
                            nota = f"ID SAP original com prefixo {prefixo} não permitido; convertido para 800921 para revisão."
                        else:
                            nota = "SIN sem CPF/CNPJ localizado na Base ID SAP; convertido para 800921 para revisão."
                        if "DESCRIÇÃO" in df_novos.columns and nota not in desc:
                            df_novos.at[idx_novo, "DESCRIÇÃO"] = " — ".join(x for x in [desc, nota] if x and x != "-")
            existing_rows = [parse_int_safe(r.attrib.get("r"), 0) for r in sheet_data]
            old_last_row = max(existing_rows) if existing_rows else 4
            next_r = old_last_row + 1 if existing_rows else 5
            cols_order = [
                "PLATAFORMA", "TRANSACAO", "PEDIDOS", "ADQUIRENTE", "VALOR", "REF. HOST",
                "REF. HOST2", "BANDEIRA", "CARTAO", "STATUS TRANSACAO", "PARCELAS",
                "NOME CLIENTE", "CPF/CNPJ", "SAP", "STATUS", "LANÇAMENTO", "OBS",
                "METODO PGTO", "OBSERVAÇÃO LOCAL", "DESCRIÇÃO", "MÊS", "SEMANAS",
                "ID_ADQUIRENTE", "ID_BANDEIRA", "ESTADO",
            ]
            for _, row_data in df_novos.iterrows():
                r_el = ET.SubElement(sheet_data, f"{{{ns_main}}}row", {"r": str(next_r)})
                for c_idx, col_name in enumerate(cols_order, start=1):
                    r_el.append(make_inline_cell(f"{col_letter(c_idx)}{next_r}", row_data.get(col_name, "")))
                next_r += 1

            # Atualiza a dimensão da worksheet para que Excel/openpyxl reconheçam
            # as linhas recém-inseridas (inclusive quando o arquivo original é XLSM).
            new_last_row = next_r - 1
            dimension_el = next((el for el in sheet_root if el.tag.endswith("}dimension")), None)

            def _expand_range_ref(ref_value: str, old_end_row: int, new_end_row: int) -> str:
                ref_value = safe_str(ref_value)
                m_ref = re.fullmatch(r"(\$?[A-Z]+\$?\d+):(\$?[A-Z]+\$?)(\d+)", ref_value)
                if not m_ref:
                    return ref_value
                end_row_ref = parse_int_safe(m_ref.group(3), 0)
                if end_row_ref == old_end_row and new_end_row > old_end_row:
                    return f"{m_ref.group(1)}:{m_ref.group(2)}{new_end_row}"
                return ref_value

            if dimension_el is not None:
                dimension_el.attrib["ref"] = _expand_range_ref(
                    dimension_el.attrib.get("ref", ""), old_last_row, new_last_row
                )

            # Expande também a Tabela do Excel vinculada à aba Dados_Adquirentes.
            # Sem isso, o XML pode conter a nova linha, mas a tabela continua
            # limitada ao intervalo antigo e alguns leitores não exibem o registro.
            target_dir = target_sheet.rsplit("/", 1)[0]
            target_file = target_sheet.rsplit("/", 1)[-1]
            sheet_rels_path = f"{target_dir}/_rels/{target_file}.rels"

            def _resolve_zip_target(base_dir: str, relative_target: str) -> str:
                parts = []
                for part in (base_dir + "/" + safe_str(relative_target)).replace("\\", "/").split("/"):
                    if part in ("", "."):
                        continue
                    if part == "..":
                        if parts:
                            parts.pop()
                    else:
                        parts.append(part)
                return "/".join(parts)

            if sheet_rels_path in zin.namelist():
                sheet_rels_root = ET.fromstring(zin.read(sheet_rels_path))
                for rel_el in sheet_rels_root:
                    if not rel_el.attrib.get("Type", "").endswith("/table"):
                        continue
                    table_path = _resolve_zip_target(
                        target_dir, rel_el.attrib.get("Target", "")
                    )
                    if table_path not in zin.namelist():
                        continue
                    table_xml_raw = zin.read(table_path)
                    table_root = ET.fromstring(table_xml_raw)
                    ref_values = []
                    if table_root.attrib.get("ref"):
                        ref_values.append(table_root.attrib["ref"])
                    for table_child in table_root.iter():
                        if table_child is table_root:
                            continue
                        ref_value = table_child.attrib.get("ref")
                        if ref_value:
                            ref_values.append(ref_value)

                    for old_ref in sorted(set(ref_values), key=len, reverse=True):
                        new_ref = _expand_range_ref(old_ref, old_last_row, new_last_row)
                        if new_ref != old_ref:
                            table_xml_raw = table_xml_raw.replace(
                                f'ref="{old_ref}"'.encode("utf-8"),
                                f'ref="{new_ref}"'.encode("utf-8"),
                            )
                    if table_xml_raw != zin.read(table_path):
                        updated_related_xml[table_path] = table_xml_raw

        updated_sheet_xml = _serializar_xml_preservando_namespaces(sheet_root, sheet_xml_original)
        with zipfile.ZipFile(in_mem, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename == target_sheet:
                    zout.writestr(item, updated_sheet_xml)
                elif item.filename in updated_related_xml:
                    zout.writestr(item, updated_related_xml[item.filename])
                elif item.filename == "xl/workbook.xml" and updated_workbook_xml is not None:
                    zout.writestr(item, updated_workbook_xml)
                else:
                    zout.writestr(item, zin.read(item.filename))

    return in_mem.getvalue()


def build_registro(
    plataforma,
    data_venda,
    auth_code,
    adquirente,
    valor,
    nsu,
    bandeira,
    cartao,
    parcelas,
    metodo_pgto,
    sap_idx,
    doc_val="",
    nom_val="",
    em_val="",
    data_lanc="",
    ref_host2_override="",
    status_transacao="Confirmada",
    force_sap_800921=False,
    override_nome="",
    override_cidade="",
    override_estado="",
    desc_prefix="",
):
    if force_sap_800921:
        sap_id = 800921
        sap_nome = override_nome or safe_str(nom_val) or "FILIAIS BAURU - EC 4374425"
        sap_doc = safe_str(doc_val)
        cidade = override_cidade or "Bauru"
        estado = override_estado or "São Paulo"
        origem_resolucao_sap = "ID_SAP_800921_FORCADO_POR_REGRA_ESPECIAL"
    else:
        (sap_id, sap_nome, sap_doc, cidade, estado), origem_resolucao_sap = resolve_sap_id(
            sap_idx, doc_val, nom_val, em_val
        )

    br_norm = norm_brand(bandeira)
    acq_norm = norm_adquirente(adquirente)

    # Sempre que Adquirente for Pagarme, Plataforma é Filiais
    plat_norm = "Filiais" if norm_text(acq_norm) == "PAGARME" else safe_str(plataforma)

    ped_final = clean_auth(auth_code)
    ref1_final = clean_nsu10(nsu)
    ref2_final = clean_auth(ref_host2_override) or ref1_final

    data_lanc_br = format_date_br(data_lanc, datetime.date.today().strftime("%d/%m/%Y"))
    data_venda_br = format_date_br(data_venda, data_lanc_br)

    mes_nome = "Dezembro"
    try:
        mes_num = int(data_venda_br.split("/")[1])
        mes_nome = MESES_PT.get(mes_num, "Dezembro")
    except Exception:
        pass

    id_acq = 3 if "STONE" in norm_text(acq_norm) else (2 if "GET" in norm_text(acq_norm) else 1)
    id_br = 3 if br_norm == "Master" else (2 if br_norm == "Visa" else (4 if br_norm == "Elo" else 1))

    is_cancelada = (norm_text(status_transacao) == "CANCELADA")
    st_trans_final = "Cancelada" if is_cancelada else "Confirmada"
    st_contabil_final = "Cancelada" if is_cancelada else "Creditar"
    valor_final = round(abs(valor), 2)

    partes_desc = []
    if desc_prefix:
        partes_desc.append(desc_prefix)
    if is_cancelada:
        partes_desc.append("ESTORNO / TRANSAÇÃO CANCELADA")
    if sap_id == 800921 and not force_sap_800921:
        if origem_resolucao_sap.startswith("ALERTA_800921_PREFIXO_"):
            prefixo_invalido = origem_resolucao_sap.rsplit("_", 1)[-1]
            partes_desc.append(
                f"ID SAP ORIGINAL COM PREFIXO {prefixo_invalido} NÃO PERMITIDO — REVISAR (800921)"
            )
        elif origem_resolucao_sap == "ALERTA_800921_SIN_SEM_DOCUMENTO":
            partes_desc.append("SIN — CPF/CNPJ NÃO LOCALIZADO NA BASE ID SAP — REVISAR (800921)")
        else:
            partes_desc.append("NÃO LOCALIZADO BASE SAP (800921)")
    desc_final = " — ".join(partes_desc) if partes_desc else "-"

    alerta = None
    if sap_id == 800921 and not force_sap_800921:
        alerta = {
            "Plataforma": plat_norm,
            "Adquirente": acq_norm,
            "Status_Transacao": st_trans_final,
            "Cod_Autorizacao": ped_final,
            "NSU": ref1_final,
            "Cliente_Extrato": safe_str(nom_val) or "NÃO IDENTIFICADO",
            "CPF_CNPJ": safe_str(doc_val),
            "Bandeira": br_norm,
            "Valor": valor_final,
            "ID_Atribuido": 800921,
            "Motivo": (
                f"ID SAP localizado na Base com prefixo não permitido ({origem_resolucao_sap.rsplit('_', 1)[-1]})."
                if origem_resolucao_sap.startswith("ALERTA_800921_PREFIXO_")
                else (
                    "Cliente identificado como SIN, mas CPF/CNPJ não localizado na Base ID SAP."
                    if origem_resolucao_sap == "ALERTA_800921_SIN_SEM_DOCUMENTO"
                    else "Cliente não localizado com correspondência válida na Base ID SAP."
                )
            ),
        }

    reg = {
        "PLATAFORMA": plat_norm,
        "TRANSACAO": data_venda_br,
        "PEDIDOS": ped_final,
        "ADQUIRENTE": acq_norm,
        "VALOR": valor_final,
        "REF. HOST": ref1_final,
        "REF. HOST2": ref2_final,
        "BANDEIRA": br_norm,
        "CARTAO": safe_str(cartao),
        "STATUS TRANSACAO": st_trans_final,
        "PARCELAS": max(1, parse_int_safe(parcelas, default=1)),
        "NOME CLIENTE": sap_nome,
        "CPF/CNPJ": sap_doc or safe_str(doc_val),
        "SAP": sap_id,
        "STATUS": st_contabil_final,
        "LANÇAMENTO": data_lanc_br,
        "OBS": ped_final,
        "METODO PGTO": norm_method(metodo_pgto),
        "OBSERVAÇÃO LOCAL": cidade,
        "DESCRIÇÃO": desc_final,
        "MÊS": mes_nome,
        "SEMANAS": "Semana 1",
        "ID_ADQUIRENTE": id_acq,
        "ID_BANDEIRA": id_br,
        "ESTADO": estado,
    }
    return reg, alerta


# ==============================================================================
# PÁGINA 1: MONTAR DADOS ADQUIRENTES
# ==============================================================================
_MONTAGEM_WIDGET_KEYS_NOVA_SEMANA = (
    "montagem_upload_relatorio_semanal", "montagem_upload_stone", "montagem_upload_pagarme_filiais",
    "montagem_upload_getnet", "montagem_upload_controlpay", "montagem_upload_paygo",
    "montagem_upload_pagarme_matriz", "montagem_upload_base_sap", "montagem_relatorio_semana_data_ref",
    "mb_equals_files", "mb_xlsm_file", "mb_getnet_file", "mb_pagarme_files", "mb_stone_file",
    "xlsm_e2", "fbl5n_e2", "fb75_xlsm_file", "fb75_csv_file",
    "vb_fbl3n_file", "vb_fbl5n_file", "vb_getnet_file", "vb_stone_file", "vb_pagarme_files",
    "vsxadq_fbl3n_file", "vsxadq_fbl5n_file", "vsxadq_getnet_file", "vsxadq_stone_file", "vsxadq_pagarme_files",
)


def _callback_consultar_historico_montagem():
    st.session_state["montagem_consultar_historico"] = True


def _callback_iniciar_nova_semana():
    """Cria uma execução limpa e avança a semana ativa sem apagar o histórico."""
    try:
        from historico_central import consultar_periodo_ativo_global, salvar_periodo_ativo_global
        from recuperacao_execucao import iniciar_nova_execucao

        periodo_global = consultar_periodo_ativo_global() or {}
        base = str(periodo_global.get("periodo_fim") or "")[:10]
        if not base:
            valor_local = st.session_state.get("montagem_relatorio_semana_data_ref")
            base = valor_local.isoformat() if hasattr(valor_local, "isoformat") else str(valor_local or "")[:10]
        if base:
            fim_atual = datetime.date.fromisoformat(base)
        else:
            fim_atual = data_ultimo_domingo_concluido(hoje_sao_paulo())
        proxima_data_ref = fim_atual + datetime.timedelta(days=1)
        proximo_inicio, proximo_fim, proxima_semana = periodo_semanal_mes(proxima_data_ref)

        ok = iniciar_nova_execucao()
        if not ok:
            st.session_state["montagem_nova_semana_resultado"] = (
                "erro", st.session_state.get("sin_recuperacao_erro") or
                "Não foi possível iniciar uma nova execução no armazenamento de continuidade."
            )
            return

        for chave in _MONTAGEM_WIDGET_KEYS_NOVA_SEMANA:
            st.session_state.pop(chave, None)
        for chave in (
            "montagem_dados_ultimo_resultado", "validacao_baixa_auto_ultimo_resultado",
            "mb_ultimo_resultado", "fb75_ultimo_resultado", "vb_ultimo_resultado",
            "vsxadq_ultimo_resultado", "vb_stats_status", "vsxadq_stats_status",
            "vb_arquivos_info", "vsxadq_arquivos_info", "montagem_base_xlsm_bytes",
            "montagem_base_xlsm_nome", "montagem_base_sap_bytes", "montagem_base_sap_nome",
            "montagem_central_snapshot_token", "montagem_historico_ultimo_status", "montagem_etapa_registrada_token",
            "validacao_baixa_automatica_overrides", "validacao_baixa_automatica_decisoes",
            "validacao_baixa_auto_upload_signature", "validacao_baixa_auto_period_signature",
            "validacao_baixa_auto_manual_mode", "validacao_baixa_auto_upload_generation",
            "validacao_sap_manual_mode", "validacao_sap_upload_generation",
            "validacao_sap_overrides", "validacao_sap_decisoes",
            "validacao_sap_adq_overrides", "validacao_sap_adq_decisoes",
            "validacao_equals_overrides", "validacao_equals_decisoes",
            "fb75_overrides", "fb75_decisoes", "montagem_dados_correcoes_ids",
            "montagem_consultar_historico", "vsxadq_resultado_period_key",
            "check_baixas_sap_resultado_periodo", "check_baixas_sap_historico",
            "check_baixas_sap_assinatura", "check_baixas_sap_relatorio_pdf",
            "check_baixas_sap_relatorio_xlsx",
            "sin_recuperacao_legendas_exibidas", "sin_recuperacao_arquivos_restaurados",
            "check_baixas_sap_period_key", "check_baixas_pacote_cache_key",
        ):
            st.session_state.pop(chave, None)

        st.session_state.pop("sin_retomada_por_periodo", None)
        st.session_state.pop("sin_indicador_retomar_etapa", None)
        st.session_state["montagem_relatorio_semana_data_ref"] = proxima_data_ref
        st.session_state["sin_montagem_periodo_global_inicializado"] = True
        st.session_state["sin_montagem_periodo_global_seen"] = proxima_data_ref.isoformat()
        usuario = str(st.session_state.get("usuario_logado", "")).strip().lower()
        salvar_periodo_ativo_global(
            data_ref=proxima_data_ref, data_inicio=proximo_inicio, data_fim=proximo_fim,
            usuario=usuario,
        )
        st.session_state.pop("sin_portal_car_periodo_global_cache", None)
        st.session_state.pop("sin_portal_car_fluxo_global_cache", None)
        salvar_contexto_execucao({
            "data_ref": proxima_data_ref.isoformat(),
            "periodo_inicio": proximo_inicio.isoformat(),
            "periodo_fim": proximo_fim.isoformat(),
            "semana_ref": int(proxima_semana),
        })
        st.session_state["montagem_nova_semana_resultado"] = (
            "ok", f"Semana {proxima_semana} iniciada: {proximo_inicio:%d/%m/%Y} a {proximo_fim:%d/%m/%Y}. "
            "A semana anterior foi preservada no histórico."
        )
    except Exception as exc:
        st.session_state["montagem_nova_semana_resultado"] = ("erro", str(exc))


def pagina_montar_dados_adquirentes():
    render_sin_header(
        titulo="Montagem Relatório Semanal",
        subtitulo="Consolidação das vendas das adquirentes e dos dados cadastrais dos clientes",
    )
    renderizar_aviso_recuperacao()
    renderizar_resumo_operacional(
        "O Relatório Semanal reúne, em um único XLSM, as vendas das adquirentes e os dados dos clientes. "
        "Ele serve como base gerencial para as baixas e conciliações de vendas da semana selecionada."
    )
    renderizar_botao_instrucoes("montar_dados")
    contexto_salvo = contexto_execucao()
    ctl_hist, ctl_nova, _ = st.columns([1.4, 1.7, 4.0], gap="small")
    with ctl_hist:
        st.button(
            "🔎 Consultar histórico", key="montagem_btn_consultar_historico",
            on_click=_callback_consultar_historico_montagem, use_container_width=True,
        )
    with ctl_nova:
        st.button(
            "➕ Iniciar nova semana", key="montagem_btn_iniciar_nova_semana",
            on_click=_callback_iniciar_nova_semana, type="primary", use_container_width=True,
            help="Preserva a semana anterior e abre uma nova execução para a próxima semana sequencial.",
        )
    st.page_link("indicador_semanal.py", label="Consultar histórico de todas as etapas", icon=":material/history:")
    mensagem_nova_semana = st.session_state.pop("montagem_nova_semana_resultado", None)
    if mensagem_nova_semana:
        tipo_msg, texto_msg = mensagem_nova_semana
        (st.success if tipo_msg == "ok" else st.error)(texto_msg)

    _periodo_global_montagem = {}
    try:
        from historico_central import consultar_periodo_ativo_global
        _periodo_global_montagem = consultar_periodo_ativo_global() or {}
    except Exception:
        pass
    _data_ref_global = _periodo_global_montagem.get("data_ref") or _periodo_global_montagem.get("periodo_inicio")
    _data_ref_global_iso = str(_data_ref_global or "")[:10]
    _data_ref_local_atual = st.session_state.get("montagem_relatorio_semana_data_ref")
    _data_ref_local_iso = _data_ref_local_atual.isoformat() if hasattr(_data_ref_local_atual, "isoformat") else str(_data_ref_local_atual or "")[:10]
    _data_ref_global_vista = str(st.session_state.get("sin_montagem_periodo_global_seen") or "")[:10]
    if not st.session_state.get("sin_montagem_periodo_global_inicializado"):
        try:
            if _data_ref_global_iso:
                st.session_state["montagem_relatorio_semana_data_ref"] = datetime.date.fromisoformat(_data_ref_global_iso)
            elif contexto_salvo.get("data_ref"):
                st.session_state["montagem_relatorio_semana_data_ref"] = datetime.date.fromisoformat(str(contexto_salvo["data_ref"])[:10])
        except Exception:
            pass
        st.session_state["sin_montagem_periodo_global_inicializado"] = True
    data_ref_semana = st.date_input(
        "Selecione uma data da semana que será montada",
        value=data_ultimo_domingo_concluido(hoje_sao_paulo()),
        format="DD/MM/YYYY",
        key="montagem_relatorio_semana_data_ref",
    )
    periodo_inicio, periodo_fim, semana_ref = periodo_semanal_mes(data_ref_semana)
    st.caption(
        f"Período selecionado: **Semana {semana_ref} — "
        f"{periodo_inicio:%d/%m/%Y} a {periodo_fim:%d/%m/%Y}**. "
        "As novas linhas deste período serão gravadas com STATUS = Creditar."
    )

    # Uma semana encerrada é apresentada apenas para consulta; a seleção histórica
    # não reabre nem altera a execução operacional de outra semana.
    fechamento_semana_montagem = None
    eventos_semana_montagem = []
    try:
        from fechamento_central import consultar_fechamento_semanal, consultar_eventos_semana, proxima_etapa_semana
        fechamento_semana_montagem = consultar_fechamento_semanal(periodo_inicio, periodo_fim)
        eventos_semana_montagem = consultar_eventos_semana(periodo_inicio, periodo_fim)
    except Exception as exc_hist_semana:
        st.caption(f"Consulta do fechamento semanal indisponível: {exc_hist_semana}")

    semana_encerrada_montagem = bool(
        fechamento_semana_montagem and fechamento_semana_montagem.get("status") == "fechamento_concluido"
    )
    if semana_encerrada_montagem:
        dados_fechamento = fechamento_semana_montagem.get("dados") if isinstance(fechamento_semana_montagem.get("dados"), dict) else {}
        st.success("🔒 Semana encerrada — modo somente consulta histórica")
        st.caption(
            f"Fechada por **{dados_fechamento.get('usuario_nome') or fechamento_semana_montagem.get('usuario') or 'usuário não identificado'}** · "
            f"{dados_fechamento.get('registrado_em') or fechamento_semana_montagem.get('criado_em') or 'data/hora não informada'}"
        )
        try:
            from historico_relatorio_semanal import consultar_historico, baixar_relatorio_historico
            historicos_semana = consultar_historico(data_ref=periodo_inicio, abrangencia="Semana")
            historicos_semana = [h for h in historicos_semana if str(h.get("data_inicio"))[:10] == periodo_inicio.isoformat() and str(h.get("data_fim"))[:10] == periodo_fim.isoformat()]
            historicos_semana.sort(key=lambda h: str(h.get("gerado_em") or ""), reverse=True)
            if historicos_semana and historicos_semana[0].get("storage_path"):
                bytes_historico = baixar_relatorio_historico(historicos_semana[0]["storage_path"])
                st.download_button(
                    "⬇️ Baixar XLSM histórico da semana", data=bytes_historico,
                    file_name=historicos_semana[0].get("arquivo_nome") or f"Relatorio_Semanal_Semana_{semana_ref}.xlsm",
                    mime="application/vnd.ms-excel.sheet.macroEnabled.12",
                    key=f"montagem_dl_historico_fechado_{periodo_inicio:%Y%m%d}", use_container_width=True,
                )
            else:
                st.info("O XLSM desta semana não está disponível no histórico legado; os eventos registrados continuam disponíveis no Indicador Semanal.")
        except Exception as exc_xlsm_hist:
            st.warning(f"Não foi possível recuperar o XLSM histórico: {exc_xlsm_hist}")
        if eventos_semana_montagem:
            st.markdown("#### Passo a passo registrado")
            st.dataframe(pd.DataFrame([{
                "Etapa": ev.get("etapa"), "Evento": ev.get("evento"), "Status": ev.get("status"),
                "Usuário": ev.get("usuario"), "Data/hora": ev.get("criado_em"), "Detalhe": ev.get("detalhe"),
            } for ev in eventos_semana_montagem]), use_container_width=True, hide_index=True)
        st.page_link("indicador_semanal.py", label="Abrir Indicador Semanal e aprovações", icon=":material/insights:")
        renderizar_rodape_sin("S.I.N. Implant System • Consulta histórica da semana encerrada")
        return

    # Se a semana permanece aberta, oferece retomada a partir da primeira etapa sem confirmação.
    if eventos_semana_montagem:
        try:
            etapa_retomada, nome_etapa_retomada = proxima_etapa_semana(eventos_semana_montagem)
        except Exception:
            etapa_retomada, nome_etapa_retomada = "montar_dados", "Montar Dados Adquirentes"
        if etapa_retomada != "montar_dados":
            st.warning(f"Semana ainda aberta. Última etapa confirmada; próxima etapa para retomar: **{nome_etapa_retomada}**.")
            if st.button("▶️ Retomar processo desta semana", key=f"montagem_retomar_semana_{periodo_inicio:%Y%m%d}", type="primary", use_container_width=True):
                st.session_state["montagem_relatorio_semana_data_ref"] = periodo_inicio
                st.session_state["sin_montagem_periodo_global_inicializado"] = True
                st.session_state["sin_montagem_periodo_global_seen"] = periodo_inicio.isoformat()
                st.session_state["check_baixas_data_ref"] = periodo_inicio
                st.session_state["sin_check_periodo_global_inicializado"] = True
                st.session_state["vsxadq_data_ref"] = periodo_inicio
                st.session_state["vsxadq_periodo_inicializado"] = True
                st.session_state["sin_retomada_por_periodo"] = {"periodo_inicio": periodo_inicio.isoformat(), "periodo_fim": periodo_fim.isoformat(), "etapa": etapa_retomada}
                st.session_state["sin_indicador_retomar_etapa"] = etapa_retomada
                rotas_retomada = {
                    "validacao_equals": "pages/2_Conciliacao_Multi_Base.py",
                    "validacao_baixa_automatica": "app.py",
                    "fb75": "fb75_page.py",
                    "validacao_sap": "pages/3_Validacao_Baixa_FBL3N_FBL5N.py",
                    "recalendarizacao": "validacao_recalendarizacao_page.py",
                    "validacao_sap_adq": "Validacao_SAP_X_ADQ.py",
                }
                st.switch_page(rotas_retomada.get(etapa_retomada, "app.py"))

    c1, c2, c3 = st.columns(3, gap="medium")
    with c1:
        renderizar_titulo_upload_com_info(
            "1. Bases Fundamentais",
            "Relatório gerencial que agrega as informações das adquirentes aos dados dos clientes para apoiar as baixas e a conciliação de vendas. No arquivo XLSM, a aba utilizada é Dados_Adquirentes; as demais abas serão mantidas, porém ocultas no arquivo final.",
        )
        f_xlsm = registrar_upload("montar_dados", "montagem_upload_relatorio_semanal", st.file_uploader(
            "Planilha de Relatório Semanal (.xlsm)", type=["xlsm"],
            key="montagem_upload_relatorio_semanal",
        ))
    with c2:
        renderizar_titulo_upload_com_info(
            "2. Adquirentes Principais",
            "Principais plataformas de dados das transações de cartões realizadas entre a S.I.N. e os clientes. Use os relatórios Stone, Pagar.me Filiais e GetNet.",
        )
        f_stone = registrar_upload("montar_dados", "montagem_upload_stone", st.file_uploader(
            "Extrato Stone (Report .xlsx)", type=["xlsx"], key="montagem_upload_stone"
        ))
        f_pagarme_filiais = registrar_upload("montar_dados", "montagem_upload_pagarme_filiais", st.file_uploader(
            "Extratos Pagar.me Filiais (.csv)", type=["csv"], accept_multiple_files=True,
            key="montagem_upload_pagarme_filiais",
        ), aceitar_multiplos=True)
        f_getnet = registrar_upload("montar_dados", "montagem_upload_getnet", st.file_uploader(
            "Extrato GetNet (CARTÕES .xlsx)", type=["xlsx"], key="montagem_upload_getnet"
        ))
    with c3:
        renderizar_titulo_upload_com_info(
            "3. Relatórios de Apoio",
            "Arquivos complementares que enriquecem o histórico de vendas e ajudam a unificar as informações dos clientes e das adquirentes.",
        )
        f_cp = registrar_upload("montar_dados", "montagem_upload_controlpay", st.file_uploader(
            "ControlPay (Vendas Analítico .xlsx)", type=["xlsx"], key="montagem_upload_controlpay"
        ))
        f_paygo = registrar_upload("montar_dados", "montagem_upload_paygo", st.file_uploader(
            "Extrato PayGo (.csv)", type=["csv"], key="montagem_upload_paygo"
        ))
        f_pagarme_matriz = registrar_upload("montar_dados", "montagem_upload_pagarme_matriz", st.file_uploader(
            "Extratos Pagar.me Matriz (.csv)", type=["csv"], accept_multiple_files=True,
            key="montagem_upload_pagarme_matriz",
        ), aceitar_multiplos=True)
        f_sap = registrar_upload("montar_dados", "montagem_upload_base_sap", st.file_uploader(
            "Base ID SAP (.xlsx ou .csv)", type=["xlsx", "csv"], key="montagem_upload_base_sap"
        ))

    # A origem do upload distingue Matriz e Filiais sem depender do nome do arquivo.
    f_pagarme = (
        [(fp, "FILIAL") for fp in (f_pagarme_filiais or [])]
        + [(fp, "MATRIZ") for fp in (f_pagarme_matriz or [])]
    )
    pagarme_token_inputs = [(tipo, fp.getvalue()) for fp, tipo in f_pagarme]

    # Prévia de continuidade: lê o XLSM existente sem modificar seu conteúdo.
    # A comparação transacional completa ocorrerá somente depois do motor oficial.
    df_base_montagem_preview = pd.DataFrame()
    resumo_base_montagem = {
        "qtd_periodo": 0, "qtd_tratadas": 0, "qtd_pendentes": 0,
        "qtd_outros_status": 0, "status": {}, "por_dia": [],
        "dias_com_venda": [], "dias_faltantes": [], "conflitos_semana": 0,
    }
    erro_leitura_base_montagem = ""
    if f_xlsm:
        try:
            df_base_montagem_preview = fast_read_excel_xml(
                f_xlsm.getvalue(), sheet_name="Dados_Adquirentes", sheet_idx=1, header_row=4
            )
            resumo_base_montagem = resumir_base_semana(
                df_base_montagem_preview, periodo_inicio, periodo_fim, int(semana_ref)
            )
        except Exception as exc_base_preview:
            erro_leitura_base_montagem = str(exc_base_preview)

    with st.container(border=True):
        st.markdown("#### Continuação incremental da semana")
        st.caption(
            "Use esta opção quando a semana já teve uma execução. O portal cruza novamente os relatórios oficiais, "
            "preserva as vendas já existentes no XLSM e acrescenta somente transações que ainda não constam na planilha. "
            "A identificação é por adquirente, data, valor exato em centavos, parcelas, bandeira e autorização/NSU — nunca apenas pela data."
        )
        if erro_leitura_base_montagem:
            st.error(f"Não foi possível ler a aba Dados_Adquirentes do XLSM: {erro_leitura_base_montagem}")
        elif f_xlsm:
            b1, b2, b3, b4 = st.columns(4)
            b1.metric("Registros no período", resumo_base_montagem["qtd_periodo"])
            b2.metric("Já tratados", resumo_base_montagem["qtd_tratadas"])
            b3.metric("Creditar / pendentes", resumo_base_montagem["qtd_pendentes"])
            b4.metric("Outros status", resumo_base_montagem["qtd_outros_status"])
            if resumo_base_montagem["por_dia"]:
                st.dataframe(pd.DataFrame(resumo_base_montagem["por_dia"]), use_container_width=True, hide_index=True)
            if resumo_base_montagem["dias_faltantes"]:
                st.caption("Dias sem linhas na base XLSM (não significa, por si só, que houve venda): " + ", ".join(resumo_base_montagem["dias_faltantes"]))
            if resumo_base_montagem["conflitos_semana"]:
                st.warning(
                    f"{resumo_base_montagem['conflitos_semana']} linha(s) têm data dentro do período, mas o campo SEMANAS não corresponde à Semana {semana_ref}. "
                    "A identificação transacional será mantida e o status original não será alterado."
                )
        else:
            st.info("Carregue o XLSM semanal para visualizar o histórico existente e habilitar a continuação incremental.")

    def token_entrada_montagem() -> str:
        if not (f_xlsm and f_sap):
            return ""
        return gerar_token_execucao(
            f_xlsm.getvalue(), f_sap.getvalue(), pagarme_token_inputs,
            f_paygo.getvalue() if f_paygo else b"",
            f_stone.getvalue() if f_stone else b"",
            f_getnet.getvalue() if f_getnet else b"",
            f_cp.getvalue() if f_cp else b"",
            periodo_inicio.isoformat(), periodo_fim.isoformat(), semana_ref,
        )

    # Mantém as bases principais em memória para que a correção dos IDs SAP
    # possa gerar novamente o XLSM sem exigir novo upload.
    if f_xlsm:
        st.session_state["montagem_base_xlsm_bytes"] = f_xlsm.getvalue()
        st.session_state["montagem_base_xlsm_nome"] = f_xlsm.name
    if f_sap:
        st.session_state["montagem_base_sap_bytes"] = f_sap.getvalue()
        st.session_state["montagem_base_sap_nome"] = f_sap.name

    c_processar_completo, c_processar_diferenca = st.columns(2, gap="medium")
    with c_processar_completo:
        btn_processar_montagem_completa = st.button(
            "Processar Bases e Gerar .XLSM", type="primary", key="montagem_processar_completo"
        )
    with c_processar_diferenca:
        btn_processar_montagem_incremental = st.button(
            "Continuar semana — processar somente a diferença",
            type="secondary",
            key="montagem_processar_somente_diferenca",
            disabled=(
                not bool(f_xlsm)
                or resumo_base_montagem.get("qtd_periodo", 0) <= 0
                or bool(erro_leitura_base_montagem)
                or resumo_base_montagem.get("conflitos_semana", 0) > 0
            ),
            help="Recruza os arquivos oficiais e acrescenta somente as transações ainda ausentes no XLSM. As linhas existentes e seus status permanecem intactos.",
        )
    btn_retomar_montagem = botao_retomar_etapa("montar_dados")
    btn_reprocessar_montagem = consumir_reprocessamento("montar_dados")
    modo_incremental_execucao = bool(btn_processar_montagem_incremental)

    if btn_processar_montagem_completa or btn_processar_montagem_incremental or btn_retomar_montagem or btn_reprocessar_montagem:
        salvar_contexto_execucao({
            "data_ref": data_ref_semana.isoformat(),
            "periodo_inicio": periodo_inicio.isoformat(),
            "periodo_fim": periodo_fim.isoformat(),
            "semana_ref": int(semana_ref),
        })
        iniciar_etapa(
            "montar_dados",
            "Continuação incremental da semana iniciada; as linhas já existentes serão preservadas."
            if modo_incremental_execucao else
            "Montagem e cruzamento das bases semanais iniciado."
        )
        if not (f_xlsm and f_sap):
            st.error("Envie a Planilha de Relatório Semanal (.xlsm) e a Base ID SAP (.xlsx ou .csv).")
        else:
            with st.spinner("Lendo bases, realizando batimentos por EC/adquirente e vinculando ID SAP..."):
                sap_idx = build_sap_index(f_sap.getvalue())
                cp_auth, cp_nsu, cp_entries = index_controlpay(f_cp.getvalue()) if f_cp else ({}, {}, [])
                data_lanc = hoje_sao_paulo().strftime("%d/%m/%Y")

                df_st = (
                    fast_read_excel_xml(f_stone.getvalue(), sheet_name="Report", sheet_idx=1, header_row=1)
                    if f_stone
                    else pd.DataFrame()
                )
                df_get = (
                    fast_read_excel_xml(
                        f_getnet.getvalue(),
                        sheet_name="CARTÕES",
                        sheet_idx=1,
                        header_row=8,
                        auto_header_keywords=["AUTORIZACAO", "COMPROVANTE DE VENDAS", "VALOR BRUTO"],
                        track_section_ec=True,
                    )
                    if f_getnet
                    else pd.DataFrame()
                )

                reconciler = AcquirerReconciler(
                    df_stone=df_st,
                    df_getnet=df_get,
                    default_date=data_lanc,
                )

                # Controle de completude: os relatórios das adquirentes são a fonte oficial
                # do universo de vendas. PayGo, ControlPay, Pagar.me Matriz e Base SAP
                # apenas complementam/identificam essas vendas; não podem reduzir o total.
                def _data_dentro_semana_ou_invalida(valor_data):
                    data_br = format_date_br(valor_data, "")
                    if not data_br:
                        # Data ausente/ilegível não pode fazer uma venda aprovada desaparecer
                        # silenciosamente: permanece no esperado e causará bloqueio de completude.
                        return True
                    try:
                        data_obj = datetime.datetime.strptime(data_br, "%d/%m/%Y").date()
                    except Exception:
                        return True
                    return periodo_inicio <= data_obj <= periodo_fim

                def _contar_status_oficial(df_origem, status_cols, data_cols, excluir_ec_gateway=False):
                    total = 0
                    if df_origem is None or df_origem.empty:
                        return total
                    for _, linha in df_origem.iterrows():
                        status_linha = classify_transaction_status(get_row_val(linha, *status_cols))
                        if not status_linha:
                            continue
                        if not _data_dentro_semana_ou_invalida(get_row_val(linha, *data_cols)):
                            continue
                        if excluir_ec_gateway:
                            ec_raw = get_row_val(
                                linha,
                                "ESTABELECIMENTO COMERCIAL", "ESTABELECIMENTO",
                                "CÓDIGO DO ESTABELECIMENTO", "CODIGO DO ESTABELECIMENTO",
                                "EC", contains_keywords=["ESTABELECIMENTO"],
                            )
                            ec_section = safe_str(linha.get("__SECTION_EC__")) if "__SECTION_EC__" in linha.index else ""
                            contexto = " ".join(safe_str(linha.get(c)) for c in linha.index if c != "__SECTION_EC__")
                            ec_linha = extract_known_ec(ec_raw) or extract_known_ec(ec_section) or extract_known_ec(contexto)
                            # EC 9529899 é rota cuja fonte oficial é Stone; não contar GetNet duas vezes.
                            if ec_linha == EC_GETNET_GATEWAY_9529899:
                                continue
                        total += 1
                    return total

                qtd_stone_oficial = _contar_status_oficial(
                    df_st, ("ULTIMO STATUS", "STATUS"), ("DATA DA VENDA", "DATA VENDA", "DATA")
                )
                # A contagem oficial considera TODAS as vendas elegíveis presentes no
                # relatório GetNet, inclusive as linhas do EC 9529899. Esse EC define
                # uma rota especial de associação em determinados cruzamentos, mas não
                # retira a venda do universo oficial do relatório GetNet. Quando a
                # Pagar.me Matriz informa Acquirer=GetNet, essas mesmas linhas são
                # enriquecidas pela Matriz e continuam contabilizadas como ADQUIRENTE=GetNet.
                qtd_getnet_oficial = _contar_status_oficial(
                    df_get,
                    ("STATUS DA TRANSAÇÃO", "STATUS DA TRANSACAO", "STATUS"),
                    ("DATA/HORA DA VENDA", "DATA DA VENDA", "DATA"),
                    excluir_ec_gateway=False,
                )
                qtd_pagarme_filiais_oficial = 0

                registros = []
                alertas_800921 = []
                divergencias_batimento = []
                avisos_status_pagarme = []
                chaves_vistas = set()

                def add_if_unique(reg, alerta, unique_token=""):
                    auth_k = clean_auth(reg["PEDIDOS"])
                    nsu_k = clean_digits(reg["REF. HOST"])
                    val_k = round(reg["VALOR"], 2)
                    dt_k = reg["TRANSACAO"]
                    st_k = reg["STATUS TRANSACAO"]
                    acq_k = reg["ADQUIRENTE"]
                    chave = unique_token or (
                        (acq_k, auth_k, nsu_k, dt_k, val_k, st_k)
                        if (auth_k or nsu_k)
                        else None
                    )
                    if chave and chave in chaves_vistas:
                        return
                    if chave:
                        chaves_vistas.add(chave)
                    registros.append(reg)
                    if alerta:
                        alertas_800921.append(alerta)

                # ==========================================================
                # ETAPA A: PREPARAÇÃO DAS TRANSAÇÕES PAYGO E PAGAR.ME MATRIZ
                # ==========================================================
                paygo_rows = []
                if f_paygo:
                    df_pg = read_csv_smart(f_paygo.getvalue())
                    for idx, r in df_pg.iterrows():
                        # PayGo aceita somente Confirmada, Aprovada, Transação executada com sucesso ou Cancelada.
                        # Estados pendentes/intermediários são ignorados, sem cruzamento.
                        status_paygo_raw = get_row_val(r, "STATUS TRANSACAO", "STATUS DA TRANSACAO", "STATUS")
                        st_class = paygo_status_exato(status_paygo_raw)
                        if not st_class:
                            continue

                        ref_host_raw = get_row_val(
                            r,
                            "REF.HOST",
                            "REF. HOST",
                            "REF HOST",
                            contains_keywords=["REF", "HOST"],
                        )
                        ref_host_digits = clean_digits(ref_host_raw)
                        ref_h1 = ref_host_digits or clean_auth(ref_host_raw)
                        ref_h2_raw = get_row_val(r, "REF.HOST2", "REF. HOST2", "REF HOST2")
                        ref_h2 = clean_digits(ref_h2_raw) or clean_auth(ref_h2_raw)
                        pedido_pg = clean_auth(get_row_val(r, "PEDIDO", "PEDIDOS"))
                        nsu_col = clean_digits(get_row_val(r, "NSU", "NSU HOST"))
                        nom_val = get_row_val(r, "NOME CLIENTE")
                        dt_venda_br = format_date_br(
                            get_row_val(r, "TRANSACAO", "DATA DA VENDA", "DATA VENDA", "DATA TRANSACAO", "DATA"),
                            "",
                        )
                        valor = abs(parse_brl_float(get_row_val(r, "VALOR", "VALOR BRUTO", "AMOUNT")))
                        bandeira_pg = get_row_val(r, "BANDEIRA", "PRODUTO", "CARD BRAND")
                        cartao_pg = get_row_val(
                            r,
                            "CARTAO",
                            "CARTÃO",
                            "N DO CARTAO",
                            "Nº DO CARTÃO",
                            "NUMERO DO CARTAO",
                            "NÚMERO DO CARTÃO",
                            "NUMERO CARTAO",
                            "PAN",
                            "Card_Number",
                            "Card Number",
                            "Masked_Card_Number",
                            "Card_Masked_Number",
                            contains_keywords=["CARTAO"],
                        )
                        if not cartao_pg:
                            cartao_pg = get_row_val(r, contains_keywords=["CARD", "NUMBER"])
                        # Reaplica a correção escolhida na linha original antes dos cruzamentos.
                        ajustes_pg = obter_campos_correcao("montar_dados", f"PAYGO|{idx + 2}")
                        for campo_pg, valor_pg in ajustes_pg.items():
                            valor_pg = str(valor_pg).strip()
                            if not valor_pg:
                                continue
                            if campo_pg == "Cartão PayGo":
                                cartao_pg = valor_pg
                            elif campo_pg == "Autorização PayGo":
                                pedido_pg = clean_auth(valor_pg)
                            elif campo_pg == "NSU PayGo":
                                ref_h1 = clean_digits(valor_pg)
                                nsu_col = clean_digits(valor_pg)
                            elif campo_pg == "Data PayGo":
                                dt_venda_br = format_date_br(valor_pg, data_lanc)
                            elif campo_pg == "Valor PayGo":
                                valor = abs(parse_brl_float(valor_pg))
                            elif campo_pg == "Bandeira PayGo":
                                bandeira_pg = valor_pg
                        parcelas_pg_raw = get_row_val(
                            r,
                            "PARCELAS",
                            "N PARCELAS",
                            "Nº PARCELAS",
                            "NUMERO DE PARCELAS",
                            "QUANTIDADE DE PARCELAS",
                            "QTDE PARCELAS",
                            "QTD PARCELAS",
                            "TOTAL PARCELAS",
                            "INSTALLMENTS",
                            contains_keywords=["PARCELA"],
                        )
                        parcelas_pg = parse_installment_count(parcelas_pg_raw, default=0)
                        if ajustes_pg.get("Parcelas PayGo"):
                            parcelas_pg = parse_installment_count(ajustes_pg["Parcelas PayGo"], default=0)

                        # PayGo só participa quando os cinco dados operacionais estão preenchidos.
                        # NSU/autorização de origem não substituem esses campos.
                        if (
                            not dt_venda_br or valor <= 0 or parcelas_pg <= 0
                            or not clean_digits(cartao_pg) or not is_supported_brand(bandeira_pg)
                        ):
                            continue

                        acq_raw_pg = get_row_val(r, "ADQUIRENTE")
                        acq_req = "GetNet" if acq_raw_pg == "" else norm_adquirente(acq_raw_pg)

                        paygo_rows.append({
                            "raw": r,
                            "st_class": st_class,
                            "acq_req": acq_req,
                            "auth_cands": [pedido_pg, ref_h1, ref_h2],
                            "nsu_cands": [nsu_col, ref_h2, ref_h1],
                            "ref_host_raw": ref_host_raw,
                            "ref_h1": ref_h1,
                            "ref_h2": ref_h2,
                            "pedido_pg": pedido_pg,
                            "nsu_col": nsu_col,
                            "nom_val": nom_val,
                            "dt_venda_br": dt_venda_br,
                            "valor": valor,
                            "bandeira_pg": bandeira_pg,
                            "cartao_pg": cartao_pg,
                            "linha_origem": idx + 2,
                            "parcelas_pg": parcelas_pg,
                            "hit": None,
                        })

                pagarme_matriz_rows = []
                for fp, tipo_pagarme in f_pagarme:
                    # Pagar.me pode trazer NSU/autorização como identificadores longos.
                    # Ler como texto evita arredondamento silencioso no CSV.
                    df_p = read_csv_smart(fp.getvalue(), preserve_identifiers=True)
                    fname_is_filial = (tipo_pagarme == "FILIAL") or (tipo_pagarme != "MATRIZ" and "FILIAL" in norm_text(fp.name))

                    for idx, r in df_p.iterrows():
                        st_class, status_aviso = classify_pagarme_matriz_status(r)
                        if fname_is_filial and st_class and _data_dentro_semana_ou_invalida(
                            get_row_val(r, "Created_Date", "Paid_Date", "Data da Venda")
                        ):
                            # Conta a venda elegível no relatório oficial de Filiais antes
                            # das validações de campos, para detectar qualquer linha omitida.
                            qtd_pagarme_filiais_oficial += 1
                        if not st_class:
                            # Ex.: Status=failed / Acquirer_Message=NAO AUTORIZADA.
                            # Esses registros não são vendas aprovadas e não entram no cruzamento.
                            continue

                        # Linhas sem Amex, Elo, Master ou Visa não entram no batimento.
                        if not is_supported_brand(get_row_val(r, "Card_Brand")):
                            continue

                        auth_acq = clean_auth(get_row_val(r, "Acquirer_Authorization_Code"))
                        auth_gen = clean_auth(get_row_val(r, "Authorization_Code"))
                        auth_pt = clean_auth(
                            get_row_val(r, "Autorização", "Código de Autorização", contains_keywords=["AUTORIZ"])
                        )
                        auth_cands_pm = []
                        for a_cand in (auth_acq, auth_gen, auth_pt):
                            if a_cand and a_cand not in ("0", "00", "000000") and a_cand not in auth_cands_pm:
                                auth_cands_pm.append(a_cand)
                        auth_code = auth_cands_pm[0] if auth_cands_pm else (auth_acq or auth_gen or auth_pt)

                        nsu_val = clean_digits(get_row_val(r, "NSU"))
                        doc_val = clean_digits(get_row_val(r, "Customer_Document"))
                        nom_val = get_row_val(r, "Customer_Name")
                        em_val = get_row_val(r, "Customer_Email")
                        dt_venda_br = format_date_br(get_row_val(r, "Created_Date"), "")

                        paid_cents = abs(parse_brl_float(get_row_val(r, "Paid_Amount_In_Cents")))
                        amt_cents = abs(parse_brl_float(get_row_val(r, "Amount_In_Cents")))
                        if paid_cents > 0:
                            valor = paid_cents / 100.0
                        elif amt_cents > 0:
                            valor = amt_cents / 100.0
                        else:
                            valor = abs(
                                parse_brl_float(
                                    get_row_val(r, "Amount", "Valor", "Valor Bruto", contains_keywords=["VALOR"])
                                )
                            )

                        acq_raw = get_row_val(r, "Acquirer")
                        acq_norm_csv = norm_adquirente(acq_raw) if acq_raw else ("Pagarme" if fname_is_filial else "")
                        # A origem definida no upload prevalece: Matriz e Filiais têm fluxos distintos.
                        # Para compatibilidade, a inferência pelo nome/coluna só existe quando não há tipo informado.
                        is_pagarme_filiais = (tipo_pagarme == "FILIAL") if tipo_pagarme in ("FILIAL", "MATRIZ") else (
                            fname_is_filial or (norm_text(acq_norm_csv) == "PAGARME")
                        )

                        # Pagar.me Matriz e Filiais resolvem o cliente diretamente pela Base ID SAP.
                        # Não enriquecemos essas linhas pelo ControlPay para evitar troca de cliente.
                        cp_hit = None
                        card_csv = extract_pagarme_card(r)

                        parcelas_pm = parse_installment_count(
                            get_row_val(r, "Installments", "Parcelas", "Quantidade de Parcelas"), default=0
                        )
                        metodo_pgto_pm = get_row_val(r, "Payment_Method", "Forma de Pagamento", "Método de Pagamento")
                        metodo_pgto_pm_norm = norm_text(metodo_pgto_pm).replace("_", " ")
                        # Regra já documentada: Pagar.me Débito sem installments (vazio/0) = 1 parcela.
                        if parcelas_pm <= 0 and ("DEBIT" in metodo_pgto_pm_norm or "DEBITO" in metodo_pgto_pm_norm):
                            parcelas_pm = 1
                        brand_pm = get_row_val(r, "Card_Brand", "Bandeira", "Produto")
                        # Status, autorização, data, valor, parcelas e bandeira são obrigatórios.
                        # O cartão da Matriz não é obrigatório nem comparado por causa da máscara.
                        if (
                            not st_class or not auth_code or not dt_venda_br or valor <= 0
                            or parcelas_pm <= 0 or not is_supported_brand(brand_pm)
                        ):
                            continue

                        if is_pagarme_filiais:
                            reg, alerta = build_registro(
                                plataforma="Filiais",
                                data_venda=dt_venda_br or data_lanc,
                                auth_code=auth_code,
                                adquirente="Pagarme",
                                valor=valor,
                                nsu=nsu_val,
                                bandeira=get_row_val(r, "Card_Brand"),
                                cartao=card_csv,
                                parcelas=parcelas_pm,
                                metodo_pgto=metodo_pgto_pm,
                                sap_idx=sap_idx,
                                doc_val=doc_val,
                                nom_val=nom_val,
                                em_val=em_val,
                                data_lanc=data_lanc,
                                status_transacao=st_class,
                            )
                            add_if_unique(reg, alerta)
                        else:
                            pagarme_matriz_rows.append({
                                "__id": f"PAGARME|{fp.name}|{idx + 2}",
                                "raw": r,
                                "linha_origem": idx + 2,
                                "arquivo_origem": fp.name,
                                "st_class": st_class,
                                "status_aviso": status_aviso,
                                "status_original": safe_str(get_row_val(r, "Status")),
                                "mensagem_adquirente": safe_str(get_row_val(r, "Acquirer_Message")),
                                "acq_req": acq_norm_csv,
                                "auth_cands": auth_cands_pm,
                                "auth_code": auth_code,
                                "nsu_val": nsu_val,
                                "doc_val": doc_val,
                                "nom_val": nom_val,
                                "em_val": em_val,
                                "dt_venda_br": dt_venda_br,
                                "valor": valor,
                                "card_csv": card_csv,
                                "brand_csv": brand_pm,
                                "parcelas_csv": parcelas_pm,
                                "hit": None,
                            })

                # Recalcula chaves PayGo após uma eventual correção de autorização ou NSU.
                for item_pg in paygo_rows:
                    item_pg["auth_cands"] = [v for v in (item_pg.get("pedido_pg"), item_pg.get("ref_h1"), item_pg.get("ref_h2")) if v]
                    item_pg["nsu_cands"] = [v for v in (item_pg.get("nsu_col"), item_pg.get("ref_h2"), item_pg.get("ref_h1")) if v]

                # Correções da fonte Pagar.me Matriz antes de tentar localizar a transação na adquirente.
                correcoes_montagem = obter_correcoes("montar_dados")
                for item_pm in pagarme_matriz_rows:
                    ajustes_pm = obter_campos_correcao("montar_dados", item_pm.get("__id", ""))
                    for campo_pm, valor_pm in ajustes_pm.items():
                        valor_pm = str(valor_pm).strip()
                        if not valor_pm:
                            continue
                        if campo_pm == "Autorização Pagar.me":
                            item_pm["auth_code"] = clean_auth(valor_pm)
                            item_pm["auth_cands"] = [item_pm["auth_code"]] if item_pm["auth_code"] else []
                        elif campo_pm == "NSU Pagar.me":
                            item_pm["nsu_val"] = clean_digits(valor_pm)
                        elif campo_pm == "Cartão Pagar.me":
                            item_pm["card_csv"] = valor_pm
                        elif campo_pm == "Data Pagar.me":
                            item_pm["dt_venda_br"] = format_date_br(valor_pm, data_lanc)
                        elif campo_pm == "Valor Pagar.me":
                            item_pm["valor"] = abs(parse_brl_float(valor_pm))
                        elif campo_pm == "Bandeira Pagar.me":
                            item_pm["brand_csv"] = valor_pm
                        elif campo_pm == "Parcelas Pagar.me":
                            item_pm["parcelas_csv"] = parse_int_safe(valor_pm, default=1)

                # Correções de linhas dos extratos GetNet/Stone antes das tentativas de cruzamento.
                for item_acq in reconciler.items:
                    id_acq = f"ACQ|{item_acq.get('acq', '')}|{item_acq.get('idx', '')}"
                    ajustes_acq = obter_campos_correcao("montar_dados", id_acq)
                    for campo_acq, valor_acq in ajustes_acq.items():
                        valor_acq = str(valor_acq).strip()
                        if not valor_acq:
                            continue
                        if campo_acq == "Autorização adquirente":
                            item_acq["auth"] = clean_auth(valor_acq)
                        elif campo_acq == "NSU adquirente":
                            item_acq["nsu"] = clean_digits(valor_acq)
                            item_acq["cv"] = clean_digits(valor_acq)
                        elif campo_acq == "Cartão adquirente":
                            item_acq["card"] = valor_acq
                        elif campo_acq == "Data adquirente":
                            item_acq["dt_br"] = format_date_br(valor_acq, data_lanc)
                        elif campo_acq == "Valor adquirente":
                            item_acq["val"] = abs(parse_brl_float(valor_acq))
                        elif campo_acq == "Bandeira adquirente":
                            item_acq["bandeira"] = valor_acq
                            item_acq["brand_norm"] = norm_brand(valor_acq)
                        elif campo_acq == "Parcelas adquirente":
                            item_acq["parcelas"] = parse_int_safe(valor_acq, default=1)
                # Os índices de autorização/NSU precisam refletir os valores corrigidos.
                reconciler.rebuild_indexes()

                # PASS 1 (Estrito): PayGo e Pagar.Me Matriz buscam par exato por Auth/NSU ou Data+Valor
                for item_pg in paygo_rows:
                    item_pg["hit"] = reconciler.match(
                        acq_required=item_pg["acq_req"],
                        source_platform="PayGo",
                        auth_candidates=item_pg["auth_cands"],
                        nsu_candidates=item_pg["nsu_cands"],
                        dt_br=item_pg["dt_venda_br"],
                        val=item_pg["valor"],
                        st_class=item_pg["st_class"],
                        strict_only=True,
                    )
                # PASS 1A (Pagar.me Matriz): usar o matcher específico, sem passar antes
                # pelo matcher genérico. O genérico podia consumir uma linha Stone/GetNet
                # por autorização + data + valor, sem exigir parcelas e bandeira, e ainda
                # priorizava GetNet genericamente. O matcher específico valida:
                # autorização + data + valor + parcelas + bandeira + status;
                # ignora o cartão mascarado da Matriz; NSU10 é apenas desempate/fallback.
                # Stone é a rota padrão. GetNet somente quando houver indicação explícita
                # ou EC 9529899, mantendo a regra especial já existente.
                for item_pm in pagarme_matriz_rows:
                    item_pm["hit"] = reconciler.match_pagarme_matriz_by_authorization(
                        auth_candidates=item_pm.get("auth_cands", []),
                        dt_br=item_pm.get("dt_venda_br", ""),
                        val=item_pm.get("valor", 0),
                        parcelas=item_pm.get("parcelas_csv", 0),
                        brand=item_pm.get("brand_csv", ""),
                        st_class=item_pm.get("st_class", ""),
                        nsu_candidate=item_pm.get("nsu_val", ""),
                        acquirer_hint=item_pm.get("acq_req", ""),
                    )

                # PASS 2B (Fallback Auth/NSU isolado para PayGo)
                for item_pg in paygo_rows:
                    if item_pg["hit"] is None:
                        item_pg["hit"] = reconciler.match(
                            acq_required=item_pg["acq_req"],
                            source_platform="PayGo",
                            auth_candidates=item_pg["auth_cands"],
                            nsu_candidates=item_pg["nsu_cands"],
                            dt_br=item_pg["dt_venda_br"],
                            val=item_pg["valor"],
                            st_class=item_pg["st_class"],
                            strict_only=False,
                        )

                # PASS 3 (Regra EC 1426773 GetNet x PayGo):
                # Cruza sempre por Valor + Bandeira + Número do Cartão.
                for item_pg in paygo_rows:
                    if item_pg["hit"] is None and item_pg["acq_req"] == "GetNet":
                        item_pg["hit"] = reconciler.match_getnet_by_val_brand_card(
                            val=item_pg["valor"],
                            brand=item_pg["bandeira_pg"],
                            card=item_pg["cartao_pg"],
                            dt_br=item_pg["dt_venda_br"],
                            st_class=item_pg["st_class"],
                            prefer_ec_1426773=True,
                        )
                        if item_pg["hit"] is None:
                            item_pg["hit"] = reconciler.match_getnet_by_val_brand_card(
                                val=item_pg["valor"],
                                brand=item_pg["bandeira_pg"],
                                card=item_pg["cartao_pg"],
                                dt_br=item_pg["dt_venda_br"],
                                st_class=item_pg["st_class"],
                                prefer_ec_1426773=False,
                            )

                # ==========================================================
                # ETAPA B: CONSOLIDAÇÃO PAYGO (PLATAFORMA = 'PayGo' SEMPRE)
                # - Adquirente oficial definida pelo EC GetNet: final 773 -> GetNet;
                #   final 899 -> Stone. O pareamento exige Data + Valor + Parcelas + Cartão + Bandeira.
                # - ControlPay usa o mesmo conjunto operacional para recuperar Documento/Nome;
                #   Base ID SAP localiza o código de cliente.
                # - Terminal GetNet 16292261 -> considerar como cliente 800921.
                # ==========================================================
                for item_pg in paygo_rows:
                    r = item_pg["raw"]
                    acq_hit = item_pg["hit"]
                    if not acq_hit:
                        # A bandeira ausente/"Outro" não deve gerar venda nem divergência.
                        if not is_supported_brand(item_pg["bandeira_pg"]):
                            continue
                        divergencias_batimento.append({
                            "__id": f"PAYGO|{item_pg['linha_origem']}",
                            "Origem": "PayGo",
                            "Adquirente_PayGo": item_pg["acq_req"] or "Vazia",
                            "Data_Venda": item_pg["dt_venda_br"],
                            "Cod_Autorizacao": item_pg["pedido_pg"] or item_pg["ref_h1"],
                            "NSU": clean_nsu10(item_pg.get("nsu_col", "")),
                            "Cartao": item_pg["cartao_pg"],
                            "Bandeira": norm_brand(item_pg["bandeira_pg"]),
                            "Valor": round(item_pg["valor"], 2),
                            "Status": item_pg["st_class"],
                            "Motivo": "Não localizado por Data + Valor + Parcelas + Cartão + Bandeira na rota GetNet (EC 773) ou Stone (EC 899); NSU dos 10 primeiros dígitos é somente o último desempate. Autorização de origem PayGo não é utilizada.",
                        })
                        continue

                    acq_final = acq_hit["acq"]
                    auth_final = clean_auth(acq_hit.get("auth", ""))
                    if not auth_final:
                        # Sem autorização oficial da adquirente, não lançar a linha.
                        continue
                    cartao_final = acq_hit["card"] or item_pg["cartao_pg"]
                    ref1_final = acq_hit["cv"] or item_pg["ref_h1"]
                    ref2_final = acq_hit["cv"] or item_pg["ref_h2"] or ref1_final
                    bandeira_final = (
                        acq_hit["bandeira"]
                        if is_supported_brand(acq_hit.get("bandeira"))
                        else item_pg["bandeira_pg"]
                    )
                    # Nunca lançar o registro com bandeira "Outro" ou vazia.
                    if not is_supported_brand(bandeira_final):
                        continue
                    parcelas_final = acq_hit["parcelas"] or item_pg.get("parcelas_pg") or get_row_val(
                        r, "PARCELAS", "N PARCELAS", "Nº PARCELAS", "QTD PARCELAS", contains_keywords=["PARCELA"]
                    )
                    dt_final = acq_hit["dt_br"] or item_pg["dt_venda_br"]
                    doc_val = acq_hit["doc"]
                    nom_val = item_pg["nom_val"]
                    # Para registros PayGo, o status de origem prevalece sem combinar
                    # com nomenclaturas do relatório GetNet/Equals.
                    st_final = item_pg["st_class"]

                    auth_search = item_pg["pedido_pg"] or item_pg["ref_h1"] or item_pg["ref_h2"]
                    # 1) Cruzamento direto REF.HOST (PayGo) == NSU/TID (ControlPay)
                    cp_hit = match_controlpay_by_paygo_refhost(
                        ref_host_raw=item_pg["ref_host_raw"],
                        cp_nsu=cp_nsu,
                        cp_entries=cp_entries,
                        val=item_pg["valor"],
                        dt_br=dt_final,
                    )

                    # 2) Fallback pelas chaves originais de Autorização / NSU
                    if not cp_hit:
                        cp_hit = (
                            cp_auth.get(auth_final)
                            or cp_auth.get(auth_final.lstrip("0"))
                            or cp_auth.get(auth_search)
                            or cp_auth.get(item_pg["pedido_pg"])
                            or cp_nsu.get(clean_digits(ref2_final))
                        )

                    # 3) Regra exclusiva EC 1426773 (GetNet x PayGo)
                    is_ec_1426773 = (acq_final == "GetNet" and acq_hit.get("ec") == EC_GETNET_PAYGO)
                    if is_ec_1426773 and (not cp_hit or norm_text(nom_val) in ("", "SINIMPLANTE")):
                        cp_ec_hit = match_controlpay_ec1426773(
                            cp_entries=cp_entries,
                            val=item_pg["valor"],
                            brand=bandeira_final,
                            parcelas=parcelas_final,
                            dt_br=dt_final,
                        )
                        if cp_ec_hit:
                            cp_hit = cp_ec_hit

                    if cp_hit:
                        if cp_hit["doc"]:
                            doc_val = cp_hit["doc"]
                        if cp_hit["nome"]:
                            if norm_text(nom_val) in ("", "SINIMPLANTE", "SIN IMPLANTE", "SIN", "S I N"):
                                nom_val = cp_hit["nome"]
                            else:
                                # Se o nome do PayGo não localizar o cliente na Base SAP, usa o nome do ControlPay
                                (sap_chk, _, _, _, _), _ = resolve_sap_id(sap_idx, doc_val, nom_val)
                                if sap_chk == 800921:
                                    nom_val = cp_hit["nome"]

                    is_teste_term = bool(acq_hit.get("is_terminal_teste_16292261"))
                    reg, alerta = build_registro(
                        plataforma="PayGo",
                        data_venda=dt_final,
                        auth_code=auth_final,
                        adquirente=acq_final,
                        valor=item_pg["valor"],
                        nsu=ref1_final,
                        bandeira=bandeira_final,
                        cartao=cartao_final,
                        parcelas=parcelas_final,
                        metodo_pgto=acq_hit["modalidade"] or get_row_val(r, "METODO PGTO") or get_row_val(r, "PRODUTO"),
                        sap_idx=sap_idx,
                        doc_val=doc_val,
                        nom_val=nom_val,
                        data_lanc=data_lanc,
                        ref_host2_override=ref2_final,
                        status_transacao=st_final,
                        force_sap_800921=is_teste_term,
                        override_nome=(safe_str(nom_val) or "TESTE GETNET - TERMINAL 16292261") if is_teste_term else "",
                        override_cidade="-" if is_teste_term else "",
                        override_estado="-" if is_teste_term else "",
                        desc_prefix="TESTE TERMINAL 16292261" if is_teste_term else "",
                    )
                    add_if_unique(reg, alerta, unique_token=f"ACQ_{acq_hit['idx']}")

                # ==========================================================
                # ETAPA C: CONSOLIDAÇÃO PAGAR.ME MATRIZ (PLATAFORMA = 'Pagar.Me')
                # - A coluna Acquirer do CSV direciona cada venda para Stone ou GetNet.
                # - Exige autorização + data + valor exato em centavos + parcelas + bandeira.
                # - Cartão mascarado da Matriz não participa do batimento; o XLSM recebe
                #   o cartão da adquirente encontrada (Stone ou GetNet).
                # - NSU10 é somente último desempate/fallback, nunca aprovação isolada.
                # - Cancelamentos são identificados e exibidos em aviso operacional.
                # - ID do cliente vem diretamente da Base ID SAP.
                # ==========================================================
                for item_pm in pagarme_matriz_rows:
                    r = item_pm["raw"]
                    acq_hit = item_pm["hit"]
                    if not acq_hit:
                        divergencias_batimento.append({
                            "__id": f"PAGARME|{item_pm.get('arquivo_origem', '')}|{item_pm.get('linha_origem', 0)}",
                            "Origem": "Pagar.me (Matriz)",
                            "Adquirente_CSV": item_pm["acq_req"] or "Não informada",
                            "Data_Venda": item_pm["dt_venda_br"],
                            "Cod_Autorizacao": item_pm["auth_code"],
                            "NSU": clean_nsu10(item_pm.get("nsu_val", "")),
                            "Cartao": item_pm["card_csv"],
                            "Bandeira": norm_brand(get_row_val(r, "Card_Brand")),
                            "Valor": round(item_pm["valor"], 2),
                            "Status": item_pm["st_class"],
                            "Motivo": (
                                "Não localizado na adquirente da rota Pagar.me (Stone como padrão; GetNet quando indicado pelo EC 9529899 ou pela origem), "
                                "após validar autorização + status aprovado/confirmado/cancelado + data + valor + parcelas + bandeira; "
                                "NSU (10 primeiros dígitos) é apenas o último desempate/fallback."
                            ),
                        })
                        continue

                    acq_final = acq_hit["acq"]
                    auth_final = clean_auth(acq_hit.get("auth", ""))
                    cartao_final = safe_str(acq_hit.get("card", ""))
                    if not auth_final or not cartao_final:
                        # A Matriz não substitui o dado oficial da adquirente.
                        continue
                    ref1_final = acq_hit["cv"] or item_pm["nsu_val"]
                    ref2_final = acq_hit["cv"] or ref1_final
                    doc_final = item_pm["doc_val"] or acq_hit["doc"]
                    st_final = (
                        "Cancelada"
                        if (item_pm["st_class"] == "Cancelada" or acq_hit["status"] == "Cancelada")
                        else "Confirmada"
                    )
                    if st_final == "Cancelada":
                        if item_pm["st_class"] == "Cancelada" and acq_hit["status"] == "Cancelada":
                            motivo_cancelamento = "Pagar.me e adquirente informam cancelamento."
                        elif item_pm["st_class"] == "Cancelada":
                            motivo_cancelamento = "Pagar.me informa cancelamento, mas a adquirente informa aprovação/confirmação. Revisar."
                        else:
                            motivo_cancelamento = "A adquirente informa cancelamento, mas a Pagar.me informa pagamento/aprovação. Revisar."
                        avisos_status_pagarme.append({
                            "Origem": "Pagar.me Matriz",
                            "Adquirente": acq_final,
                            "Código de Autorização": auth_final,
                            "Data da Venda": acq_hit["dt_br"] or item_pm["dt_venda_br"],
                            "Valor": round(float(item_pm["valor"]), 2),
                            "Parcelas": item_pm.get("parcelas_csv", ""),
                            "Bandeira": item_pm.get("brand_csv", ""),
                            "Status Pagar.me": item_pm["st_class"],
                            "Status Adquirente": acq_hit.get("status", ""),
                            "Aviso": motivo_cancelamento,
                        })

                    is_teste_term = bool(acq_hit.get("is_terminal_teste_16292261"))
                    reg, alerta = build_registro(
                        plataforma="Pagar.Me",
                        data_venda=acq_hit["dt_br"] or item_pm["dt_venda_br"],
                        auth_code=auth_final,
                        adquirente=acq_final,
                        valor=item_pm["valor"],
                        nsu=ref1_final,
                        bandeira=acq_hit["bandeira"] or item_pm.get("brand_csv") or get_row_val(r, "Card_Brand"),
                        cartao=cartao_final,
                        parcelas=acq_hit["parcelas"] or item_pm.get("parcelas_csv") or get_row_val(r, "Installments"),
                        metodo_pgto=acq_hit["modalidade"] or get_row_val(r, "Payment_Method"),
                        sap_idx=sap_idx,
                        doc_val=doc_final,
                        nom_val=item_pm["nom_val"],
                        em_val=item_pm["em_val"],
                        data_lanc=data_lanc,
                        ref_host2_override=ref2_final,
                        status_transacao=st_final,
                        force_sap_800921=is_teste_term,
                        override_nome=(safe_str(item_pm["nom_val"]) or "TESTE GETNET - TERMINAL 16292261") if is_teste_term else "",
                        override_cidade="-" if is_teste_term else "",
                        override_estado="-" if is_teste_term else "",
                        desc_prefix="TESTE TERMINAL 16292261" if is_teste_term else "",
                    )
                    add_if_unique(reg, alerta, unique_token=f"ACQ_{acq_hit['idx']}")

                # ==========================================================
                # ETAPA D: GETNET — FILIAIS BAURU (4374425), BELO HORIZONTE (4374468) E TESTE
                # ==========================================================
                for bauru_item in reconciler.get_unmatched_getnet_bauru():
                    auth_b = bauru_item["auth"]
                    cv_b = bauru_item["cv"]
                    reg, alerta = build_registro(
                        plataforma="Filiais",
                        data_venda=bauru_item["dt_br"] or data_lanc,
                        auth_code=auth_b,
                        adquirente="GetNet",
                        valor=bauru_item["val"],
                        nsu=cv_b,
                        bandeira=bauru_item["bandeira"],
                        cartao=bauru_item["card"],
                        parcelas=bauru_item["parcelas"],
                        metodo_pgto=bauru_item["modalidade"],
                        sap_idx=sap_idx,
                        data_lanc=data_lanc,
                        ref_host2_override=cv_b,
                        status_transacao=bauru_item["status"],
                        force_sap_800921=True,
                        override_nome="FILIAIS BAURU - EC 4374425",
                        override_cidade="Bauru",
                        override_estado="São Paulo",
                    )
                    add_if_unique(reg, alerta, unique_token=f"ACQ_{bauru_item['idx']}")

                for bh_item in reconciler.get_unmatched_getnet_belo_horizonte():
                    auth_bh = bh_item["auth"]
                    cv_bh = bh_item["cv"]
                    reg, alerta = build_registro(
                        plataforma="Filiais",
                        data_venda=bh_item["dt_br"] or data_lanc,
                        auth_code=auth_bh,
                        adquirente="GetNet",
                        valor=bh_item["val"],
                        nsu=cv_bh,
                        bandeira=bh_item["bandeira"],
                        cartao=bh_item["card"],
                        parcelas=bh_item["parcelas"],
                        metodo_pgto=bh_item["modalidade"],
                        sap_idx=sap_idx,
                        data_lanc=data_lanc,
                        ref_host2_override=cv_bh,
                        status_transacao=bh_item["status"],
                        force_sap_800921=True,
                        override_nome="FILIAIS BELO HORIZONTE - EC 4374468",
                        override_cidade="Belo Horizonte",
                        override_estado="Minas Gerais",
                    )
                    add_if_unique(reg, alerta, unique_token=f"ACQ_{bh_item['idx']}")

                for teste_item in reconciler.get_unmatched_getnet_teste_16292261():
                    auth_t = teste_item["auth"]
                    cv_t = teste_item["cv"]
                    plat_t = (
                        "PayGo"
                        if teste_item.get("ec") == EC_GETNET_PAYGO
                        else ("Pagar.Me" if teste_item.get("ec") == EC_GETNET_GATEWAY_9529899 else "Filiais")
                    )
                    reg, alerta = build_registro(
                        plataforma=plat_t,
                        data_venda=teste_item["dt_br"] or data_lanc,
                        auth_code=auth_t,
                        adquirente="GetNet",
                        valor=teste_item["val"],
                        nsu=cv_t,
                        bandeira=teste_item["bandeira"],
                        cartao=teste_item["card"],
                        parcelas=teste_item["parcelas"],
                        metodo_pgto=teste_item["modalidade"],
                        sap_idx=sap_idx,
                        data_lanc=data_lanc,
                        ref_host2_override=cv_t,
                        status_transacao=teste_item["status"],
                        force_sap_800921=True,
                        override_nome="TESTE GETNET - TERMINAL 16292261",
                        override_cidade="-",
                        override_estado="-",
                        desc_prefix="TESTE TERMINAL 16292261",
                    )
                    add_if_unique(reg, alerta, unique_token=f"ACQ_{teste_item['idx']}")

                for sobra in reconciler.get_unmatched_acquirer_items():
                    ec_sobra = extract_known_ec(sobra.get("ec", "")) or safe_str(sobra.get("ec", ""))
                    if sobra.get("acq") == "GetNet" and ec_sobra == EC_GETNET_PAYGO:
                        motivo_sobra = "EC 1426773: venda GetNet elegível, mas sem correspondência inequívoca no PayGo pelos critérios operacionais."
                    elif sobra.get("acq") == "GetNet" and ec_sobra == EC_GETNET_GATEWAY_9529899:
                        motivo_sobra = "EC 9529899: venda da rota Pagar.me via GetNet, mas sem correspondência inequívoca por autorização e critérios operacionais."
                    else:
                        motivo_sobra = "Transação elegível da adquirente sem correspondência inequívoca na origem correspondente; revisar autorização, data, valor, parcelas, cartão e bandeira."
                    divergencias_batimento.append({
                        "__id": f"ACQ|{sobra.get('acq', '')}|{sobra.get('idx', '')}",
                        "Origem": f"Extrato {sobra['acq']}" + (f" (EC {sobra['ec']})" if sobra.get("ec") else ""),
                        "Adquirente_CSV": sobra["acq"],
                        "Data_Venda": sobra["dt_br"],
                        "Cod_Autorizacao": sobra["auth"],
                        "NSU": clean_nsu10(sobra.get("cv", "")),
                        "Cartao": sobra["card"],
                        "Bandeira": sobra["brand_norm"],
                        "Valor": round(sobra["val"], 2),
                        "Status": sobra["status"],
                        "Motivo": motivo_sobra,
                    })

                df_novos = pd.DataFrame(registros)
                # O relatório semanal acrescenta somente vendas da semana selecionada.
                df_novos, qtd_fora_periodo = filtrar_registros_periodo(
                    df_novos, periodo_inicio, periodo_fim
                )
                qtd_stone_geradas = 0
                qtd_getnet_geradas = 0
                qtd_pagarme_filiais_geradas = 0
                if not df_novos.empty and "ADQUIRENTE" in df_novos.columns:
                    adquirentes_saida = df_novos["ADQUIRENTE"].map(norm_text)
                    # A origem/plataforma de apoio (PayGo ou Pagar.Me Matriz) não muda
                    # a adquirente oficial do registro. Por isso a conferência é feita
                    # por ADQUIRENTE, e não pela coluna PLATAFORMA.
                    qtd_stone_geradas = int(adquirentes_saida.eq("STONE").sum())
                    qtd_getnet_geradas = int(adquirentes_saida.eq("GETNET").sum())
                    if "PLATAFORMA" in df_novos.columns:
                        qtd_pagarme_filiais_geradas = int((
                            df_novos["PLATAFORMA"].map(norm_text).eq("FILIAIS")
                            & adquirentes_saida.eq("PAGARME")
                        ).sum())
                qtd_fonte_oficial = int(qtd_stone_oficial + qtd_getnet_oficial + qtd_pagarme_filiais_oficial)
                qtd_xlsm_geradas = int(len(df_novos))
                fontes_oficiais_enviadas = bool(f_stone and f_getnet and f_pagarme_filiais)
                completude_por_adquirente = bool(
                    qtd_stone_oficial == qtd_stone_geradas
                    and qtd_getnet_oficial == qtd_getnet_geradas
                    and qtd_pagarme_filiais_oficial == qtd_pagarme_filiais_geradas
                )
                completude_100 = bool(
                    fontes_oficiais_enviadas
                    and qtd_fonte_oficial == qtd_xlsm_geradas
                    and completude_por_adquirente
                )
                divergencias_batimento = filtrar_divergencias_periodo(
                    divergencias_batimento, periodo_inicio, periodo_fim
                )
                if not df_novos.empty:
                    # Toda transação da nova semana permanece em Creditar até a etapa de baixa/conciliação.
                    df_novos["STATUS"] = "Creditar"
                    df_novos["MÊS"] = MESES_PT.get(periodo_inicio.month, "")
                    df_novos["SEMANAS"] = f"Semana {semana_ref}"

                # A completude e as contagens oficiais acima consideram o universo
                # integral reconciliado pelos motores existentes. Na continuação,
                # somente filtramos o que já está no XLSM para não reprocessar vendas.
                df_candidatas_completas = df_novos.copy()
                resumo_incremental = {
                    "qtd_candidatas": int(len(df_candidatas_completas)),
                    "qtd_ja_tratadas": 0,
                    "qtd_ja_pendentes": 0,
                    "qtd_ja_existentes_outros": 0,
                    "qtd_novas": int(len(df_candidatas_completas)),
                    "qtd_ambiguas": 0,
                    "qtd_sem_chave": 0,
                    "qtd_duplicadas_entre_candidatas": 0,
                    "qtd_total_representado": int(len(df_candidatas_completas)),
                    "qtd_linhas_base_periodo": 0,
                    "conflitos_status": 0,
                    "requer_revisao": False,
                    "dias_novas": [],
                }
                df_revisao_incremental = pd.DataFrame()
                if modo_incremental_execucao:
                    try:
                        df_base_incremental = fast_read_excel_xml(
                            f_xlsm.getvalue(), sheet_name="Dados_Adquirentes", sheet_idx=1, header_row=4
                        )
                        resultado_incremental = separar_diferenca_incremental(
                            df_candidatas_completas,
                            df_base_incremental,
                            periodo_inicio,
                            periodo_fim,
                            int(semana_ref),
                        )
                        df_novos = resultado_incremental["df_delta"]
                        resumo_incremental = resultado_incremental["resumo"]
                        df_revisao_incremental = resultado_incremental["df_revisao"]
                        if resumo_incremental.get("requer_revisao"):
                            completude_100 = False
                    except Exception as exc_incremental:
                        st.error(
                            "A continuação incremental foi interrompida por segurança: não foi possível comparar "
                            f"as transações com o XLSM existente. Nenhuma linha foi acrescentada. Detalhe: {exc_incremental}"
                        )
                        st.stop()

                # Recupera correções de ID SAP confirmadas antes de uma eventual
                # interrupção. A assinatura impede reaplicar IDs em outro conjunto de arquivos/período.
                correcoes_ids_salvas = st.session_state.get("montagem_dados_correcoes_ids", {})
                token_entrada_atual_recovery = token_entrada_montagem()
                if isinstance(correcoes_ids_salvas, dict) and correcoes_ids_salvas:
                    if correcoes_ids_salvas.get("input_token") == token_entrada_atual_recovery:
                        lookup_ids_recuperado = build_sap_lookup_by_id(f_sap.getvalue())
                        for idx_salvo, id_salvo in (correcoes_ids_salvas.get("ids", {}) or {}).items():
                            try:
                                idx_df_salvo = int(idx_salvo)
                                id_lookup_salvo = clean_digits(id_salvo).lstrip("0") or "0"
                                info_sap_salvo = lookup_ids_recuperado.get(id_lookup_salvo)
                                if info_sap_salvo and idx_df_salvo in df_novos.index:
                                    sap_id, sap_nome, sap_doc, cidade, estado = info_sap_salvo
                                    df_novos.at[idx_df_salvo, "SAP"] = sap_id
                                    df_novos.at[idx_df_salvo, "NOME CLIENTE"] = sap_nome
                                    if sap_doc:
                                        df_novos.at[idx_df_salvo, "CPF/CNPJ"] = sap_doc
                                    df_novos.at[idx_df_salvo, "OBSERVAÇÃO LOCAL"] = cidade
                                    df_novos.at[idx_df_salvo, "ESTADO"] = estado
                                    descricao_salva = safe_str(df_novos.at[idx_df_salvo, "DESCRIÇÃO"])
                                    partes_salvas = [
                                        parte.strip() for parte in descricao_salva.split(" — ")
                                        if parte.strip() and "NAO LOCALIZADO BASE SAP" not in norm_text(parte)
                                    ]
                                    df_novos.at[idx_df_salvo, "DESCRIÇÃO"] = " — ".join(partes_salvas) if partes_salvas else "-"
                            except Exception:
                                continue
                    else:
                        st.session_state.pop("montagem_dados_correcoes_ids", None)
                        salvar_estado_interativo(["montagem_dados_correcoes_ids"])

                if qtd_fora_periodo:
                    st.info(
                        f"{qtd_fora_periodo} linha(s) fora do período semanal selecionado foram deixadas fora da nova inclusão. "
                        "Os registros já existentes na planilha base foram preservados."
                    )
                # Inclui também os 800921 definidos por regras especiais (filiais/terminal de teste).
                alertas_800921 = gerar_alertas_id_800921(df_novos)
                xlsm_out = update_xlsm_dados_adquirentes(
                    f_xlsm.getvalue(), df_novos=df_novos, ocultar_outras_abas=True
                )
                # Verifica o XLSM completo, inclusive linhas de semanas anteriores,
                # para que IDs antigos 4/5/6/7 convertidos em 800921 também acionem alerta.
                df_alertas_sap_planilha = listar_linhas_sap_800921_xlsm(
                    xlsm_out, periodo_inicio=periodo_inicio, periodo_fim=periodo_fim
                )

                qtd_conf = int((df_novos["STATUS TRANSACAO"] == "Confirmada").sum()) if not df_novos.empty else 0
                qtd_canc = int((df_novos["STATUS TRANSACAO"] == "Cancelada").sum()) if not df_novos.empty else 0
                val_conf = float(df_novos.loc[df_novos["STATUS TRANSACAO"] == "Confirmada", "VALOR"].sum()) if not df_novos.empty else 0.0
                val_canc = float(df_novos.loc[df_novos["STATUS TRANSACAO"] == "Cancelada", "VALOR"].sum()) if not df_novos.empty else 0.0

                st.session_state["montagem_dados_ultimo_resultado"] = {
                    "xlsm_out": xlsm_out,
                    "df_novos": df_novos.copy(),
                    "alertas_800921": list(alertas_800921),
                    "df_alertas_sap_planilha": df_alertas_sap_planilha.copy(),
                    "divergencias_batimento": list(divergencias_batimento),
                    "avisos_status_pagarme": list(avisos_status_pagarme),
                    "qtd_conf": qtd_conf,
                    "qtd_canc": qtd_canc,
                    "val_conf": val_conf,
                    "val_canc": val_canc,
                    "qtd_stone_oficial": int(qtd_stone_oficial),
                    "qtd_stone_geradas": int(qtd_stone_geradas),
                    "qtd_getnet_oficial": int(qtd_getnet_oficial),
                    "qtd_getnet_geradas": int(qtd_getnet_geradas),
                    "qtd_pagarme_filiais_oficial": int(qtd_pagarme_filiais_oficial),
                    "qtd_pagarme_filiais_geradas": int(qtd_pagarme_filiais_geradas),
                    "completude_por_adquirente": bool(completude_por_adquirente),
                    "qtd_fonte_oficial": int(qtd_fonte_oficial),
                    "qtd_xlsm_geradas": int(qtd_xlsm_geradas),
                    "fontes_oficiais_enviadas": bool(fontes_oficiais_enviadas),
                    "completude_100": bool(completude_100),
                    "modo_incremental": bool(modo_incremental_execucao),
                    "resumo_incremental": dict(resumo_incremental),
                    "df_revisao_incremental": df_revisao_incremental.copy(),
                    "qtd_base_tratadas": int(resumo_base_montagem.get("qtd_tratadas", 0)) if modo_incremental_execucao else 0,
                    "qtd_base_pendentes": int(resumo_base_montagem.get("qtd_pendentes", 0)) if modo_incremental_execucao else 0,
                    "input_token": token_entrada_montagem(),
                    "run_token": token_entrada_montagem(),
                    "periodo_inicio": periodo_inicio.isoformat(),
                    "periodo_fim": periodo_fim.isoformat(),
                    "semana_ref": int(semana_ref),
                }
                salvar_artefato(
                    "montar_dados", "montagem_relatorio_xlsm",
                    f"Relatorio_Semanal_{periodo_inicio:%Y_%m}_Semana_{semana_ref}.xlsm",
                    xlsm_out, "application/vnd.ms-excel.sheet.macroEnabled.12",
                )

    # Resultado fica salvo na sessão para que decisões por linha permaneçam
    # disponíveis depois de cada clique no painel de tratamento.
    resultado_montagem = st.session_state.get("montagem_dados_ultimo_resultado")
    if resultado_montagem:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Confirmadas / Aprovadas", f"{resultado_montagem['qtd_conf']}")
        m2.metric("Canceladas (Estornos)", f"{resultado_montagem['qtd_canc']}", delta=f"R$ {resultado_montagem['val_canc']:,.2f}" if resultado_montagem['qtd_canc'] else None, delta_color="off")
        m3.metric("Valor Bruto (Aprovadas)", f"R$ {resultado_montagem['val_conf']:,.2f}")
        df_alertas_metric = resultado_montagem.get("df_alertas_sap_planilha", pd.DataFrame())
        qtd_alertas_planilha = max(
            len(df_alertas_metric) if df_alertas_metric is not None else 0,
            len(resultado_montagem.get("alertas_800921", [])),
        )
        m4.metric("Alertas ID 800921", f"{qtd_alertas_planilha}")

        if resultado_montagem.get("modo_incremental"):
            resumo_inc_ui = resultado_montagem.get("resumo_incremental", {})
            st.markdown("#### Resultado da continuação incremental")
            i1, i2, i3, i4 = st.columns(4)
            i1.metric("Já tratados no XLSM", int(resultado_montagem.get("qtd_base_tratadas", 0)))
            i2.metric("Candidatas já tratadas", int(resumo_inc_ui.get("qtd_ja_tratadas", 0)))
            i3.metric("Novas linhas para adicionar", int(resumo_inc_ui.get("qtd_novas", 0)))
            i4.metric("Já existentes / pendentes", int(resumo_inc_ui.get("qtd_ja_pendentes", 0)))
            st.caption(
                f"{resumo_inc_ui.get('qtd_candidatas', 0)} venda(s) reconciliada(s) pelos motores; "
                f"{resumo_inc_ui.get('qtd_ambiguas', 0)} correspondência(s) ambígua(s), "
                f"{resumo_inc_ui.get('qtd_sem_chave', 0)} linha(s) sem chave completa e "
                f"{resumo_inc_ui.get('qtd_ja_existentes_outros', 0)} registro(s) existentes com outro status."
            )
            if resumo_inc_ui.get("dias_novas"):
                st.markdown("**Distribuição das novas vendas por data**")
                st.dataframe(pd.DataFrame(resumo_inc_ui["dias_novas"]), use_container_width=True, hide_index=True)
            elif int(resumo_inc_ui.get("qtd_novas", 0)) == 0:
                st.success("Nenhuma nova venda precisa ser acrescentada. As transações identificadas já constam no XLSM.")
            df_revisao_inc_ui = resultado_montagem.get("df_revisao_incremental", pd.DataFrame())
            if df_revisao_inc_ui is not None and not df_revisao_inc_ui.empty:
                st.warning("Há transações que exigem revisão antes de considerar a continuação completa. Elas não foram duplicadas no XLSM.")
                st.dataframe(df_revisao_inc_ui, use_container_width=True, hide_index=True)
            if resumo_inc_ui.get("qtd_novas", 0) > 0:
                st.success(
                    f"Continuação concluída: {resumo_inc_ui.get('qtd_novas', 0)} nova(s) linha(s) serão acrescentadas. "
                    "As linhas e os status já existentes no XLSM foram preservados."
                )

        st.markdown("#### Conferência de completude dos relatórios oficiais")
        coluna_incluidas_label = (
            "Identificadas pelo cruzamento (universo)"
            if resultado_montagem.get("modo_incremental") else "Incluídas no XLSM"
        )
        df_completude = pd.DataFrame([
            {
                "Relatório oficial": "Stone",
                "Vendas elegíveis": resultado_montagem.get("qtd_stone_oficial", 0),
                coluna_incluidas_label: resultado_montagem.get("qtd_stone_geradas", 0),
                "Diferença": resultado_montagem.get("qtd_stone_oficial", 0) - resultado_montagem.get("qtd_stone_geradas", 0),
            },
            {
                "Relatório oficial": "GetNet",
                "Vendas elegíveis": resultado_montagem.get("qtd_getnet_oficial", 0),
                coluna_incluidas_label: resultado_montagem.get("qtd_getnet_geradas", 0),
                "Diferença": resultado_montagem.get("qtd_getnet_oficial", 0) - resultado_montagem.get("qtd_getnet_geradas", 0),
            },
            {
                "Relatório oficial": "Pagar.me Filiais",
                "Vendas elegíveis": resultado_montagem.get("qtd_pagarme_filiais_oficial", 0),
                coluna_incluidas_label: resultado_montagem.get("qtd_pagarme_filiais_geradas", 0),
                "Diferença": resultado_montagem.get("qtd_pagarme_filiais_oficial", 0) - resultado_montagem.get("qtd_pagarme_filiais_geradas", 0),
            },
        ])
        st.dataframe(df_completude, use_container_width=True, hide_index=True)
        qtd_fonte_oficial_ui = int(resultado_montagem.get("qtd_fonte_oficial", 0))
        qtd_xlsm_geradas_ui = int(resultado_montagem.get("qtd_xlsm_geradas", 0))
        if not resultado_montagem.get("fontes_oficiais_enviadas", False):
            st.error("Para fechar o Relatório Semanal, envie os três relatórios oficiais: Stone, GetNet e Pagar.me Filiais. Os arquivos de apoio não substituem essas fontes.")
        elif not resultado_montagem.get("completude_100", False):
            st.error(
                f"Fechamento não aprovado: os relatórios oficiais indicam {qtd_fonte_oficial_ui} venda(s), "
                f"mas o XLSM contém {qtd_xlsm_geradas_ui}. Diferença: {qtd_fonte_oficial_ui - qtd_xlsm_geradas_ui}. "
                "Confira também a coluna Diferença por adquirente; zero divergências de cruzamento não comprova completude."
            )
        else:
            st.success(
                "Fechamento 100%: "
                f"Stone {resultado_montagem.get('qtd_stone_geradas', 0)}/ {resultado_montagem.get('qtd_stone_oficial', 0)}; "
                f"GetNet {resultado_montagem.get('qtd_getnet_geradas', 0)}/ {resultado_montagem.get('qtd_getnet_oficial', 0)}; "
                f"Pagar.me Filiais {resultado_montagem.get('qtd_pagarme_filiais_geradas', 0)}/ {resultado_montagem.get('qtd_pagarme_filiais_oficial', 0)}. "
                f"Total: {qtd_xlsm_geradas_ui} vendas no XLSM."
            )

        avisos_cancelamento = resultado_montagem.get("avisos_status_pagarme", [])
        if avisos_cancelamento:
            st.warning(
                f"⚠️ {len(avisos_cancelamento)} transação(ões) da Pagar.me foram identificadas com status Cancelada. "
                "Elas foram vinculadas pelos dados da venda, mas precisam de conferência antes da baixa."
            )
            st.dataframe(
                pd.DataFrame(avisos_cancelamento),
                use_container_width=True,
                hide_index=True,
            )

        df_div_montagem = pd.DataFrame(resultado_montagem["divergencias_batimento"])
        if not df_div_montagem.empty:
            st.warning(f"🔎 {len(df_div_montagem)} divergência(s) após as tentativas de batimento:")
            df_div_pendentes = renderizar_painel_tratamento(
                df_div_montagem,
                chave_pagina="montar_dados",
                campos_corrigiveis=lambda row: (
                    (["Autorização adquirente", "NSU adquirente", "Cartão adquirente", "Data adquirente", "Bandeira adquirente", "Parcelas adquirente", "Valor PayGo"]
                     if row.get("__id_adq") else
                     ["Cartão PayGo", "Data PayGo", "Valor PayGo", "Bandeira PayGo", "Parcelas PayGo"])
                    if str(row.get("__id", "")).startswith("PAYGO|") else
                    ((["Autorização adquirente", "NSU adquirente", "Cartão adquirente", "Data adquirente", "Bandeira adquirente", "Parcelas adquirente", "Valor Pagar.me"]
                      if row.get("__id_adq") else
                      ["Autorização Pagar.me", "Data Pagar.me", "Valor Pagar.me", "Bandeira Pagar.me", "Parcelas Pagar.me"])
                     if str(row.get("__id", "")).startswith("PAGARME|") else
                     (["Autorização adquirente", "NSU adquirente", "Cartão adquirente", "Data adquirente", "Valor adquirente", "Bandeira adquirente", "Parcelas adquirente"]
                      if str(row.get("__id", "")).startswith("ACQ|") else []))
                ),
                colunas_resumo=["Origem", "Cod_Autorizacao", "NSU", "Motivo"],
            )
            df_div_exibir = df_div_pendentes.drop(columns=[c for c in df_div_pendentes.columns if c.startswith("__")], errors="ignore")
            if df_div_exibir.empty:
                st.success("Todas as divergências desta execução foram justificadas e retiradas da fila de análise.")
                st.caption("A justificativa fica registrada, mas não substitui a conciliação 100% exigida para liberar a próxima página.")
            st.dataframe(df_div_exibir, use_container_width=True)
        else:
            st.success("Nenhuma divergência entre os arquivos de adquirentes foi identificada.")

        df_novos_resultado = resultado_montagem.get("df_novos", pd.DataFrame()).copy()
        alertas_atuais = gerar_alertas_id_800921(df_novos_resultado)
        resultado_montagem["alertas_800921"] = alertas_atuais
        qtd_ids_pendentes = len(alertas_atuais)

        if alertas_atuais:
            st.warning(
                f"⚠️ {qtd_ids_pendentes} transação(ões) ainda estão com ID SAP **800921**. "
                "Informe o ID correto da Base ID SAP na própria linha e clique em Reprocessar."
            )
            linhas_editor = []
            indices_editor = []
            for alerta in alertas_atuais:
                idx_df = alerta["__row_idx"]
                linha = df_novos_resultado.loc[idx_df]
                linhas_editor.append({
                    "Plataforma": alerta["Plataforma"],
                    "Adquirente": alerta["Adquirente"],
                    "Autorização": alerta["Cod_Autorizacao"],
                    "NSU": alerta["NSU"],
                    "Cliente / Extrato": alerta["Cliente_Extrato"],
                    "Valor": alerta["Valor"],
                    "ID_Atribuido": 800921,
                    "Motivo": alerta.get("Motivo", ""),
                    "ID SAP Correto": "",
                })
                indices_editor.append(idx_df)
            df_editor_ids = pd.DataFrame(linhas_editor, index=indices_editor)
            df_editor_ids = st.data_editor(
                df_editor_ids,
                use_container_width=True,
                hide_index=True,
                num_rows="fixed",
                disabled=["Plataforma", "Adquirente", "Autorização", "NSU", "Cliente / Extrato", "Valor", "ID_Atribuido", "Motivo"],
                column_config={
                    "ID SAP Correto": st.column_config.TextColumn(
                        "ID SAP Correto",
                        help="Digite o código Cliente da Base ID SAP. Ao reprocessar, o SAP, nome, documento e dados cadastrais serão gravados automaticamente no novo XLSM.",
                        max_chars=20,
                    )
                },
                key=f"montagem_editor_ids_800921_{resultado_montagem.get('run_token', 'execucao')}",
            )

            if st.button("Aplicar IDs e reprocessar XLSM", type="primary", key="montagem_reprocessar_ids_800921"):
                sap_bytes = st.session_state.get("montagem_base_sap_bytes")
                xlsm_base_bytes = st.session_state.get("montagem_base_xlsm_bytes")
                if not sap_bytes or not xlsm_base_bytes:
                    st.error("As bases XLSM e Base ID SAP não estão disponíveis nesta sessão. Recarregue os dois arquivos e processe novamente.")
                else:
                    lookup_ids = build_sap_lookup_by_id(sap_bytes)
                    correcoes_ids = {}
                    correcoes_ids_digitadas = {}
                    ids_invalidos = []
                    for idx_df, linha_editada in df_editor_ids.iterrows():
                        id_digitado = clean_digits(linha_editada.get("ID SAP Correto", ""))
                        if not id_digitado:
                            continue
                        # A Base ID SAP é indexada como número; remove zeros à esquerda
                        # para aceitar a digitação com ou sem formatação visual.
                        id_lookup = id_digitado.lstrip("0") or "0"
                        if id_lookup == "800921" or id_lookup not in lookup_ids:
                            ids_invalidos.append(id_digitado)
                            continue
                        correcoes_ids[int(idx_df)] = lookup_ids[id_lookup]
                        correcoes_ids_digitadas[str(int(idx_df))] = id_digitado

                    if ids_invalidos:
                        st.error(
                            "Os IDs informados não foram encontrados na Base ID SAP ou são o próprio 800921: "
                            + ", ".join(ids_invalidos)
                        )
                    elif not correcoes_ids:
                        st.error("Informe ao menos um ID SAP correto para reprocessar.")
                    else:
                        # Checkpoint das correções informadas. Se o computador desligar
                        # durante a reconstrução do XLSM, os IDs serão reaplicados após retomar.
                        st.session_state["montagem_dados_correcoes_ids"] = {
                            "input_token": token_entrada_montagem(),
                            "ids": correcoes_ids_digitadas,
                        }
                        salvar_estado_interativo(["montagem_dados_correcoes_ids"])
                        df_atualizado = df_novos_resultado.copy()
                        for idx_df, info_sap in correcoes_ids.items():
                            sap_id, sap_nome, sap_doc, cidade, estado = info_sap
                            df_atualizado.at[idx_df, "SAP"] = sap_id
                            df_atualizado.at[idx_df, "NOME CLIENTE"] = sap_nome
                            if sap_doc:
                                df_atualizado.at[idx_df, "CPF/CNPJ"] = sap_doc
                            df_atualizado.at[idx_df, "OBSERVAÇÃO LOCAL"] = cidade
                            df_atualizado.at[idx_df, "ESTADO"] = estado
                            descricao_atual = safe_str(df_atualizado.at[idx_df, "DESCRIÇÃO"])
                            partes_descricao = [
                                parte.strip() for parte in descricao_atual.split(" — ")
                                if parte.strip() and "NAO LOCALIZADO BASE SAP" not in norm_text(parte)
                            ]
                            df_atualizado.at[idx_df, "DESCRIÇÃO"] = " — ".join(partes_descricao) if partes_descricao else "-"

                        novo_xlsm = update_xlsm_dados_adquirentes(
                            xlsm_base_bytes, df_novos=df_atualizado, ocultar_outras_abas=True
                        )
                        resultado_montagem["df_novos"] = df_atualizado
                        resultado_montagem["xlsm_out"] = novo_xlsm
                        resultado_montagem["alertas_800921"] = gerar_alertas_id_800921(df_atualizado)
                        resultado_montagem["df_alertas_sap_planilha"] = listar_linhas_sap_800921_xlsm(
                            novo_xlsm,
                            periodo_inicio=datetime.date.fromisoformat(resultado_montagem.get("periodo_inicio", periodo_inicio.isoformat())),
                            periodo_fim=datetime.date.fromisoformat(resultado_montagem.get("periodo_fim", periodo_fim.isoformat())),
                        )
                        resultado_montagem["run_token"] = gerar_token_execucao(
                            resultado_montagem.get("run_token", ""),
                            sorted((idx, info[0]) for idx, info in correcoes_ids.items()),
                        )
                        resultado_montagem["qtd_conf"] = int((df_atualizado["STATUS TRANSACAO"] == "Confirmada").sum()) if not df_atualizado.empty else 0
                        resultado_montagem["qtd_canc"] = int((df_atualizado["STATUS TRANSACAO"] == "Cancelada").sum()) if not df_atualizado.empty else 0
                        resultado_montagem["val_conf"] = float(df_atualizado.loc[df_atualizado["STATUS TRANSACAO"] == "Confirmada", "VALOR"].sum()) if not df_atualizado.empty else 0.0
                        resultado_montagem["val_canc"] = float(df_atualizado.loc[df_atualizado["STATUS TRANSACAO"] == "Cancelada", "VALOR"].sum()) if not df_atualizado.empty else 0.0
                        st.session_state["montagem_dados_ultimo_resultado"] = resultado_montagem
                        salvar_artefato(
                            "montar_dados", "montagem_relatorio_xlsm",
                            f"Relatorio_Semanal_{resultado_montagem.get('periodo_inicio', '')}_corrigido.xlsm",
                            novo_xlsm, "application/vnd.ms-excel.sheet.macroEnabled.12",
                        )
                        st.success("IDs SAP validados na Base ID SAP, aplicados às linhas correspondentes e gravados no XLSM reprocessado. Confira se ainda existe algum registro com 800921.")
                        st.rerun()

            if len(gerar_alertas_id_800921(resultado_montagem.get("df_novos", pd.DataFrame()))) > 0:
                st.caption("Repita o preenchimento e o reprocessamento quantas vezes forem necessárias até zerar os IDs 800921.")
        else:
            df_alertas_sap_planilha = resultado_montagem.get("df_alertas_sap_planilha", pd.DataFrame())
            if df_alertas_sap_planilha is not None and not df_alertas_sap_planilha.empty:
                st.warning(
                    f"O XLSM contém {len(df_alertas_sap_planilha)} registro(s) com SAP 800921 no período. "
                    "Isso inclui linhas anteriores que foram normalizadas de IDs com prefixos não permitidos. "
                    "Confira a Base ID SAP antes de liberar a próxima etapa."
                )
            else:
                st.success("Todos os registros possuem ID SAP definido. Nenhuma linha permanece com 800921.")

        df_alertas_sap_planilha = resultado_montagem.get("df_alertas_sap_planilha", pd.DataFrame())
        if df_alertas_sap_planilha is not None and not df_alertas_sap_planilha.empty:
            st.markdown("#### Registros do XLSM que exigem revisão do ID SAP")
            st.dataframe(df_alertas_sap_planilha, use_container_width=True, hide_index=True)

        token_entrada_atual = token_entrada_montagem()
        arquivos_atuais_processados = bool(
            token_entrada_atual
            and resultado_montagem.get("input_token")
            and token_entrada_atual == resultado_montagem.get("input_token")
        )

        df_novos_final = resultado_montagem.get("df_novos", pd.DataFrame())
        df_alertas_sap_planilha_final = resultado_montagem.get("df_alertas_sap_planilha", pd.DataFrame())
        if df_alertas_sap_planilha_final is None or df_alertas_sap_planilha_final.empty:
            df_alertas_sap_planilha_final = listar_linhas_sap_800921_xlsm(
                resultado_montagem.get("xlsm_out", b""),
                periodo_inicio=datetime.date.fromisoformat(resultado_montagem.get("periodo_inicio", periodo_inicio.isoformat())),
                periodo_fim=datetime.date.fromisoformat(resultado_montagem.get("periodo_fim", periodo_fim.isoformat())),
            )
        qtd_ids_800921_final = max(
            len(df_alertas_sap_planilha_final) if df_alertas_sap_planilha_final is not None else 0,
            len(gerar_alertas_id_800921(df_novos_final)),
        )
        # Para liberar a etapa seguinte, não basta justificar: a execução original
        # precisa ter zero divergências e zero IDs provisórios 800921.
        qtd_divergencias_abertas = len(resultado_montagem.get("divergencias_batimento", []))
        resumo_incremental_final = resultado_montagem.get("resumo_incremental", {}) or {}
        total_periodo_no_xlsm_final = int(resumo_incremental_final.get("qtd_linhas_base_periodo", 0))
        possui_linhas_validas_no_periodo = bool(
            not df_novos_final.empty
            or (resultado_montagem.get("modo_incremental") and total_periodo_no_xlsm_final > 0)
        )
        montagem_100 = (
            bool(resultado_montagem.get("run_token"))
            and arquivos_atuais_processados
            and possui_linhas_validas_no_periodo
            and not bool(resumo_incremental_final.get("requer_revisao"))
            and qtd_ids_800921_final == 0
            and qtd_divergencias_abertas == 0
            and bool(resultado_montagem.get("completude_100", False))
        )
        resultado_montagem["montagem_100"] = bool(montagem_100)
        periodo_inicio_hist = datetime.date.fromisoformat(resultado_montagem.get("periodo_inicio", periodo_inicio.isoformat()))
        periodo_fim_hist = datetime.date.fromisoformat(resultado_montagem.get("periodo_fim", periodo_fim.isoformat()))
        semana_hist = int(resultado_montagem.get("semana_ref", semana_ref))
        resumo_hist = resumir_status_relatorio_periodo(
            resultado_montagem["xlsm_out"], periodo_inicio_hist, periodo_fim_hist
        )
        resultado_montagem["resumo_historico"] = resumo_hist
        token_status_historico = st.session_state.get("montagem_historico_ultimo_status", {})
        if token_status_historico.get("run_token") == resultado_montagem.get("run_token"):
            if token_status_historico.get("ok"):
                st.success(token_status_historico.get("mensagem", "Relatório registrado no histórico."))
            elif token_status_historico.get("mensagem"):
                st.warning("O XLSM pode ser baixado, mas não foi registrado no histórico: " + token_status_historico["mensagem"])

        nome_relatorio_semana = (
            f"Relatorio_Semanal_{periodo_inicio_hist.year}_{periodo_inicio_hist.month:02d}_"
            f"Semana_{semana_hist}_{periodo_inicio_hist:%d-%m}_a_{periodo_fim_hist:%d-%m}.xlsm"
        )
        st.download_button(
            label="⬇️ Baixar Relatório Semanal (.XLSM)",
            data=resultado_montagem["xlsm_out"],
            file_name=nome_relatorio_semana,
            mime="application/vnd.ms-excel.sheet.macroEnabled.12",
            key="montagem_dados_download_xlsm",
            disabled=not arquivos_atuais_processados,
            on_click=callback_registrar_historico_montagem,
            args=(
                resultado_montagem.get("run_token", ""),
                periodo_inicio_hist.isoformat(),
                periodo_fim_hist.isoformat(),
                semana_hist,
                resumo_hist,
            ),
        )
        if not arquivos_atuais_processados:
            st.warning("Os arquivos carregados foram alterados ou ainda não foram processados nesta execução. Clique em ‘Processar Bases e Gerar .XLSM’ novamente para validar os arquivos atuais.")
        _token_etapa_montagem = str(resultado_montagem.get("run_token") or "")
        if st.session_state.get("montagem_etapa_registrada_token") != _token_etapa_montagem:
            registrar_etapa(
                "montar_dados",
                montagem_100,
                detalhe=(
                (
                    f"Continuação incremental concluída: {resumo_incremental_final.get('qtd_novas', 0)} nova(s) venda(s) adicionada(s); "
                    f"{resultado_montagem.get('qtd_base_tratadas', 0)} venda(s) tratada(s) preservadas no XLSM."
                ) if montagem_100 and resultado_montagem.get("modo_incremental") else
                "Montagem concluída sem IDs 800921 nem divergências pendentes."
                if montagem_100 else
                f"Pendente: {qtd_ids_800921_final} ID(s) 800921 e {qtd_divergencias_abertas} divergência(s) identificada(s) na execução."
            ),
                token=resultado_montagem.get("run_token"),
                periodo=(periodo_inicio_hist, periodo_fim_hist),
            )
            st.session_state["montagem_etapa_registrada_token"] = _token_etapa_montagem
        if montagem_100 and resultado_montagem.get("xlsm_out"):
            _token_snapshot = str(resultado_montagem.get("run_token") or "")
            if st.session_state.get("montagem_central_snapshot_token") != _token_snapshot:
                try:
                    from historico_central import sincronizar_snapshot_xlsm
                    sincronizar_snapshot_xlsm(
                        xlsm_bytes=resultado_montagem["xlsm_out"],
                        data_inicio=periodo_inicio_hist, data_fim=periodo_fim_hist,
                        run_token=_token_snapshot,
                        usuario=str(st.session_state.get("usuario_logado", "")),
                        nome_arquivo=nome_relatorio_semana,
                        etapa="montar_dados", evento="montagem_concluida_snapshot",
                    )
                    st.session_state["montagem_central_snapshot_token"] = _token_snapshot
                except Exception as exc_historico:
                    st.session_state["montagem_central_snapshot_erro"] = str(exc_historico)
        if montagem_100:
            if resultado_montagem.get("modo_incremental"):
                st.success(
                    "✅ Continuação da Semana "
                    f"{semana_hist} concluída. O XLSM preserva {resumo_hist.get('quantidade_registros', 0)} registro(s) no período, "
                    f"incluindo {resultado_montagem.get('qtd_base_tratadas', 0)} venda(s) já tratada(s) e "
                    f"{resumo_incremental_final.get('qtd_novas', 0)} nova(s) linha(s) acrescentada(s). Validação Equals está liberada."
                )
            else:
                st.success("✅ Etapa 1 concluída. Validação Equals está liberada no menu.")
        if not montagem_100:
            st.warning("A montagem desta semana permanece pendente até zerar os IDs 800921 e reprocessar com zero divergências. As demais páginas continuam disponíveis para consulta.")

    if not st.session_state.get("montagem_dados_ultimo_resultado"):
        try:
            artefato_recuperado = recuperar_artefato("montagem_relatorio_xlsm")
        except Exception:
            artefato_recuperado = None
        if artefato_recuperado:
            nome_recuperado, bytes_recuperados = artefato_recuperado
            st.info("Relatório consolidado recuperado da execução anterior. Você pode baixá-lo sem refazer a montagem.")
            st.download_button(
                "Baixar Relatório Semanal recuperado (.XLSM)",
                data=bytes_recuperados,
                file_name=nome_recuperado,
                mime="application/vnd.ms-excel.sheet.macroEnabled.12",
                key="montagem_relatorio_recuperado_download",
            )

    renderizar_historico_relatorios()
    renderizar_rodape_sin("S.I.N. Implant System • Contas a Receber • Montagem Relatório Semanal")


def pagina_validacao_baixa_automatica():
    exigir_etapa("validacao_baixa_automatica")
    render_sin_header(
        titulo="Validação de Baixa Automática (FBL5N)",
        subtitulo="Conferência das vendas do Relatório Semanal com as baixas efetivadas no SAP pela rotina ZFI_CONCILIADORA_V2.",
    )
    renderizar_aviso_recuperacao()

    renderizar_resumo_operacional(
        "O Relatório Semanal Consolidado é recuperado automaticamente da Montagem e corresponde ao mesmo XLSM utilizado como base na Validação Equals. Carregue a exportação SAP FBL5N do mesmo período. A baixa só é confirmada quando autorização, data, bandeira, quantidade de parcelas e soma total da venda coincidem exatamente. Não existe tolerância: qualquer diferença, inclusive R$ 0,01, mantém a venda fora da Baixa Automática. Vendas sem baixa no SAP permanecem como Creditar para a etapa FB75."
    )

    url_sharepoint_instrucoes = (
        "https://sinimplante.sharepoint.com/:f:/s/Financeiro/"
        "IgBRH_bG5HNCTpDOqP-8ArPcAVexpJa-UjxOi9iDqtm9jWA?e=8mWby2"
    )
    instrucoes_fbl5n = """S.I.N. PORTAL CAR — INSTRUÇÕES DE USO
PÁGINA: VALIDAÇÃO DE BAIXA AUTOMÁTICA (FBL5N)

OBJETIVO
Conferir as baixas alocadas no SAP pela rotina interna ZFI_CONCILIADORA_V2 contra o Relatório Semanal Consolidado gerado na página Montar Dados Adquirentes.

MODO AUTOMÁTICO — PADRÃO
1. Conclua a página Montar Dados Adquirentes e a etapa Validação Equals.
2. O Relatório Semanal Consolidado utilizado nesta página é recuperado automaticamente da Montagem. Não é necessário carregá-lo novamente.
3. Carregue apenas a exportação SAP FBL5N do mesmo período, contemplando as contas/bandeiras 123321 (Master), 123324 (Visa), 123326 (Elo) e 123323 (Amex), quando aplicáveis.
4. Confira o período da validação e clique em “Validar FBL5N e Atualizar .XLSM”.
5. Analise os indicadores e a tabela interativa, que permite filtrar por adquirente, bandeira e parcelas e comparar os valores do XLSM e da FBL5N.
6. Havendo divergências, corrija a informação na origem e use “Reprocessar validação com os mesmos arquivos”. Se o arquivo FBL5N tiver sido atualizado, use “Limpar tudo desta página” para carregá-lo novamente.
7. Baixe o XLSM atualizado após a validação.

MODO MANUAL — LIMPAR TUDO
1. Clique em “Limpar tudo desta página” para limpar somente os arquivos, filtros, resultados e decisões desta página e habilitar o upload manual do Relatório Semanal Consolidado e da FBL5N.
2. O XLSM manual deve ser exatamente o arquivo aprovado na página Montar Dados Adquirentes.
3. Para voltar ao fluxo automático, clique em “Reutilizar XLSM da Montagem”.

REGRAS OBRIGATÓRIAS DE CONCILIAÇÃO
• Somente linhas com STATUS = Creditar são elegíveis para receber Baixa Automática.
• Os demais STATUS são preservados, sem alteração.
• Autorização, data, bandeira, quantidade de parcelas e soma total da venda devem corresponder.
• O total da venda deve ser idêntico até o centavo. Não existe tolerância: uma diferença de R$ 0,01 reprova a correspondência.
• Cada grupo FBL5N só pode ser utilizado uma vez. Todos os grupos FBL5N precisam ter correspondência completa e não pode haver divergências para liberar a etapa FB75.
• Vendas sem baixa localizada na FBL5N permanecem como Creditar para o lançamento manual na FB75.
"""
    col_instrucao, col_sharepoint = st.columns(2, gap="small")
    with col_instrucao:
        st.download_button(
            "📘 Baixar instruções",
            data=instrucoes_fbl5n.encode("utf-8-sig"),
            file_name="Instrucoes_Validacao_Baixa_Automatica_FBL5N.txt",
            mime="text/plain; charset=utf-8",
            help="Baixe o passo a passo atualizado da Validação de Baixa Automática (FBL5N).",
            use_container_width=True,
            key="download_instrucoes_validacao_baixa_fbl5n",
        )
    with col_sharepoint:
        st.link_button(
            "📂 Abrir pasta de instruções no SharePoint",
            url=url_sharepoint_instrucoes,
            use_container_width=True,
        )

    # Limpeza isolada desta página. O relatório da Montagem e o resultado da Equals
    # não são apagados; a limpeza apenas muda para o modo de upload manual nesta etapa.
    contexto_modo_baixa = contexto_execucao()
    if "validacao_baixa_auto_manual_mode" not in st.session_state:
        st.session_state["validacao_baixa_auto_manual_mode"] = bool(
            contexto_modo_baixa.get("validacao_baixa_auto_manual_mode", False)
        )
    if "validacao_baixa_auto_upload_generation" not in st.session_state:
        st.session_state["validacao_baixa_auto_upload_generation"] = int(
            contexto_modo_baixa.get("validacao_baixa_auto_upload_generation", 0) or 0
        )
    manual_mode = bool(st.session_state.get("validacao_baixa_auto_manual_mode", False))
    upload_generation = int(st.session_state.get("validacao_baixa_auto_upload_generation", 0) or 0)
    id_execucao_upload = safe_str(st.session_state.get("sin_recuperacao_execucao_id", "")) or "local"
    namespace_upload = hashlib.sha256(id_execucao_upload.encode("utf-8")).hexdigest()[:10]
    chave_upload_atual = f"{namespace_upload}_{upload_generation}"
    acao_col, _ = st.columns([1.5, 4.5])
    with acao_col:
        if not manual_mode:
            if st.button("🧹 Limpar tudo desta página", key="validacao_baixa_auto_limpar_tudo", use_container_width=True):
                st.session_state["validacao_baixa_auto_manual_mode"] = True
                st.session_state["validacao_baixa_auto_upload_generation"] = upload_generation + 1
                for chave in (
                    "validacao_baixa_auto_ultimo_resultado",
                    "validacao_baixa_auto_upload_signature",
                    "validacao_baixa_auto_period_signature",
                    "validacao_baixa_automatica_overrides",
                    "validacao_baixa_automatica_decisoes",
                    "validacao_baixa_automatica_force_reprocess",
                    "validacao_baixa_auto_reprocess_liberar",
                ):
                    st.session_state.pop(chave, None)
                for chave in list(st.session_state.keys()):
                    if str(chave).startswith((
                        "baixa_auto_data_ini_",
                        "baixa_auto_data_fim_",
                        "baixa_auto_filtro_adq_",
                        "baixa_auto_filtro_band_",
                        "baixa_auto_filtro_parc_",
                    )):
                        st.session_state.pop(chave, None)
                try:
                    salvar_contexto_execucao({
                        "periodos_validacao_baixa": {},
                        "validacao_baixa_auto_manual_mode": True,
                        "validacao_baixa_auto_upload_generation": upload_generation + 1,
                        "validacao_baixa_auto_upload_signature": "",
                    })
                except Exception:
                    pass
                invalidar_fluxo_desde("validacao_baixa_automatica")
                st.rerun()
        else:
            if st.button("↩ Reutilizar XLSM da Montagem", key="validacao_baixa_auto_reutilizar_montagem", use_container_width=True):
                st.session_state["validacao_baixa_auto_manual_mode"] = False
                # Mantém a geração atual para preservar o FBL5N selecionado ao voltar
                # ao carregamento automático do XLSM da Montagem.
                salvar_contexto_execucao({
                    "validacao_baixa_auto_manual_mode": False,
                    "validacao_baixa_auto_upload_generation": upload_generation,
                    "validacao_baixa_auto_upload_signature": "",
                })
                for chave in (
                    "validacao_baixa_auto_ultimo_resultado",
                    "validacao_baixa_auto_upload_signature",
                    "validacao_baixa_auto_period_signature",
                    "validacao_baixa_automatica_overrides",
                    "validacao_baixa_automatica_decisoes",
                    "validacao_baixa_automatica_force_reprocess",
                    "validacao_baixa_auto_reprocess_liberar",
                ):
                    st.session_state.pop(chave, None)
                invalidar_fluxo_desde("validacao_baixa_automatica")
                st.rerun()

    manual_mode = bool(st.session_state.get("validacao_baixa_auto_manual_mode", False))
    upload_generation = int(st.session_state.get("validacao_baixa_auto_upload_generation", 0) or 0)

    # Arquivo de origem da etapa 1: primeiro tenta a sessão atual, depois o artefato
    # persistido em Supabase. No modo normal, não exige novo upload do XLSM.
    f_xlsm_etapa1 = None
    xlsm_original = None
    nome_xlsm = "Relatorio_Semanal_Consolidado.xlsm"
    if not manual_mode:
        montagem_atual = st.session_state.get("montagem_dados_ultimo_resultado", {})
        bytes_montagem = montagem_atual.get("xlsm_out") if isinstance(montagem_atual, dict) else None
        if bytes_montagem:
            xlsm_original = bytes(bytes_montagem)
            nome_xlsm = "Relatorio_Semanal_Consolidado.xlsm"
        else:
            try:
                f_xlsm_etapa1 = recuperar_upload_artefato("montagem_relatorio_xlsm")
            except Exception:
                f_xlsm_etapa1 = None
            if f_xlsm_etapa1:
                xlsm_original = f_xlsm_etapa1.getvalue()
                nome_xlsm = getattr(f_xlsm_etapa1, "name", nome_xlsm)

    c_e1, c_e2 = st.columns(2, gap="large")
    with c_e1:
        renderizar_titulo_upload_com_info(
            "1. Relatório Semanal Consolidado",
            "Arquivo XLSM aprovado na página Montar Dados Adquirentes e utilizado como base oficial na Validação Equals. A aba Dados_Adquirentes contém as vendas, autorizações, datas, bandeiras, parcelas e STATUS. Nesta etapa somente as linhas com STATUS = Creditar são elegíveis para receber Baixa Automática. No modo padrão, o mesmo XLSM da etapa anterior é carregado automaticamente.",
        )
        if manual_mode:
            f_xlsm_etapa1 = registrar_upload(
                "validacao_baixa_automatica",
                f"baixa_auto_xlsm_{chave_upload_atual}",
                st.file_uploader(
                    "Carregar Relatório Semanal Consolidado (.xlsm)",
                    type=["xlsm"],
                    key=f"baixa_auto_xlsm_{chave_upload_atual}",
                    help="Use o mesmo XLSM consolidado aprovado na Montagem Relatório Semanal.",
                ),
            )
            if f_xlsm_etapa1:
                xlsm_original = f_xlsm_etapa1.getvalue()
                nome_xlsm = getattr(f_xlsm_etapa1, "name", nome_xlsm)
        elif xlsm_original:
            st.success("Relatório Semanal Consolidado carregado automaticamente da etapa Montar Dados Adquirentes.")
            st.caption(f"Arquivo utilizado: **{nome_xlsm}**")
        else:
            st.warning("Não foi possível recuperar o XLSM da etapa anterior. Clique em “Limpar tudo desta página” para selecionar o arquivo manualmente.")

    with c_e2:
        renderizar_titulo_upload_com_info(
            "2. Relatório SAP FBL5N",
            "Exportação extraída da transação SAP FBL5N, que apresenta as partidas em que as baixas das vendas foram alocadas pela rotina interna ZFI_CONCILIADORA_V2. O sistema agrupa as linhas pela autorização, data do documento e conta/bandeira, soma os montantes e compara a quantidade de linhas com as parcelas do XLSM. Utilize a extração do mesmo período do Relatório Semanal.",
        )
        f_fbl5n = registrar_upload(
            "validacao_baixa_automatica",
            f"baixa_auto_fbl5n_{chave_upload_atual}",
            st.file_uploader(
                "Exportação SAP FBL5N (XLSX, XLS ou CSV)",
                type=["xlsx", "xls", "csv"],
                key=f"baixa_auto_fbl5n_{chave_upload_atual}",
                help="Relatório de baixas no SAP: autorização, data do documento, montante e conta/bandeira.",
            ),
        )

    if not xlsm_original or not f_fbl5n:
        st.info("O XLSM é recuperado automaticamente da etapa anterior. Para iniciar a conferência, carregue o relatório SAP FBL5N do mesmo período.")
        renderizar_rodape_sin("S.I.N. Implant System • Contas a Receber • Validação de Baixa Automática (FBL5N)")
        return

    fbl5n_bytes = f_fbl5n.getvalue()

    # Mesmo no modo manual, o XLSM precisa ser o arquivo liberado pela Montagem.
    xlsm_montagem_liberado = st.session_state.get("montagem_dados_ultimo_resultado", {}).get("xlsm_out")
    if not xlsm_montagem_liberado:
        try:
            artefato_montagem = recuperar_upload_artefato("montagem_relatorio_xlsm")
            xlsm_montagem_liberado = artefato_montagem.getvalue() if artefato_montagem else None
        except Exception:
            xlsm_montagem_liberado = None
    if manual_mode and xlsm_montagem_liberado and xlsm_original != xlsm_montagem_liberado:
        registrar_etapa(
            "validacao_baixa_automatica", False,
            "O XLSM enviado não corresponde ao arquivo aprovado na Montagem de Dados.",
            gerar_token_execucao(xlsm_original, fbl5n_bytes),
            periodo=(data_inicial, data_final),
        )
        st.error("O XLSM carregado não corresponde ao relatório aprovado na página Montar Dados Adquirentes. Utilize o arquivo consolidado original da semana.")
        renderizar_rodape_sin("S.I.N. Implant System • Contas a Receber • Validação de Baixa Automática (FBL5N)")
        return

    try:
        df_xlsm_base = fast_read_excel_xml(
            xlsm_original, sheet_name="Dados_Adquirentes", sheet_idx=1, header_row=4
        )
        if df_xlsm_base is None or df_xlsm_base.empty:
            raise ValueError("A aba Dados_Adquirentes está vazia ou não foi localizada no XLSM.")
    except Exception as exc:
        st.error(f"Não foi possível ler a aba Dados_Adquirentes do XLSM: {exc}")
        renderizar_rodape_sin("S.I.N. Implant System • Contas a Receber • Validação de Baixa Automática (FBL5N)")
        return

    datas_xlsm = []
    for _, linha in df_xlsm_base.iterrows():
        data_txt = format_date_br(get_row_val(linha, "TRANSACAO", "DATA VENDA", "DATA DA VENDA"), "")
        if data_txt:
            try:
                datas_xlsm.append(datetime.datetime.strptime(data_txt, "%d/%m/%Y").date())
            except Exception:
                continue
    if datas_xlsm:
        data_min_sugerida = min(datas_xlsm)
        data_max_sugerida = max(datas_xlsm)
    else:
        st.error("Não foram identificadas datas válidas na coluna TRANSACAO do XLSM. Confira a planilha antes de continuar.")
        renderizar_rodape_sin("S.I.N. Implant System • Contas a Receber • Validação de Baixa Automática (FBL5N)")
        return

    assinatura_upload = hashlib.sha256(xlsm_original + b"\0" + fbl5n_bytes).hexdigest()
    contexto_assinatura_baixa = contexto_execucao()
    if "validacao_baixa_auto_upload_signature" not in st.session_state:
        st.session_state["validacao_baixa_auto_upload_signature"] = contexto_assinatura_baixa.get(
            "validacao_baixa_auto_upload_signature", ""
        )
    if st.session_state.get("validacao_baixa_auto_upload_signature") != assinatura_upload:
        assinatura_anterior = st.session_state.get("validacao_baixa_auto_upload_signature")
        st.session_state["validacao_baixa_auto_upload_signature"] = assinatura_upload
        salvar_contexto_execucao({"validacao_baixa_auto_upload_signature": assinatura_upload})
        st.session_state.pop("validacao_baixa_auto_ultimo_resultado", None)
        st.session_state["validacao_baixa_automatica_overrides"] = {}
        st.session_state["validacao_baixa_automatica_decisoes"] = {}
        # Qualquer conjunto novo de arquivos exige uma nova validação; isso também
        # força revalidação após a instalação desta versão com valor exato em centavos.
        invalidar_fluxo_desde("validacao_baixa_automatica")
        st.rerun()

    chave_periodo = assinatura_upload[:16]
    st.caption(f"Arquivos em uso: **{nome_xlsm}** e **{getattr(f_fbl5n, 'name', 'Relatório FBL5N')}**")
    contexto_baixa = contexto_execucao()
    periodos_baixa_salvos = contexto_baixa.get("periodos_validacao_baixa", {})
    periodo_baixa_salvo = periodos_baixa_salvos.get(assinatura_upload, {}) if isinstance(periodos_baixa_salvos, dict) else {}
    if "validacao_baixa_auto_period_signature" not in st.session_state:
        data_ini_prev = safe_str(periodo_baixa_salvo.get("data_inicial", ""))
        data_fim_prev = safe_str(periodo_baixa_salvo.get("data_final", ""))
        st.session_state["validacao_baixa_auto_period_signature"] = (
            (data_ini_prev, data_fim_prev) if data_ini_prev and data_fim_prev else None
        )
    try:
        data_ini_recuperada = datetime.date.fromisoformat(periodo_baixa_salvo.get("data_inicial", ""))
        if not (data_min_sugerida <= data_ini_recuperada <= data_max_sugerida):
            data_ini_recuperada = data_min_sugerida
    except Exception:
        data_ini_recuperada = data_min_sugerida
    try:
        data_fim_recuperada = datetime.date.fromisoformat(periodo_baixa_salvo.get("data_final", ""))
        if not (data_min_sugerida <= data_fim_recuperada <= data_max_sugerida):
            data_fim_recuperada = data_max_sugerida
    except Exception:
        data_fim_recuperada = data_max_sugerida

    cp1, cp2 = st.columns(2)
    with cp1:
        data_inicial = st.date_input(
            "Data inicial da validação",
            value=data_ini_recuperada,
            key=f"baixa_auto_data_ini_{chave_periodo}",
        )
    with cp2:
        data_final = st.date_input(
            "Data final da validação",
            value=data_fim_recuperada,
            key=f"baixa_auto_data_fim_{chave_periodo}",
        )
    periodos_baixa_salvos = dict(periodos_baixa_salvos) if isinstance(periodos_baixa_salvos, dict) else {}
    periodos_baixa_salvos[assinatura_upload] = {
        "data_inicial": data_inicial.isoformat(),
        "data_final": data_final.isoformat(),
    }
    salvar_contexto_execucao({
        "periodos_validacao_baixa": periodos_baixa_salvos,
    })
    assinatura_periodo_atual = (data_inicial.isoformat(), data_final.isoformat())
    assinatura_periodo_anterior = st.session_state.get("validacao_baixa_auto_period_signature")
    st.session_state["validacao_baixa_auto_period_signature"] = assinatura_periodo_atual
    if assinatura_periodo_anterior and assinatura_periodo_anterior != assinatura_periodo_atual:
        st.session_state.pop("validacao_baixa_auto_ultimo_resultado", None)
        invalidar_fluxo_desde("validacao_baixa_automatica")
        st.rerun()
    st.caption("O período sugerido considera as datas existentes no XLSM. Ajuste-o para o mesmo intervalo da extração FBL5N.")

    executar = (
        st.button("Validar FBL5N e Atualizar .XLSM", type="primary", key="validacao_baixa_auto_executar")
        or botao_retomar_etapa("validacao_baixa_automatica")
        or consumir_reprocessamento("validacao_baixa_automatica")
    )

    if executar:
        iniciar_etapa("validacao_baixa_automatica", "Cruzamento do XLSM com o SAP FBL5N iniciado.")
        st.session_state.pop("validacao_baixa_auto_ultimo_resultado", None)
        if data_inicial > data_final:
            st.error("A data inicial não pode ser posterior à data final.")
        else:
            try:
                if getattr(f_fbl5n, "name", "").lower().endswith(".csv"):
                    df_fbl5n = read_csv_smart(fbl5n_bytes)
                else:
                    try:
                        df_fbl5n = fast_read_excel_xml(
                            fbl5n_bytes,
                            sheet_idx=1,
                            header_row=1,
                            auto_header_keywords=["CLIENTE", "CONTA", "MONTANTE", "AUTORIZACAO", "DATA"],
                        )
                    except Exception:
                        df_fbl5n = pd.DataFrame()
                    if df_fbl5n is None or df_fbl5n.empty:
                        df_fbl5n = pd.read_excel(io.BytesIO(fbl5n_bytes), dtype=str).fillna("")

                if df_fbl5n is None or df_fbl5n.empty:
                    raise ValueError("A exportação FBL5N não apresentou linhas de dados reconhecíveis.")

                data_ini_txt = data_inicial.strftime("%d/%m/%Y")
                data_fim_txt = data_final.strftime("%d/%m/%Y")

                def _auth_norm_baixa(valor):
                    return _normalizar_auth_baixa_automatica(valor)

                def _parse_valor_sap(valor):
                    """Lê montantes SAP em formatos BR/US e negativos com sinal à direita."""
                    if isinstance(valor, (int, float)):
                        return parse_brl_float(valor)
                    texto = safe_str(valor).replace("\xa0", " ").replace("R$", "").replace("BRL", "").strip()
                    if not texto:
                        return 0.0
                    negativo = False
                    if texto.endswith("-"):
                        negativo = True
                        texto = texto[:-1].strip()
                    if texto.startswith("-"):
                        negativo = True
                        texto = texto[1:].strip()
                    if texto.startswith("(") and texto.endswith(")"):
                        negativo = True
                        texto = texto[1:-1].strip()
                    texto = re.sub(r"[^0-9.,]", "", texto)
                    if not texto:
                        return 0.0
                    if "," in texto and "." in texto:
                        texto = texto.replace(".", "").replace(",", ".") if texto.rfind(",") > texto.rfind(".") else texto.replace(",", "")
                    elif "," in texto:
                        texto = texto.replace(",", ".") if texto.count(",") == 1 else texto.replace(",", "")
                    elif texto.count(".") > 1:
                        texto = texto.replace(".", "")
                    try:
                        numero = float(texto)
                        return -abs(numero) if negativo else numero
                    except Exception:
                        return 0.0

                def _valor_em_centavos(valor):
                    """Converte o montante para centavos inteiros, sem tolerância financeira."""
                    try:
                        decimal_valor = Decimal(str(abs(parse_brl_float(valor)))).quantize(
                            Decimal("0.01"), rounding=ROUND_HALF_UP
                        )
                        return int(decimal_valor * 100)
                    except Exception:
                        return 0

                # Reaplica correções de autorização feitas no painel desta página.
                correcoes = obter_correcoes("validacao_baixa_automatica")
                auth_overrides = {}
                for row_id in correcoes:
                    if str(row_id).startswith("XLSM|"):
                        valor_auth = obter_campos_correcao("validacao_baixa_automatica", row_id).get("Autorização XLSM")
                        if valor_auth:
                            auth_overrides[str(row_id).split("|", 1)[1]] = valor_auth

                # Somente STATUS = Creditar participa. Os demais STATUS permanecem intactos.
                linhas_xlsm = []
                xlsm_sem_data = []
                for idx, linha in df_xlsm_base.iterrows():
                    if norm_text(get_row_val(linha, "STATUS")) != "CREDITAR":
                        continue
                    linha_excel = idx + 5
                    auth_original = get_row_val(linha, "PEDIDOS", "PEDIDO")
                    auth = auth_overrides.get(str(linha_excel), auth_original)
                    data_venda = format_date_br(get_row_val(linha, "TRANSACAO", "DATA VENDA", "DATA DA VENDA"), "")
                    valor_xlsm = round(abs(parse_brl_float(get_row_val(linha, "VALOR", "VALOR BRUTO"))), 2)
                    parcelas_xlsm = max(1, parse_int_safe(get_row_val(linha, "PARCELAS", "N PARCELAS"), default=1))
                    bandeira_xlsm = get_row_val(linha, "BANDEIRA", "PRODUTO")
                    if not data_venda:
                        xlsm_sem_data.append({
                            "__id": f"XLSM|{linha_excel}",
                            "Linha Excel": linha_excel,
                            "Autorização": safe_str(auth),
                            "Data XLSM": "Não informada",
                            "Adquirente": get_row_val(linha, "ADQUIRENTE"),
                            "Valor XLSM": valor_xlsm,
                            "Parcelas XLSM": parcelas_xlsm,
                            "Bandeira": bandeira_xlsm,
                            "Status": "Creditar",
                            "Motivo": "Data de venda ausente ou inválida no XLSM; não foi possível confirmar o período.",
                        })
                        continue
                    try:
                        data_obj = datetime.datetime.strptime(data_venda, "%d/%m/%Y").date()
                    except Exception:
                        xlsm_sem_data.append({
                            "__id": f"XLSM|{linha_excel}",
                            "Linha Excel": linha_excel,
                            "Autorização": safe_str(auth),
                            "Data XLSM": data_venda,
                            "Adquirente": get_row_val(linha, "ADQUIRENTE"),
                            "Valor XLSM": valor_xlsm,
                            "Parcelas XLSM": parcelas_xlsm,
                            "Bandeira": bandeira_xlsm,
                            "Status": "Creditar",
                            "Motivo": "Data de venda inválida no XLSM; não foi possível confirmar o período.",
                        })
                        continue
                    if data_obj < data_inicial or data_obj > data_final:
                        continue
                    linhas_xlsm.append({
                        "__id": f"XLSM|{linha_excel}",
                        "linha_excel": linha_excel,
                        "auth": safe_str(auth),
                        "data": data_venda,
                        "valor": valor_xlsm,
                        "parcelas": parcelas_xlsm,
                        "bandeira": norm_brand(bandeira_xlsm) if safe_str(bandeira_xlsm) else "",
                        "adquirente": get_row_val(linha, "ADQUIRENTE"),
                    })

                # Identifica as colunas SAP sem assumir posição fixa na exportação ALV.
                col_conta = next((c for c in df_fbl5n.columns if norm_text(c) in ("CONTA", "CLIENTE", "CUSTOMER", "ACCOUNT") or "CLIENTE" in norm_text(c)), None)
                col_auth = next((c for c in df_fbl5n.columns if "AUTORIZ" in norm_text(c)), None)
                if col_auth is None:
                    col_auth = next((c for c in df_fbl5n.columns if norm_text(c) in ("ATRIBUICAO", "ASSIGNMENT", "REFERENCIA")), None)
                col_data = next((c for c in df_fbl5n.columns if "DATA" in norm_text(c) and ("DOC" in norm_text(c) or "DOCUMENT" in norm_text(c))), None)
                if col_data is None:
                    col_data = next((c for c in df_fbl5n.columns if "DATA" in norm_text(c)), None)
                col_valor = next((c for c in df_fbl5n.columns if norm_text(c) in ("MONTANTE EM MOEDA INTERNA", "MONTANTE EM MI", "MONTANTE", "AMOUNT IN LOCAL CURRENCY")), None)
                if col_valor is None:
                    col_valor = next((c for c in df_fbl5n.columns if "MONTANTE" in norm_text(c)), None)
                if col_valor is None:
                    col_valor = next((c for c in df_fbl5n.columns if norm_text(c) in ("VALOR", "AMOUNT")), None)

                if col_auth is None:
                    raise ValueError("Não encontrei uma coluna de Nº Autorização na FBL5N. Confira o layout da exportação SAP.")
                if col_data is None:
                    raise ValueError("Não encontrei a coluna Data do Documento/Data na FBL5N.")
                if col_valor is None:
                    raise ValueError("Não encontrei a coluna Montante/Valor na FBL5N.")

                mapa_bandeira_conta = {
                    "123323": "Amex", "123324": "Visa", "123321": "Master", "123326": "Elo",
                }
                grupos_fbl = {}
                linhas_fbl_sem_chave = []
                for idx, linha in df_fbl5n.iterrows():
                    auth = clean_auth(linha.get(col_auth, ""))
                    data_fbl = format_date_br(linha.get(col_data, ""), "")
                    conta = clean_digits(linha.get(col_conta, "")) if col_conta else ""
                    if col_conta and conta and conta not in CONTAS_BANDEIRAS_FBL5N:
                        continue
                    if not auth or not data_fbl:
                        data_sem_chave_obj = None
                        if data_fbl:
                            try:
                                data_sem_chave_obj = datetime.datetime.strptime(data_fbl, "%d/%m/%Y").date()
                            except Exception:
                                data_sem_chave_obj = None
                        if data_sem_chave_obj and not (data_inicial <= data_sem_chave_obj <= data_final):
                            continue
                        conta_sem_chave = conta
                        valor_sem_chave = round(abs(_parse_valor_sap(linha.get(col_valor, ""))), 2)
                        # Linhas de totalização/rodapé sem conta, autorização e data não são lançamentos.
                        # Qualquer linha SAP com autorização, data ou conta de bandeira e valor positivo
                        # precisa ter chave válida; caso contrário, bloqueia a aprovação silenciosamente.
                        eh_linha_operacional = bool(auth or data_fbl or conta_sem_chave in CONTAS_BANDEIRAS_FBL5N)
                        if eh_linha_operacional and valor_sem_chave > 0:
                            linhas_fbl_sem_chave.append({
                                "__id": criar_id_divergencia("FBL5N", idx + 2, data_fbl, safe_str(linha.get(col_auth, ""))),
                                "Linha SAP": idx + 2,
                                "Autorização": safe_str(linha.get(col_auth, "")),
                                "Data FBL5N": data_fbl or "Não informada",
                                "Bandeira": "Não identificada",
                                "Valor FBL5N": valor_sem_chave,
                                "Linhas FBL5N": 1,
                                "Motivo": "Linha FBL5N sem código de autorização ou data válida; não pode ser conciliada automaticamente.",
                            })
                        continue
                    try:
                        data_obj = datetime.datetime.strptime(data_fbl, "%d/%m/%Y").date()
                    except Exception:
                        valor_sem_data = round(abs(_parse_valor_sap(linha.get(col_valor, ""))), 2)
                        conta_sem_data = conta
                        if (auth or conta_sem_data in CONTAS_BANDEIRAS_FBL5N) and valor_sem_data > 0:
                            linhas_fbl_sem_chave.append({
                                "__id": criar_id_divergencia("FBL5N", idx + 2, data_fbl, auth),
                                "Linha SAP": idx + 2,
                                "Autorização": auth,
                                "Data FBL5N": data_fbl,
                                "Bandeira": mapa_bandeira_conta.get(conta_sem_data, "Não identificada"),
                                "Valor FBL5N": valor_sem_data,
                                "Linhas FBL5N": 1,
                                "Motivo": "Data do documento inválida na FBL5N; a linha não pode ser conciliada automaticamente.",
                            })
                        continue
                    if data_obj < data_inicial or data_obj > data_final:
                        continue

                    bandeira = mapa_bandeira_conta.get(conta, "")
                    valor_item = round(abs(_parse_valor_sap(linha.get(col_valor, ""))), 2)
                    if valor_item <= 0:
                        continue

                    chave_base = (_auth_norm_baixa(auth), data_fbl, bandeira)
                    grupo = grupos_fbl.setdefault(chave_base, {
                        "auth": auth,
                        "data": data_fbl,
                        "bandeira": bandeira,
                        # O total é acumulado em centavos inteiros para impedir
                        # qualquer tolerância ou erro de ponto flutuante na soma.
                        "valor_centavos": 0,
                        "valor": 0.0,
                        "parcelas": 0,
                        "linhas_sap": [],
                    })
                    grupo["valor_centavos"] += _valor_em_centavos(valor_item)
                    grupo["valor"] = grupo["valor_centavos"] / 100.0
                    grupo["parcelas"] += 1
                    grupo["linhas_sap"].append(idx + 2)

                grupos_por_auth = {}
                for chave_base, grupo in grupos_fbl.items():
                    grupos_por_auth.setdefault(chave_base[0], []).append((chave_base, grupo))

                encontrados = []
                nao_encontrados = []
                divergencias = list(xlsm_sem_data)
                detalhes_resultado = []
                chaves_fbl_utilizadas = set()
                chaves_fbl_em_divergencia = set()
                status_match_rows = set()

                for linha_x in linhas_xlsm:
                    detalhe = {
                        "Linha Excel": linha_x["linha_excel"],
                        "Adquirente": linha_x["adquirente"],
                        "Bandeira": linha_x["bandeira"] or "Não informada",
                        "Data": linha_x["data"],
                        "Parcelas": linha_x["parcelas"],
                        "Valor XLSM": linha_x["valor"],
                        "Valor FBL5N": None,
                        "Diferença": None,
                        "Situação": "Creditar",
                        "Motivo": "Não localizada na FBL5N; permanece como Creditar para a etapa FB75.",
                    }
                    auth_n = _auth_norm_baixa(linha_x["auth"])
                    grupos_auth = grupos_por_auth.get(auth_n, []) if auth_n else []
                    candidatos_data = [(k, g) for k, g in grupos_auth if g["data"] == linha_x["data"]]
                    candidatos_bandeira = [
                        (k, g) for k, g in candidatos_data
                        if not linha_x["bandeira"] or not g["bandeira"] or norm_brand(g["bandeira"]) == linha_x["bandeira"]
                    ]
                    # REGRA DE VALOR: comparação exata em centavos. R$ 0,01 de diferença reprova.
                    candidatos_valor = [
                        (k, g) for k, g in candidatos_bandeira
                        if int(g.get("valor_centavos", _valor_em_centavos(g["valor"])))
                        == _valor_em_centavos(linha_x["valor"])
                    ]
                    candidatos_ok = [
                        (k, g) for k, g in candidatos_valor
                        if int(g["parcelas"]) == int(linha_x["parcelas"])
                    ]
                    candidatos_disponiveis = [(k, g) for k, g in candidatos_ok if k not in chaves_fbl_utilizadas]

                    if len(candidatos_disponiveis) == 1:
                        chave_fbl, grupo = candidatos_disponiveis[0]
                        chaves_fbl_utilizadas.add(chave_fbl)
                        status_match_rows.add(int(linha_x["linha_excel"]))
                        detalhe.update({
                            "Valor FBL5N": round(grupo["valor"], 2),
                            "Diferença": 0.00,
                            "Situação": "Baixa Automática",
                            "Motivo": "Correspondência exata: autorização, data, bandeira, valor total e parcelas.",
                        })
                        encontrados.append({
                            "Linha XLSM": linha_x["linha_excel"],
                            "Autorização": linha_x["auth"],
                            "Data": linha_x["data"],
                            "Bandeira": linha_x["bandeira"] or grupo["bandeira"] or "Não informada",
                            "Adquirente": linha_x["adquirente"],
                            "Valor XLSM": linha_x["valor"],
                            "Valor FBL5N": round(grupo["valor"], 2),
                            "Parcelas XLSM": linha_x["parcelas"],
                            "Linhas FBL5N": grupo["parcelas"],
                            "Linhas SAP": ", ".join(map(str, grupo["linhas_sap"])),
                            "Resultado": "Encontrado — Baixa Automática",
                        })
                        detalhes_resultado.append(detalhe)
                        continue

                    # Ausência de autorização/grupo na FBL5N é uma situação operacional esperada:
                    # a venda não recebeu baixa automática e permanece Creditar para a FB75.
                    if not auth_n or not grupos_auth:
                        nao_encontrados.append({
                            "Linha Excel": linha_x["linha_excel"],
                            "Autorização": linha_x["auth"],
                            "Data": linha_x["data"],
                            "Adquirente": linha_x["adquirente"],
                            "Bandeira": linha_x["bandeira"],
                            "Valor XLSM": linha_x["valor"],
                            "Parcelas XLSM": linha_x["parcelas"],
                            "Status": "Creditar",
                            "Motivo": "Não localizada na FBL5N; permanece como Creditar para a etapa FB75.",
                        })
                        detalhes_resultado.append(detalhe)
                        continue

                    # A autorização existe no FBL5N, mas algum critério obrigatório diverge.
                    # Liga um único grupo à divergência quando possível para não duplicar o alerta.
                    grupo_referencia = None
                    if not candidatos_data:
                        motivo = "Autorização localizada, mas com data diferente."
                        if len(grupos_auth) == 1:
                            grupo_referencia = grupos_auth[0]
                    elif not candidatos_bandeira:
                        motivo = "Autorização e data localizadas, mas a bandeira/conta SAP diverge."
                        if len(candidatos_data) == 1:
                            grupo_referencia = candidatos_data[0]
                    elif not candidatos_valor:
                        valores = sorted({round(g["valor"], 2) for _, g in candidatos_bandeira})
                        motivo = "Autorização, data e bandeira localizadas, mas o valor total diverge. Valores FBL5N: " + ", ".join(f"R$ {v:,.2f}" for v in valores[:5])
                        if len(candidatos_bandeira) == 1:
                            grupo_referencia = candidatos_bandeira[0]
                    elif not candidatos_ok:
                        parcelas_fbl = sorted({int(g["parcelas"]) for _, g in candidatos_valor})
                        motivo = "Autorização, data, bandeira e valor exato localizados, mas a quantidade de parcelas/linhas diverge. Linhas FBL5N: " + ", ".join(map(str, parcelas_fbl))
                        if len(candidatos_valor) == 1:
                            grupo_referencia = candidatos_valor[0]
                    else:
                        motivo = "Mais de uma correspondência possível ou grupo FBL5N já utilizado por outra linha XLSM. Revisar duplicidade."
                        refs = candidatos_ok or candidatos_disponiveis
                        if refs:
                            for chave_ref, _ in refs:
                                chaves_fbl_em_divergencia.add(chave_ref)

                    valor_ref = None
                    parcelas_ref = None
                    bandeira_ref = linha_x["bandeira"]
                    linhas_sap_ref = ""
                    if grupo_referencia:
                        chave_ref, grupo_ref = grupo_referencia
                        chaves_fbl_em_divergencia.add(chave_ref)
                        valor_ref = round(grupo_ref["valor"], 2)
                        parcelas_ref = grupo_ref["parcelas"]
                        bandeira_ref = grupo_ref["bandeira"] or bandeira_ref
                        linhas_sap_ref = ", ".join(map(str, grupo_ref["linhas_sap"]))
                    detalhe.update({
                        "Bandeira FBL5N": bandeira_ref or "Não identificada",
                        "Valor FBL5N": valor_ref,
                        "Diferença": round(linha_x["valor"] - valor_ref, 2) if valor_ref is not None else None,
                        "Situação": "Divergência",
                        "Motivo": motivo,
                    })
                    divergencias.append({
                        "__id": linha_x["__id"],
                        "Linha Excel": linha_x["linha_excel"],
                        "Autorização": linha_x["auth"],
                        "Data XLSM": linha_x["data"],
                        "Adquirente": linha_x["adquirente"],
                        "Valor XLSM": linha_x["valor"],
                        "Valor FBL5N": valor_ref,
                        "Parcelas XLSM": linha_x["parcelas"],
                        "Linhas FBL5N": parcelas_ref,
                        "Linhas SAP": linhas_sap_ref,
                        "Bandeira XLSM": linha_x["bandeira"],
                        "Bandeira FBL5N": bandeira_ref,
                        "Status": "Creditar",
                        "Motivo": motivo,
                    })
                    detalhes_resultado.append(detalhe)

                # Erros de data no XLSM permanecem como divergência e não são alterados.
                for item_sem_data in xlsm_sem_data:
                    detalhes_resultado.append({
                        "Linha Excel": item_sem_data.get("Linha Excel"),
                        "Adquirente": item_sem_data.get("Adquirente", ""),
                        "Bandeira": item_sem_data.get("Bandeira", "Não informada"),
                        "Data": item_sem_data.get("Data XLSM", ""),
                        "Parcelas": item_sem_data.get("Parcelas XLSM", 0),
                        "Valor XLSM": item_sem_data.get("Valor XLSM", 0),
                        "Valor FBL5N": None,
                        "Diferença": None,
                        "Situação": "Divergência",
                        "Motivo": item_sem_data.get("Motivo", "Data inválida no XLSM."),
                    })

                fbl5n_sem_xlsm = []
                for chave_base, grupo in grupos_fbl.items():
                    if chave_base in chaves_fbl_utilizadas or chave_base in chaves_fbl_em_divergencia:
                        continue
                    identificador = criar_id_divergencia(
                        "FBL5N", chave_base[0], chave_base[1], chave_base[2], grupo["valor"], grupo["parcelas"]
                    )
                    item_sem_xlsm = {
                        "__id": identificador,
                        "Autorização": grupo["auth"],
                        "Data FBL5N": grupo["data"],
                        "Bandeira": grupo["bandeira"] or "Não identificada",
                        "Valor FBL5N": round(grupo["valor"], 2),
                        "Linhas FBL5N": grupo["parcelas"],
                        "Linhas SAP": ", ".join(map(str, grupo["linhas_sap"])),
                        "Motivo": "Grupo encontrado na FBL5N sem correspondência completa no XLSM dentro do período.",
                    }
                    fbl5n_sem_xlsm.append(item_sem_xlsm)
                    detalhes_resultado.append({
                        "Linha Excel": "—",
                        "Adquirente": "Não identificada no FBL5N",
                        "Bandeira": item_sem_xlsm["Bandeira"],
                        "Data": item_sem_xlsm["Data FBL5N"],
                        "Parcelas": item_sem_xlsm["Linhas FBL5N"],
                        "Valor XLSM": None,
                        "Valor FBL5N": item_sem_xlsm["Valor FBL5N"],
                        "Diferença": None,
                        "Situação": "Divergência",
                        "Motivo": item_sem_xlsm["Motivo"],
                    })

                fbl5n_sem_xlsm.extend(linhas_fbl_sem_chave)
                for item_sem_chave in linhas_fbl_sem_chave:
                    detalhes_resultado.append({
                        "Linha Excel": "—",
                        "Adquirente": "Não identificada no FBL5N",
                        "Bandeira": item_sem_chave.get("Bandeira", "Não identificada"),
                        "Data": item_sem_chave.get("Data FBL5N", ""),
                        "Parcelas": item_sem_chave.get("Linhas FBL5N", 1),
                        "Valor XLSM": None,
                        "Valor FBL5N": item_sem_chave.get("Valor FBL5N"),
                        "Diferença": None,
                        "Situação": "Divergência",
                        "Motivo": item_sem_chave.get("Motivo", "Linha FBL5N sem chave."),
                    })

                xlsm_final = update_xlsm_dados_adquirentes(
                    xlsm_original,
                    df_novos=None,
                    authorization_overrides=auth_overrides,
                    status_match_rows=status_match_rows,
                )

                # Releitura do arquivo final comprova que somente as linhas encontradas
                # e que já estavam como Creditar receberam Baixa Automática.
                df_xlsm_final = fast_read_excel_xml(
                    xlsm_final, sheet_name="Dados_Adquirentes", sheet_idx=1, header_row=4
                )
                qtd_baixa_auto_total = int((df_xlsm_final.get("STATUS", pd.Series(dtype=str)).map(norm_text) == "BAIXA AUTOMATICA").sum()) if not df_xlsm_final.empty else 0
                qtd_creditar_total = int((df_xlsm_final.get("STATUS", pd.Series(dtype=str)).map(norm_text) == "CREDITAR").sum()) if not df_xlsm_final.empty else 0
                qtd_linhas_fbl_total = sum(int(g["parcelas"]) for g in grupos_fbl.values())
                qtd_linhas_fbl_conciliadas = sum(int(grupos_fbl[k]["parcelas"]) for k in chaves_fbl_utilizadas)
                cobertura_fbl = (100.0 * len(chaves_fbl_utilizadas) / len(grupos_fbl)) if grupos_fbl else 0.0

                st.session_state["validacao_baixa_auto_ultimo_resultado"] = {
                    "xlsm_final": xlsm_final,
                    "encontrados": encontrados,
                    "nao_encontrados": nao_encontrados,
                    "divergencias": divergencias,
                    "fbl5n_sem_xlsm": fbl5n_sem_xlsm,
                    "detalhes": detalhes_resultado,
                    "qtd_chaves": len(grupos_fbl),
                    "qtd_chaves_conciliadas": len(chaves_fbl_utilizadas),
                    "qtd_linhas_fbl_total": qtd_linhas_fbl_total,
                    "qtd_linhas_fbl_conciliadas": qtd_linhas_fbl_conciliadas,
                    "cobertura_fbl": round(cobertura_fbl, 2),
                    "qtd_baixa_auto": len(encontrados),
                    "qtd_baixa_auto_total": qtd_baixa_auto_total,
                    "qtd_creditar_total": qtd_creditar_total,
                    "data_ini": data_ini_txt,
                    "data_fim": data_fim_txt,
                    "run_token": gerar_token_execucao(
                        xlsm_original, fbl5n_bytes, data_ini_txt, data_fim_txt,
                        sorted(auth_overrides.items()), sorted(status_match_rows),
                    ),
                }
                salvar_artefato(
                    "validacao_baixa_automatica", "baixa_automatica_xlsm",
                    f"XLSM_Baixa_Automatica_{data_ini_txt.replace('/', '-')}_a_{data_fim_txt.replace('/', '-')}.xlsm",
                    xlsm_final, "application/vnd.ms-excel.sheet.macroEnabled.12",
                )
            except Exception as exc:
                st.error(f"Falha ao validar a FBL5N: {exc}")

    resultado_e2 = st.session_state.get("validacao_baixa_auto_ultimo_resultado")
    if resultado_e2:
        st.caption(f"Última validação: {resultado_e2.get('data_ini', '')} a {resultado_e2.get('data_fim', '')}")
        encontrados = resultado_e2.get("encontrados", [])
        nao_encontrados = resultado_e2.get("nao_encontrados", [])
        divergencias_originais = resultado_e2.get("divergencias", [])
        fbl5n_sem_xlsm_originais = resultado_e2.get("fbl5n_sem_xlsm", [])
        total_fbl = int(resultado_e2.get("qtd_chaves", 0) or 0)
        conciliados_fbl = int(resultado_e2.get("qtd_chaves_conciliadas", 0) or 0)
        cobertura_fbl = float(resultado_e2.get("cobertura_fbl", 0.0) or 0.0)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Baixas automáticas identificadas", len(encontrados))
        m2.metric("Vendas que permanecem Creditar", len(nao_encontrados))
        m3.metric("Divergências identificadas", len(divergencias_originais) + len(fbl5n_sem_xlsm_originais))
        m4.metric("Cobertura dos grupos FBL5N", f"{cobertura_fbl:.2f}%")

        st.info(
            f"O XLSM final contém {resultado_e2.get('qtd_baixa_auto_total', 0)} registros com STATUS = Baixa Automática "
            f"e {resultado_e2.get('qtd_creditar_total', 0)} registros que permanecem como Creditar. "
            "Todos os demais STATUS foram preservados."
        )
        st.caption(
            "Regra financeira: o valor total da venda no XLSM precisa ser idêntico ao total agrupado na FBL5N, "
            "sem tolerância de centavos. A quantidade de linhas FBL5N também deve ser igual ao número de parcelas."
        )

        # Tabela dinâmica interativa por adquirente, bandeira e parcelas.
        df_detalhes = pd.DataFrame(resultado_e2.get("detalhes", []))
        if not df_detalhes.empty:
            st.markdown("#### Resumo dinâmico por adquirente, bandeira e parcelas")
            opcoes_adq = ["Todas"] + sorted([str(v) for v in df_detalhes["Adquirente"].dropna().unique() if str(v).strip()])
            opcoes_band = ["Todas"] + sorted([str(v) for v in df_detalhes["Bandeira"].dropna().unique() if str(v).strip()])
            opcoes_parc = ["Todas"] + sorted([str(v) for v in df_detalhes["Parcelas"].dropna().unique() if str(v).strip()], key=lambda v: (not v.isdigit(), int(v) if v.isdigit() else v))
            f1, f2, f3 = st.columns(3)
            with f1:
                filtro_adq = st.selectbox("Adquirente", opcoes_adq, key=f"baixa_auto_filtro_adq_{chave_periodo}")
            with f2:
                filtro_band = st.selectbox("Bandeira", opcoes_band, key=f"baixa_auto_filtro_band_{chave_periodo}")
            with f3:
                filtro_parc = st.selectbox("Parcelas", opcoes_parc, key=f"baixa_auto_filtro_parc_{chave_periodo}")

            df_filtrado = df_detalhes.copy()
            if filtro_adq != "Todas":
                df_filtrado = df_filtrado[df_filtrado["Adquirente"].astype(str) == filtro_adq]
            if filtro_band != "Todas":
                df_filtrado = df_filtrado[df_filtrado["Bandeira"].astype(str) == filtro_band]
            if filtro_parc != "Todas":
                df_filtrado = df_filtrado[df_filtrado["Parcelas"].astype(str) == filtro_parc]

            if not df_filtrado.empty:
                resumo_dinamico = (
                    df_filtrado.groupby(["Adquirente", "Bandeira", "Parcelas"], dropna=False)
                    .agg(
                        Vendas=("Situação", "size"),
                        Baixas_Automáticas=("Situação", lambda serie: int((serie == "Baixa Automática").sum())),
                        Creditar=("Situação", lambda serie: int((serie == "Creditar").sum())),
                        Divergências=("Situação", lambda serie: int((serie == "Divergência").sum())),
                        Valor_XLSM=("Valor XLSM", "sum"),
                        Valor_FBL5N=("Valor FBL5N", "sum"),
                    )
                    .reset_index()
                    .sort_values(["Adquirente", "Bandeira", "Parcelas"], kind="stable")
                )
                resumo_dinamico = resumo_dinamico.rename(columns={
                    "Baixas_Automáticas": "Baixas Automáticas",
                    "Valor_XLSM": "Valor XLSM",
                    "Valor_FBL5N": "Valor FBL5N",
                })
                def _formatar_moeda_ptbr(valor):
                    if pd.isna(valor):
                        return "—"
                    return "R$ " + f"{float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

                st.dataframe(
                    resumo_dinamico.style.format({
                        "Valor XLSM": _formatar_moeda_ptbr,
                        "Valor FBL5N": _formatar_moeda_ptbr,
                    }),
                    use_container_width=True,
                    hide_index=True,
                )
                with st.expander("Ver detalhamento das transações", expanded=False):
                    colunas_detalhe = [
                        "Linha Excel", "Adquirente", "Bandeira", "Bandeira FBL5N", "Data", "Parcelas",
                        "Valor XLSM", "Valor FBL5N", "Diferença", "Situação", "Motivo",
                    ]
                    exibir = [c for c in colunas_detalhe if c in df_filtrado.columns]
                    st.dataframe(df_filtrado[exibir], use_container_width=True, hide_index=True)
            else:
                st.info("Nenhum registro corresponde aos filtros selecionados.")

        # Painéis de divergência. Justificar registra a decisão, mas não transforma
        # uma diferença em conciliação nem substitui o batimento financeiro de 100%.
        df_div_e2 = pd.DataFrame(divergencias_originais)
        df_div_pendentes = pd.DataFrame()
        if not df_div_e2.empty:
            st.warning(f"{len(df_div_e2)} divergência(s) no XLSM exigem correção e nova validação.")
            df_div_pendentes = renderizar_painel_tratamento(
                df_div_e2,
                chave_pagina="validacao_baixa_automatica",
                campos_corrigiveis=["Autorização XLSM"],
                colunas_resumo=["Linha Excel", "Autorização", "Adquirente", "Motivo"],
            )
            if not df_div_pendentes.empty:
                st.dataframe(
                    df_div_pendentes.drop(columns=[c for c in df_div_pendentes.columns if c.startswith("__")], errors="ignore"),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.success("As divergências do XLSM foram justificadas nesta sessão. A justificativa não altera o STATUS nem conta como baixa automática.")

        df_fbl_sem = pd.DataFrame(fbl5n_sem_xlsm_originais)
        df_fbl_pendentes = pd.DataFrame()
        if not df_fbl_sem.empty:
            st.warning(f"{len(df_fbl_sem)} grupo(s)/linha(s) da FBL5N não encontraram correspondência completa no XLSM.")
            df_fbl_pendentes = renderizar_painel_tratamento(
                df_fbl_sem,
                chave_pagina="validacao_baixa_automatica",
                campos_corrigiveis=[],
                colunas_resumo=["Autorização", "Data FBL5N", "Bandeira", "Motivo"],
            )
            if not df_fbl_pendentes.empty:
                st.dataframe(
                    df_fbl_pendentes.drop(columns=[c for c in df_fbl_pendentes.columns if c.startswith("__")], errors="ignore"),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("Os itens FBL5N sem correspondência foram justificados, mas continuam sem representar um batimento automático.")

        st.download_button(
            label="⬇️ Baixar .XLSM atualizado (Baixa Automática / Creditar preservados)",
            data=resultado_e2["xlsm_final"],
            file_name="Relatorio_Semanal_Baixa_Automatica_FBL5N.xlsm",
            mime="application/vnd.ms-excel.sheet.macroEnabled.12",
            key="validacao_baixa_auto_download",
        )

        qtd_divergencias_abertas = len(df_div_pendentes) + len(df_fbl_pendentes)
        cobertura_100 = total_fbl > 0 and conciliados_fbl == total_fbl and cobertura_fbl == 100.0
        baixa_100 = (
            bool(resultado_e2.get("run_token"))
            and len(encontrados) > 0
            and len(divergencias_originais) == 0
            and len(fbl5n_sem_xlsm_originais) == 0
            and qtd_divergencias_abertas == 0
            and cobertura_100
        )
        registrar_etapa(
            "validacao_baixa_automatica",
            baixa_100,
            detalhe=(
                "FBL5N conciliado em 100%, com autorização, data, bandeira, valor exato e parcelas; registros sem baixa permanecem Creditar."
                if baixa_100 else
                f"Validação pendente: {qtd_divergencias_abertas} divergência(s) em aberto; cobertura FBL5N {cobertura_fbl:.2f}%."
            ),
            token=resultado_e2.get("run_token"),
            periodo=(data_inicial, data_final),
        )
        try:
            from historico_central import registrar_evento_etapa, sincronizar_snapshot_xlsm
            _usuario_hist = str(st.session_state.get("usuario_logado", ""))
            _token_hist = str(resultado_e2.get("run_token") or "")
            _arquivo_hist = "Relatorio_Semanal_Baixa_Automatica_FBL5N.xlsm"
            _evento_status = "baixa_automatica_confirmada" if len(encontrados) > 0 else "nenhuma_baixa_confirmada"
            sincronizar_snapshot_xlsm(
                xlsm_bytes=resultado_e2.get("xlsm_final") or b"",
                data_inicio=data_inicial, data_fim=data_final, run_token=_token_hist,
                usuario=_usuario_hist, nome_arquivo=_arquivo_hist,
                etapa="validacao_baixa_automatica", evento="snapshot_pos_fbl5n",
            )
            registrar_evento_etapa(
                etapa="validacao_baixa_automatica", evento="resultado_validacao_fbl5n",
                status=_evento_status, data_inicio=data_inicial, data_fim=data_final,
                run_token=_token_hist, usuario=_usuario_hist, arquivo_nome=_arquivo_hist,
                detalhe=(f"{len(encontrados)} venda(s) com baixa automática identificada(s) e valor total validado com tolerância zero."),
                dados={"baixas_confirmadas": len(encontrados), "grupos_fbl5n": len(grupos_fbl),
                       "grupos_conciliados": len(chaves_fbl_utilizadas), "divergencias_abertas": qtd_divergencias_abertas,
                       "cobertura_percentual": round(cobertura_fbl, 2), "baixa_100": bool(baixa_100)},
            )
        except Exception as exc_historico:
            st.caption(f"Histórico central FBL5N não atualizado nesta execução: {exc_historico}")
        if baixa_100:
            st.success("✅ Validação de Baixa Automática concluída com 100% de correspondência FBL5N. Lançamento FB75 está liberado.")
        else:
            st.warning(
                "🔒 Lançamento FB75 permanece bloqueado até que todos os grupos da FBL5N tenham correspondência exata "
                "(ou sejam corrigidos na origem) e não existam divergências. Vendas sem baixa localizada permanecem Creditar; "
                "justificativas não substituem o batimento exato."
            )
            if st.button("🔄 Reprocessar validação com os mesmos arquivos", key="validacao_baixa_auto_reprocessar", use_container_width=True):
                st.session_state["validacao_baixa_automatica_force_reprocess"] = True
                st.rerun()

        # Evidência visual SAP FBL5N: camada de auditoria independente do motor.
        # O envio é habilitado após a validação e a atualização do XLSM.
        try:
            renderizar_evidencias_fbl5n(
                resultado=resultado_e2,
                data_inicio=data_inicial,
                data_fim=data_final,
                email_usuario=str(st.session_state.get("usuario_logado", "")),
                validacao_100=bool(baixa_100),
            )
        except Exception as exc_evidencia:
            st.warning(f"A área de evidências FBL5N não pôde ser carregada: {exc_evidencia}")

    renderizar_rodape_sin("S.I.N. Implant System • Contas a Receber • Validação de Baixa Automática (FBL5N)")

def _esta_autenticado() -> bool:
    auth_ret = verificar_autenticacao()
    if auth_ret is True:
        return True
    if auth_ret is False:
        return False
    auth_tokens = ("auth", "user", "usuario", "login", "logado", "token", "sessao", "session", "perfil")
    return any(
        bool(v)
        for k, v in st.session_state.items()
        if any(tok in k.lower() for tok in auth_tokens)
    )


if not _esta_autenticado():
    st.stop()

# Recupera a execução incompleta do usuário antes de montar o menu/páginas.
# Se o Supabase não estiver preparado, o módulo registra aviso e mantém o portal operacional.
inicializar_recuperacao()
# Monitor compartilhado em fragmento: atualiza somente este bloco da sidebar.
# Não provoca rerun integral e, portanto, não interrompe cálculos, uploads,
# formulários nem execuções que estejam em andamento nesta sessão.
try:
    with st.sidebar:
        renderizar_monitor_sincronizacao_global()
except Exception as exc_sync:
    # O monitor é informativo; uma falha de consulta não interrompe o portal.
    st.session_state["sin_portal_global_refresh_erro"] = str(exc_sync)


def _resolver_pagina_pasta(palavras_chave: tuple[str, ...], fallback_path: str) -> str:
    if os.path.isdir("pages"):
        for fname in sorted(os.listdir("pages")):
            if fname.endswith(".py") and not fname.startswith("__"):
                nome_norm = norm_text(fname)
                if any(kw in nome_norm for kw in palavras_chave):
                    return os.path.join("pages", fname)
    return fallback_path


# ==============================================================================
# 2) ROTEAMENTO DO PORTAL (EXECUTADO SOMENTE APÓS LOGIN CONFIRMADO)
#    - Módulos de Conciliação Recebíveis e Recalendarização de Cartões em
#      arquivos independentes, sem inflar o app.py
# ==============================================================================
pag_principal = st.Page(
    pagina_montar_dados_adquirentes,
    title=titulo_menu_fluxo("montar_dados", "Montar Dados Adquirentes"),
    default=True,
)
pag_validacao_equals = st.Page(
    _resolver_pagina_pasta(
        ("CONCILIACAO", "MULTI_BASE", "MULTI BASE", "EQUALS"),
        os.path.join("pages", "2_Conciliacao_Multi_Base.py"),
    ),
    title=titulo_menu_fluxo("validacao_equals", "Validação Equals"),
)
pag_validacao_baixa = st.Page(
    pagina_validacao_baixa_automatica,
    title=titulo_menu_fluxo("validacao_baixa_automatica", "Validação de Baixa Automática (FBL5N)"),
)
pag_fb75 = st.Page(
    "fb75_page.py",
    title=titulo_menu_fluxo("fb75", "Lançamento SAP (FB75)"),
)
pag_validacao_sap = st.Page(
    _resolver_pagina_pasta(
        ("VALIDACAO", "FBL3N", "FBL5N", "BAIXA"),
        os.path.join("pages", "3_Validacao_Baixa_FBL3N_FBL5N.py"),
    ),
    title=titulo_menu_fluxo("validacao_sap", "CHECK DAS BAIXAS SAP (FBL3N + FBL5N)"),
)

# Subitens do menu "Conciliação Recebíveis" em arquivos independentes
pag_baixa_recebimento = st.Page(
    "baixa_recebimento_page.py",
    title="Baixa de Recebimento",
)
pag_extratos_cartoes = st.Page(
    "extratos_cartoes_page.py",
    title="Extratos de Cartões",
)
pag_provisao_tarifas = st.Page(
    "provisao_tarifas_cartao_page.py",
    title="Provisão de Tarifas de Cartão",
)

# Subitem do menu "Recalendarização de Cartões"
pag_validacao_recalendarizacao = st.Page(
    "validacao_recalendarizacao_page.py",
    title=titulo_menu_fluxo("recalendarizacao", "Recalendarização"),
)
pag_validacao_sap_adq = st.Page(
    "Validacao_SAP_X_ADQ.py",
    title=titulo_menu_fluxo("validacao_sap_adq", "Validação SAP x ADQ"),
)
pag_indicador_semanal = st.Page(
    "indicador_semanal.py",
    title="Indicador Semanal",
)

menus_portal = {
    "GESTÃO E FECHAMENTO": [
        pag_indicador_semanal,
    ],
    "Conciliação e Recalendarização de Cartão": [
        pag_principal,
        pag_validacao_equals,
        pag_validacao_baixa,
        pag_fb75,
        pag_validacao_sap,
        pag_validacao_recalendarizacao,
        pag_validacao_sap_adq,
    ],
    "CONCILIAÇÃO RECEBÍVEIS": [
        pag_baixa_recebimento,
        pag_extratos_cartoes,
        pag_provisao_tarifas,
    ],
}

nav = st.navigation(menus_portal, position="sidebar")

# A Validação de Baixa Automática é uma página callable dentro do app.py. Quando
# a retomada histórica apontar para ela, direciona diretamente para o st.Page correspondente.
_etapa_retomada_pendente = st.session_state.pop("sin_indicador_retomar_etapa", None)
if _etapa_retomada_pendente == "validacao_baixa_automatica":
    st.switch_page(pag_validacao_baixa)

# Páginas modulares autônomas já gerenciam o próprio cabeçalho, sidebar e rodapé
paginas_modulares = {
    pag_fb75,
    pag_baixa_recebimento,
    pag_extratos_cartoes,
    pag_provisao_tarifas,
    pag_validacao_recalendarizacao,
    pag_validacao_sap_adq,
    pag_indicador_semanal,
}
if nav not in paginas_modulares:
    aplicar_tema_sin()
    st.markdown(SIN_EXTRA_CSS, unsafe_allow_html=True)
    with st.sidebar:
        renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()

nav.run()