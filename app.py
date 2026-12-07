import io
import re
import zipfile
import unicodedata
import datetime
from decimal import Decimal
import xml.etree.ElementTree as ET
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Conciliação SAP x Adquirentes", layout="wide")

UF_MAP = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia",
    "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás",
    "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul", "MG": "Minas Gerais",
    "PA": "Pará", "PB": "Paraíba", "PR": "Paraná", "PE": "Pernambuco", "PI": "Piauí",
    "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte", "RS": "Rio Grande do Sul",
    "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina", "SP": "São Paulo",
    "SE": "Sergipe", "TO": "Tocantins",
}

CONTAS_BANDEIRAS_FBL5N = {"123321", "123324", "123326", "123323"}  # Master, Visa, Elo, Amex


def norm_text(s) -> str:
    if pd.isna(s) or s is None:
        return ""
    txt = unicodedata.normalize("NFKD", str(s)).encode("ASCII", "ignore").decode("ASCII")
    return re.sub(r"\s+", " ", txt).strip().upper()


def clean_digits(v) -> str:
    if pd.isna(v) or v is None:
        return ""
    s = str(v).strip()
    if "e+" in s.lower():
        try:
            s = f"{int(Decimal(s))}"
        except Exception:
            pass
    if s.endswith(".0"):
        s = s[:-2]
    return re.sub(r"\D", "", s)


def clean_auth(v) -> str:
    if pd.isna(v) or v is None:
        return ""
    s = str(v).strip()
    if s.endswith(".0"):
        s = s[:-2]
    return re.sub(r"\s+", "", s).upper()


def parse_brl_float(v) -> float:
    if pd.isna(v) or v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").replace(" ", "").strip()
    if not s or s == "-":
        return 0.0
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except Exception:
        return 0.0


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
    return str(b or "").strip().title() or "Outro"


def norm_method(m) -> str:
    mn = norm_text(m)
    if "DEBIT" in mn or "DÉBIT" in mn:
        return "Débito"
    return "Crédito"


def fast_read_excel_xml(file_bytes: bytes, sheet_name: str = None, sheet_idx: int = 1, header_row: int = 1) -> pd.DataFrame:
    """Lê XLSX/XLSM em streaming XML com root.clear() (< 0.5s para 20+ MB) e ignora bugs de styles.xml."""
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
                if el.tag.endswith("}sheet") and el.attrib.get("name") == sheet_name:
                    rid = el.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                    t = rid_map[rid].lstrip("/")
                    sheet_target = t if t.startswith("xl/") else "xl/" + t
                    break

        rows = []
        max_col = 0
        with z.open(sheet_target) as f:
            ctx = ET.iterparse(f, events=("start", "end"))
            _, root = next(ctx)
            cur_row = {}
            for ev, el in ctx:
                if ev == "end" and el.tag.endswith("}c"):
                    ref = el.attrib.get("r", "")
                    col_str = "".join(ch for ch in ref if ch.isalpha())
                    col_idx = 0
                    for ch in col_str:
                        col_idx = col_idx * 26 + (ord(ch) - 64)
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
                    cur_row[col_idx] = val
                elif ev == "end" and el.tag.endswith("}row"):
                    r_num = int(el.attrib.get("r", 0))
                    if r_num >= header_row and cur_row:
                        rows.append(dict(cur_row))
                    cur_row = {}
                    root.clear()

    if not rows:
        return pd.DataFrame()
    matrix = [[r.get(c, None) for c in range(1, max_col + 1)] for r in rows]
    hdr = [str(c).strip() if c is not None else f"col_{i}" for i, c in enumerate(matrix[0])]
    return pd.DataFrame(matrix[1:], columns=hdr)


def read_csv_smart(file_bytes: bytes) -> pd.DataFrame:
    for enc in ("utf-8-sig", "cp1252", "latin1"):
        try:
            return pd.read_csv(io.BytesIO(file_bytes), sep=None, engine="python", encoding=enc)
        except Exception:
            continue
    return pd.DataFrame()


