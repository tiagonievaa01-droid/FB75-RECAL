import io
import os
import re
import hmac
import zipfile
import unicodedata
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

import pandas as pd
import streamlit as st

# ==============================================================================
# PÁGINA 2: CONCILIAÇÃO MULTI-BASE + AUTOMAÇÃO SAP ECC FB75
# Arquivo: pages/2_Conciliacao_Multi_Base.py
# Preserva o app.py original (Página 1) intacto e aplica a identidade visual
# original da S.I.N. Implant System (s.i.n.-logo-rgb-colorido.png + cores v1).
# ==============================================================================

st.set_page_config(
    page_title="Conciliação Multi-Base — S.I.N. Implant System",
    page_icon="💳",
    layout="wide",
    initial_sidebar_state="expanded",
)

LOGO_SIN = "s.i.n.-logo-rgb-colorido.png"

CONTAS_RAZAO_PADRAO = {
    "AMEX": "112023",
    "AMERICAN EXPRESS": "112023",
    "VISA": "112025",
    "MASTER": "112026",
    "MASTERCARD": "112026",
    "ELO": "112028",
}


# ==============================================================================
# IDENTIDADE VISUAL ORIGINAL (LOGO + CORES S.I.N. IMPLANT SYSTEM)
# ==============================================================================
def aplicar_identidade_visual_sin():
    if os.path.exists(LOGO_SIN):
        try:
            st.logo(LOGO_SIN)
        except Exception:
            pass

    st.markdown(
        """
        <style>
        .stApp {
            background-color: #F4F6F9;
            color: #1E293B;
        }
        section[data-testid="stSidebar"] {
            background-color: #FFFFFF;
            border-right: 1px solid #E1E9EF;
        }
        .sin-banner {
            background: linear-gradient(90deg, #1667AE 0%, #1A75C4 85%, #F9942E 100%);
            padding: 16px 24px;
            border-radius: 10px;
            color: #FFFFFF;
            margin-bottom: 18px;
            box-shadow: 0 2px 8px rgba(22, 103, 174, 0.14);
        }
        .sin-banner h2 {
            color: #FFFFFF !important;
            margin: 0;
            font-size: 1.4rem;
            font-weight: 700;
        }
        .sin-banner p {
            color: #EEF5FC !important;
            margin: 4px 0 0 0;
            font-size: 0.88rem;
        }
        div[data-testid="stMetric"] {
            background-color: #FFFFFF;
            border: 1px solid #E1E9EF;
            border-top: 4px solid #1667AE;
            padding: 14px 18px;
            border-radius: 8px;
            box-shadow: 0 1px 4px rgba(16, 80, 144, 0.06);
        }
        .stButton > button, .stDownloadButton > button {
            background-color: #1667AE !important;
            color: #FFFFFF !important;
            border: none !important;
            border-radius: 6px !important;
            font-weight: 600 !important;
        }
        .stButton > button:hover, .stDownloadButton > button:hover {
            background-color: #1A75C4 !important;
            border-bottom: 2px solid #F9942E !important;
        }
        button[data-baseweb="tab"][aria-selected="true"] {
            color: #1667AE !important;
            border-bottom-color: #F9942E !important;
            font-weight: 700 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def renderizar_cabecalho_sin(subtitulo: str):
    c_logo, c_tit = st.columns([1.2, 5.8])
    with c_logo:
        if os.path.exists(LOGO_SIN):
            st.image(LOGO_SIN, use_container_width=True)
    with c_tit:
        st.markdown(
            f"""
            <div class="sin-banner">
                <h2>Portal de Conciliação e Baixa SAP ECC — FB75</h2>
                <p>{subtitulo}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )


# ==============================================================================
# AUTENTICAÇÃO COMPATÍVEL COM ST.SECRETS["AUTH"] (V1/V2) E AUTH_USER
# ==============================================================================
def verificar_autenticacao() -> bool:
    # 1. Reaproveita sessao ja autenticada na Pagina 1 (app.py) ou na Pagina 2
    chaves_sessao_ok = ("autenticado", "authenticated", "logged_in", "logado", "auth_ok")
    if any(bool(st.session_state.get(k)) for k in chaves_sessao_ok):
        return True

    # 2. Protege leitura de st.secrets (evita erro no Codespaces sem secrets.toml)
    try:
        has_auth_dict = "auth" in st.secrets and hasattr(st.secrets["auth"], "items")
        has_auth_flat = "auth_user" in st.secrets and "auth_pass" in st.secrets
    except Exception:
        return True

    if not has_auth_dict and not has_auth_flat:
        return True

    renderizar_cabecalho_sin("Acesso Restrito • Departamento Financeiro / Contas a Receber")
    _, c_form, _ = st.columns([1.5, 2, 1.5])
    with c_form:
        with st.form("form_login_multibase"):
            st.subheader("Autenticação Corporativa")
            usuario = st.text_input("Usuário")
            senha = st.text_input("Senha", type="password")
            entrar = st.form_submit_button("Acessar Painel SAP FB75", use_container_width=True)
            if entrar:
                u_clean = usuario.strip()
                u_lower = u_clean.lower()
                s_clean = senha.strip()
                ok = False

                if has_auth_dict:
                    auth_map = {str(k).strip().lower(): str(v).strip() for k, v in st.secrets["auth"].items()}
                    if u_lower in auth_map:
                        ok = hmac.compare_digest(s_clean, auth_map[u_lower]) or hmac.compare_digest(
                            senha, auth_map[u_lower]
                        )
                    elif ("user" in auth_map or "username" in auth_map) and (
                        "password" in auth_map or "pass" in auth_map
                    ):
                        cfg_u = auth_map.get("user") or auth_map.get("username", "")
                        cfg_p = auth_map.get("password") or auth_map.get("pass", "")
                        ok = hmac.compare_digest(u_lower, cfg_u.lower()) and (
                            hmac.compare_digest(s_clean, cfg_p) or hmac.compare_digest(senha, cfg_p)
                        )
                elif has_auth_flat:
                    u_ok = hmac.compare_digest(u_lower, str(st.secrets["auth_user"]).strip().lower())
                    p_ok = hmac.compare_digest(s_clean, str(st.secrets["auth_pass"]).strip()) or hmac.compare_digest(
                        senha, str(st.secrets["auth_pass"])
                    )
                    ok = u_ok and p_ok

                if ok:
                    st.session_state["autenticado"] = True
                    st.session_state["authenticated"] = True
                    st.session_state["usuario_logado"] = u_clean
                    st.rerun()
                else:
                    st.error("Usuário ou senha inválidos.")
    return False


