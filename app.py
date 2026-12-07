import hmac
import io
import os
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple

import openpyxl
import pandas as pd
import streamlit as st

try:
    from supabase import Client, create_client
    SUPABASE_DISPONIVEL = True
except ImportError:
    SUPABASE_DISPONIVEL = False


# ==============================================================================
# CONFIGURAÇÃO INICIAL E IDENTIDADE VISUAL CORPORATIVA (S.I.N. IMPLANT SYSTEM)
# ==============================================================================
st.set_page_config(
    page_title="Portal Financeiro & Automação SAP | S.I.N. Implant System",
    page_icon="💠",
    layout="wide",
    initial_sidebar_state="expanded",
)

DEPARA_CONTAS_PADRAO: Dict[str, str] = {
    "AMEX": "112023",
    "VISA": "112025",
    "MASTER": "112026",
    "ELO": "112028",
}

MAPA_CLIENTE_FBL5N_BANDEIRA: Dict[str, str] = {
    "123323": "AMEX",
    "123324": "VISA",
    "123321": "MASTER",
    "123326": "ELO",
    "123364": "DINERS",
}


def aplicar_estilo_corporativo() -> None:
    st.markdown(
        """
        <style>
        :root {
            --sin-navy: #0A192F;
            --sin-royal: #00529B;
            --sin-petrol: #1B4965;
            --sin-cyan: #00A8E8;
            --sin-bg: #F4F7FB;
            --sin-card: #FFFFFF;
            --sin-text: #1E293B;
            --sin-muted: #64748B;
            --sin-border: #E2E8F0;
        }
        .stApp {
            background-color: var(--sin-bg);
            color: var(--sin-text);
        }
        section[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #0A192F 0%, #0F294A 65%, #1B4965 100%);
            color: #FFFFFF;
        }
        section[data-testid="stSidebar"] * {
            color: #F8FAFC !important;
        }
        section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] * {
            color: #0F172A !important;
        }
        section[data-testid="stSidebar"] input {
            color: #0F172A !important;
        }
        .sin-header {
            background: linear-gradient(135deg, #0A192F 0%, #00529B 60%, #0088CC 100%);
            padding: 1.4rem 1.8rem;
            border-radius: 12px;
            color: #FFFFFF;
            margin-bottom: 1.4rem;
            box-shadow: 0 6px 18px rgba(10, 25, 47, 0.14);
            border-left: 6px solid #00A8E8;
        }
        .sin-header h1 {
            margin: 0;
            font-size: 1.55rem;
            font-weight: 700;
            letter-spacing: -0.01em;
            color: #FFFFFF;
        }
        .sin-header p {
            margin: 0.35rem 0 0 0;
            font-size: 0.92rem;
            color: #E0F2FE;
        }
        .kpi-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-top: 4px solid #00529B;
            border-radius: 10px;
            padding: 1rem 1.2rem;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
        }
        .kpi-card.cyan { border-top-color: #00A8E8; }
        .kpi-card.green { border-top-color: #10B981; }
        .kpi-card.amber { border-top-color: #F59E0B; }
        .kpi-title {
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            color: #64748B;
            letter-spacing: 0.04em;
            margin-bottom: 0.35rem;
        }
        .kpi-value {
            font-size: 1.5rem;
            font-weight: 700;
            color: #0A192F;
            line-height: 1.2;
        }
        .kpi-sub {
            font-size: 0.78rem;
            color: #64748B;
            margin-top: 0.25rem;
        }
        .login-box {
            max-width: 440px;
            margin: 3rem auto;
            background: #FFFFFF;
            padding: 2.2rem;
            border-radius: 14px;
            border: 1px solid #E2E8F0;
            border-top: 5px solid #00529B;
            box-shadow: 0 10px 28px rgba(10, 25, 47, 0.10);
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header(titulo: str, subtitulo: str) -> None:
    st.markdown(
        f"""
        <div class="sin-header">
            <h1>{titulo}</h1>
            <p>{subtitulo}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(titulo: str, valor: str, subtitulo: str = "", variant: str = "") -> None:
    cls = f"kpi-card {variant}".strip()
    st.markdown(
        f"""
        <div class="{cls}">
            <div class="kpi-title">{titulo}</div>
            <div class="kpi-value">{valor}</div>
            <div class="kpi-sub">{subtitulo}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ==============================================================================
# AUTENTICAÇÃO UNIFICADA (SUPABASE AUTH + FALLBACK STREAMLIT SECRETS)
# ==============================================================================
def _obter_cliente_supabase() -> Optional["Client"]:
    if not SUPABASE_DISPONIVEL:
        return None
    url = ""
    key = ""
    if "supabase" in st.secrets:
        url = str(st.secrets["supabase"].get("url", "") or st.secrets["supabase"].get("SUPABASE_URL", ""))
        key = str(st.secrets["supabase"].get("key", "") or st.secrets["supabase"].get("SUPABASE_KEY", ""))
    if not url:
        url = os.getenv("SUPABASE_URL", "")
    if not key:
        key = os.getenv("SUPABASE_KEY", "")
    if url and key:
        try:
            return create_client(url, key)
        except Exception:
            return None
    return None


def _autenticar_credenciais(usuario_ou_email: str, senha: str) -> Tuple[bool, str]:
    identificador = usuario_ou_email.strip()
    if not identificador or not senha:
        return False, "Informe usuário/e-mail e senha."

    sb_client = _obter_cliente_supabase()
    if sb_client is not None and "@" in identificador:
        try:
            res = sb_client.auth.sign_in_with_password({"email": identificador, "password": senha})
            if res and getattr(res, "user", None):
                nome_exibicao = res.user.email or identificador
                return True, nome_exibicao
        except Exception:
            pass

    if "auth" in st.secrets:
        usuarios_secrets = st.secrets["auth"]
        for user_key, stored_pwd in usuarios_secrets.items():
            if hmac.compare_digest(identificador.lower(), str(user_key).strip().lower()):
                if hmac.compare_digest(senha, str(stored_pwd)):
                    return True, str(user_key).strip()

    return False, "Credenciais inválidas. Verifique seu usuário/e-mail e senha corporativa."


def verificar_autenticacao() -> str:
    if st.session_state.get("autenticado") and st.session_state.get("usuario_logado"):
        return st.session_state["usuario_logado"]

    st.markdown(
        """
        <div class="login-box">
            <div style="text-align:center; margin-bottom:1.2rem;">
                <div style="font-size:0.8rem; font-weight:700; color:#00529B; letter-spacing:0.08em;">
                    S.I.N. IMPLANT SYSTEM • CONTAS A RECEBER
                </div>
                <h2 style="margin:0.3rem 0 0.2rem 0; color:#0A192F; font-size:1.35rem;">
                    Portal de Conciliação & Automação SAP
                </h2>
                <p style="margin:0; color:#64748B; font-size:0.85rem;">
                    Acesso restrito aos analistas financeiros autorizados
                </p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    _, col_centro, _ = st.columns([1, 1.3, 1])
    with col_centro:
        with st.form("form_login_sin", clear_on_submit=False):
            usuario = st.text_input("E-mail ou Usuário Corporativo", placeholder="analista@sinimplantsystem.com.br")
            senha = st.text_input("Senha", type="password", placeholder="••••••••")
            submitted = st.form_submit_button("Entrar no Sistema", use_container_width=True, type="primary")
            if submitted:
                ok, msg = _autenticar_credenciais(usuario, senha)
                if ok:
                    st.session_state["autenticado"] = True
                    st.session_state["usuario_logado"] = msg
                    st.rerun()
                else:
                    st.error(msg)

    st.stop()


# ==============================================================================
# UTILITÁRIOS DE SANITIZAÇÃO, NORMALIZAÇÃO E CÁLCULO DECIMAL
# ==============================================================================
def sanitizar_codigo_numerico(valor: object) -> str:
    """Remove sufixo '.0' de números vindos do Excel e preserva alfanuméricos limpos."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return ""
    s = str(valor).strip()
    if s.lower() in ("nan", "none", "nat", ""):
        return ""
    if re.match(r"^-?\d+\.0+$", s):
        s = s.split(".")[0]
    return s


def normalizar_comprovante_10_digitos(valor: object) -> str:
    """Decodifica notação científica via Decimal e extrai os 10 primeiros caracteres."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return ""
    s = str(valor).strip()
    if not s or s.lower() in ("nan", "none"):
        return ""
    try:
        if "e" in s.lower() or re.match(r"^\d+(\.\d+)?$", s.replace(",", ".")):
            d = Decimal(s.replace(",", "."))
            s_int = format(d.to_integral_value(rounding=ROUND_HALF_UP), "f")
            return s_int[:10]
    except (InvalidOperation, ValueError):
        pass
    apenas_digitos = re.sub(r"\D", "", s)
    if apenas_digitos:
        return apenas_digitos[:10]
    return s[:10]


def normalizar_bandeira(valor: object) -> str:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return ""
    s = str(valor).strip().upper()
    if not s or s in ("NAN", "NONE"):
        return ""
    if "AMEX" in s or "AMERICAN" in s:
        return "AMEX"
    if "VISA" in s:
        return "VISA"
    if "MASTER" in s:
        return "MASTER"
    if "ELO" in s:
        return "ELO"
    if "DINERS" in s:
        return "DINERS"
    if "HIPER" in s:
        return "HIPER"
    return re.sub(r"[^A-Z0-9]", "", s)


def normalizar_operadora(valor: object) -> str:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return ""
    s = re.sub(r"[^A-Z0-9]", "", str(valor).strip().upper())
    if "GETNET" in s:
        return "GETNET"
    if "STONE" in s:
        return "STONE"
    if "PAGARME" in s:
        return "PAGARME"
    if "REDE" in s:
        return "REDE"
    if "CIELO" in s:
        return "CIELO"
    return s


def parse_decimal_monetario(valor: object) -> Optional[Decimal]:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    if isinstance(valor, Decimal):
        return valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if isinstance(valor, (int, float)):
        return Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    s = str(valor).strip()
    if not s or s.lower() in ("nan", "none", "-"):
        return None
    s = re.sub(r"[R$\s]", "", s)
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return Decimal(s).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None


def formatar_brl(valor: Decimal) -> str:
    v = valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    negativo = v < 0
    v_abs = abs(v)
    inteiro, dec = f"{v_abs:.2f}".split(".")
    inteiro_fmt = f"{int(inteiro):,}".replace(",", ".")
    return f"{'-' if negativo else ''}R$ {inteiro_fmt},{dec}"


def formatar_numero_sap(valor: Decimal) -> str:
    v = valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    negativo = v < 0
    v_abs = abs(v)
    inteiro, dec = f"{v_abs:.2f}".split(".")
    inteiro_fmt = f"{int(inteiro):,}".replace(",", ".")
    return f"{'-' if negativo else ''}{inteiro_fmt},{dec}"


def parse_data_padrao(valor: object) -> Optional[pd.Timestamp]:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    if isinstance(valor, (pd.Timestamp, datetime)):
        return pd.Timestamp(valor).normalize()
    s = str(valor).strip()
    if not s or s.lower() in ("nan", "nat", "none", "-"):
        return None
    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
        dt = pd.to_datetime(s[:10], format="%Y-%m-%d", errors="coerce")
    else:
        dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
    if pd.isna(dt):
        return None
    return pd.Timestamp(dt).normalize()


def ratear_parcelas_decimal(valor_total: Decimal, qtd_parcelas: int) -> List[Decimal]:
    """Divide valor_total em qtd_parcelas exatas, somando eventual resíduo de centavos na última parcela."""
    if qtd_parcelas <= 1:
        return [valor_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)]
    n = Decimal(qtd_parcelas)
    parcela_base = (valor_total / n).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    parcelas = [parcela_base for _ in range(qtd_parcelas)]
    diferenca = valor_total - (parcela_base * n)
    parcelas[-1] = (parcelas[-1] + diferenca).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return parcelas


def ler_aba_dados_adquirentes(
    file_bytes: bytes,
    nome_aba_preferencial: str = "Dados_Adquirentes",
) -> Tuple[pd.DataFrame, str, int]:
    """
    Lê a aba Dados_Adquirentes de um .xlsm/.xlsx em modo read_only,
    detectando automaticamente a linha de cabeçalho nas primeiras 30 linhas.
    """
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
    aba_escolhida = nome_aba_preferencial if nome_aba_preferencial in wb.sheetnames else wb.sheetnames[0]
    ws = wb[aba_escolhida]

    colunas_chave = {"PEDIDOS", "TRANSACAO", "VALOR", "BANDEIRA", "PARCELAS", "STATUS"}
    header_row_1based: Optional[int] = None
    headers: List[str] = []
    todas_linhas = []

    for idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
        todas_linhas.append(row)
        if header_row_1based is None and idx <= 30:
            norm = [str(c).strip().upper() if c is not None else "" for c in row]
            if colunas_chave.issubset(set(norm)):
                header_row_1based = idx
                headers = [str(c).strip() if c is not None else f"COL_{i}" for i, c in enumerate(row)]

    wb.close()

    if header_row_1based is None:
        raise ValueError(
            f"Não foi possível localizar o cabeçalho obrigatório ({', '.join(sorted(colunas_chave))}) "
            f"nas primeiras 30 linhas da aba '{aba_escolhida}'."
        )

    dados = []
    linhas_excel_originais = []
    for offset, row in enumerate(todas_linhas[header_row_1based:], start=header_row_1based + 1):
        fatia = list(row[: len(headers)])
        if len(fatia) < len(headers):
            fatia.extend([None] * (len(headers) - len(fatia)))
        if any(v is not None and str(v).strip() != "" for v in fatia):
            dados.append(fatia)
            linhas_excel_originais.append(offset)

    df = pd.DataFrame(dados, columns=headers)
    df["_EXCEL_ROW"] = linhas_excel_originais
    return df, aba_escolhida, header_row_1based


# ==============================================================================
# MOTOR COMPARTILHADO DE LEITURA E CONCILIAÇÃO CRUZADA (XLSM × CSV - 7 ETAPAS)
# ==============================================================================
def ler_csv_operadora_inteligente(file_bytes: bytes) -> pd.DataFrame:
    """Detecta codificação (UTF-8, CP1252, Latin-1) e delimitador (; ou ,) do extrato CSV."""
    texto = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            texto = file_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if texto is None:
        texto = file_bytes.decode("latin-1", errors="replace")

    primeiras_linhas = "\n".join(texto.splitlines()[:10])
    sep = ";" if primeiras_linhas.count(";") >= primeiras_linhas.count(",") else ","
    return pd.read_csv(io.StringIO(texto), sep=sep, dtype=str)


def _mapear_colunas_extrato_csv(df_csv: pd.DataFrame) -> Dict[str, str]:
    mapa: Dict[str, str] = {}
    for col in df_csv.columns:
        c_up = str(col).strip().upper()
        if "AUTORIZA" in c_up and "auth" not in mapa:
            mapa["auth"] = col
        elif ("COMPROVANTE" in c_up or "NSU" in c_up or "CV" in c_up) and "comprovante" not in mapa:
            mapa["comprovante"] = col
        elif ("DATA DA VENDA" in c_up or "DATA VENDA" in c_up or "TRANSACAO" in c_up) and "data_venda" not in mapa:
            mapa["data_venda"] = col
        elif ("OPERADORA" in c_up or "ADQUIRENTE" in c_up) and "operadora" not in mapa:
            mapa["operadora"] = col
        elif ("VALOR BRUTO" in c_up or c_up == "VALOR") and "valor_bruto" not in mapa:
            mapa["valor_bruto"] = col
        elif ("PREVIS" in c_up and "PAGAMENTO" in c_up) and "previsao" not in mapa:
            mapa["previsao"] = col
        elif "BANDEIRA" in c_up and "bandeira" not in mapa:
            mapa["bandeira"] = col
    return mapa


def preparar_extrato_csv_consolidado(arqs_csv: List[object]) -> pd.DataFrame:
    lista_csv = []
    for f_csv in arqs_csv:
        df_tmp = ler_csv_operadora_inteligente(f_csv.getvalue())
        df_tmp["_ARQUIVO_CSV"] = f_csv.name
        lista_csv.append(df_tmp)

    df_extrato = pd.concat(lista_csv, ignore_index=True)
    mapa_cols = _mapear_colunas_extrato_csv(df_extrato)

    obrigatorias_csv = ["auth", "data_venda", "valor_bruto"]
    faltantes = [k for k in obrigatorias_csv if k not in mapa_cols]
    if faltantes:
        raise ValueError(f"Colunas essenciais não identificadas no(s) CSV(s): {', '.join(faltantes)}")

    df_extrato["_AUTH_NORM"] = df_extrato[mapa_cols["auth"]].apply(sanitizar_codigo_numerico)
    df_extrato["_AUTH_NOZERO"] = df_extrato["_AUTH_NORM"].str.lstrip("0")
    df_extrato["_DATA_NORM"] = df_extrato[mapa_cols["data_venda"]].apply(parse_data_padrao)
    df_extrato["_VALOR_DEC"] = df_extrato[mapa_cols["valor_bruto"]].apply(parse_decimal_monetario)
    df_extrato["_COMP10"] = (
        df_extrato[mapa_cols["comprovante"]].apply(normalizar_comprovante_10_digitos)
        if "comprovante" in mapa_cols
        else ""
    )
    df_extrato["_OP_NORM"] = (
        df_extrato[mapa_cols["operadora"]].apply(normalizar_operadora)
        if "operadora" in mapa_cols
        else ""
    )
    df_extrato["_PREV_DATA"] = (
        df_extrato[mapa_cols["previsao"]].apply(parse_data_padrao)
        if "previsao" in mapa_cols
        else pd.NaT
    )
    return df_extrato


def executar_batimento_xlsm_csv(
    df_adq: pd.DataFrame,
    df_extrato: pd.DataFrame,
    depara_contas: Dict[str, str],
    filtro_status: Optional[str] = None,
    exigir_confirmada: bool = False,
) -> Tuple[List[Dict[str, object]], pd.DataFrame, pd.DataFrame]:
    """
    Executa as 7 etapas do batimento cruzado XLSM × CSV:
    1. Integridade cadastral (Cliente SAP, Conta Razão, Pedido, Valor > 0)
    2. Chave de Autorização (PEDIDOS == NÚMERO DE AUTORIZAÇÃO, com fallback sem zeros à esquerda)
    3. Comprovante em 10 dígitos (REF. HOST2 vs Nº COMPROVANTE DE VENDAS)
    4. Data da venda exata (TRANSACAO == DATA DA VENDA)
    5. Operadora normalizada (ADQUIRENTE == OPERADORA DO CARTÃO)
    6. Ordenação por PREVISÃO DE PAGAMENTO e batimento de quantidade de parcelas
    7. Valor Bruto total com tolerância de centavos e ajuste residual na última parcela
    """
    df_work = df_adq.copy()
    if filtro_status:
        df_work = df_work[
            df_work["STATUS"].astype(str).str.strip().str.lower() == filtro_status.strip().lower()
        ].copy()
    if exigir_confirmada and "STATUS TRANSACAO" in df_work.columns:
        df_work = df_work[
            df_work["STATUS TRANSACAO"].astype(str).str.strip().str.lower() == "confirmada"
        ].copy()

    lancamentos_prontos: List[Dict[str, object]] = []
    linhas_conciliadas = []
    linhas_divergentes = []

    for _, row in df_work.iterrows():
        linha_excel = int(row["_EXCEL_ROW"])
        cliente_sap = re.sub(r"\D", "", sanitizar_codigo_numerico(row.get("SAP")))
        bandeira_norm = normalizar_bandeira(row.get("BANDEIRA"))
        conta_razao = depara_contas.get(bandeira_norm, "")
        ped = sanitizar_codigo_numerico(row.get("PEDIDOS"))
        ped_nz = ped.lstrip("0")
        dt_adq = parse_data_padrao(row.get("TRANSACAO"))
        val_adq = parse_decimal_monetario(row.get("VALOR")) or Decimal("0.00")
        op_adq = normalizar_operadora(row.get("ADQUIRENTE"))
        comp_adq = normalizar_comprovante_10_digitos(row.get("REF. HOST2") or row.get("REF. HOST"))
        try:
            parc_adq = max(1, int(float(row.get("PARCELAS", 1) or 1)))
        except (ValueError, TypeError):
            parc_adq = 1

        data_sap = dt_adq.strftime("%d.%m.%Y") if dt_adq is not None else ""
        data_br = dt_adq.strftime("%d/%m/%Y") if dt_adq is not None else ""

        # Etapa 1: Integridade cadastral
        erros_et1 = []
        if not cliente_sap or not cliente_sap.isdigit():
            erros_et1.append("Cliente SAP inválido")
        if not conta_razao:
            erros_et1.append(f"Bandeira '{bandeira_norm}' sem Conta Razão")
        if not ped:
            erros_et1.append("Pedido/Autorização vazio")
        if val_adq <= Decimal("0.00"):
            erros_et1.append("Valor <= 0")
        if dt_adq is None:
            erros_et1.append("Data da transação inválida")

        if erros_et1:
            linhas_divergentes.append(
                {
                    "Linha Excel": linha_excel,
                    "Data": data_br,
                    "Cliente SAP": cliente_sap,
                    "Pedido / Auth": ped,
                    "Adquirente": row.get("ADQUIRENTE", ""),
                    "Bandeira": bandeira_norm,
                    "Parcelas XLSM": parc_adq,
                    "Valor XLSM": float(val_adq),
                    "Parcelas CSV": 0,
                    "Valor CSV": 0.0,
                    "Status XLSM": row.get("STATUS", ""),
                    "Etapa da Falha": "Etapa 1 — Integridade Cadastral",
                    "Diagnóstico": " | ".join(erros_et1),
                }
            )
            continue

        # Etapa 2: Chave de Autorização
        sub = df_extrato[
            (df_extrato["_AUTH_NORM"] == ped)
            | ((ped_nz != "") & (df_extrato["_AUTH_NOZERO"] == ped_nz))
        ].copy()

        if sub.empty:
            linhas_divergentes.append(
                {
                    "Linha Excel": linha_excel,
                    "Data": data_br,
                    "Cliente SAP": cliente_sap,
                    "Pedido / Auth": ped,
                    "Adquirente": row.get("ADQUIRENTE", ""),
                    "Bandeira": bandeira_norm,
                    "Parcelas XLSM": parc_adq,
                    "Valor XLSM": float(val_adq),
                    "Parcelas CSV": 0,
                    "Valor CSV": 0.0,
                    "Status XLSM": row.get("STATUS", ""),
                    "Etapa da Falha": "Etapa 2 — Chave de Autorização",
                    "Diagnóstico": "Autorização não localizada no extrato CSV",
                }
            )
            continue

        # Etapa 3: Comprovante em 10 dígitos (quando preenchido em ambos)
        if comp_adq and sub["_COMP10"].str.len().gt(0).any():
            sub_comp = sub[sub["_COMP10"] == comp_adq]
            if sub_comp.empty:
                linhas_divergentes.append(
                    {
                        "Linha Excel": linha_excel,
                        "Data": data_br,
                        "Cliente SAP": cliente_sap,
                        "Pedido / Auth": ped,
                        "Adquirente": row.get("ADQUIRENTE", ""),
                        "Bandeira": bandeira_norm,
                        "Parcelas XLSM": parc_adq,
                        "Valor XLSM": float(val_adq),
                        "Parcelas CSV": len(sub),
                        "Valor CSV": float(sum((v for v in sub["_VALOR_DEC"] if v is not None), Decimal("0.00"))),
                        "Status XLSM": row.get("STATUS", ""),
                        "Etapa da Falha": "Etapa 3 — Comprovante (10 dígitos)",
                        "Diagnóstico": f"Comprovante divergente (XLSM 10d: {comp_adq})",
                    }
                )
                continue
            sub = sub_comp

        # Etapa 4: Data da venda exata
        sub_dt = sub[sub["_DATA_NORM"] == dt_adq]
        if sub_dt.empty:
            linhas_divergentes.append(
                {
                    "Linha Excel": linha_excel,
                    "Data": data_br,
                    "Cliente SAP": cliente_sap,
                    "Pedido / Auth": ped,
                    "Adquirente": row.get("ADQUIRENTE", ""),
                    "Bandeira": bandeira_norm,
                    "Parcelas XLSM": parc_adq,
                    "Valor XLSM": float(val_adq),
                    "Parcelas CSV": len(sub),
                    "Valor CSV": float(sum((v for v in sub["_VALOR_DEC"] if v is not None), Decimal("0.00"))),
                    "Status XLSM": row.get("STATUS", ""),
                    "Etapa da Falha": "Etapa 4 — Data da Venda",
                    "Diagnóstico": "Data da venda divergente entre XLSM e CSV",
                }
            )
            continue
        sub = sub_dt

        # Etapa 5: Operadora normalizada
        if op_adq and sub["_OP_NORM"].str.len().gt(0).any():
            sub_op = sub[sub["_OP_NORM"] == op_adq]
            if sub_op.empty:
                linhas_divergentes.append(
                    {
                        "Linha Excel": linha_excel,
                        "Data": data_br,
                        "Cliente SAP": cliente_sap,
                        "Pedido / Auth": ped,
                        "Adquirente": row.get("ADQUIRENTE", ""),
                        "Bandeira": bandeira_norm,
                        "Parcelas XLSM": parc_adq,
                        "Valor XLSM": float(val_adq),
                        "Parcelas CSV": len(sub),
                        "Valor CSV": float(sum((v for v in sub["_VALOR_DEC"] if v is not None), Decimal("0.00"))),
                        "Status XLSM": row.get("STATUS", ""),
                        "Etapa da Falha": "Etapa 5 — Operadora/Adquirente",
                        "Diagnóstico": f"Operadora divergente (XLSM: {op_adq} | CSV: {', '.join(sorted(set(sub['_OP_NORM'])))})",
                    }
                )
                continue
            sub = sub_op

        # Etapas 6 e 7: Ordenação por Previsão de Pagamento, Parcelas e Valor Bruto
        sub = sub.sort_values(by=["_PREV_DATA"], na_position="last").reset_index(drop=True)
        qtd_csv = len(sub)
        valores_csv = [v for v in sub["_VALOR_DEC"] if v is not None]
        soma_csv = sum(valores_csv, Decimal("0.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        if qtd_csv != parc_adq or abs(soma_csv - val_adq) > Decimal("0.02"):
            linhas_divergentes.append(
                {
                    "Linha Excel": linha_excel,
                    "Data": data_br,
                    "Cliente SAP": cliente_sap,
                    "Pedido / Auth": ped,
                    "Adquirente": row.get("ADQUIRENTE", ""),
                    "Bandeira": bandeira_norm,
                    "Parcelas XLSM": parc_adq,
                    "Valor XLSM": float(val_adq),
                    "Parcelas CSV": qtd_csv,
                    "Valor CSV": float(soma_csv),
                    "Status XLSM": row.get("STATUS", ""),
                    "Etapa da Falha": "Etapas 6/7 — Parcelas e Valor Bruto",
                    "Diagnóstico": f"Divergência Parcelas/Valor (XLSM: {parc_adq}x {formatar_brl(val_adq)} | CSV: {qtd_csv}x {formatar_brl(soma_csv)})",
                }
            )
            continue

        # Ajuste residual de centavos na última parcela para garantir soma 100% exata com val_adq
        parcelas_ajustadas = list(valores_csv)
        diferenca_centavos = val_adq - sum(parcelas_ajustadas, Decimal("0.00"))
        if diferenca_centavos != Decimal("0.00"):
            parcelas_ajustadas[-1] = (parcelas_ajustadas[-1] + diferenca_centavos).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )

        itens_sap = []
        for idx_p, val_parc in enumerate(parcelas_ajustadas):
            prev_dt = sub.loc[idx_p, "_PREV_DATA"]
            data_prev_str = prev_dt.strftime("%d/%m/%Y") if pd.notna(prev_dt) else data_br
            op_item = sub.loc[idx_p, "_OP_NORM"] or op_adq
            atrib_item = f"{bandeira_norm} {data_prev_str}".strip()[:18]
            texto_item = str(op_item).strip().upper()[:50]
            itens_sap.append(
                {
                    "valor_fmt": formatar_numero_sap(val_parc),
                    "atribuicao": atrib_item,
                    "texto_item": texto_item,
                }
            )

        lancamentos_prontos.append(
            {
                "linha_excel": linha_excel,
                "cliente_sap": cliente_sap,
                "data_doc": data_sap,
                "ref_pedido": ped[:16],
                "valor_total_dec": val_adq,
                "valor_total_fmt": formatar_numero_sap(val_adq),
                "texto_cab": f"CRÉDITO {bandeira_norm}"[:50],
                "conta_razao": conta_razao,
                "parcelas_qtd": len(itens_sap),
                "itens_sap": itens_sap,
            }
        )

        linhas_conciliadas.append(
            {
                "Linha Excel": linha_excel,
                "Data": data_br,
                "Cliente SAP": cliente_sap,
                "Pedido / Auth": ped,
                "Adquirente": op_adq or row.get("ADQUIRENTE", ""),
                "Bandeira": bandeira_norm,
                "Conta Razão": conta_razao,
                "Parcelas": len(itens_sap),
                "Valor Total": formatar_brl(val_adq),
                "Status XLSM": row.get("STATUS", ""),
                "Situação": "Conciliado 100%",
            }
        )

    return lancamentos_prontos, pd.DataFrame(linhas_conciliadas), pd.DataFrame(linhas_divergentes)


# ==============================================================================
# PÁGINA 1 — ETAPA 1: CONCILIAÇÃO ADQUIRENTES × EXTRATOS DE OPERADORAS
# ==============================================================================
def pagina_etapa_1() -> None:
    render_header(
        "Etapa 1 — Conciliação Adquirentes × Extratos de Operadoras",
        "Batimento analítico em 7 etapas entre o controle interno (Dados_Adquirentes) e os extratos CSV das adquirentes.",
    )

    col_up1, col_up2 = st.columns(2)
    with col_up1:
        arq_xlsm = st.file_uploader(
            "1. Planilha Controle de Adquirentes (.xlsm / .xlsx)",
            type=["xlsm", "xlsx"],
            key="etapa1_xlsm",
        )
    with col_up2:
        arqs_csv = st.file_uploader(
            "2. Extrato(s) Analítico(s) das Operadoras (.csv)",
            type=["csv"],
            accept_multiple_files=True,
            key="etapa1_csv",
        )

    if not arq_xlsm or not arqs_csv:
        st.info("Carregue a planilha de adquirentes (.xlsm/.xlsx) e ao menos um extrato CSV para iniciar o batimento da Etapa 1.")
        return

    try:
        df_adq, aba_usada, _ = ler_aba_dados_adquirentes(arq_xlsm.getvalue())
        df_extrato = preparar_extrato_csv_consolidado(arqs_csv)
        _, df_conc, df_div = executar_batimento_xlsm_csv(
            df_adq=df_adq,
            df_extrato=df_extrato,
            depara_contas=DEPARA_CONTAS_PADRAO,
        )
    except Exception as exc:
        st.error(f"Erro ao processar Etapa 1: {exc}")
        return

    total_analisado = len(df_conc) + len(df_div)
    c1, c2, c3 = st.columns(3)
    with c1:
        render_kpi_card("Registros Analisados", f"{total_analisado:,}".replace(",", "."), f"Aba: {aba_usada}")
    with c2:
        render_kpi_card("Conciliados 100%", f"{len(df_conc):,}".replace(",", "."), "Batimento completo com CSV", "green")
    with c3:
        render_kpi_card("Divergências / Pendentes", f"{len(df_div):,}".replace(",", "."), "Segregados para análise", "amber")

    tab_ok, tab_nok = st.tabs(
        [
            f"Conciliados 100% ({len(df_conc)})",
            f"Divergências e Pendências ({len(df_div)})",
        ]
    )
    with tab_ok:
        st.dataframe(df_conc, use_container_width=True, hide_index=True)
    with tab_nok:
        st.dataframe(df_div, use_container_width=True, hide_index=True)

    buf_et1 = io.BytesIO()
    with pd.ExcelWriter(buf_et1, engine="openpyxl") as writer:
        df_conc.to_excel(writer, index=False, sheet_name="Conciliados_100")
        df_div.to_excel(writer, index=False, sheet_name="Divergencias_Conciliacao")
    st.download_button(
        label="Baixar Relatório Etapa 1 — Conciliados e Divergências (.xlsx)",
        data=buf_et1.getvalue(),
        file_name=f"conciliacao_etapa1_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
    )


# ==============================================================================
# PÁGINA 2 — ETAPA 2 (ATUALIZADA): VALIDAÇÃO FBL5N × XLSM -> BAIXA AUTOMÁTICA
# ==============================================================================
def _extrair_bandeira_fbl5n(row: pd.Series) -> str:
    atrib = normalizar_bandeira(row.get("Atribuição"))
    if atrib in ("AMEX", "VISA", "MASTER", "ELO", "DINERS", "HIPER"):
        return atrib
    texto = normalizar_bandeira(row.get("Texto"))
    if texto in ("AMEX", "VISA", "MASTER", "ELO", "DINERS", "HIPER"):
        return texto
    cli = sanitizar_codigo_numerico(row.get("Cliente"))
    return MAPA_CLIENTE_FBL5N_BANDEIRA.get(cli, "")


def carregar_e_sanitizar_fbl5n(file_bytes: bytes, nome_arquivo: str) -> pd.DataFrame:
    """
    Lê o relatório exportado da FBL5N (.xlsx, .xls ou .csv), localiza o cabeçalho,
    descarta linhas de subtotal/totalização do SAP e normaliza os campos de cruzamento.
    """
    if nome_arquivo.lower().endswith(".csv"):
        df_raw = ler_csv_operadora_inteligente(file_bytes)
    else:
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        rows = list(ws.iter_rows(values_only=True))
        wb.close()

        header_idx = 0
        for i, r in enumerate(rows[:20]):
            r_up = {str(v).strip().upper() for v in r if v is not None}
            if {"CLIENTE", "DATA DO DOCUMENTO", "MONTANTE EM MOEDA INTERNA"}.issubset(r_up) or (
                "ATRIBUIÇÃO" in r_up and "MONTANTE EM MOEDA INTERNA" in r_up
            ):
                header_idx = i
                break

        headers = [
            str(c).strip() if c is not None else f"COL_{idx}"
            for idx, c in enumerate(rows[header_idx])
        ]
        dados = []
        for r in rows[header_idx + 1 :]:
            fatia = list(r[: len(headers)])
            if len(fatia) < len(headers):
                fatia.extend([None] * (len(headers) - len(fatia)))
            if any(v is not None and str(v).strip() != "" for v in fatia):
                dados.append(fatia)
        df_raw = pd.DataFrame(dados, columns=headers)

    col_auth = next((c for c in df_raw.columns if "AUTORIZA" in str(c).upper()), None)
    col_data = next(
        (c for c in df_raw.columns if "DATA DO DOCUMENTO" in str(c).upper() or "DATA DOC" in str(c).upper()),
        None,
    )
    col_valor = next((c for c in df_raw.columns if "MONTANTE" in str(c).upper() or "VALOR" in str(c).upper()), None)
    col_atrib = next((c for c in df_raw.columns if "ATRIBUI" in str(c).upper()), None)
    col_doc = next(
        (
            c
            for c in df_raw.columns
            if "DOCUMENTO" in str(c).upper() and "DATA" not in str(c).upper() and "TIPO" not in str(c).upper()
        ),
        None,
    )

    if not col_auth or not col_data or not col_valor:
        raise ValueError(
            "O arquivo FBL5N deve conter as colunas 'Nº Autorização', 'Data do documento' e 'Montante em moeda interna'."
        )

    df = df_raw.copy()
    # Remove linhas de subtotal/totalização do SAP (onde Atribuição ou Nº Autorização estão vazios)
    if col_atrib:
        df = df[df[col_atrib].notna() & (df[col_atrib].astype(str).str.strip() != "")]
    df = df[df[col_auth].notna() & (df[col_auth].astype(str).str.strip() != "")]
    if col_doc:
        df = df[df[col_doc].notna() & (df[col_doc].astype(str).str.strip() != "")]

    df["_AUTH_NORM"] = df[col_auth].apply(sanitizar_codigo_numerico)
    df["_AUTH_NOZERO"] = df["_AUTH_NORM"].str.lstrip("0")
    df["_BANDEIRA_NORM"] = df.apply(_extrair_bandeira_fbl5n, axis=1)
    df["_DATA_NORM"] = df[col_data].apply(parse_data_padrao)
    df["_VALOR_DEC"] = df[col_valor].apply(parse_decimal_monetario)
    df = df[df["_VALOR_DEC"].notna() & df["_DATA_NORM"].notna()].copy()
    return df


def executar_validacao_etapa_2(
    xlsm_bytes: bytes,
    df_fbl5n: pd.DataFrame,
    status_elegivel: str = "Creditar",
    tolerancia_centavos: Decimal = Decimal("0.02"),
    tolerancia_dias: int = 0,
) -> Tuple[bytes, pd.DataFrame, pd.DataFrame, Dict[str, object]]:
    """
    Cruza 100% os dados da aba Dados_Adquirentes (.xlsm) com a FBL5N por:
    1) Nº Autorização / Pedido
    2) Bandeira
    3) Data do Documento
    4) Quantidade de Parcelas
    5) Valor Total
    Atualiza apenas a coluna STATUS para 'Baixa Automática' nas linhas 100% conciliadas,
    preservando todos os demais status originais e macros VBA do .xlsm.
    """
    df_adq, aba_nome, header_row_1based = ler_aba_dados_adquirentes(xlsm_bytes)

    wb = openpyxl.load_workbook(io.BytesIO(xlsm_bytes), keep_vba=True)
    ws = wb[aba_nome]

    status_col_1based: Optional[int] = None
    for c_idx in range(1, ws.max_column + 1):
        val = ws.cell(row=header_row_1based, column=c_idx).value
        if val is not None and str(val).strip().upper() == "STATUS":
            status_col_1based = c_idx
            break

    if status_col_1based is None:
        wb.close()
        raise ValueError(f"Coluna 'STATUS' não encontrada na linha {header_row_1based} da aba '{aba_nome}'.")

    registros_auditoria = []
    total_atualizados = 0
    valor_total_atualizado = Decimal("0.00")

    for _, row in df_adq.iterrows():
        excel_row = int(row["_EXCEL_ROW"])
        status_orig = str(row.get("STATUS") or "").strip()
        pedido_norm = sanitizar_codigo_numerico(row.get("PEDIDOS"))
        pedido_nozero = pedido_norm.lstrip("0")
        bandeira_adq = normalizar_bandeira(row.get("BANDEIRA"))
        data_adq = parse_data_padrao(row.get("TRANSACAO"))
        valor_adq = parse_decimal_monetario(row.get("VALOR")) or Decimal("0.00")
        try:
            parcelas_adq = int(float(row.get("PARCELAS", 1) or 1))
        except (ValueError, TypeError):
            parcelas_adq = 1

        if status_orig.lower() != status_elegivel.strip().lower():
            registros_auditoria.append(
                {
                    "Linha Excel": excel_row,
                    "Pedido / Auth": pedido_norm,
                    "Data": data_adq.strftime("%d/%m/%Y") if data_adq is not None else "",
                    "Adquirente": str(row.get("ADQUIRENTE") or ""),
                    "Bandeira XLSM": bandeira_adq,
                    "Parcelas XLSM": parcelas_adq,
                    "Valor XLSM": float(valor_adq),
                    "Parcelas FBL5N": 0,
                    "Valor FBL5N": 0.0,
                    "Status Anterior": status_orig,
                    "Status Novo": status_orig,
                    "Situação": "Preservado (Status Não Elegível)",
                    "Motivo": f"Status original '{status_orig}' mantido sem alteração",
                }
            )
            continue

        # 1. Nº Autorização / Pedido
        sub_auth = df_fbl5n[
            (df_fbl5n["_AUTH_NORM"] == pedido_norm)
            | ((pedido_nozero != "") & (df_fbl5n["_AUTH_NOZERO"] == pedido_nozero))
        ]

        if sub_auth.empty:
            registros_auditoria.append(
                {
                    "Linha Excel": excel_row,
                    "Pedido / Auth": pedido_norm,
                    "Data": data_adq.strftime("%d/%m/%Y") if data_adq is not None else "",
                    "Adquirente": str(row.get("ADQUIRENTE") or ""),
                    "Bandeira XLSM": bandeira_adq,
                    "Parcelas XLSM": parcelas_adq,
                    "Valor XLSM": float(valor_adq),
                    "Parcelas FBL5N": 0,
                    "Valor FBL5N": 0.0,
                    "Status Anterior": status_orig,
                    "Status Novo": status_orig,
                    "Situação": "Não Conciliado",
                    "Motivo": "Nº Autorização/Pedido não localizado na FBL5N",
                }
            )
            continue

        # 2. Bandeira
        sub_band = sub_auth[sub_auth["_BANDEIRA_NORM"] == bandeira_adq]
        if sub_band.empty:
            bands_fbl = ", ".join(sorted(set(sub_auth["_BANDEIRA_NORM"].dropna())))
            registros_auditoria.append(
                {
                    "Linha Excel": excel_row,
                    "Pedido / Auth": pedido_norm,
                    "Data": data_adq.strftime("%d/%m/%Y") if data_adq is not None else "",
                    "Adquirente": str(row.get("ADQUIRENTE") or ""),
                    "Bandeira XLSM": bandeira_adq,
                    "Parcelas XLSM": parcelas_adq,
                    "Valor XLSM": float(valor_adq),
                    "Parcelas FBL5N": len(sub_auth),
                    "Valor FBL5N": float(sum(sub_auth["_VALOR_DEC"], Decimal("0.00"))),
                    "Status Anterior": status_orig,
                    "Status Novo": status_orig,
                    "Situação": "Divergência",
                    "Motivo": f"Divergência de Bandeira (XLSM: {bandeira_adq} | FBL5N: {bands_fbl})",
                }
            )
            continue

        # 3. Data do Documento
        if data_adq is None:
            sub_data = pd.DataFrame()
        elif tolerancia_dias == 0:
            sub_data = sub_band[sub_band["_DATA_NORM"] == data_adq]
        else:
            sub_data = sub_band[(sub_band["_DATA_NORM"] - data_adq).abs().dt.days <= tolerancia_dias]

        if sub_data.empty:
            datas_fbl = ", ".join(sorted({d.strftime("%d/%m/%Y") for d in sub_band["_DATA_NORM"].dropna()}))
            registros_auditoria.append(
                {
                    "Linha Excel": excel_row,
                    "Pedido / Auth": pedido_norm,
                    "Data": data_adq.strftime("%d/%m/%Y") if data_adq is not None else "",
                    "Adquirente": str(row.get("ADQUIRENTE") or ""),
                    "Bandeira XLSM": bandeira_adq,
                    "Parcelas XLSM": parcelas_adq,
                    "Valor XLSM": float(valor_adq),
                    "Parcelas FBL5N": len(sub_band),
                    "Valor FBL5N": float(sum(sub_band["_VALOR_DEC"], Decimal("0.00"))),
                    "Status Anterior": status_orig,
                    "Status Novo": status_orig,
                    "Situação": "Divergência",
                    "Motivo": f"Divergência de Data (XLSM: {data_adq.strftime('%d/%m/%Y') if data_adq else '-'} | FBL5N: {datas_fbl})",
                }
            )
            continue

        # 4 e 5. Quantidade de Parcelas e Valor Total
        qtd_fbl = len(sub_data)
        soma_fbl = sum(sub_data["_VALOR_DEC"], Decimal("0.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        diff_valor = abs(soma_fbl - valor_adq)

        if qtd_fbl == parcelas_adq and diff_valor <= tolerancia_centavos:
            ws.cell(row=excel_row, column=status_col_1based).value = "Baixa Automática"
            total_atualizados += 1
            valor_total_atualizado += valor_adq
            registros_auditoria.append(
                {
                    "Linha Excel": excel_row,
                    "Pedido / Auth": pedido_norm,
                    "Data": data_adq.strftime("%d/%m/%Y"),
                    "Adquirente": str(row.get("ADQUIRENTE") or ""),
                    "Bandeira XLSM": bandeira_adq,
                    "Parcelas XLSM": parcelas_adq,
                    "Valor XLSM": float(valor_adq),
                    "Parcelas FBL5N": qtd_fbl,
                    "Valor FBL5N": float(soma_fbl),
                    "Status Anterior": status_orig,
                    "Status Novo": "Baixa Automática",
                    "Situação": "Baixa Automática (100%)",
                    "Motivo": "Validado 100% (Autorização, Bandeira, Data, Parcelas e Valor)",
                }
            )
        else:
            registros_auditoria.append(
                {
                    "Linha Excel": excel_row,
                    "Pedido / Auth": pedido_norm,
                    "Data": data_adq.strftime("%d/%m/%Y"),
                    "Adquirente": str(row.get("ADQUIRENTE") or ""),
                    "Bandeira XLSM": bandeira_adq,
                    "Parcelas XLSM": parcelas_adq,
                    "Valor XLSM": float(valor_adq),
                    "Parcelas FBL5N": qtd_fbl,
                    "Valor FBL5N": float(soma_fbl),
                    "Status Anterior": status_orig,
                    "Status Novo": status_orig,
                    "Situação": "Divergência",
                    "Motivo": (
                        f"Parcelas/Valor divergente (XLSM: {parcelas_adq}x {formatar_brl(valor_adq)} | "
                        f"FBL5N: {qtd_fbl}x {formatar_brl(soma_fbl)})"
                    ),
                }
            )

    out_xlsm = io.BytesIO()
    wb.save(out_xlsm)
    wb.close()

    df_auditoria = pd.DataFrame(registros_auditoria)
    df_divergencias = df_auditoria[df_auditoria["Situação"] != "Baixa Automática (100%)"].copy()

    metricas = {
        "aba_nome": aba_nome,
        "total_linhas": len(df_adq),
        "total_atualizados": total_atualizados,
        "valor_atualizado": valor_total_atualizado,
        "total_nao_atualizados": len(df_adq) - total_atualizados,
        "total_divergencias_reais": int((df_auditoria["Situação"] == "Divergência").sum()),
    }
    return out_xlsm.getvalue(), df_auditoria, df_divergencias, metricas


def pagina_etapa_2() -> None:
    render_header(
        "Etapa 2 — Validação FBL5N × XLSM (Atualização para Baixa Automática)",
        "Cruzamento 100% por Autorização, Bandeira, Data, Parcelas e Valor para atualização segura da coluna Status no .xlsm.",
    )

    with st.sidebar:
        st.markdown("---")
        st.markdown("### Parâmetros — Etapa 2")
        status_elegivel = st.text_input("Status Elegível no XLSM", value="Creditar", key="et2_status")
        tolerancia_centavos = st.number_input(
            "Tolerância de Centavos (R$)",
            min_value=0.00,
            max_value=1.00,
            value=0.02,
            step=0.01,
            format="%.2f",
            key="et2_tol_val",
        )
        tolerancia_dias = st.number_input(
            "Tolerância de Data (dias)",
            min_value=0,
            max_value=5,
            value=0,
            step=1,
            key="et2_tol_dias",
        )

    col_f1, col_f2 = st.columns(2)
    with col_f1:
        arq_xlsm = st.file_uploader(
            "1. Planilha Consolidada de Adquirentes (.xlsm / .xlsx)",
            type=["xlsm", "xlsx"],
            key="et2_xlsm",
        )
    with col_f2:
        arq_fbl5n = st.file_uploader(
            "2. Relatório SAP FBL5N (.xlsx / .xls / .csv)",
            type=["xlsx", "xls", "csv"],
            key="et2_fbl5n",
        )

    if not arq_xlsm or not arq_fbl5n:
        st.info(
            "Carregue o arquivo consolidado `.xlsm` (com a aba `Dados_Adquirentes`) e o arquivo exportado da transação `FBL5N` para processar a Etapa 2."
        )
        return

    try:
        with st.spinner("Processando validação cruzada 100% entre FBL5N e Dados_Adquirentes..."):
            df_fbl5n = carregar_e_sanitizar_fbl5n(arq_fbl5n.getvalue(), arq_fbl5n.name)
            xlsm_atualizado_bytes, df_auditoria, df_divergencias, metricas = executar_validacao_etapa_2(
                xlsm_bytes=arq_xlsm.getvalue(),
                df_fbl5n=df_fbl5n,
                status_elegivel=status_elegivel,
                tolerancia_centavos=Decimal(str(tolerancia_centavos)).quantize(Decimal("0.01")),
                tolerancia_dias=int(tolerancia_dias),
            )
    except Exception as exc:
        st.error(f"Falha ao processar a Etapa 2: {exc}")
        return

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card(
            "Baixa Automática (100%)",
            f"{metricas['total_atualizados']:,}".replace(",", "."),
            f"De {metricas['total_linhas']} linhas na aba {metricas['aba_nome']}",
            "green",
        )
    with k2:
        render_kpi_card(
            "Montante Baixa Automática",
            formatar_brl(metricas["valor_atualizado"]),
            "Validado 100% com FBL5N",
            "cyan",
        )
    with k3:
        render_kpi_card(
            "Status Preservados",
            f"{metricas['total_nao_atualizados']:,}".replace(",", "."),
            "Mantidos com status original no .xlsm",
        )
    with k4:
        render_kpi_card(
            "Divergências Detectadas",
            f"{metricas['total_divergencias_reais']:,}".replace(",", "."),
            "Bandeira, Data, Parcelas ou Valor",
            "amber",
        )

    st.markdown("### Downloads da Etapa 2")
    col_dl1, col_dl2 = st.columns(2)
    nome_base_xlsm = os.path.splitext(arq_xlsm.name)[0]
    ext_xlsm = os.path.splitext(arq_xlsm.name)[1] or ".xlsm"
    nome_saida_xlsm = f"{nome_base_xlsm}_Atualizado_{datetime.now().strftime('%Y%m%d_%H%M')}{ext_xlsm}"

    with col_dl1:
        st.download_button(
            label="Baixar Arquivo .XLSM Atualizado (Coluna Status Alterada)",
            data=xlsm_atualizado_bytes,
            file_name=nome_saida_xlsm,
            mime="application/vnd.ms-excel.sheet.macroEnabled.12",
            type="primary",
            use_container_width=True,
        )

    buf_div = io.BytesIO()
    with pd.ExcelWriter(buf_div, engine="openpyxl") as writer:
        df_auditoria.to_excel(writer, index=False, sheet_name="Auditoria_Completa")
        df_divergencias.to_excel(writer, index=False, sheet_name="Nao_Conciliados_Divergencias")
    with col_dl2:
        st.download_button(
            label="Baixar Relatório de Auditoria e Divergências (.xlsx)",
            data=buf_div.getvalue(),
            file_name=f"auditoria_etapa2_fbl5n_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

    tab_conc, tab_div, tab_all = st.tabs(
        [
            f"Atualizados para Baixa Automática ({metricas['total_atualizados']})",
            f"Não Atualizados / Divergências ({len(df_divergencias)})",
            f"Base Completa Auditada ({len(df_auditoria)})",
        ]
    )
    with tab_conc:
        st.dataframe(
            df_auditoria[df_auditoria["Situação"] == "Baixa Automática (100%)"],
            use_container_width=True,
            hide_index=True,
        )
    with tab_div:
        st.dataframe(df_divergencias, use_container_width=True, hide_index=True)
    with tab_all:
        st.dataframe(df_auditoria, use_container_width=True, hide_index=True)


# ==============================================================================
# PÁGINA 3 — LANÇAMENTO FB75: AUTOMAÇÃO SAP ECC (VERSÃO 2.0 COMPLETA)
# ==============================================================================
def _vbs_escape(texto: str) -> str:
    return str(texto).replace('"', '""').replace("\r", " ").replace("\n", " ").strip()


def gerar_vbscript_fb75(
    lancamentos: List[Dict[str, object]],
    empresa_sap: str = "1000",
    modo_execucao: str = "Gravar Definitivo (Ctrl+S)",
) -> str:
    """
    Gera o robô VBScript v2.0 para SAP GUI Scripting na transação /nFB75:
    - Localização dinâmica das colunas da grade SAPLFSKBTABLE pelos nomes técnicos
      (HKONT, SHKZG, WRBTR, ZUONR, SGTXT), pulando explicitamente Dt. efetiva (VALUT)
      e bloqueando Domicílio fiscal (TXJCD), com rolagem vertical e horizontal automática;
    - Trava de semáforo verde (S_TL_G);
    - Preenchimento das abas Pagamentos (8) e Detalhe (CONCILIAÇÃO CAR);
    - Gravação definitiva (Ctrl+S) ou Pré-edição com geração de log local detalhado.
    """
    gravar_definitivo = "True" if "Gravar" in modo_execucao else "False"
    linhas: List[str] = [
        "' ============================================================================",
        "' ROBÔ SAP ECC v2.0 - TRANSAÇÃO FB75 (CRÉDITO DE CLIENTE / BAIXA DE CARTÕES)",
        "' S.I.N. Implant System - Departamento Financeiro / Contas a Receber",
        f"' Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')} | Lote: {len(lancamentos)} lançamentos",
        "' ============================================================================",
        "Option Explicit",
        "",
        "Dim SapGuiAuto, application, connection, session",
        "Dim fso, logFile, logPath, tsNow",
        "Dim strUser, strSystem, strClient",
        "",
        "On Error Resume Next",
        'Set SapGuiAuto = GetObject("SAPGUI")',
        "If Err.Number <> 0 Or SapGuiAuto Is Nothing Then",
        '    MsgBox "SAP Logon não encontrado. Abra o SAP e faça login antes de executar o robô.", vbCritical, "Automação FB75 - S.I.N."',
        "    WScript.Quit 1",
        "End If",
        "Set application = SapGuiAuto.GetScriptingEngine",
        "If application.Children.Count = 0 Then",
        '    MsgBox "Nenhuma conexão SAP ativa encontrada.", vbCritical, "Automação FB75 - S.I.N."',
        "    WScript.Quit 1",
        "End If",
        "Set connection = application.Children(0)",
        "If connection.Children.Count = 0 Then",
        '    MsgBox "Nenhuma sessão SAP aberta.", vbCritical, "Automação FB75 - S.I.N."',
        "    WScript.Quit 1",
        "End If",
        "Set session = connection.Children(0)",
        "On Error GoTo 0",
        "",
        "strUser = session.Info.User",
        "strSystem = session.Info.SystemName",
        "strClient = session.Info.Client",
        "",
        'Set fso = CreateObject("Scripting.FileSystemObject")',
        'tsNow = Year(Now) & Right("0" & Month(Now), 2) & Right("0" & Day(Now), 2) & "_" & Right("0" & Hour(Now), 2) & Right("0" & Minute(Now), 2) & Right("0" & Second(Now), 2)',
        'logPath = fso.GetParentFolderName(WScript.ScriptFullName) & "\\resultado_fb75_" & tsNow & ".txt"',
        "Set logFile = fso.CreateTextFile(logPath, True, False)",
        'logFile.WriteLine "Usuario_SAP;Ambiente_SAP;Linha_Excel;Cliente;Referencia_Pedido;Valor_Total;Parcelas;Numero_Documento_SAP;Status;Detalhe_SAP"',
        "",
        "Sub FecharPopups()",
        "    On Error Resume Next",
        "    If session.Children.Count > 1 Then",
        '        session.findById("wnd[1]/usr/btnSPOP-OPTION1").press',
        "        If Err.Number <> 0 Then",
        "            Err.Clear",
        '            session.findById("wnd[1]/tbar[0]/btn[0]").press',
        "        End If",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Sub",
        "",
        "Sub GarantirEmpresa(codEmpresa)",
        "    On Error Resume Next",
        "    If session.Children.Count > 1 Then",
        "        Dim objBukrs",
        '        Set objBukrs = session.findById("wnd[1]/usr/ctxtBKPF-BUKRS")',
        "        If Err.Number = 0 And Not objBukrs Is Nothing Then",
        "            objBukrs.Text = codEmpresa",
        '            session.findById("wnd[1]").sendVKey 0',
        "        End If",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Sub",
        "",
        "Function ExtrairNumeroDoc(msgTexto)",
        "    Dim regEx, matches",
        "    Set regEx = New RegExp",
        '    regEx.Pattern = "\\b\\d{7,12}\\b"',
        "    regEx.Global = False",
        "    If regEx.Test(msgTexto) Then",
        "        Set matches = regEx.Execute(msgTexto)",
        "        ExtrairNumeroDoc = matches(0).Value",
        "    Else",
        '        ExtrairNumeroDoc = ""',
        "    End If",
        "End Function",
        "",
        "Function EncontrarCelulaGrade(tbl, nomeTecnico, rowVis)",
        "    ' Localiza a célula pelo identificador técnico (ex: HKONT, SHKZG, WRBTR, ZUONR, SGTXT)",
        "    ' Ignora explicitamente VALUT (Dt. efetiva) e bloqueia TXJCD (Domicílio fiscal)",
        "    On Error Resume Next",
        "    Dim c, cellObj, cellName, hPos, maxH",
        '    If InStr(1, nomeTecnico, "TXJCD", vbTextCompare) > 0 Or InStr(1, nomeTecnico, "VALUT", vbTextCompare) > 0 Then',
        "        Set EncontrarCelulaGrade = Nothing",
        "        Exit Function",
        "    End If",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Set cellObj = Nothing",
        "        Set cellObj = tbl.GetCell(rowVis, c)",
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        "            cellName = cellObj.Name",
        "            If InStr(1, cellName, nomeTecnico, vbTextCompare) > 0 Then",
        "                Set EncontrarCelulaGrade = cellObj",
        "                On Error GoTo 0",
        "                Exit Function",
        "            End If",
        "        End If",
        "        Err.Clear",
        "    Next",
        "    ' Fallback com rolagem horizontal automática se a coluna estiver fora da área visível",
        "    maxH = tbl.horizontalScrollbar.Maximum",
        "    For hPos = 0 To maxH Step 3",
        "        tbl.horizontalScrollbar.Position = hPos",
        '        Set tbl = session.findById("wnd[0]/usr/subITEMS:SAPLFSKB:0100/tblSAPLFSKBTABLE")',
        "        For c = 0 To tbl.Columns.Count - 1",
        "            Set cellObj = Nothing",
        "            Set cellObj = tbl.GetCell(rowVis, c)",
        "            If Err.Number = 0 And Not cellObj Is Nothing Then",
        "                cellName = cellObj.Name",
        "                If InStr(1, cellName, nomeTecnico, vbTextCompare) > 0 Then",
        "                    Set EncontrarCelulaGrade = cellObj",
        "                    On Error GoTo 0",
        "                    Exit Function",
        "                End If",
        "            End If",
        "            Err.Clear",
        "        Next",
        "    Next",
        "    Set EncontrarCelulaGrade = Nothing",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Sub ProcessarLancamento(linhaExcel, clienteSap, dataDoc, refPedido, valorTotalFmt, textoCab, contaRazao, arrParcelasVal, arrParcelasAtrib, arrParcelasTexto, codEmpresa, gravarDef)",
        "    Dim statusReg, detalheSap, numDocSap, i, rowVis, maxVis, scrollPos, sbarText, sbarType, iconName",
        "    Dim tbl, celHkont, celShkzg, celWrbtr, celZuonr, celSgtxt",
        '    statusReg = "INICIADO"',
        '    detalheSap = ""',
        '    numDocSap = ""',
        "",
        "    On Error Resume Next",
        '    session.findById("wnd[0]/tbar[0]/okcd").Text = "/nFB75"',
        '    session.findById("wnd[0]").sendVKey 0',
        "    Call FecharPopups()",
        "    Call GarantirEmpresa(codEmpresa)",
        "",
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/ctxtINVFO-ACCNT").Text = clienteSap',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/ctxtINVFO-BLDAT").Text = dataDoc',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/ctxtINVFO-BUDAT").Text = dataDoc',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/txtINVFO-XBLNR").Text = refPedido',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/txtINVFO-WRBTR").Text = valorTotalFmt',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/ctxtINVFO-WAERS").Text = "BRL"',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/ctxtINVFO-SGTXT").Text = textoCab',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/chkINVFO-XMWST").Selected = False',
        "    If Err.Number <> 0 Then",
        '        statusReg = "ERRO_CABECALHO"',
        '        detalheSap = Replace(Err.Description, ";", ",")',
        "        Err.Clear",
        '        logFile.WriteLine strUser & ";" & strSystem & "_" & strClient & ";" & linhaExcel & ";" & clienteSap & ";" & refPedido & ";" & valorTotalFmt & ";" & (UBound(arrParcelasVal) + 1) & ";;" & statusReg & ";" & detalheSap',
        "        Exit Sub",
        "    End If",
        "",
        '    Set tbl = session.findById("wnd[0]/usr/subITEMS:SAPLFSKB:0100/tblSAPLFSKBTABLE")',
        "    maxVis = tbl.VisibleRowCount",
        "    If maxVis <= 0 Then maxVis = 8",
        "",
        "    For i = 0 To UBound(arrParcelasVal)",
        "        If i >= maxVis Then",
        "            scrollPos = i - maxVis + 1",
        "            tbl.verticalScrollbar.Position = scrollPos",
        '            Set tbl = session.findById("wnd[0]/usr/subITEMS:SAPLFSKB:0100/tblSAPLFSKBTABLE")',
        "            rowVis = maxVis - 1",
        "        Else",
        "            rowVis = i",
        "        End If",
        "",
        "        tbl.horizontalScrollbar.Position = 0",
        '        Set tbl = session.findById("wnd[0]/usr/subITEMS:SAPLFSKB:0100/tblSAPLFSKBTABLE")',
        "",
        '        Set celHkont = EncontrarCelulaGrade(tbl, "ACGL_ITEM-HKONT", rowVis)',
        '        Set celShkzg = EncontrarCelulaGrade(tbl, "ACGL_ITEM-SHKZG", rowVis)',
        '        Set celWrbtr = EncontrarCelulaGrade(tbl, "ACGL_ITEM-WRBTR", rowVis)',
        '        Set celZuonr = EncontrarCelulaGrade(tbl, "ACGL_ITEM-ZUONR", rowVis)',
        '        Set celSgtxt = EncontrarCelulaGrade(tbl, "ACGL_ITEM-SGTXT", rowVis)',
        "",
        "        If celHkont Is Nothing Or celShkzg Is Nothing Or celWrbtr Is Nothing Then",
        '            statusReg = "ERRO_CELULA"',
        '            detalheSap = "Coluna tecnica obrigatoria nao localizada na grade SAPLFSKBTABLE"',
        '            logFile.WriteLine strUser & ";" & strSystem & "_" & strClient & ";" & linhaExcel & ";" & clienteSap & ";" & refPedido & ";" & valorTotalFmt & ";" & (UBound(arrParcelasVal) + 1) & ";;" & statusReg & ";" & detalheSap',
        "            Exit Sub",
        "        End If",
        "",
        "        celHkont.Text = contaRazao",
        '        celShkzg.Key = "S"',
        "        celWrbtr.Text = arrParcelasVal(i)",
        "        If Not celZuonr Is Nothing Then celZuonr.Text = arrParcelasAtrib(i)",
        "        If Not celSgtxt Is Nothing Then celSgtxt.Text = arrParcelasTexto(i)",
        "",
        "        If Err.Number <> 0 Then",
        '            statusReg = "ERRO_CELULA"',
        '            detalheSap = Replace(Err.Description, ";", ",")',
        "            Err.Clear",
        '            logFile.WriteLine strUser & ";" & strSystem & "_" & strClient & ";" & linhaExcel & ";" & clienteSap & ";" & refPedido & ";" & valorTotalFmt & ";" & (UBound(arrParcelasVal) + 1) & ";;" & statusReg & ";" & detalheSap',
        "            Exit Sub",
        "        End If",
        "    Next",
        "",
        '    session.findById("wnd[0]").sendVKey 0',
        '    sbarType = session.findById("wnd[0]/sbar").MessageType',
        '    If sbarType = "W" Or sbarType = "I" Then',
        '        session.findById("wnd[0]").sendVKey 0',
        "    End If",
        "",
        '    iconName = ""',
        '    iconName = session.findById("wnd[0]/usr/lblAMPEL").IconName',
        "    Err.Clear",
        '    If InStr(1, iconName, "S_TL_G", vbTextCompare) = 0 Then',
        '        statusReg = "BLOQUEADO_SEMAFORO"',
        '        sbarText = session.findById("wnd[0]/sbar").Text',
        '        detalheSap = "Semaforo=" & iconName & " | " & Replace(sbarText, ";", ",")',
        '        logFile.WriteLine strUser & ";" & strSystem & "_" & strClient & ";" & linhaExcel & ";" & clienteSap & ";" & refPedido & ";" & valorTotalFmt & ";" & (UBound(arrParcelasVal) + 1) & ";;" & statusReg & ";" & detalheSap',
        "        Exit Sub",
        "    End If",
        "",
        '    session.findById("wnd[0]/usr/tabsTS/tabpPAYM").select',
        '    session.findById("wnd[0]/usr/tabsTS/tabpPAYM/ssubPAGE:SAPLFDCB:0520/ctxtINVFO-ZLSCH").Text = "8"',
        "    If Err.Number <> 0 Then",
        '        statusReg = "ERRO_ABA_PAGAMENTOS"',
        '        detalheSap = Replace(Err.Description, ";", ",")',
        "        Err.Clear",
        '        logFile.WriteLine strUser & ";" & strSystem & "_" & strClient & ";" & linhaExcel & ";" & clienteSap & ";" & refPedido & ";" & valorTotalFmt & ";" & (UBound(arrParcelasVal) + 1) & ";;" & statusReg & ";" & detalheSap',
        "        Exit Sub",
        "    End If",
        "",
        '    session.findById("wnd[0]/usr/tabsTS/tabpDETAIL").select',
        '    session.findById("wnd[0]/usr/tabsTS/tabpDETAIL/ssubPAGE:SAPLFDCB:0530/txtINVFO-ZUONR").Text = "CONCILIAÇÃO CAR"',
        "    If Err.Number <> 0 Then",
        '        statusReg = "ERRO_ABA_DETALHE"',
        '        detalheSap = Replace(Err.Description, ";", ",")',
        "        Err.Clear",
        '        logFile.WriteLine strUser & ";" & strSystem & "_" & strClient & ";" & linhaExcel & ";" & clienteSap & ";" & refPedido & ";" & valorTotalFmt & ";" & (UBound(arrParcelasVal) + 1) & ";;" & statusReg & ";" & detalheSap',
        "        Exit Sub",
        "    End If",
        "",
        "    If gravarDef Then",
        '        session.findById("wnd[0]").sendVKey 11',
        "    Else",
        '        session.findById("wnd[0]/tbar[1]/btn[13]").press',
        "    End If",
        "",
        '    sbarType = session.findById("wnd[0]/sbar").MessageType',
        '    sbarText = session.findById("wnd[0]/sbar").Text',
        '    If sbarType = "E" Or sbarType = "A" Or Err.Number <> 0 Then',
        '        statusReg = "ERRO_AO_SALVAR"',
        '        detalheSap = Replace(sbarText & " " & Err.Description, ";", ",")',
        "        Err.Clear",
        "    Else",
        '        statusReg = "SUCESSO"',
        "        numDocSap = ExtrairNumeroDoc(sbarText)",
        '        detalheSap = Replace(sbarText, ";", ",")',
        "    End If",
        "",
        '    logFile.WriteLine strUser & ";" & strSystem & "_" & strClient & ";" & linhaExcel & ";" & clienteSap & ";" & refPedido & ";" & valorTotalFmt & ";" & (UBound(arrParcelasVal) + 1) & ";" & numDocSap & ";" & statusReg & ";" & detalheSap',
        "    On Error GoTo 0",
        "End Sub",
        "",
        "' --- EXECUÇÃO DO LOTE ---",
    ]

    for item in lancamentos:
        itens_sap = item["itens_sap"]
        vals_str = ", ".join(f'"{_vbs_escape(p["valor_fmt"])}"' for p in itens_sap)
        atribs_str = ", ".join(f'"{_vbs_escape(p["atribuicao"])}"' for p in itens_sap)
        textos_str = ", ".join(f'"{_vbs_escape(p["texto_item"])}"' for p in itens_sap)
        linhas.append(
            f'Call ProcessarLancamento({item["linha_excel"]}, "{_vbs_escape(item["cliente_sap"])}", '
            f'"{_vbs_escape(item["data_doc"])}", "{_vbs_escape(item["ref_pedido"])}", '
            f'"{_vbs_escape(item["valor_total_fmt"])}", "{_vbs_escape(item["texto_cab"])}", '
            f'"{_vbs_escape(item["conta_razao"])}", '
            f'Array({vals_str}), Array({atribs_str}), Array({textos_str}), '
            f'"{_vbs_escape(empresa_sap)}", {gravar_definitivo})'
        )

    linhas.extend(
        [
            "",
            "logFile.Close",
            'MsgBox "Processamento FB75 concluído!" & vbCrLf & "Log salvo em: " & logPath, vbInformation, "Automação FB75 - S.I.N."',
        ]
    )
    return "\r\n".join(linhas)


def pagina_lancamento_fb75() -> None:
    render_header(
        "Lançamento FB75 — Automação SAP ECC (Baixa de Cartões)",
        "Conciliação cruzada obrigatória (XLSM × CSV) e geração do robô VBScript v2.0 com rateio decimal exato e trava de semáforo verde.",
    )

    with st.sidebar:
        st.markdown("---")
        st.markdown("### Parâmetros — Lançamento FB75")
        empresa_sap = st.text_input("Empresa SAP", value="1000", key="fb75_empresa")
        filtro_status = st.text_input(
            "Filtro de Status no XLSM",
            value="Baixa Automática",
            help="Use 'Baixa Automática' para lançar os registros validados na Etapa 2 ou 'Creditar' conforme o fluxo.",
            key="fb75_status",
        )
        exigir_confirmada = st.checkbox(
            "Exigir Status Transação = Confirmada",
            value=True,
            key="fb75_confirmada",
        )
        exigir_cruzamento_csv = st.checkbox(
            "Exigir Conciliação Cruzada com Extrato CSV (Regra v2.0)",
            value=True,
            key="fb75_exigir_csv",
        )
        modo_execucao = st.selectbox(
            "Modo de Execução no SAP",
            options=["Gravar Definitivo (Ctrl+S)", "Pré-editar (Salvar Pré-editado)"],
            key="fb75_modo",
        )
        with st.expander("Contas do Razão por Bandeira (FBL3N)", expanded=False):
            depara_contas = {}
            for band, conta_padrao in DEPARA_CONTAS_PADRAO.items():
                depara_contas[band] = st.text_input(
                    f"Conta {band}",
                    value=conta_padrao,
                    key=f"fb75_conta_{band}",
                ).strip()

    col_u1, col_u2 = st.columns(2)
    with col_u1:
        arq_excel = st.file_uploader(
            "1. Planilha de Adquirentes (.xlsm ou .xlsx)",
            type=["xlsm", "xlsx"],
            key="fb75_upload_xlsm",
        )
    with col_u2:
        arqs_csv = st.file_uploader(
            "2. Extrato(s) Analítico(s) das Operadoras (.csv)",
            type=["csv"],
            accept_multiple_files=True,
            key="fb75_upload_csv",
        )

    if not arq_excel:
        st.info("Carregue a planilha `.xlsm` ou `.xlsx` (aba `Dados_Adquirentes`) para preparar o lote da transação FB75.")
        return

    if exigir_cruzamento_csv and not arqs_csv:
        st.warning(
            "Pela regra de governança v2.0, carregue também o(s) extrato(s) `.csv` da(s) operadora(s) para liberar o script FB75 "
            "(ou desmarque a opção na barra lateral se desejar gerar sem previsão de pagamento do CSV)."
        )
        return

    try:
        df_adq, aba_usada, _ = ler_aba_dados_adquirentes(arq_excel.getvalue())
    except Exception as exc:
        st.error(f"Erro ao ler planilha Excel: {exc}")
        return

    lancamentos_prontos: List[Dict[str, object]] = []
    df_previa_conc = pd.DataFrame()
    df_divergencias = pd.DataFrame()

    if exigir_cruzamento_csv and arqs_csv:
        try:
            df_extrato = preparar_extrato_csv_consolidado(arqs_csv)
            lancamentos_prontos, df_previa_conc, df_divergencias = executar_batimento_xlsm_csv(
                df_adq=df_adq,
                df_extrato=df_extrato,
                depara_contas=depara_contas,
                filtro_status=filtro_status,
                exigir_confirmada=exigir_confirmada,
            )
        except Exception as exc:
            st.error(f"Erro no batimento cruzado XLSM × CSV: {exc}")
            return
    else:
        df_filtrado = df_adq[
            df_adq["STATUS"].astype(str).str.strip().str.lower() == filtro_status.strip().lower()
        ].copy()
        if exigir_confirmada and "STATUS TRANSACAO" in df_filtrado.columns:
            df_filtrado = df_filtrado[
                df_filtrado["STATUS TRANSACAO"].astype(str).str.strip().str.lower() == "confirmada"
            ].copy()

        ok_rows = []
        div_rows = []
        for _, row in df_filtrado.iterrows():
            linha_excel = int(row["_EXCEL_ROW"])
            cliente_sap = re.sub(r"\D", "", sanitizar_codigo_numerico(row.get("SAP")))
            bandeira_norm = normalizar_bandeira(row.get("BANDEIRA"))
            conta_razao = depara_contas.get(bandeira_norm, "")
            ref_pedido = sanitizar_codigo_numerico(row.get("PEDIDOS"))[:16]
            valor_dec = parse_decimal_monetario(row.get("VALOR")) or Decimal("0.00")
            dt_transacao = parse_data_padrao(row.get("TRANSACAO"))
            op_norm = normalizar_operadora(row.get("ADQUIRENTE"))
            try:
                qtd_parcelas = max(1, int(float(row.get("PARCELAS", 1) or 1)))
            except (ValueError, TypeError):
                qtd_parcelas = 1

            data_sap = dt_transacao.strftime("%d.%m.%Y") if dt_transacao is not None else ""
            data_atrib = dt_transacao.strftime("%d/%m/%Y") if dt_transacao is not None else ""

            erros = []
            if not cliente_sap or not cliente_sap.isdigit():
                erros.append("Cliente SAP inválido")
            if not conta_razao:
                erros.append(f"Bandeira '{bandeira_norm}' sem Conta Razão")
            if not ref_pedido:
                erros.append("Pedido vazio")
            if valor_dec <= Decimal("0.00"):
                erros.append("Valor <= 0")
            if not data_sap:
                erros.append("Data inválida")

            if erros:
                div_rows.append(
                    {
                        "Linha Excel": linha_excel,
                        "Data": data_atrib,
                        "Cliente SAP": cliente_sap,
                        "Pedido / Auth": ref_pedido,
                        "Bandeira": bandeira_norm,
                        "Valor Total": float(valor_dec),
                        "Diagnóstico": " | ".join(erros),
                    }
                )
            else:
                parcelas_lista = ratear_parcelas_decimal(valor_dec, qtd_parcelas)
                itens_sap = [
                    {
                        "valor_fmt": formatar_numero_sap(p),
                        "atribuicao": f"{bandeira_norm} {data_atrib}".strip()[:18],
                        "texto_item": op_norm[:50],
                    }
                    for p in parcelas_lista
                ]
                lancamentos_prontos.append(
                    {
                        "linha_excel": linha_excel,
                        "cliente_sap": cliente_sap,
                        "data_doc": data_sap,
                        "ref_pedido": ref_pedido,
                        "valor_total_dec": valor_dec,
                        "valor_total_fmt": formatar_numero_sap(valor_dec),
                        "texto_cab": f"CRÉDITO {bandeira_norm}"[:50],
                        "conta_razao": conta_razao,
                        "parcelas_qtd": qtd_parcelas,
                        "itens_sap": itens_sap,
                    }
                )
                ok_rows.append(
                    {
                        "Linha Excel": linha_excel,
                        "Data": data_atrib,
                        "Cliente SAP": cliente_sap,
                        "Pedido / Auth": ref_pedido,
                        "Adquirente": op_norm,
                        "Bandeira": bandeira_norm,
                        "Conta Razão": conta_razao,
                        "Parcelas": qtd_parcelas,
                        "Valor Total": formatar_brl(valor_dec),
                        "Situação": "Pronto (Sem CSV)",
                    }
                )
        df_previa_conc = pd.DataFrame(ok_rows)
        df_divergencias = pd.DataFrame(div_rows)

    valor_total_lote = sum((item["valor_total_dec"] for item in lancamentos_prontos), Decimal("0.00"))
    total_linhas_sap = sum(int(item["parcelas_qtd"]) for item in lancamentos_prontos)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card(
            "Lançamentos Prontos",
            f"{len(lancamentos_prontos):,}".replace(",", "."),
            f"Filtro: {filtro_status} ({aba_usada})",
            "green",
        )
    with k2:
        render_kpi_card(
            "Valor Total Lote",
            formatar_brl(valor_total_lote),
            "Rateio decimal exato",
            "cyan",
        )
    with k3:
        render_kpi_card(
            "Parcelas / Linhas SAP",
            f"{total_linhas_sap:,}".replace(",", "."),
            "Itens na grade ACGL_ITEM",
        )
    with k4:
        render_kpi_card(
            "Divergências Isoladas",
            f"{len(df_divergencias):,}".replace(",", "."),
            f"Modo: {'GRAVAR' if 'Gravar' in modo_execucao else 'PRÉ-EDITAR'}",
            "amber",
        )

    tab_lote, tab_div = st.tabs(
        [
            f"Lote Pronto para FB75 ({len(df_previa_conc)})",
            f"Divergências Segregadas ({len(df_divergencias)})",
        ]
    )
    with tab_lote:
        st.dataframe(df_previa_conc, use_container_width=True, hide_index=True)
    with tab_div:
        st.dataframe(df_divergencias, use_container_width=True, hide_index=True)

    col_b1, col_b2 = st.columns(2)
    with col_b1:
        if lancamentos_prontos:
            vbs_codigo = gerar_vbscript_fb75(
                lancamentos=lancamentos_prontos,
                empresa_sap=empresa_sap,
                modo_execucao=modo_execucao,
            )
            vbs_bytes = vbs_codigo.encode("cp1252", errors="replace")
            st.download_button(
                label="Baixar Robô SAP Pronto (.vbs)",
                data=vbs_bytes,
                file_name=f"executar_fb75_{datetime.now().strftime('%Y%m%d_%H%M')}.vbs",
                mime="application/x-vbs",
                type="primary",
                use_container_width=True,
            )
        else:
            st.error("Nenhum lançamento está apto para geração do script VBScript.")

    with col_b2:
        if not df_divergencias.empty:
            buf_div_fb75 = io.BytesIO()
            with pd.ExcelWriter(buf_div_fb75, engine="openpyxl") as writer:
                df_divergencias.to_excel(writer, index=False, sheet_name="Divergencias_Conciliacao")
            st.download_button(
                label="Baixar Planilha de Divergências (.xlsx)",
                data=buf_div_fb75.getvalue(),
                file_name=f"divergencias_conciliacao_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )


# ==============================================================================
# ORQUESTRADOR PRINCIPAL E MENU LATERAL
# ==============================================================================
def main() -> None:
    aplicar_estilo_corporativo()
    usuario_logado = verificar_autenticacao()

    with st.sidebar:
        st.markdown("## S.I.N. Implant System")
        st.caption(f"Operador: **{usuario_logado}**")
        st.markdown("---")
        pagina_selecionada = st.radio(
            "Navegação do Sistema",
            options=[
                "Etapa 1 — Conciliação Adquirentes",
                "Etapa 2 — Validação FBL5N × XLSM",
                "Lançamento FB75",
            ],
            index=1,
            key="menu_navegacao_sin",
        )

        st.markdown("---")
        if st.button("Sair / Limpar Sessão", use_container_width=True):
            for k in list(st.session_state.keys()):
                del st.session_state[k]
            st.rerun()

    if pagina_selecionada == "Etapa 1 — Conciliação Adquirentes":
        pagina_etapa_1()
    elif pagina_selecionada == "Etapa 2 — Validação FBL5N × XLSM":
        pagina_etapa_2()
    else:
        pagina_lancamento_fb75()


if __name__ == "__main__":
    main()