@st.cache_data(show_spinner=False)
def build_sap_index(sap_bytes: bytes):
    df_sap = fast_read_excel_xml(sap_bytes, sheet_idx=1, header_row=1)
    s_doc, s_nom, s_n35, s_em = {}, {}, {}, {}
    for _, r in df_sap.iterrows():
        cli = r.get("Cliente")
        if not cli:
            continue
        try:
            cli_int = int(float(cli))
        except Exception:
            continue
        dc = clean_digits(r.get("CPF/CNPJ")) or clean_digits(r.get("CNPJ"))
        dp = dc.zfill(11) if 0 < len(dc) <= 11 else (dc.zfill(14) if 11 < len(dc) <= 14 else dc)
        nn = norm_text(r.get("Nome 1"))
        em = str(r.get("Endereço de e-mail") or "").strip().upper()
        info = (
            cli_int,
            str(r.get("Nome 1") or "").strip(),
            dp,
            str(r.get("Local") or "-").strip(),
            UF_MAP.get(str(r.get("Rg") or "").strip().upper(), "-"),
        )
        if dp and dp not in s_doc:
            s_doc[dp] = info
        if nn and nn not in s_nom:
            s_nom[nn] = info
        if len(nn) >= 12 and nn[:35] not in s_n35:
            s_n35[nn[:35]] = info
        if "@" in em and em not in s_em:
            s_em[em] = info
    return s_doc, s_nom, s_n35, s_em


def resolve_sap_id(sap_index, doc="", nome="", email=""):
    s_doc, s_nom, s_n35, s_em = sap_index
    dc = clean_digits(doc)
    dp = dc.zfill(11) if 0 < len(dc) <= 11 else (dc.zfill(14) if 11 < len(dc) <= 14 else dc)
    if dp and dp in s_doc:
        return s_doc[dp], "CPF/CNPJ Exato"
    nn = norm_text(nome)
    if nn and nn in s_nom:
        return s_nom[nn], "Nome Exato"
    if len(nn) >= 12 and nn[:35] in s_n35:
        return s_n35[nn[:35]], "Nome SAP (35 chars)"
    em = str(email or "").strip().upper()
    if "@" in em and em in s_em:
        return s_em[em], "E-mail"
    return (800921, nome or "CLIENTE NÃO LOCALIZADO", dp, "-", "-"), "ALERTA_800921"


def index_controlpay(cp_bytes: bytes):
    df_cp = fast_read_excel_xml(cp_bytes, sheet_idx=1, header_row=1)
    by_auth, by_nsu = {}, {}
    for _, r in df_cp.iterrows():
        au = clean_auth(r.get("Token/ Referência", ""))
        nsu = clean_digits(r.get("NSU/TID", ""))
        cli_raw = str(r.get("Cliente") or "")
        m_doc = re.search(r"\(([\d\.\-\/]+)\)\s*(.*)", cli_raw)
        doc_cp = clean_digits(m_doc.group(1)) if m_doc else ""
        nom_cp = m_doc.group(2).strip() if m_doc else cli_raw.strip()
        ent = {"doc": doc_cp, "nome": nom_cp, "auth": au}
        if au:
            by_auth[au] = ent
            by_auth[au.lstrip("0")] = ent
        if nsu:
            by_nsu[nsu] = ent
    return by_auth, by_nsu