# ==============================================================================
# LEITORES RESILIENTES E FUNÇÕES DE NORMALIZAÇÃO
# ==============================================================================
def ler_excel_resiliente(uploaded_file, sheet_name=0, header=0):
    raw = uploaded_file.getvalue() if hasattr(uploaded_file, "getvalue") else uploaded_file
    try:
        return pd.read_excel(io.BytesIO(raw), sheet_name=sheet_name, header=header, engine="openpyxl")
    except Exception:
        buf_out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zin, zipfile.ZipFile(
            buf_out, "w", zipfile.ZIP_DEFLATED
        ) as zout:
            for item in zin.infolist():
                if item.filename != "xl/styles.xml":
                    zout.writestr(item, zin.read(item.filename))
        buf_out.seek(0)
        return pd.read_excel(buf_out, sheet_name=sheet_name, header=header, engine="openpyxl")


def ler_csv_inteligente(uploaded_file, sep=None) -> pd.DataFrame:
    raw = uploaded_file.getvalue() if hasattr(uploaded_file, "getvalue") else uploaded_file
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
        try:
            txt = raw.decode(enc)
            primeira_linha = txt.splitlines()[0] if txt.splitlines() else ""
            det_sep = sep or (";" if primeira_linha.count(";") >= primeira_linha.count(",") else ",")
            return pd.read_csv(io.StringIO(txt), sep=det_sep, dtype=str)
        except Exception:
            continue
    raise ValueError(f"Não foi possível decodificar o arquivo CSV: {getattr(uploaded_file, 'name', 'arquivo')}")


def norm_nsu(val) -> tuple[str, str]:
    if pd.isna(val):
        return "", ""
    if isinstance(val, float) and val.is_integer():
        txt = f"{int(val)}"
    else:
        txt = str(val).strip()
    txt_sci = txt.replace(" ", "").replace(",", ".")
    if re.match(r"^[+-]?\d+(?:\.\d+)?[eE][+-]?\d+$", txt_sci):
        try:
            txt = format(Decimal(txt_sci).quantize(Decimal("1")), "f")
        except Exception:
            pass
    if re.match(r"^\d+\.0+$", txt):
        txt = txt.split(".")[0]
    limpo = re.sub(r"[^A-Z0-9]", "", txt.upper())
    if not limpo:
        return "", ""
    return limpo, (limpo.lstrip("0") or "0")


def norm_doc(val) -> str:
    if pd.isna(val):
        return ""
    txt = str(val).strip()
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


def norm_txt(val) -> str:
    if pd.isna(val):
        return ""
    s = unicodedata.normalize("NFKD", str(val)).encode("ascii", "ignore").decode("ascii").upper().strip()
    return re.sub(r"\s+", " ", s)


def norm_bandeira(val) -> str:
    b = norm_txt(val)
    if "MASTER" in b:
        return "MASTERCARD"
    if "VISA" in b:
        return "VISA"
    if "ELO" in b:
        return "ELO"
    if "AMEX" in b or "AMERICAN" in b:
        return "AMEX"
    return b


def to_dec(val) -> Decimal:
    if pd.isna(val):
        return Decimal("0.00")
    if isinstance(val, Decimal):
        return val
    if isinstance(val, (int, float)):
        return Decimal(str(val))
    s = str(val).strip().replace("R$", "").replace(" ", "")
    if not s or s == "-":
        return Decimal("0.00")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return Decimal(s)
    except Exception:
        return Decimal("0.00")


def fmt_brl_sap(val: Decimal) -> str:
    q = val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    s = f"{q:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


# ==============================================================================
# PARSERS ESPECIALIZADOS DAS FONTES DE DADOS
# ==============================================================================
def indexar_base_sap(file_sap) -> tuple[dict, dict, dict]:
    df = ler_excel_resiliente(file_sap, sheet_name=0, header=0)
    by_doc, by_email, by_nome = {}, {}, {}
    for _, r in df.iterrows():
        sap_id = str(r.get("Cliente", "")).strip()
        if re.match(r"^\d+\.0+$", sap_id):
            sap_id = sap_id.split(".")[0]
        if not sap_id or sap_id.lower() == "nan":
            continue
        info = {
            "sap_id": sap_id,
            "nome_sap": str(r.get("Nome 1", "")).strip(),
            "blq": str(r.get("BlqE", "")).strip() if pd.notna(r.get("BlqE")) else "",
        }
        for col in ("CNPJ", "CPF/CNPJ"):
            if col in df.columns:
                d = norm_doc(r[col])
                if d and d not in by_doc:
                    by_doc[d] = info
        if "Endereço de e-mail" in df.columns:
            em = norm_txt(r["Endereço de e-mail"]).lower()
            if em and "@" in em and em not in by_email:
                by_email[em] = info
        if "Nome 1" in df.columns:
            nm = norm_txt(r["Nome 1"])
            if nm and nm not in by_nome:
                by_nome[nm] = info
    return by_doc, by_email, by_nome