def update_xlsm_dados_adquirentes(xlsm_bytes: bytes, df_novos: pd.DataFrame = None, overwrite_status_map: dict = None) -> bytes:
    ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ET.register_namespace("", ns_main)
    in_mem = io.BytesIO()

    with zipfile.ZipFile(io.BytesIO(xlsm_bytes), "r") as zin:
        wb_xml = ET.fromstring(zin.read("xl/workbook.xml"))
        rels_xml = ET.fromstring(zin.read("xl/_rels/workbook.xml.rels"))
        rid_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels_xml}
        target_sheet = None
        for el in wb_xml.iter():
            if el.tag.endswith("}sheet") and el.attrib.get("name") == "Dados_Adquirentes":
                rid = el.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                t = rid_map[rid].lstrip("/")
                target_sheet = t if t.startswith("xl/") else "xl/" + t
                break

        shared = []
        if "xl/sharedStrings.xml" in zin.namelist():
            s_root = ET.fromstring(zin.read("xl/sharedStrings.xml"))
            for si in s_root.iter():
                if si.tag.endswith("}si"):
                    shared.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t")))

        sheet_root = ET.fromstring(zin.read(target_sheet))
        sheet_data = next(el for el in sheet_root.iter() if el.tag.endswith("}sheetData"))

        def col_letter(idx: int) -> str:
            res = ""
            while idx > 0:
                idx, rem = divmod(idx - 1, 26)
                res = chr(65 + rem) + res
            return res

        def make_inline_cell(ref: str, val):
            c = ET.Element(f"{{{ns_main}}}c", {"r": ref})
            if val is None or (isinstance(val, float) and pd.isna(val)) or str(val).strip() == "":
                return c
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                v = ET.SubElement(c, f"{{{ns_main}}}v")
                v.text = str(val)
            else:
                c.attrib["t"] = "inlineStr"
                is_el = ET.SubElement(c, f"{{{ns_main}}}is")
                t_el = ET.SubElement(is_el, f"{{{ns_main}}}t")
                t_el.text = str(val)
            return c

        if overwrite_status_map is not None:
            for row_el in list(sheet_data):
                r_num = int(row_el.attrib.get("r", 0))
                if r_num <= 4:
                    continue
                pedido_val = ""
                status_cell = None
                for c_el in list(row_el):
                    ref = c_el.attrib.get("r", "")
                    c_letters = "".join(ch for ch in ref if ch.isalpha())
                    if c_letters == "C":
                        t = c_el.attrib.get("t", "")
                        v_el = next((x for x in c_el if x.tag.endswith("}v")), None)
                        is_el = next((x for x in c_el if x.tag.endswith("}is")), None)
                        if t == "s" and v_el is not None:
                            pedido_val = shared[int(v_el.text)]
                        elif t == "inlineStr" and is_el is not None:
                            pedido_val = "".join(x.text or "" for x in is_el.iter() if x.tag.endswith("}t"))
                        elif v_el is not None:
                            pedido_val = v_el.text or ""
                    elif c_letters == "O":
                        status_cell = c_el

                auth_key = clean_auth(pedido_val)
                if auth_key:
                    novo_status = (
                        "Baixa Automatica"
                        if (auth_key in overwrite_status_map or auth_key.lstrip("0") in overwrite_status_map)
                        else "Creditar"
                    )
                    new_c = make_inline_cell(f"O{r_num}", novo_status)
                    if status_cell is not None:
                        row_el.remove(status_cell)
                    row_el.append(new_c)

        if df_novos is not None and not df_novos.empty:
            existing_rows = [int(r.attrib.get("r", 0)) for r in sheet_data]
            next_r = max(existing_rows) + 1 if existing_rows else 5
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

        updated_sheet_xml = ET.tostring(sheet_root, encoding="utf-8", xml_declaration=True)
        with zipfile.ZipFile(in_mem, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename == target_sheet:
                    zout.writestr(item, updated_sheet_xml)
                else:
                    zout.writestr(item, zin.read(item.filename))

    return in_mem.getvalue()


def build_registro(
    plataforma, data_venda, auth_code, adquirente, valor, nsu, bandeira, cartao,
    parcelas, metodo_pgto, sap_idx, doc_val="", nom_val="", em_val="", data_lanc=""
):
    (sap_id, sap_nome, sap_doc, cidade, estado), origem_match = resolve_sap_id(sap_idx, doc_val, nom_val, em_val)
    br_norm = norm_brand(bandeira)
    acq_norm = str(adquirente or "").strip().title()
    id_acq = 3 if "STONE" in acq_norm.upper() else (2 if "GET" in acq_norm.upper() else 1)
    id_br = 3 if br_norm == "Master" else (2 if br_norm == "Visa" else (4 if br_norm == "Elo" else 1))

    alerta = None
    if sap_id == 800921:
        alerta = {
            "Plataforma": plataforma,
            "Adquirente": acq_norm,
            "Cod_Autorizacao": auth_code,
            "NSU": nsu,
            "Cliente_Extrato": nom_val or "NÃO IDENTIFICADO",
            "CPF_CNPJ": doc_val,
            "Bandeira": br_norm,
            "Valor": round(valor, 2),
            "ID_Atribuido": 800921,
        }

    reg = {
        "PLATAFORMA": plataforma,
        "TRANSACAO": str(data_venda or "")[:10],
        "PEDIDOS": auth_code,
        "ADQUIRENTE": acq_norm,
        "VALOR": round(valor, 2),
        "REF. HOST": nsu,
        "REF. HOST2": nsu,
        "BANDEIRA": br_norm,
        "CARTAO": str(cartao or "").strip(),
        "STATUS TRANSACAO": "Confirmada",
        "PARCELAS": max(1, int(float(parcelas or 1))),
        "NOME CLIENTE": sap_nome,
        "CPF/CNPJ": sap_doc or doc_val,
        "SAP": sap_id,
        "STATUS": "Creditar",
        "LANÇAMENTO": data_lanc,
        "OBS": auth_code,
        "METODO PGTO": norm_method(metodo_pgto),
        "OBSERVAÇÃO LOCAL": cidade,
        "DESCRIÇÃO": "-" if sap_id != 800921 else "NÃO LOCALIZADO BASE SAP (800921)",
        "MÊS": "Dezembro",
        "SEMANAS": "Semana 1",
        "ID_ADQUIRENTE": id_acq,
        "ID_BANDEIRA": id_br,
        "ESTADO": estado,
    }
    return reg, alerta


st.title("Conciliação Adquirentes x SAP (100% Vínculo + Stone/GetNet + Pós-FBL5N)")

aba1, aba2 = st.tabs([
    "1️⃣ Montar .XLSM Consolidado (Pagar.me, PayGo, Stone, GetNet + ID SAP)",
    "2️⃣ Cruzar FBL5N Bandeiras (Baixa Automática vs. Creditar)",
])

with aba1:
    st.subheader("Etapa 1 — Consolidação Multi-Base e Vínculo 100% com Base ID SAP")
    c1, c2 = st.columns(2)
    with c1:
        f_xlsm = st.file_uploader("Planilha Base (.xlsm)", type=["xlsm"])
        f_sap = st.file_uploader("Base ID SAP (.xlsx)", type=["xlsx"])
        f_cp = st.file_uploader("ControlPAY - Vendas Analítico (.xlsx)", type=["xlsx"])
    with c2:
        f_pagarme = st.file_uploader("Extratos Pagar.me Matriz/Filiais (.csv)", type=["csv"], accept_multiple_files=True)
        f_paygo = st.file_uploader("Extrato PayGo (.csv)", type=["csv"])
        f_stone = st.file_uploader("Extrato Stone (.xlsx)", type=["xlsx"])
        f_getnet = st.file_uploader("Extrato GetNet (.xlsx)", type=["xlsx"])

    if st.button("Processar Todas as Bases e Gerar .XLSM", type="primary"):
        if not (f_xlsm and f_sap):
            st.error("Envie ao menos a planilha .xlsm e a Base ID SAP.XLSX.")
        else:
            with st.spinner("Lendo bases, vinculando ID SAP e consolidando transações..."):
                sap_idx = build_sap_index(f_sap.getvalue())
                cp_auth, cp_nsu = index_controlpay(f_cp.getvalue()) if f_cp else ({}, {})

                registros = []
                alertas_800921 = []
                chaves_vistas = set()
                data_lanc = datetime.date.today().strftime("%d/%m/%Y")

                def add_if_unique(reg, alerta):
                    chave = (clean_auth(reg["PEDIDOS"]), clean_digits(reg["REF. HOST"]), round(reg["VALOR"], 2))
                    if chave in chaves_vistas and chave[0]:
                        return
                    chaves_vistas.add(chave)
                    registros.append(reg)
                    if alerta:
                        alertas_800921.append(alerta)

                # 1. Pagar.me (Matriz e Filiais)
                for fp in f_pagarme:
                    df_p = read_csv_smart(fp.getvalue())
                    for _, r in df_p.iterrows():
                        if str(r.get("Status", "")).lower() != "paid":
                            continue
                        auth_code = clean_auth(r.get("Acquirer_Authorization_Code", ""))
                        nsu_val = clean_digits(r.get("NSU", ""))
                        doc_val = clean_digits(r.get("Customer_Document", ""))
                        nom_val = str(r.get("Customer_Name") or "").strip()
                        em_val = str(r.get("Customer_Email") or "").strip()

                        cp_hit = cp_auth.get(auth_code) or cp_auth.get(auth_code.lstrip("0")) or cp_nsu.get(nsu_val)
                        if cp_hit:
                            doc_val = doc_val or cp_hit["doc"]
                            nom_val = nom_val or cp_hit["nome"]

                        valor = float(r.get("Paid_Amount_In_Cents") or r.get("Amount_In_Cents") or 0) / 100.0
                        cartao = f"{clean_digits(r.get('Card_First_Six_Digits',''))}******{clean_digits(r.get('Card_Last_Four_Digits',''))}"
                        reg, alerta = build_registro(
                            plataforma="Pagar.Me",
                            data_venda=r.get("Created_Date", data_lanc),
                            auth_code=auth_code,
                            adquirente=r.get("Acquirer") or "Pagarme",
                            valor=valor,
                            nsu=nsu_val,
                            bandeira=r.get("Card_Brand"),
                            cartao=cartao,
                            parcelas=r.get("Installments"),
                            metodo_pgto=r.get("Payment_Method"),
                            sap_idx=sap_idx,
                            doc_val=doc_val,
                            nom_val=nom_val,
                            em_val=em_val,
                            data_lanc=data_lanc,
                        )
                        add_if_unique(reg, alerta)

                # 2. PayGo
                if f_paygo:
                    df_pg = read_csv_smart(f_paygo.getvalue())
                    for _, r in df_pg.iterrows():
                        if "CONFIRM" not in norm_text(r.get("STATUS TRANSACAO", "")):
                            continue
                        auth_code = clean_auth(r.get("REF. HOST", ""))
                        pedido_pg = clean_auth(r.get("PEDIDO", ""))
                        nom_val = str(r.get("NOME CLIENTE") or "").strip()
                        doc_val = ""

                        cp_hit = cp_auth.get(auth_code) or cp_auth.get(auth_code.lstrip("0")) or cp_auth.get(pedido_pg)
                        if cp_hit:
                            doc_val = cp_hit["doc"]
                            if norm_text(nom_val) in ("", "SINIMPLANTE"):
                                nom_val = cp_hit["nome"]

                        reg, alerta = build_registro(
                            plataforma="PayGo",
                            data_venda=r.get("TRANSACAO", data_lanc),
                            auth_code=auth_code or pedido_pg,
                            adquirente=r.get("ADQUIRENTE") or "PayGo",
                            valor=parse_brl_float(r.get("VALOR", 0)),
                            nsu=auth_code,
                            bandeira=r.get("BANDEIRA"),
                            cartao=r.get("CARTAO"),
                            parcelas=r.get("PARCELAS"),
                            metodo_pgto=r.get("METODO PGTO") or r.get("PRODUTO"),
                            sap_idx=sap_idx,
                            doc_val=doc_val,
                            nom_val=nom_val,
                            data_lanc=data_lanc,
                        )
                        add_if_unique(reg, alerta)

                # 3. Extrato Stone (.xlsx -> aba Report)
                if f_stone:
                    df_st = fast_read_excel_xml(f_stone.getvalue(), sheet_name="Report", sheet_idx=1, header_row=1)
                    for _, r in df_st.iterrows():
                        st_status = norm_text(r.get("ULTIMO STATUS", ""))
                        if st_status and "APROV" not in st_status and "CONFIRM" not in st_status:
                            continue
                        auth_code = clean_auth(r.get("CÓDIGO DE AUTORIZAÇÃO", ""))
                        nsu_val = clean_digits(r.get("STONE ID", ""))
                        doc_val = clean_digits(r.get("DOCUMENTO", ""))
                        nom_val = ""

                        cp_hit = cp_auth.get(auth_code) or cp_auth.get(auth_code.lstrip("0")) or cp_nsu.get(nsu_val)
                        if cp_hit:
                            nom_val = cp_hit["nome"]
                            if len(doc_val) != 11 and cp_hit["doc"]:
                                doc_val = cp_hit["doc"]

                        reg, alerta = build_registro(
                            plataforma="Stone",
                            data_venda=r.get("DATA DA VENDA", data_lanc),
                            auth_code=auth_code,
                            adquirente="Stone",
                            valor=parse_brl_float(r.get("VALOR BRUTO", 0)),
                            nsu=nsu_val,
                            bandeira=r.get("BANDEIRA"),
                            cartao=r.get("N DO CARTAO"),
                            parcelas=r.get("N DE PARCELAS"),
                            metodo_pgto=r.get("PRODUTO"),
                            sap_idx=sap_idx,
                            doc_val=doc_val,
                            nom_val=nom_val,
                            data_lanc=data_lanc,
                        )
                        add_if_unique(reg, alerta)

                # 4. Extrato GetNet (.xlsx -> aba CARTÕES, header na linha 8)
                if f_getnet:
                    df_get = fast_read_excel_xml(f_getnet.getvalue(), sheet_name="CARTÕES", sheet_idx=1, header_row=8)
                    for _, r in df_get.iterrows():
                        st_get = norm_text(r.get("STATUS DA TRANSAÇÃO", ""))
                        if "APROV" not in st_get and "CONFIRM" not in st_get:
                            continue
                        auth_code = clean_auth(r.get("NÚMERO DE AUTORIZAÇÃO (AUT)", ""))
                        nsu_val = clean_digits(r.get("NÚMERO DO COMPROVANTE DE VENDAS (CV)", ""))
                        doc_val = ""
                        nom_val = ""

                        cp_hit = cp_auth.get(auth_code) or cp_auth.get(auth_code.lstrip("0")) or cp_nsu.get(nsu_val)
                        if cp_hit:
                            doc_val = cp_hit["doc"]
                            nom_val = cp_hit["nome"]

                        reg, alerta = build_registro(
                            plataforma="GetNet",
                            data_venda=r.get("DATA/HORA DA VENDA", data_lanc),
                            auth_code=auth_code,
                            adquirente="GetNet",
                            valor=parse_brl_float(r.get("VALOR BRUTO", 0)),
                            nsu=nsu_val,
                            bandeira=r.get("BANDEIRA"),
                            cartao=r.get("NÚMERO DO CARTÃO"),
                            parcelas=r.get("PARCELAS"),
                            metodo_pgto=r.get("MODALIDADE"),
                            sap_idx=sap_idx,
                            doc_val=doc_val,
                            nom_val=nom_val,
                            data_lanc=data_lanc,
                        )
                        add_if_unique(reg, alerta)

                df_novos = pd.DataFrame(registros)
                xlsm_out = update_xlsm_dados_adquirentes(f_xlsm.getvalue(), df_novos=df_novos)

                st.success(f"Consolidação concluída: {len(df_novos)} transações | Valor bruto: R$ {df_novos['VALOR'].sum():,.2f}")
                if alertas_800921:
                    st.warning(
                        f"⚠️ {len(alertas_800921)} transação(ões) sem vínculo na Base ID SAP receberam o ID **800921**. "
                        "Confira os Códigos de Autorização abaixo:"
                    )
                    st.dataframe(pd.DataFrame(alertas_800921), use_container_width=True)

                st.download_button(
                    label="⬇️ Baixar .XLSM Consolidado (Etapa 1)",
                    data=xlsm_out,
                    file_name="Indicadores_SAP_x_Adquirentes_Consolidado.xlsm",
                    mime="application/vnd.ms-excel.sheet.macroEnabled.12",
                )

with aba2:
    st.subheader("Etapa 2 — Pós-Processamento com FBL5N (Bandeiras 123321, 123324, 123326, 123323)")
    f_xlsm_etapa1 = st.file_uploader("1. Arquivo .XLSM gerado na Etapa 1", type=["xlsm"], key="xlsm_e2")
    f_fbl5n = st.file_uploader("2. Exportação SAP FBL5N das Bandeiras (.xlsx, .xls ou .csv)", type=["xlsx", "xls", "csv"], key="fbl5n_e2")

    if st.button("Cruzar FBL5N e Atualizar STATUS no .XLSM", type="primary"):
        if not (f_xlsm_etapa1 and f_fbl5n):
            st.error("Carregue o arquivo .xlsm da Etapa 1 e a exportação FBL5N.")
        else:
            df_fbl5n = (
                read_csv_smart(f_fbl5n.getvalue())
                if f_fbl5n.name.lower().endswith(".csv")
                else fast_read_excel_xml(f_fbl5n.getvalue(), sheet_idx=1, header_row=1)
            )

            col_conta = next((c for c in df_fbl5n.columns if norm_text(c) in ("CONTA", "CLIENTE", "ACCOUNT")), None)
            if col_conta:
                df_f = df_fbl5n[df_fbl5n[col_conta].apply(lambda x: clean_digits(x) in CONTAS_BANDEIRAS_FBL5N)]
                if not df_f.empty:
                    df_fbl5n = df_f

            cols_chave = [
                c for c in df_fbl5n.columns
                if norm_text(c) in ("ATRIBUICAO", "REFERENCIA", "TEXTO", "ZUONR", "XBLNR", "SGTXT")
            ] or list(df_fbl5n.columns)

            auth_fbl5n_set = set()
            for col in cols_chave:
                for val in df_fbl5n[col].dropna():
                    token = clean_auth(val)
                    if token:
                        auth_fbl5n_set.add(token)
                        auth_fbl5n_set.add(token.lstrip("0"))
                    for m in re.findall(r"[A-Z0-9]{5,12}", norm_text(val)):
                        auth_fbl5n_set.add(m)
                        auth_fbl5n_set.add(m.lstrip("0"))

            xlsm_final = update_xlsm_dados_adquirentes(
                f_xlsm_etapa1.getvalue(),
                df_novos=None,
                overwrite_status_map={k: True for k in auth_fbl5n_set},
            )

            st.success(f"Cruzamento FBL5N concluído! {len(auth_fbl5n_set)} chaves de autorização indexadas.")
            st.download_button(
                label="⬇️ Baixar .XLSM Final (Baixa Automática / Creditar Atualizados)",
                data=xlsm_final,
                file_name="Indicadores_SAP_x_Adquirentes_FINAL_FBL5N.xlsm",
                mime="application/vnd.ms-excel.sheet.macroEnabled.12",
            )