def carregar_vendas_fundamentais(files_gn, files_st, files_pg) -> tuple[list[dict], list[dict]]:
    vendas = []
    pg_matriz = []

    for f in files_gn or []:
        df = ler_excel_resiliente(f, sheet_name="CARTÕES", header=7)
        df = df[df["STATUS DA TRANSAÇÃO"].astype(str).str.strip().str.upper() == "APROVADA"].copy()
        for _, r in df.iterrows():
            _, nsu = norm_nsu(r["NÚMERO DO COMPROVANTE DE VENDAS (CV)"])
            dt_str = str(r["DATA/HORA DA VENDA"]).strip()[:10]
            parc = int(float(r["PARCELAS"])) if pd.notna(r["PARCELAS"]) else 1
            vendas.append({
                "origem": "GETNET",
                "nsu": nsu,
                "data_venda": dt_str,
                "valor_bruto": to_dec(r["VALOR BRUTO"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                "parcelas": parc,
                "bandeira": norm_bandeira(r["BANDEIRA"]),
                "autorizacao": str(r["NÚMERO DE AUTORIZAÇÃO (AUT)"]).strip(),
                "cliente_doc_direto": "",
                "cliente_nome_direto": "",
                "cliente_email_direto": "",
            })

    for f in files_st or []:
        df = ler_excel_resiliente(f, sheet_name="Report", header=0)
        df = df[df["ULTIMO STATUS"].astype(str).str.strip().str.upper() == "APROVADA"].copy()
        for _, r in df.iterrows():
            _, nsu = norm_nsu(r["STONE ID"])
            dt_str = str(r["DATA DA VENDA"]).strip()[:10]
            parc = int(float(r["N DE PARCELAS"])) if pd.notna(r["N DE PARCELAS"]) else 1
            vendas.append({
                "origem": "STONE",
                "nsu": nsu,
                "data_venda": dt_str,
                "valor_bruto": to_dec(r["VALOR BRUTO"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                "parcelas": parc,
                "bandeira": norm_bandeira(r["BANDEIRA"]),
                "autorizacao": str(r["CÓDIGO DE AUTORIZAÇÃO"]).strip(),
                "cliente_doc_direto": "",
                "cliente_nome_direto": "",
                "cliente_email_direto": "",
            })

    for f in files_pg or []:
        df = ler_csv_inteligente(f)
        df = df[df["Status"].astype(str).str.strip().str.lower() == "paid"].copy()
        for _, r in df.iterrows():
            _, nsu = norm_nsu(r.get("NSU", ""))
            acq = norm_txt(r.get("Acquirer", ""))
            meta = str(r.get("Metadata", ""))
            dt_raw = str(r.get("Paid_Date") or r.get("Created_Date") or "").strip()[:10]
            if "-" in dt_raw:
                partes = dt_raw.split("-")
                dt_str = f"{partes[2]}/{partes[1]}/{partes[0]}"
            else:
                dt_str = dt_raw
            parc_raw = str(r.get("Installments", "")).strip()
            parc = int(float(parc_raw)) if parc_raw and parc_raw.lower() != "nan" else 1
            val = (to_dec(r.get("Amount_In_Cents", "0")) / Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            doc = norm_doc(r.get("Customer_Document", ""))
            nome = str(r.get("Customer_Name", "")).strip()
            email = norm_txt(r.get("Customer_Email", "")).lower()

            if acq == "PAGARME" or "codigos_pos" in meta or "centro" in meta:
                vendas.append({
                    "origem": "PAGARME_FILIAL",
                    "nsu": nsu,
                    "data_venda": dt_str,
                    "valor_bruto": val,
                    "parcelas": parc,
                    "bandeira": norm_bandeira(r.get("Card_Brand", "")),
                    "autorizacao": str(r.get("Acquirer_Authorization_Code", "")).strip(),
                    "cliente_doc_direto": doc,
                    "cliente_nome_direto": nome,
                    "cliente_email_direto": email,
                })
            else:
                pg_matriz.append({
                    "nsu": nsu,
                    "doc": doc,
                    "nome": nome,
                    "email": email,
                    "charge_id": str(r.get("Charge_Id", "")).strip(),
                })

    return vendas, pg_matriz


def carregar_auxiliares_cliente(pg_matriz: list[dict], files_cp, files_paygo):
    pg_by_nsu = {item["nsu"]: item for item in pg_matriz if item["nsu"]}

    cp_by_nsu = {}
    cp_by_dvb = {}
    for f in files_cp or []:
        df = ler_excel_resiliente(f, sheet_name=0, header=0)
        df = df[df["Data"].notna()].copy()
        for _, r in df.iterrows():
            _, nsu = norm_nsu(r.get("NSU/TID", ""))
            cli = str(r.get("Cliente", "")) if pd.notna(r.get("Cliente")) else ""
            m_doc = re.search(r"\(([\d.\-/]+)\)", cli)
            doc = norm_doc(m_doc.group(1)) if m_doc else ""
            nome = re.sub(r"\([^)]*\)", "", cli).strip()
            dt_str = str(r.get("Data", "")).strip()[:10]
            val_str = f"{to_dec(r.get('Valor Bruto', '0')):.2f}"
            band = norm_bandeira(r.get("Bandeira", ""))[:4]
            token = str(r.get("Token/ Referência", "")).strip() if pd.notna(r.get("Token/ Referência")) else ""
            item = {"doc": doc, "nome": nome, "token": token}
            if nsu:
                cp_by_nsu[nsu] = item
            cp_by_dvb.setdefault((dt_str, val_str, band), []).append(item)

    paygo_by_nsu = {}
    for f in files_paygo or []:
        df = ler_csv_inteligente(f)
        df = df[df["STATUS TRANSACAO"].astype(str).str.strip().str.upper() == "CONFIRMADA"].copy()
        for _, r in df.iterrows():
            _, nsu = norm_nsu(r.get("REF. HOST", ""))
            if nsu:
                paygo_by_nsu[nsu] = {
                    "pedido": str(r.get("PEDIDO", "")).strip(),
                    "nome": str(r.get("NOME CLIENTE", "")).strip(),
                }

    return pg_by_nsu, cp_by_nsu, cp_by_dvb, paygo_by_nsu


def carregar_equals(files_eq) -> dict[str, list[dict]]:
    parcelas_por_nsu = {}
    for f in files_eq or []:
        df = ler_csv_inteligente(f)
        for _, r in df.iterrows():
            _, nsu = norm_nsu(r.get("N° DO COMPROVANTE DE VENDAS", ""))
            if not nsu:
                continue
            parcelas_por_nsu.setdefault(nsu, []).append({
                "parcela_num": int(float(r.get("PARCELA", 1))),
                "total_parcelas": int(float(r.get("PARCELAS", 1))),
                "previsao_pgto": str(r.get("PREVISÃO DE PAGAMENTO", "")).strip(),
                "data_venda": str(r.get("DATA DA VENDA", "")).strip(),
                "operadora": norm_txt(r.get("OPERADORA DO CARTÃO", "")).replace(".", ""),
                "autorizacao": str(r.get("NÚMERO DE AUTORIZAÇÃO", "")).strip(),
                "cod_conciliadora": str(r.get("CÓDIGO DE VENDA DA CONCILIADORA", "")).strip(),
                "valor_bruto": to_dec(r.get("VALOR BRUTO", "0")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                "status_equals": norm_txt(r.get("STATUS", "")),
            })
    for nsu in parcelas_por_nsu:
        parcelas_por_nsu[nsu].sort(key=lambda x: x["parcela_num"])
    return parcelas_por_nsu


# ==============================================================================
# MOTOR DE CONCILIAÇÃO MULTI-BASE
# ==============================================================================
def executar_conciliacao_multibase(
    vendas: list[dict],
    parcelas_equals: dict[str, list[dict]],
    pg_by_nsu: dict,
    cp_by_nsu: dict,
    cp_by_dvb: dict,
    paygo_by_nsu: dict,
    sap_by_doc: dict,
    sap_by_email: dict,
    sap_by_nome: dict,
    contas_razao: dict,
    exigir_conciliado_equals: bool = False,
):
    conciliados = []
    divergencias = []

    for idx_v, v in enumerate(vendas, start=1):
        nsu = v["nsu"]
        val_str = f"{v['valor_bruto']:.2f}"
        band4 = v["bandeira"][:4]
        motivos = []

        doc = v["cliente_doc_direto"]
        nome = v["cliente_nome_direto"]
        email = v["cliente_email_direto"]
        fonte_cli = "Pagar.me Filial" if v["origem"] == "PAGARME_FILIAL" else ""
        pedido = ""

        if nsu in pg_by_nsu:
            rm = pg_by_nsu[nsu]
            doc = doc or rm["doc"]
            nome = nome or rm["nome"]
            email = email or rm["email"]
            fonte_cli = "Pagar.me Matriz"
        elif nsu in cp_by_nsu:
            rc = cp_by_nsu[nsu]
            doc = doc or rc["doc"]
            nome = nome or rc["nome"]
            fonte_cli = "ControlPay (NSU)"
        elif len(cp_by_dvb.get((v["data_venda"], val_str, band4), [])) == 1:
            rc = cp_by_dvb[(v["data_venda"], val_str, band4)][0]
            doc = doc or rc["doc"]
            nome = nome or rc["nome"]
            fonte_cli = "ControlPay (Data+Valor)"

        if nsu in paygo_by_nsu:
            pedido = paygo_by_nsu[nsu]["pedido"]
            if not fonte_cli:
                fonte_cli = "PayGo (Sem CPF/CNPJ)"

        sap_info = sap_by_doc.get(doc) if doc else None
        if not sap_info and email and email in sap_by_email:
            sap_info = sap_by_email[email]
        if not sap_info and nome and norm_txt(nome) in sap_by_nome:
            sap_info = sap_by_nome[norm_txt(nome)]

        sap_id = sap_info["sap_id"] if sap_info else ""
        nome_sap = sap_info["nome_sap"] if sap_info else nome
        blq_sap = sap_info["blq"] if sap_info else ""

        if not sap_id:
            if doc or nome:
                motivos.append(f"Cliente identificado ({nome} / {doc}), mas sem ID na Base SAP")
            else:
                motivos.append("Cliente sem CPF/CNPJ nas bases auxiliares (venda POS ou fora do corte)")
        elif blq_sap:
            motivos.append(f"Cliente SAP {sap_id} possui bloqueio BlqE='{blq_sap}'")

        conta_razao = contas_razao.get(v["bandeira"], "")
        if not conta_razao:
            motivos.append(f"Bandeira '{v['bandeira']}' sem Conta do Razão mapeada")

        parcs_eq = parcelas_equals.get(nsu, [])
        if not parcs_eq:
            motivos.append("NSU não localizado no extrato da conciliadora Equals")
        else:
            if len(parcs_eq) != v["parcelas"]:
                motivos.append(
                    f"Divergência de parcelas: Adquirente={v['parcelas']} vs. Equals={len(parcs_eq)}"
                )
            soma_eq = sum((p["valor_bruto"] for p in parcs_eq), Decimal("0.00"))
            diff = (v["valor_bruto"] - soma_eq).copy_abs()
            if diff > Decimal("0.05"):
                motivos.append(
                    f"Divergência de valor bruto: Adquirente=R$ {v['valor_bruto']:.2f} vs. Equals=R$ {soma_eq:.2f}"
                )
            elif diff > Decimal("0.00") and parcs_eq:
                parcs_eq = [dict(x) for x in parcs_eq]
                parcs_eq[-1]["valor_bruto"] += (v["valor_bruto"] - soma_eq)

            if exigir_conciliado_equals:
                nao_conc = [p for p in parcs_eq if p["status_equals"] != "CONCILIADO"]
                if nao_conc:
                    motivos.append(f"{len(nao_conc)} parcela(s) ainda EM ABERTO na Equals")

        registro = {
            "linha_origem": idx_v,
            "Origem": v["origem"],
            "Data Venda": v["data_venda"],
            "NSU": nsu,
            "Autorização": v["autorizacao"],
            "Pedido": pedido or nsu,
            "ID SAP": sap_id,
            "Cliente": nome_sap,
            "CPF/CNPJ": doc,
            "Fonte Cliente": fonte_cli or "Não identificada",
            "Bandeira": v["bandeira"],
            "Conta Razão": conta_razao,
            "Parcelas": v["parcelas"],
            "Valor Bruto": float(v["valor_bruto"]),
            "Status Equals": ", ".join(sorted({p["status_equals"] for p in parcs_eq})) if parcs_eq else "AUSENTE",
            "itens_fb75": parcs_eq,
        }

        if motivos:
            registro["Motivo Bloqueio"] = " | ".join(motivos)
            divergencias.append(registro)
        else:
            conciliados.append(registro)

    return conciliados, divergencias


# ==============================================================================
# GERADOR DE VBSCRIPT OFICIAL DA V2.0 (PRESERVADO 100%)
# - Modal Empresa BKPF-BUKRS = 1000
# - Deteccao dinamica de separador de data ('.' ou '/')
# - SetCellDirect / SetTextoItemCell com rolagem vertical e horizontal
# - Pula VALUT (Dt. efetiva) e TXJCD (Domicilio fiscal)
# - ConfirmarAvisos + Semaforo Verde (S_TL_G)
# - Abas Pagamentos (8) e Detalhe (CONCILIACAO CAR)
# - Gravar Definitivo (Ctrl+S) ou Pre-editar (tbar[1]/btn[13])
# - Log local resultado_fb75_*.txt em 10 colunas
# ==============================================================================
def _vbs_esc(texto) -> str:
    return str(texto or "").replace('"', '""').strip()


def gerar_vbscript_fb75_homologado(
    conciliados: list[dict],
    empresa: str = "1000",
    modo_execucao: str = "Pré-editar (Salvar Pré-editado)",
) -> str:
    modo_pre_editar = "Pré-editar" in modo_execucao
    linhas = [
        "' ==========================================================================",
        "' ROBÔ SAP ECC FB75 — S.I.N. IMPLANT SYSTEM (NÚCLEO V2.0 HOMOLOGADO)",
        f"' Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')} | Lote: {len(conciliados)} documentos",
        "' ==========================================================================",
        "Option Explicit",
        "Dim SapGuiAuto, application, connection, session",
        "Dim fso, logFile, logPath, ts, sepData, usuarioSap, sistemaSap, mandanteSap",
        "",
        "On Error Resume Next",
        'Set SapGuiAuto = GetObject("SAPGUI")',
        "If Err.Number <> 0 Or SapGuiAuto Is Nothing Then",
        '    MsgBox "SAP Logon não encontrado. Abra o SAP e faça login antes de executar.", vbCritical, "Erro SAP GUI"',
        "    WScript.Quit 1",
        "End If",
        "Set application = SapGuiAuto.GetScriptingEngine",
        "Set connection = application.Children(0)",
        "Set session = connection.Children(0)",
        "On Error GoTo 0",
        "",
        "usuarioSap = session.Info.User",
        "sistemaSap = session.Info.SystemName",
        "mandanteSap = session.Info.Client",
        "",
        'Set fso = CreateObject("Scripting.FileSystemObject")',
        'ts = Year(Now) & Right("0" & Month(Now), 2) & Right("0" & Day(Now), 2) & "_" & Right("0" & Hour(Now), 2) & Right("0" & Minute(Now), 2) & Right("0" & Second(Now), 2)',
        'logPath = fso.GetParentFolderName(WScript.ScriptFullName) & "\resultado_fb75_" & ts & ".txt"',
        "Set logFile = fso.CreateTextFile(logPath, True)",
        'logFile.WriteLine "Usuario_SAP;Ambiente_SAP;Linha_Excel;Cliente;Referencia_Pedido;Valor_Total;Parcelas;Numero_Documento_SAP;Status;Detalhe_SAP"',
        "",
        "Function FormatarDataSAP(dtStr, sep)",
        "    Dim p",
        '    p = Split(Replace(dtStr, ".", "/"), "/")',
        "    If UBound(p) = 2 Then",
        "        FormatarDataSAP = p(0) & sep & p(1) & sep & p(2)",
        "    Else",
        "        FormatarDataSAP = dtStr",
        "    End If",
        "End Function",
        "",
        "Sub ConfirmarAvisos()",
        "    Dim i, msgType",
        "    For i = 1 To 5",
        "        On Error Resume Next",
        "        If session.Children.Count > 1 Then",
        '            session.findById("wnd[1]/tbar[0]/btn[0]").press',
        "        End If",
        '        msgType = session.findById("wnd[0]/sbar").MessageType',
        '        If msgType = "W" Or msgType = "I" Then',
        '            session.findById("wnd[0]").sendVKey 0',
        "        Else",
        "            Exit For",
        "        End If",
        "        On Error GoTo 0",
        "    Next",
        "End Sub",
        "",
        "Function SetCellDirect(tbl, visRow, colSuffix, valor)",
        "    Dim c, cellObj, cellName",
        "    SetCellDirect = False",
        "    On Error Resume Next",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Set cellObj = tbl.GetCell(visRow, c)",
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        "            cellName = UCase(cellObj.Name)",
        '            If InStr(cellName, "VALUT") = 0 And InStr(cellName, "TXJCD") = 0 Then',
        '                If Right(cellName, Len(colSuffix)) = UCase(colSuffix) Or InStr(cellName, "-" & UCase(colSuffix)) > 0 Then',
        "                    cellObj.Text = valor",
        "                    If Err.Number = 0 Then",
        "                        SetCellDirect = True",
        "                        Exit Function",
        "                    End If",
        "                End If",
        "            End If",
        "        End If",
        "        Err.Clear",
        "    Next",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Function SetTextoItemCell(tbl, visRow, valor)",
        "    Dim origH, maxH, stepH",
        '    If SetCellDirect(tbl, visRow, "SGTXT", valor) Then',
        "        SetTextoItemCell = True",
        "        Exit Function",
        "    End If",
        "    On Error Resume Next",
        "    origH = tbl.horizontalScrollbar.Position",
        "    maxH = tbl.horizontalScrollbar.Maximum",
        "    For stepH = 1 To maxH",
        "        tbl.horizontalScrollbar.Position = stepH",
        '        Set tbl = session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/tblSAPLFSKBTABLE")',
        '        If SetCellDirect(tbl, visRow, "SGTXT", valor) Then',
        "            tbl.horizontalScrollbar.Position = origH",
        "            SetTextoItemCell = True",
        "            Exit Function",
        "        End If",
        "    Next",
        "    tbl.horizontalScrollbar.Position = origH",
        "    On Error GoTo 0",
        "    SetTextoItemCell = False",
        "End Function",
        "",
    ]

    for idx, doc in enumerate(conciliados, start=1):
        itens = doc["itens_fb75"]
        vals = ", ".join(f'"{fmt_brl_sap(it["valor_bruto"])}"' for it in itens)
        atrs = ", ".join(
            f'"{_vbs_esc((doc["Bandeira"] + " " + it["previsao_pgto"])[:18])}"' for it in itens
        )
        opers = ", ".join(f'"{_vbs_esc(it["operadora"])}"' for it in itens)
        mont_sap = fmt_brl_sap(Decimal(str(doc["Valor Bruto"])))
        ref_sap = _vbs_esc(str(doc["Pedido"])[:16])
        txt_cab = _vbs_esc(f"CRÉDITO {doc['Bandeira']}"[:50])

        linhas.append(f"' Lançamento #{idx} — NSU {doc['NSU']} ({_vbs_esc(doc['Cliente'])})")
        linhas.append(
            f'ProcessarDocumentoFB75 "{doc["linha_origem"]}", "{_vbs_esc(doc["ID SAP"])}", '
            f'"{_vbs_esc(doc["Data Venda"])}", "{ref_sap}", "{mont_sap}", '
            f'"{txt_cab}", "{_vbs_esc(doc["Conta Razão"])}", Array({vals}), Array({atrs}), Array({opers})'
        )

    linhas += [
        "",
        "logFile.Close",
        'MsgBox "Processamento FB75 concluído! Log salvo em:" & vbCrLf & logPath, vbInformation, "Automação SAP FB75"',
        "WScript.Quit 0",
        "",
        "Sub ProcessarDocumentoFB75(linhaOrig, clienteSAP, dataVenda, referencia, montanteTotal, textoCab, contaRazao, arrValores, arrAtribuicoes, arrOperadoras)",
        "    Dim i, tbl, visRows, rowSlot, ampelIcon, statusMsg, qtdParc",
        "    qtdParc = UBound(arrValores) + 1",
        "    On Error Resume Next",
        '    session.findById("wnd[0]/tbar[0]/okcd").text = "/nFB75"',
        '    session.findById("wnd[0]").sendVKey 0',
        "    If session.Children.Count > 1 Then",
        f'        session.findById("wnd[1]/usr/txtBKPF-BUKRS").text = "{_vbs_esc(empresa)}"',
        '        session.findById("wnd[1]/tbar[0]/btn[0]").press',
        "    End If",
        '    If InStr(session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/ctxtINVFO-BUDAT").text, "/") > 0 Then',
        '        sepData = "/"',
        "    Else",
        '        sepData = "."',
        "    End If",
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/ctxtINVFO-ACCNT").text = clienteSAP',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/ctxtINVFO-BLDAT").text = FormatarDataSAP(dataVenda, sepData)',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/ctxtINVFO-BUDAT").text = FormatarDataSAP(dataVenda, sepData)',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/txtINVFO-XBLNR").text = referencia',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/txtINVFO-WRBTR").text = montanteTotal',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/ctxtINVFO-WAERS").text = "BRL"',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/txtINVFO-SGTXT").text = textoCab',
        '    session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/chkINVFO-XMWST").selected = False',
        "    If Err.Number <> 0 Then",
        '        logFile.WriteLine usuarioSap & ";" & sistemaSap & "-" & mandanteSap & ";" & linhaOrig & ";" & clienteSAP & ";" & referencia & ";" & montanteTotal & ";" & qtdParc & ";;ERRO_CABECALHO;" & Err.Description',
        "        Err.Clear",
        "        Exit Sub",
        "    End If",
        "",
        '    Set tbl = session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/tblSAPLFSKBTABLE")',
        "    visRows = tbl.VisibleRowCount",
        "    For i = 0 To UBound(arrValores)",
        "        If i >= visRows Then",
        "            tbl.verticalScrollbar.Position = i - visRows + 1",
        '            Set tbl = session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/tblSAPLFSKBTABLE")',
        "            rowSlot = visRows - 1",
        "        Else",
        "            rowSlot = i",
        "        End If",
        '        Call SetCellDirect(tbl, rowSlot, "HKONT", contaRazao)',
        '        Call SetCellDirect(tbl, rowSlot, "SHKZG", "S")',
        '        Call SetCellDirect(tbl, rowSlot, "WRBTR", arrValores(i))',
        '        Call SetCellDirect(tbl, rowSlot, "ZUONR", arrAtribuicoes(i))',
        "        Call SetTextoItemCell(tbl, rowSlot, arrOperadoras(i))",
        "    Next",
        "",
        '    session.findById("wnd[0]").sendVKey 0',
        "    ConfirmarAvisos",
        '    ampelIcon = session.findById("wnd[0]/usr/tabsTS/tabpMAIN/ssubPAGE:SAPLFDCB:0510/lblINVFO-AMPEL").IconName',
        '    If InStr(UCase(ampelIcon), "S_TL_G") = 0 Then',
        '        statusMsg = session.findById("wnd[0]/sbar").Text',
        '        logFile.WriteLine usuarioSap & ";" & sistemaSap & "-" & mandanteSap & ";" & linhaOrig & ";" & clienteSAP & ";" & referencia & ";" & montanteTotal & ";" & qtdParc & ";;BLOQUEADO_SEMAFORO;" & statusMsg',
        "        Exit Sub",
        "    End If",
        "",
        '    session.findById("wnd[0]/usr/tabsTS/tabpPAYM").select',
        '    session.findById("wnd[0]/usr/tabsTS/tabpPAYM/ssubPAGE:SAPLFDCB:0520/ctxtINVFO-ZLSCH").text = "8"',
        '    session.findById("wnd[0]/usr/tabsTS/tabpDETAIL").select',
        '    session.findById("wnd[0]/usr/tabsTS/tabpDETAIL/ssubPAGE:SAPLFDCB:0530/txtINVFO-ZUONR").text = "CONCILIAÇÃO CAR"',
    ]

    if modo_pre_editar:
        linhas.append('    session.findById("wnd[0]/tbar[1]/btn[13]").press')
    else:
        linhas.append('    session.findById("wnd[0]").sendVKey 11')

    linhas += [
        "    ConfirmarAvisos",
        '    statusMsg = session.findById("wnd[0]/sbar").Text',
        '    If session.findById("wnd[0]/sbar").MessageType = "E" Or session.findById("wnd[0]/sbar").MessageType = "A" Then',
        '        logFile.WriteLine usuarioSap & ";" & sistemaSap & "-" & mandanteSap & ";" & linhaOrig & ";" & clienteSAP & ";" & referencia & ";" & montanteTotal & ";" & qtdParc & ";;ERRO_AO_SALVAR;" & statusMsg',
        "    Else",
        '        logFile.WriteLine usuarioSap & ";" & sistemaSap & "-" & mandanteSap & ";" & linhaOrig & ";" & clienteSAP & ";" & referencia & ";" & montanteTotal & ";" & qtdParc & ";" & statusMsg & ";SUCESSO;" & statusMsg',
        "    End If",
        "    On Error GoTo 0",
        "End Sub",
    ]
    return "\r\n".join(linhas)


# ==============================================================================
# INTERFACE PRINCIPAL DA PÁGINA 2
# ==============================================================================
def main():
    aplicar_identidade_visual_sin()
    if not verificar_autenticacao():
        return

    renderizar_cabecalho_sin(
        "Conciliação Automática Multi-Base (GetNet, Stone, Pagar.me) × Equals × Gateways × Base ID SAP"
    )

    with st.sidebar:
        if st.session_state.get("usuario_logado"):
            st.markdown(f"**Usuário:** `{st.session_state['usuario_logado']}`")
            if st.button("Sair / Limpar Sessão", use_container_width=True):
                st.session_state.clear()
                st.rerun()
            st.divider()

        st.header("Parâmetros Contábeis")
        empresa_sap = st.text_input("Empresa SAP", value="1000")
        exigir_conc = st.checkbox(
            "Exigir status 'CONCILIADO' na Equals",
            value=False,
            help="Se marcado, parcelas ainda 'EM ABERTO' na Equals ficam retidas na aba de pendências.",
        )
        modo_execucao = st.selectbox(
            "Modo de Finalização no SAP FB75",
            ["Pré-editar (Salvar Pré-editado)", "Gravar definitivo (Ctrl+S)"],
        )
        with st.expander("Contas do Razão (FBL3N)"):
            c_amex = st.text_input("AMEX", value="112023")
            c_visa = st.text_input("VISA", value="112025")
            c_master = st.text_input("MASTERCARD", value="112026")
            c_elo = st.text_input("ELO", value="112028")

    contas = {
        "AMEX": c_amex.strip(),
        "AMERICAN EXPRESS": c_amex.strip(),
        "VISA": c_visa.strip(),
        "MASTER": c_master.strip(),
        "MASTERCARD": c_master.strip(),
        "ELO": c_elo.strip(),
    }

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("#### 1. Bases Fundamentais")
        up_gn = st.file_uploader("GetNet (Vendas Detalhado .xlsx)", type=["xlsx", "xls"], accept_multiple_files=True)
        up_st = st.file_uploader("Stone (Report .xlsx)", type=["xlsx", "xls"], accept_multiple_files=True)
        up_pg = st.file_uploader("Pagar.me (Matriz + Filiais .csv)", type=["csv"], accept_multiple_files=True)

    with col2:
        st.markdown("#### 2. Conciliadora & Cadastro SAP")
        up_eq = st.file_uploader("Equals (Extrato Conciliadora .csv)", type=["csv"], accept_multiple_files=True)
        up_sap = st.file_uploader("Base ID SAP (.xlsx)", type=["xlsx", "xls"], accept_multiple_files=False)

    with col3:
        st.markdown("#### 3. Gateways Auxiliares (Clientes)")
        up_cp = st.file_uploader("ControlPay (Vendas Analítico .xlsx)", type=["xlsx", "xls"], accept_multiple_files=True)
        up_paygo = st.file_uploader("PayGo (export-vendas .csv)", type=["csv"], accept_multiple_files=True)

    if st.button("Executar Conciliação Cruzada", type="primary", use_container_width=True):
        if not (up_gn or up_st or up_pg) or not up_eq or not up_sap:
            st.warning("Envie ao menos uma Base Fundamental (GetNet, Stone ou Pagar.me), o arquivo da Equals e a Base ID SAP.")
            return

        with st.spinner("Processando bases, cruzando NSUs/TIDs e validando IDs SAP..."):
            sap_doc, sap_email, sap_nome = indexar_base_sap(up_sap)
            vendas, pg_mat = carregar_vendas_fundamentais(up_gn, up_st, up_pg)
            pg_nsu, cp_nsu, cp_dvb, paygo_nsu = carregar_auxiliares_cliente(pg_mat, up_cp, up_paygo)
            parcs_eq = carregar_equals(up_eq)

            conc, div = executar_conciliacao_multibase(
                vendas,
                parcs_eq,
                pg_nsu,
                cp_nsu,
                cp_dvb,
                paygo_nsu,
                sap_doc,
                sap_email,
                sap_nome,
                contas,
                exigir_conciliado_equals=exigir_conc,
            )

        tot_vendas = len(vendas)
        val_conc = sum(d["Valor Bruto"] for d in conc)
        val_div = sum(d["Valor Bruto"] for d in div)

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Total Vendas Fundamentais", f"{tot_vendas}")
        k2.metric("Prontas para FB75", f"{len(conc)}", f"R$ {val_conc:,.2f}")
        k3.metric("Retidas / Pendências", f"{len(div)}", f"R$ {val_div:,.2f}", delta_color="inverse")
        k4.metric("Taxa de Automação", f"{(len(conc)/tot_vendas*100 if tot_vendas else 0):.1f}%")

        tab_ok, tab_err = st.tabs([f"Conciliados ({len(conc)})", f"Pendências / Auditoria ({len(div)})"])
        with tab_ok:
            if conc:
                df_ok = pd.DataFrame(conc).drop(columns=["itens_fb75", "linha_origem"])
                st.dataframe(df_ok, use_container_width=True, hide_index=True)
                vbs_txt = gerar_vbscript_fb75_homologado(
                    conc,
                    empresa=empresa_sap,
                    modo_execucao=modo_execucao,
                )
                st.download_button(
                    "Baixar Robô SAP Pronto (executar_fb75.vbs)",
                    data=vbs_txt.encode("cp1252", errors="replace"),
                    file_name=f"executar_fb75_multibase_{datetime.now().strftime('%Y%m%d_%H%M')}.vbs",
                    mime="text/plain",
                )
            else:
                st.info("Nenhum lançamento apto neste filtro.")

        with tab_err:
            if div:
                df_err = pd.DataFrame(div).drop(columns=["itens_fb75", "linha_origem"])
                st.dataframe(df_err, use_container_width=True, hide_index=True)
                buf_xlsx = io.BytesIO()
                with pd.ExcelWriter(buf_xlsx, engine="openpyxl") as writer:
                    df_err.to_excel(writer, index=False, sheet_name="Pendencias_Conciliacao")
                st.download_button(
                    "Baixar Planilha de Pendências (.xlsx)",
                    data=buf_xlsx.getvalue(),
                    file_name=f"pendencias_conciliacao_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            else:
                st.success("Zero pendências! 100% do lote conciliado.")


if __name__ == "__main__":
    main()
