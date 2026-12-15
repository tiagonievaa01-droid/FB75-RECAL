import csv
import io
import math
import re
import warnings
from datetime import date, datetime, timezone

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd
import streamlit as st
from instrucoes_uso import renderizar_botao_instrucoes
from recuperacao_execucao import (
    registrar_upload, salvar_artefato, recuperar_artefato,
    contexto_execucao, salvar_contexto_execucao,
    limpar_upload_persistido, limpar_artefato_persistido,
)

from auth_supabase import renderizar_controle_usuario_sidebar, verificar_autenticacao
from tema_sin import (
    aplicar_tema_sin,
    renderizar_cabecalho_sin,
    renderizar_logo_sidebar,
    renderizar_rodape_sin,
    renderizar_stepper_sin,
)

try:
    st.set_page_config(
        page_title="S.I.N. Implant System | Extratos de Cartões",
        page_icon="favicon_sin.png",
        layout="wide",
    )
except Exception:
    pass

if not verificar_autenticacao():
    aplicar_tema_sin()
    st.stop()

aplicar_tema_sin()
renderizar_cabecalho_sin(
    badge="S.I.N. Implant System • Contas a Receber",
    titulo="Extratos de Cartão por Adquirente",
    subtitulo="Getnet · Stone · PagarMe — vendas e recebíveis no layout da planilha geral (CARTÕES DE CRÉDITO - Adquirentes)",
    mostrar_stepper=False,
)
renderizar_botao_instrucoes("extratos_cartoes")


# ==============================================================================
# ESTILOS COMPLEMENTARES DA BANDEJA DE EXTRATOS (IDENTIDADE S.I.N.)
# ==============================================================================
st.markdown(
    """
    <style>
        .ec-tray-box {
            border: 2px dashed #ED8C00;
            border-radius: 14px;
            padding: 18px 20px 14px 20px;
            background: #FFFFFF;
            margin-bottom: 14px;
            box-shadow: 0 4px 14px rgba(84, 88, 96, 0.05);
        }
        .ec-tray-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 8px;
            margin-bottom: 6px;
        }
        .ec-tray-title {
            font-size: 16.5px;
            font-weight: 800;
            color: #23272D;
        }
        .ec-slots-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
            gap: 10px;
            margin-top: 10px;
        }
        .ec-slot {
            background: #F8F9FB;
            border: 1px solid #D8D4D7;
            border-radius: 10px;
            padding: 11px 14px;
            min-height: 84px;
            transition: all 0.15s ease;
        }
        .ec-slot.on {
            background: #FFFFFF;
            border-color: #00629D;
            box-shadow: inset 4px 0 0 #00629D, 0 2px 8px rgba(0, 98, 157, 0.08);
        }
        .ec-slot-acq {
            display: block;
            font-size: 11.5px;
            font-weight: 700;
            color: #ED8C00;
            text-transform: uppercase;
            letter-spacing: 0.4px;
        }
        .ec-slot-title {
            display: block;
            font-size: 14px;
            font-weight: 700;
            color: #23272D;
            margin: 2px 0 4px 0;
        }
        .ec-slot.on .ec-slot-title::after {
            content: " ✓";
            color: #1E8E3E;
            font-weight: 800;
        }
        .ec-slot-file {
            display: block;
            font-size: 12.5px;
            color: #6E737D;
            overflow-wrap: anywhere;
        }
        .ec-slot.on .ec-slot-file {
            color: #00629D;
            font-weight: 600;
        }
        .ec-summary-table {
            width: 100%;
            border-collapse: collapse;
            background: #FFFFFF;
            border-radius: 12px;
            overflow: hidden;
            border: 1px solid #D8D4D7;
            font-size: 14px;
            font-variant-numeric: tabular-nums;
            margin-bottom: 14px;
        }
        .ec-summary-table th {
            background: #F3F5F8;
            color: #00629D;
            font-weight: 700;
            font-size: 12.5px;
            text-transform: uppercase;
            letter-spacing: 0.4px;
            padding: 10px 14px;
            border-bottom: 2px solid #00629D;
            text-align: right;
        }
        .ec-summary-table th:first-child {
            text-align: left;
        }
        .ec-summary-table td {
            padding: 10px 14px;
            border-bottom: 1px solid #E6E4E6;
            text-align: right;
            color: #23272D;
        }
        .ec-summary-table td:first-child {
            text-align: left;
            font-weight: 700;
        }
        .ec-summary-table tr.neg td {
            color: #C20019;
            background: rgba(194, 0, 25, 0.03);
        }
        .ec-summary-table tr.neg td:first-child {
            color: #6E737D;
            font-weight: 600;
        }
        .ec-msg-list {
            list-style: none;
            padding: 0;
            margin: 8px 0 18px 0;
            display: grid;
            gap: 8px;
        }
        .ec-msg-item {
            padding: 10px 14px;
            border-radius: 10px;
            background: #FFFFFF;
            border: 1px solid #D8D4D7;
            font-size: 14px;
            color: #23272D;
            line-height: 1.45;
        }
        .ec-msg-item.ok {
            border-left: 4px solid #1E8E3E;
        }
        .ec-msg-item.ok::before {
            content: "✓ ";
            color: #1E8E3E;
            font-weight: 800;
        }
        .ec-msg-item.warn {
            border-left: 4px solid #ED8C00;
            background: #FFFDF9;
        }
        .ec-msg-item.warn::before {
            content: "! ";
            color: #B86B00;
            font-weight: 800;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# CONSTANTES E UTILITÁRIOS DO MOTOR DE CONVERSÃO (100% FIEL AO MODELO S.I.N.)
# ==============================================================================
SLOTS = [
    {"k": "gnParc", "acq": "Getnet", "t": "Vendas – Vencimento de Parcelas (.xlsx)"},
    {"k": "gnRec", "acq": "Getnet", "t": "Recebíveis Completos (.xlsx)"},
    {"k": "pgVen", "acq": "Pagar.me", "t": "Vendas (.csv)"},
    {"k": "pgRec", "acq": "Pagar.me", "t": "Extrato de recebíveis (.xlsx)"},
    {"k": "stVen", "acq": "Stone", "t": "Vendas (.xlsx)"},
    {"k": "stRec", "acq": "Stone", "t": "Recebimentos (.csv)"},
]

MESES = [
    "Janeiro",
    "Fevereiro",
    "Março",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
]

HEAD = [
    "Adquirente",
    "Estabelecimento",
    "Vencimento",
    "Mês Recebimento",
    "Produto",
    "Nº Parcela",
    "Qtd Parcela",
    "Nº Cartão",
    "Final Cartão",
    "Data da Venda",
    "Mês Venda",
    "Valor Bruto",
    "Tarifa",
    "Valor Líquido",
    "Bandeira",
]

EXTRA = {
    "GETNET": [
        "Antecipação",
        "Cancelamento",
        "Status",
        "Data Real da Venda | Cancelamento",
    ],
    "PAGARME": ["Antecipação", "Cancelamento", "Status SAP"],
    "STONE": ["Antecipação", "Cancelamento", "Status SAP", "Data do Cancelamento"],
}

COL_WIDTHS = [11, 15, 12, 15, 19, 9, 9, 19, 9, 17, 15, 13, 11, 13, 15, 34, 13, 17, 12, 18]


def esc_html(s: object) -> str:
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def fmt_br(n: float) -> str:
    val = float(n or 0.0)
    if abs(val) < 1e-9:
        val = 0.0
    s = f"{val:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def parse_csv_rows(text: str) -> list[list]:
    if text.startswith("\ufeff"):
        text = text[1:]
    first_line = text.split("\n", 1)[0]
    delim = ";" if first_line.count(";") >= first_line.count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    return [row for row in reader]


def read_file_sheets(filename: str, raw_bytes: bytes) -> list[list[list]]:
    if re.search(r"\.csv$", filename, re.I):
        try:
            txt = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            txt = raw_bytes.decode("cp1252", errors="replace")
        return [parse_csv_rows(txt)]

    # Tenta openpyxl primeiro (.xlsx/.xlsm); fallback para pandas (.xls legado)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True, read_only=False)
        sheets = []
        for name in wb.sheetnames:
            ws = wb[name]
            if getattr(ws, "_cells", None):
                max_r = max((r for r, _ in ws._cells.keys()), default=0)
                max_c = max((c for _, c in ws._cells.keys()), default=0)
            else:
                max_r = ws.max_row or 0
                max_c = ws.max_column or 0
            rows = []
            if max_r > 0 and max_c > 0:
                for r in ws.iter_rows(
                    min_row=1, max_row=max_r, min_col=1, max_col=max_c, values_only=True
                ):
                    rows.append(["" if v is None else v for v in r])
            sheets.append(rows)
        return sheets
    except Exception:
        xls = pd.ExcelFile(io.BytesIO(raw_bytes))
        sheets = []
        for name in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=name, header=None, dtype=object)
            df = df.where(pd.notnull(df), "")
            sheets.append(df.values.tolist())
        return sheets


def detect_slot(rows: list[list]) -> str | None:
    head = [[str(v).strip() for v in r] for r in rows[:15]]
    has = lambda s: any(s in r for r in head)
    any_prefix = lambda p: any(any(v.startswith(p) for v in r) for r in head)

    if has("Charge_Id"):
        return "pgVen"
    if has("ID da Transação") and has("Data de pagamento"):
        return "pgRec"
    if has("CATEGORIA") and has("Nº DA PARCELA"):
        return "stRec"
    if has("STONECODE") and has("N DO CARTAO"):
        return "stVen"
    if any_prefix("O que vendi") or any_prefix("Cód. Estabelecimento"):
        return "getnet"
    if has("EC CENTRALIZADOR") and has("TIPO DE LANÇAMENTO"):
        return "gnRec"
    if (
        has("NÚMERO DO COMPROVANTE DE VENDAS (CV)")
        and has("PARCELA")
        and has("DATA DO VENCIMENTO")
    ):
        return "gnParc"
    return None


def parse_num(v) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return None if math.isnan(float(v)) else float(v)
    s = str(v).strip()
    if not s or s == "-":
        return None
    try:
        if "," in s:
            return float(s.replace(".", "").replace(",", "."))
        return float(s)
    except ValueError:
        return None


def parse_dt(v) -> dict | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)) and float(v) > 20000:
        t_sec = round((float(v) - 25569.0) * 86400.0)
        d = datetime.fromtimestamp(t_sec, tz=timezone.utc)
        return {
            "y": d.year,
            "m": d.month,
            "d": d.day,
            "h": d.hour,
            "mi": d.minute,
            "s": d.second,
        }
    if isinstance(v, datetime):
        return {
            "y": v.year,
            "m": v.month,
            "d": v.day,
            "h": v.hour,
            "mi": v.minute,
            "s": v.second,
        }
    if isinstance(v, date):
        return {"y": v.year, "m": v.month, "d": v.day, "h": 0, "mi": 0, "s": 0}

    s = str(v).strip()
    if not s:
        return None
    m = re.match(
        r"^(\d{1,2})[/.](\d{1,2})[/.](\d{4})(?:\s+(\d{1,2}):(\d{2})(?::(\d{2}))?)?",
        s,
    )
    if m:
        return {
            "y": int(m.group(3)),
            "m": int(m.group(2)),
            "d": int(m.group(1)),
            "h": int(m.group(4) or 0),
            "mi": int(m.group(5) or 0),
            "s": int(m.group(6) or 0),
        }
    m = re.match(
        r"^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?",
        s,
    )
    if m:
        return {
            "y": int(m.group(1)),
            "m": int(m.group(2)),
            "d": int(m.group(3)),
            "h": int(m.group(4) or 0),
            "mi": int(m.group(5) or 0),
            "s": int(m.group(6) or 0),
        }
    return None


def fmt_dbr(o: dict, sep: str = "/") -> str:
    return f"{o['d']:02d}{sep}{o['m']:02d}{sep}{o['y']}"


def fmt_mes(o: dict) -> str:
    return f"{MESES[o['m'] - 1]} {o['y']}"


def fmt_ym(o: dict) -> str:
    return f"{o['y']}-{o['m']:02d}"


def excel_serial(o: dict) -> float:
    dt_utc = datetime(
        o["y"],
        o["m"],
        o["d"],
        o.get("h", 0),
        o.get("mi", 0),
        o.get("s", 0),
        tzinfo=timezone.utc,
    )
    epoch_1899 = datetime(1899, 12, 30, tzinfo=timezone.utc)
    return (dt_utc - epoch_1899).total_seconds() / 86400.0


def to_py_datetime(o: dict, include_time: bool = True) -> datetime | date:
    if include_time:
        return datetime(
            o["y"], o["m"], o["d"], o.get("h", 0), o.get("mi", 0), o.get("s", 0)
        )
    return date(o["y"], o["m"], o["d"])


def br_num_compact(x: float) -> str:
    s = f"{x:.2f}"
    s = re.sub(r"0+$", "", s)
    s = re.sub(r"\.$", "", s)
    return s.replace(".", ",")


def hdr_idx(row: list) -> dict[str, int]:
    m: dict[str, int] = {}
    for i, v in enumerate(row):
        key = re.sub(r"\s+", " ", str(v if v is not None else "")).strip()
        m[key] = i
    return m


def safe_cell(row: list, idx: int | None):
    if idx is None or idx < 0 or idx >= len(row):
        return ""
    return row[idx]


def guess_month(files: dict) -> tuple[int, int] | None:
    counts: dict[str, int] = {}

    def add(o: dict | None):
        if o:
            k = fmt_ym(o)
            counts[k] = counts.get(k, 0) + 1

    if "stVen" in files:
        r = files["stVen"]["rows"]
        if r:
            h = hdr_idx(r[0])
            for x in r[1:]:
                add(parse_dt(safe_cell(x, h.get("DATA DA VENDA"))))
    elif "pgVen" in files:
        r = files["pgVen"]["rows"]
        if r:
            h = hdr_idx(r[0])
            for x in r[1:]:
                add(parse_dt(safe_cell(x, h.get("Created_Date"))))
    elif "gnParc" in files:
        r = files["gnParc"]["rows"]
        hi = next(
            (i for i, x in enumerate(r) if x and str(x[0]).strip() == "ESTABELECIMENTO COMERCIAL"),
            -1,
        )
        if hi >= 0:
            h = hdr_idx(r[hi])
            col_dv = h.get("DATA/HORA DA VENDA")
            for x in r[hi + 1 :]:
                val = safe_cell(x, col_dv)
                if val != "":
                    add(parse_dt(val))
    elif "getnet" in files:
        for x in files["getnet"]["rows"]:
            if len(x) > 2 and x[2] != "":
                o = parse_dt(x[2])
                if o:
                    add(o)

    if not counts:
        return None
    best_ym = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[0][0]
    y_str, m_str = best_ym.split("-")
    return int(y_str), int(m_str)


# ==============================================================================
# CONVERSORES POR ADQUIRENTE
# ==============================================================================
def converter_getnet_antigo(files: dict) -> list[dict]:
    rows_raw = files["getnet"]["rows"]
    hi = next(
        (i for i, r in enumerate(rows_raw) if r and str(r[0]).strip() == "Cód. Estabelecimento"),
        -1,
    )
    h = hdr_idx(rows_raw[hi]) if hi >= 0 else {}
    ix = lambda name, default: h.get(name, default)
    c_map = {
        "prod": ix("Cartões", 1),
        "dv": ix("Data/Hora da Venda", 2),
        "card": ix("Número do Cartão", 5),
        "parc": ix("Parcela De/Para", 12),
        "venc": ix("Data Prevista do Pagamento", 14),
        "L": ix("Valor Bruto", 15),
        "M": ix("Valor da Taxa e/ou Tarifa", 17),
        "N": ix("Valor Líquido", 19),
    }
    band_map = {
        "VISA": "Visa",
        "MASTERCARD": "Master",
        "ELO": "Elo",
        "AMEX": "Amex",
        "HIPERCARD": "Hipercard",
    }
    out = []
    cur = None
    for r in rows_raw[hi + 1 :]:
        val_l = parse_num(safe_cell(r, c_map["L"]))
        if not r or str(r[0]).strip() == "" or val_l is None or math.isnan(val_l):
            continue
        dv_raw = str(safe_cell(r, c_map["dv"])).strip()
        if dv_raw != "":
            cur = {
                "dv": parse_dt(safe_cell(r, c_map["dv"])),
                "card": str(safe_cell(r, c_map["card"])).strip(),
            }
        if not cur or not cur["dv"]:
            continue

        nums_pq = [int(x) for x in re.findall(r"\d+", str(safe_cell(r, c_map["parc"])))]
        p = nums_pq[0] if len(nums_pq) >= 1 else 1
        q = nums_pq[1] if len(nums_pq) >= 2 else 1

        venc = parse_dt(safe_cell(r, c_map["venc"]))
        if not venc:
            continue
        prod = str(safe_cell(r, c_map["prod"])).strip()
        b = prod.split(" ")[0] if prod else ""
        band = band_map.get(b, (b[0] + b[1:].lower()) if b else "")

        out.append(
            {
                "A": "Getnet",
                "B": parse_num(r[0]),
                "C": fmt_dbr(venc),
                "D": fmt_mes(venc),
                "E": prod,
                "F": p,
                "G": q,
                "H": cur["card"],
                "J": fmt_dbr(cur["dv"]),
                "K": fmt_mes(cur["dv"]),
                "L": val_l,
                "M": parse_num(safe_cell(r, c_map["M"])) or 0.0,
                "N": parse_num(safe_cell(r, c_map["N"])) or 0.0,
                "O": band,
                "P": cur["card"][-4:] + fmt_dbr(cur["dv"]) + br_num_compact(val_l) + str(p) + str(q),
                "R": "Cancelamento" if val_l < 0 else None,
                "T": None,
                "_k": 0.0,
            }
        )
    return out


def converter_getnet_novo(files: dict, ref: str) -> tuple[list[dict], list[str]]:
    pr = files["gnParc"]["rows"]
    phi = next(
        (i for i, r in enumerate(pr) if r and str(r[0]).strip() == "ESTABELECIMENTO COMERCIAL"),
        -1,
    )
    ph = hdr_idx(pr[phi])

    rr = files["gnRec"]["rows"]
    rhi = next(
        (i for i, r in enumerate(rr) if r and str(r[0]).strip() == "EC CENTRALIZADOR"),
        -1,
    )
    rh = hdr_idx(rr[rhi])

    g = lambda r, h, n: safe_cell(r, h.get(n))
    s_clean = lambda v: str(v if v is not None else "").strip()
    band_map = {
        "VISA": "Visa",
        "MASTERCARD": "Master",
        "ELO": "Elo",
        "AMEX": "Amex",
        "HIPERCARD": "Hipercard",
    }

    def parse_pq(val) -> tuple[int, int]:
        nums = [int(x) for x in re.findall(r"\d+", s_clean(val))]
        return (nums[0] if len(nums) >= 1 else 1, nums[1] if len(nums) >= 2 else 1)

    # Recebíveis: linhas de venda e de cancelamento
    rec = []
    for r in rr[rhi + 1 :]:
        dv = parse_dt(g(r, rh, "DATA DA VENDA"))
        hr = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?", s_clean(g(r, rh, "HORA DA VENDA")))
        if dv and hr:
            dv["h"] = int(hr.group(1))
            dv["mi"] = int(hr.group(2))
            dv["s"] = int(hr.group(3) or 0)
        val_l = parse_num(g(r, rh, "VALOR DA PARCELA"))
        if dv and val_l is not None and not math.isnan(val_l):
            rec.append(
                {
                    "tipo": s_clean(g(r, rh, "TIPO DE LANÇAMENTO")),
                    "lanc": s_clean(g(r, rh, "LANÇAMENTO")),
                    "venc": parse_dt(g(r, rh, "DATA DE VENCIMENTO")),
                    "bm": s_clean(g(r, rh, "BANDEIRA / MODALIDADE")),
                    "card": s_clean(g(r, rh, "NÚMERO DO CARTÃO")),
                    "dv": dv,
                    "tot": parse_num(g(r, rh, "VALOR DA VENDA")),
                    "parc": s_clean(g(r, rh, "PARCELAS")),
                    "L": val_l,
                    "M": parse_num(g(r, rh, "DESCONTOS")) or 0.0,
                    "N": parse_num(g(r, rh, "VALOR LIQUIDO DA PARCELA")) or 0.0,
                    "ec": g(r, rh, "ESTABELECIMENTO COMERCIAL"),
                }
            )

    vendas_rec = [x for x in rec if x["tipo"] == "Vendas"]
    minuto = lambda o: f"{fmt_dbr(o)} {o['h']:02d}:{o['mi']:02d}"
    idx: dict[str, list[dict]] = {}
    for x in vendas_rec:
        k = f"{minuto(x['dv'])}|{x['card'][-3:]}"
        idx.setdefault(k, []).append(x)

    out: list[dict] = []
    al: list[str] = []
    cur = None
    sem_band = 0
    vendas: list[dict] = []

    def mk_row(o: dict) -> dict:
        return {
            "A": "Getnet",
            "B": o["B"],
            "C": fmt_dbr(o["_venc"]),
            "D": fmt_mes(o["_venc"]),
            "E": o["E"],
            "F": o["F"],
            "G": o["G"],
            "H": o["H"],
            "I": o["H"][-4:],
            "J": fmt_dbr(o["_dv"]),
            "K": fmt_mes(o["_dv"]),
            "L": o["L"],
            "M": o["M"],
            "N": o["N"],
            "O": o["O"],
            "P": o["H"][-4:] + fmt_dbr(o["_dv"]) + br_num_compact(o["L"]) + str(o["F"]) + str(o["G"]),
            "R": o.get("R"),
            "T": o.get("T"),
            "_k": excel_serial(o["_dv"]),
        }

    for r in pr[phi + 1 :]:
        if s_clean(g(r, ph, "ESTABELECIMENTO COMERCIAL")) != "":
            cur = {
                "r": r,
                "dv": parse_dt(g(r, ph, "DATA/HORA DA VENDA")),
                "card": s_clean(g(r, ph, "NÚMERO DO CARTÃO")),
                "band": s_clean(g(r, ph, "BANDEIRA")),
                "mod": s_clean(g(r, ph, "MODALIDADE")) or "Crédito",
                "st": s_clean(g(r, ph, "STATUS DA TRANSAÇÃO")),
                "ec": parse_num(g(r, ph, "ESTABELECIMENTO COMERCIAL")),
                "tot": parse_num(g(r, ph, "VALOR TOTAL DA VENDA")),
                "n": 0,
            }
            if cur["dv"] and cur["st"] != "Negada":
                vendas.append(cur)

        if not cur or not cur["dv"] or s_clean(g(r, ph, "PARCELA")) == "":
            continue
        val_l = parse_num(g(r, ph, "VALOR PARCELA"))
        if val_l is None or math.isnan(val_l):
            continue

        m = idx.get(f"{minuto(cur['dv'])}|{cur['card'][-3:]}", [])
        card = m[0]["card"] if m and m[0]["card"] else cur["card"]
        band = cur["band"] or (m[0]["bm"].split(" ")[0] if m and m[0]["bm"] else "")
        if not band:
            sem_band += 1
        p, q = parse_pq(g(r, ph, "PARCELA"))
        cur["n"] += 1
        venc_dt = parse_dt(g(r, ph, "DATA DO VENCIMENTO"))
        if not venc_dt:
            continue
        out.append(
            mk_row(
                {
                    "B": cur["ec"],
                    "E": f"{band} {cur['mod']}".upper().strip(),
                    "F": p,
                    "G": q,
                    "H": card,
                    "L": val_l,
                    "M": parse_num(g(r, ph, "VALOR TAXA")) or 0.0,
                    "N": parse_num(g(r, ph, "VALOR LÍQUIDO")) or 0.0,
                    "O": band_map.get(band.upper(), band),
                    "R": None,
                    "_venc": venc_dt,
                    "_dv": cur["dv"],
                }
            )
        )

    # Vendas aprovadas/estornadas sem parcelas no arquivo de parcelas -> vêm do recebíveis
    recup = []
    for v in [v for v in vendas if v["n"] == 0]:
        m = idx.get(f"{minuto(v['dv'])}|{v['card'][-3:]}", [])
        if not m:
            if v["st"] == "Aprovada":
                al.append(
                    f"Getnet: venda aprovada de {fmt_dbr(v['dv'])} (R$ {fmt_br(v['tot'] or 0)}, "
                    f"cartão {v['card']}) sem parcelas nos dois arquivos. Não entrou."
                )
            continue
        vistos = set()
        for x in m:
            p, q = parse_pq(x["parc"])
            if p in vistos or not x["venc"]:
                continue
            vistos.add(p)
            band = x["bm"].split(" ")[0] if x["bm"] else ""
            rest_bm = " ".join(x["bm"].split(" ")[1:])
            out.append(
                mk_row(
                    {
                        "B": v["ec"],
                        "E": f"{band} {rest_bm}".upper().strip(),
                        "F": p,
                        "G": q,
                        "H": x["card"],
                        "L": x["L"],
                        "M": x["M"],
                        "N": x["N"],
                        "O": band_map.get(band.upper(), band),
                        "R": None,
                        "_venc": x["venc"],
                        "_dv": v["dv"],
                    }
                )
            )
        suf = " (estornada)" if v["st"] == "Estornada" else ""
        recup.append(f"{fmt_dbr(v['dv'])} R$ {fmt_br(v['tot'] or 0)}{suf}")

    if recup:
        al.append(
            "Getnet: venda(s) que não vieram com parcelas no arquivo de parcelas e foram "
            "completadas pelo Recebíveis: " + "; ".join(recup) + "."
        )
    if sem_band:
        al.append(
            f"Getnet: {sem_band} parcela(s) ficaram sem bandeira (não encontradas no Recebíveis)."
        )

    # Cancelamentos / chargebacks feitos no mês de referência
    canc = [x for x in rec if x["tipo"] == "Cancelamento/Chargeback" and fmt_ym(x["dv"]) == ref]
    vistos_c = set()
    auto = []
    for x in canc:
        kk = f"{x['card']}|{minuto(x['dv'])}|{x['parc']}|{x['L']}"
        if kk in vistos_c or not x["venc"]:
            continue
        vistos_c.add(kk)
        p, q = parse_pq(x["parc"])
        band = x["bm"].split(" ")[0] if x["bm"] else ""
        rest_bm = " ".join(x["bm"].split(" ")[1:])

        # Data real da venda: mesmo cartão e mesmo valor, antes do cancelamento (prefere mesma qtd de parcelas)
        target_val = abs(x["tot"] if x["tot"] is not None else x["L"])
        cand = [
            v
            for v in vendas_rec
            if v["card"] == x["card"]
            and abs((v["tot"] or 0.0) - target_val) < 0.005
            and excel_serial(v["dv"]) <= excel_serial(x["dv"])
        ]
        same_q = [v for v in cand if parse_pq(v["parc"])[1] == q]
        best_pool = same_q if same_q else cand
        best = sorted(best_pool, key=lambda v: excel_serial(v["dv"]), reverse=True)[0] if best_pool else None

        if best:
            auto.append(
                f"{fmt_dbr(x['dv'])} R$ {fmt_br(x['L'])} → venda de {fmt_dbr(best['dv'])} "
                f"{best['dv']['h']:02d}:{best['dv']['mi']:02d}"
            )
        out.append(
            mk_row(
                {
                    "B": parse_num(x["ec"]) if x["ec"] != "" else None,
                    "E": f"{band} {rest_bm}".upper().strip(),
                    "F": p,
                    "G": q,
                    "H": x["card"],
                    "L": x["L"],
                    "M": x["M"],
                    "N": x["N"],
                    "O": band_map.get(band.upper(), band),
                    "R": "Chargeback" if re.search(r"chargeback", x["lanc"], re.I) else "Cancelamento",
                    "T": best["dv"] if best else None,
                    "_venc": x["venc"],
                    "_dv": x["dv"],
                }
            )
        )

    if canc:
        tot_canc_l = sum(o["L"] for o in out if o.get("R"))
        detalhe_auto = f": {'; '.join(auto)}" if auto else ""
        al.append(
            f"Getnet: {len(vistos_c)} cancelamento(s)/chargeback(s) no mês (R$ {fmt_br(tot_canc_l)}). "
            f"A Data da Venda é a do cancelamento; a coluna T traz a data real da venda encontrada "
            f"no Recebíveis{detalhe_auto}. Confira."
        )

    out.sort(key=lambda a: (a["_k"], a["H"], a["R"] or "", a["F"]))
    return out, al


def converter_pagarme(files: dict) -> tuple[list[dict], list[str]]:
    v_rows = files["pgVen"]["rows"]
    vh = hdr_idx(v_rows[0])
    ven = {}
    for r in v_rows[1:]:
        nsu = str(safe_cell(r, vh.get("NSU"))).strip()
        if nsu:
            ven[nsu] = r

    r_rows = files["pgRec"]["rows"]
    h = hdr_idx(r_rows[0])
    used = set()
    out = []

    for r in r_rows[1:]:
        tx_id = str(safe_cell(r, h.get("ID da Transação"))).strip()
        s = ven.get(tx_id)
        if not s:
            continue
        used.add(tx_id)
        dv = parse_dt(safe_cell(s, vh.get("Created_Date")))
        venc = parse_dt(safe_cell(r, h.get("Data de pagamento")))
        if not dv or not venc:
            continue

        est = str(safe_cell(r, h.get("Descrição da Operação"))).strip() != "Crédito"
        val_l = parse_num(safe_cell(r, h.get("Saída" if est else "Entrada"))) or 0.0
        val_m = parse_num(safe_cell(r, h.get("Taxa total da operação"))) or 0.0
        val_n = parse_num(safe_cell(r, h.get("Saida líquida" if est else "Entrada líquida"))) or 0.0
        p = int(parse_num(safe_cell(r, h.get("Parcela"))) or 1)
        q = int(parse_num(safe_cell(s, vh.get("Installments"))) or 1)
        card = str(safe_cell(s, vh.get("Masked_Card"))).strip()

        out.append(
            {
                "A": "Pagarme",
                "B": 4298106000174,
                "C": fmt_dbr(venc, "."),
                "D": fmt_mes(venc),
                "E": str(safe_cell(r, h.get("Método de Pagamento"))).strip(),
                "F": p,
                "G": q,
                "H": card,
                "J": fmt_dbr(dv),
                "K": fmt_mes(dv),
                "L": val_l,
                "M": val_m,
                "N": val_n,
                "O": str(safe_cell(s, vh.get("Card_Brand"))).strip(),
                "P": card[-4:] + fmt_dbr(dv) + br_num_compact(val_l) + str(p) + str(q),
                "R": "Cancelamento" if est else None,
                "T": None,
                "_k": excel_serial(dv),
            }
        )

    pend = []
    for tx_id, r in ven.items():
        status = str(safe_cell(r, vh.get("Status"))).strip()
        if tx_id not in used and status in ("paid", "pending"):
            amt = (parse_num(safe_cell(r, vh.get("Amount_In_Cents"))) or 0.0) / 100.0
            dt_created = parse_dt(safe_cell(r, vh.get("Created_Date")))
            dt_txt = fmt_dbr(dt_created) if dt_created else "-"
            pend.append(f"{status} de R$ {fmt_br(amt)} em {dt_txt}")

    out.sort(key=lambda a: (a["_k"], a["H"], a["F"]))
    return out, pend


def converter_stone(files: dict, ref: str) -> tuple[list[dict], list[dict], int]:
    v_rows = files["stVen"]["rows"]
    vh = hdr_idx(v_rows[0])
    cards = {}
    for r in v_rows[1:]:
        sid = str(safe_cell(r, vh.get("STONE ID"))).strip()
        if sid:
            cards[sid] = str(safe_cell(r, vh.get("N DO CARTAO"))).strip()

    r_rows = files["stRec"]["rows"]
    h = hdr_idx(r_rows[0])
    cats = {"Venda", "Cancelamento", "Cancelamento Parcial", "Chargeback"}

    parsed_rows = []
    for r in r_rows[1:]:
        cat = str(safe_cell(r, h.get("CATEGORIA"))).strip()
        if cat in cats:
            parsed_rows.append(
                {
                    "r": r,
                    "id": str(safe_cell(r, h.get("STONE ID"))).strip(),
                    "cat": cat,
                    "d": parse_dt(safe_cell(r, h.get("DATA DA VENDA"))),
                }
            )

    real: dict[str, dict] = {}
    for x in parsed_rows:
        if x["cat"] == "Venda" and x["d"]:
            k = excel_serial(x["d"])
            if x["id"] not in real or k < real[x["id"]]["k"]:
                real[x["id"]] = {"k": k, "d": x["d"]}

    band_map = {
        "MasterCard": "Master",
        "AmericanExpress": "Amex",
        "American Express": "Amex",
    }

    def conv(x: dict) -> dict:
        r = x["r"]
        venc = parse_dt(safe_cell(r, h.get("DATA DE VENCIMENTO")))
        dv = real[x["id"]]["d"] if x["id"] in real else x["d"]
        val_l = parse_num(safe_cell(r, h.get("VALOR BRUTO"))) or 0.0
        val_n = parse_num(safe_cell(r, h.get("VALOR LÍQUIDO"))) or 0.0
        bd = str(safe_cell(r, h.get("BANDEIRA"))).strip()
        return {
            "A": "Stone",
            "B": parse_num(safe_cell(r, h.get("STONECODE"))),
            "C": venc,
            "D": fmt_mes(venc) if venc else "",
            "E": str(safe_cell(r, h.get("PRODUTO"))).strip(),
            "F": int(parse_num(safe_cell(r, h.get("Nº DA PARCELA"))) or 1),
            "G": int(parse_num(safe_cell(r, h.get("QTD DE PARCELAS"))) or 1),
            "H": cards.get(x["id"], ""),
            "J": dv,
            "K": fmt_mes(dv) if dv else "",
            "L": val_l,
            "M": round((val_n - val_l) * 1e6) / 1e6,
            "N": val_n,
            "O": band_map.get(bd, bd),
            "R": None if x["cat"] == "Venda" else x["cat"],
            "T": None if x["cat"] == "Venda" else x["d"],
            "SID": x["id"],
            "_k": excel_serial(dv) if dv else 0.0,
        }

    main: list[dict] = []
    ant: list[dict] = []
    for x in parsed_rows:
        if not x["d"]:
            continue
        dv = real[x["id"]]["d"] if x["id"] in real else x["d"]
        if fmt_ym(dv) == ref:
            main.append(conv(x))
        elif x["cat"] != "Venda" and fmt_ym(x["d"]) == ref:
            ant.append(conv(x))

    main.sort(key=lambda a: (a["_k"], a["H"], a["R"] or "", a["F"]))
    ant.sort(key=lambda a: (a["_k"], a["F"]))
    sem_cartao = sum(1 for x in main if not x["H"])
    return main, ant, sem_cartao


# ==============================================================================
# GERAÇÃO DA PLANILHA EXCEL (.XLSX) NO LAYOUT DA PLANILHA GERAL S.I.N.
# ==============================================================================
def build_sheet(wb: openpyxl.Workbook, kind: str, rows: list[dict], title: str):
    ws = wb.create_sheet(title=title)
    last = len(rows) + 2
    is_stone = kind == "STONE"

    ws["A1"] = title
    ws["A1"].font = Font(name="Calibri", size=11, bold=True)

    for col_let in ("L", "M", "N"):
        cell = ws[f"{col_let}1"]
        cell.value = f"=SUBTOTAL(9,{col_let}3:{col_let}{last})" if rows else 0.0
        cell.number_format = "#,##0.00"
        cell.font = Font(name="Calibri", size=11, bold=True)

    col_p_header = (
        "Final CartãoVencimentoValor BrutoNº ParcelaQtd Parcela"
        if is_stone
        else "Final CartãoData da VendaValor BrutoNº ParcelaQtd Parcela"
    )
    heads = [*HEAD, col_p_header, *EXTRA[kind]]

    header_fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True)

    for idx_c, h_text in enumerate(heads, start=1):
        c = ws.cell(row=2, column=idx_c, value=h_text)
        c.font = header_font
        c.fill = header_fill
        c.alignment = Alignment(vertical="center")

    for i, d in enumerate(rows):
        n = i + 3

        def set_val(col_letter: str, val):
            if val is not None and val != "":
                ws[f"{col_letter}{n}"] = val

        set_val("A", d["A"])
        set_val("B", d["B"])
        set_val("D", d["D"])
        set_val("E", d["E"])
        set_val("F", d["F"])
        set_val("G", d["G"])
        set_val("K", d["K"])
        set_val("O", d["O"])
        set_val("R", d.get("R"))

        card_h = d["H"] or (f"STONE ID {d['SID']}" if "ant" in title else "")
        set_val("H", card_h)
        ws[f"I{n}"] = f"=RIGHT(H{n},4)"

        for col_let in ("L", "M", "N"):
            c_num = ws[f"{col_let}{n}"]
            c_num.value = float(d[col_let])
            c_num.number_format = "#,##0.00"

        if is_stone:
            if d["C"]:
                c_venc = ws[f"C{n}"]
                c_venc.value = to_py_datetime(d["C"], include_time=False)
                c_venc.number_format = "dd/mm/yyyy"
            if d["J"]:
                c_dv = ws[f"J{n}"]
                c_dv.value = to_py_datetime(d["J"], include_time=True)
                c_dv.number_format = "dd/mm/yyyy hh:mm"
            ws[f"P{n}"] = f"=_xlfn.CONCAT(I{n},C{n},L{n},F{n},G{n})"
            if d.get("T"):
                c_t = ws[f"T{n}"]
                c_t.value = to_py_datetime(d["T"], include_time=True)
                c_t.number_format = "dd/mm/yyyy hh:mm"
        else:
            set_val("C", d["C"])
            set_val("J", d["J"])
            set_val("P", d["P"])
            if d.get("T"):
                c_t = ws[f"T{n}"]
                t_zero = {**d["T"], "h": 0, "mi": 0, "s": 0}
                c_t.value = to_py_datetime(t_zero, include_time=False)
                c_t.number_format = "dd/mm/yyyy"

    for idx_c, width in enumerate(COL_WIDTHS[: len(heads)], start=1):
        ws.column_dimensions[get_column_letter(idx_c)].width = width

    if rows:
        ws.auto_filter.ref = f"A2:{get_column_letter(len(heads))}{last}"


def gerar_planilha_adquirentes(files: dict, ano: int, mes_num: int) -> dict:
    ref = f"{ano}-{mes_num:02d}"
    wb = openpyxl.Workbook()
    default_ws = wb.active
    wb.remove(default_ws)

    summary: list[dict] = []
    alerts: list[str] = []
    sheets_preview: dict[str, list[dict]] = {}

    def add_tot(nome: str, rows_list: list[dict]):
        summary.append(
            {
                "n": nome,
                "l": len(rows_list),
                "L": sum(x["L"] for x in rows_list),
                "M": sum(x["M"] for x in rows_list),
                "N": sum(x["N"] for x in rows_list),
                "c": sum(1 for x in rows_list if x.get("R")),
            }
        )
        sheets_preview[nome] = rows_list

    has_gn_novo = ("gnParc" in files) and ("gnRec" in files)
    if has_gn_novo:
        gn_out, gn_al = converter_getnet_novo(files, ref)
        build_sheet(wb, "GETNET", gn_out, "GETNET")
        add_tot("GETNET", gn_out)
        alerts.extend(gn_al)
        if "getnet" in files:
            alerts.append(
                "Getnet: o extrato antigo também foi carregado, mas foi usado o extrato novo "
                "(Parcelas + Recebíveis)."
            )
    elif ("gnParc" in files) or ("gnRec" in files):
        alerts.append(
            "Getnet: o extrato novo precisa dos dois arquivos (Vendas – Vencimento de Parcelas e "
            "Recebíveis Completos), então a aba não foi gerada."
        )

    if ("getnet" in files) and not has_gn_novo:
        g_out = converter_getnet_antigo(files)
        build_sheet(wb, "GETNET", g_out, "GETNET")
        add_tot("GETNET", g_out)
        canc_old = [x for x in g_out if x.get("R")]
        if canc_old:
            tot_c_old = sum(x["L"] for x in canc_old)
            alerts.append(
                f"Getnet: {len(canc_old)} linha(s) de cancelamento (R$ {fmt_br(tot_c_old)}). "
                f"A data é a do cancelamento; a data real da venda (coluna T) fica para vocês preencherem."
            )

    if ("pgVen" in files) and ("pgRec" in files):
        pg_out, pg_pend = converter_pagarme(files)
        build_sheet(wb, "PAGARME", pg_out, "PAGARME")
        add_tot("PAGARME", pg_out)
        if pg_pend:
            alerts.append(
                "Pagar.me: vendas sem recebível no extrato (não entraram): "
                + "; ".join(pg_pend)
                + "."
            )
    elif ("pgVen" in files) != ("pgRec" in files):
        alerts.append(
            "Pagar.me: faltou um dos dois arquivos (vendas e recebíveis), então a aba não foi gerada."
        )

    if ("stVen" in files) and ("stRec" in files):
        st_main, st_ant, sem_cartao = converter_stone(files, ref)
        build_sheet(wb, "STONE", st_main, "STONE")
        add_tot("STONE", st_main)
        if sem_cartao:
            alerts.append(
                f"Stone: {sem_cartao} linha(s) sem número do cartão (venda não encontrada no arquivo de vendas)."
            )
        if st_ant:
            build_sheet(wb, "STONE", st_ant, "STONE - Canc meses ant")
            add_tot("STONE - Canc meses ant", st_ant)
            tot_ant_l = sum(x["L"] for x in st_ant)
            alerts.append(
                f"Stone: {len(st_ant)} linha(s) de cancelamento feitas no mês, mas de vendas de meses "
                f"anteriores (R$ {fmt_br(tot_ant_l)}). Estão na aba \"STONE - Canc meses ant\", "
                f"para lançar no mês da venda."
            )
    elif ("stVen" in files) or ("stRec" in files):
        alerts.append(
            "Stone: faltou um dos dois arquivos (vendas e recebimentos), então a aba não foi gerada."
        )

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    out_name = f"Adquirentes_{MESES[mes_num - 1]}_{ano}.xlsx"
    return {
        "xlsx_bytes": buf.getvalue(),
        "out_name": out_name,
        "summary": summary,
        "alerts": alerts,
        "sheets_preview": sheets_preview,
    }


# ==============================================================================
# ESTADO DE SESSÃO & INTERFACE STREAMLIT S.I.N.
# ==============================================================================
if "ec_uploader_key" not in st.session_state:
    st.session_state["ec_uploader_key"] = 0
if "ec_resultado" not in st.session_state:
    st.session_state["ec_resultado"] = None
if "ec_last_sig" not in st.session_state:
    st.session_state["ec_last_sig"] = None

# Recupera mês/ano escolhidos anteriormente mesmo após uma nova sessão do navegador.
_contexto_ec = contexto_execucao()
if "ec_ref_ano" not in st.session_state and _contexto_ec.get("extratos_cartoes_ano"):
    st.session_state["ec_ref_ano"] = int(_contexto_ec["extratos_cartoes_ano"])
if "ec_ref_mes_idx" not in st.session_state and _contexto_ec.get("extratos_cartoes_mes_idx") is not None:
    st.session_state["ec_ref_mes_idx"] = int(_contexto_ec["extratos_cartoes_mes_idx"])

# Bandeja de Upload
st.markdown(
    """
    <div class="ec-tray-box">
      <div class="ec-tray-header">
        <span class="ec-tray-title">Extratos do mês</span>
        <span style="font-size:12.5px; color:#6E737D;">Da Getnet, use os dois arquivos da versão nova: <b>Vendas – Vencimento de Parcelas</b> e <b>Recebíveis Completos</b>.</span>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

col_up, col_clr = st.columns([5, 1], gap="medium")
with col_up:
    uploaded_files_widget = st.file_uploader(
        "Selecione ou arraste os arquivos de vendas e recebíveis do mês (CSV, XLSX ou XLS, em qualquer ordem)",
        type=["csv", "xlsx", "xls"],
        accept_multiple_files=True,
        key=f"ec_multi_upload_{st.session_state['ec_uploader_key']}",
    )
    uploaded_files = registrar_upload(
        "extratos_cartoes", "ec_multi_upload", uploaded_files_widget,
        aceitar_multiplos=True,
    )
with col_clr:
    st.markdown("<div style='height: 1.95rem;'></div>", unsafe_allow_html=True)
    if st.button("Limpar", use_container_width=True, key="ec_btn_clear"):
        limpar_upload_persistido("ec_multi_upload")
        limpar_artefato_persistido("extratos_cartoes_planilha")
        salvar_contexto_execucao({
            "extratos_cartoes_resultado_sig": "",
            "extratos_cartoes_ano": int(st.session_state.get("ec_ref_ano", date.today().year)),
            "extratos_cartoes_mes_idx": int(st.session_state.get("ec_ref_mes_idx", date.today().month - 1)),
        })
        st.session_state["ec_uploader_key"] += 1
        st.session_state["ec_resultado"] = None
        st.session_state["ec_last_sig"] = None
        st.rerun()

# Leitura e detecção automática dos slots
detected_files: dict[str, dict] = {}
unrecognized_files: list[str] = []

if uploaded_files:
    for f in uploaded_files:
        try:
            sheets = read_file_sheets(f.name, f.getvalue())
            slot_key = None
            matched_rows = None
            for s_rows in sheets:
                slot_key = detect_slot(s_rows)
                if slot_key:
                    matched_rows = s_rows
                    break
            if slot_key and matched_rows is not None:
                detected_files[slot_key] = {"name": f.name, "rows": matched_rows}
            else:
                unrecognized_files.append(f.name)
        except Exception:
            unrecognized_files.append(f.name)

# Sugestão automática do mês de referência quando os arquivos mudam
sig_atual = tuple(sorted((k, v["name"]) for k, v in detected_files.items()))
if sig_atual != st.session_state["ec_last_sig"]:
    st.session_state["ec_last_sig"] = sig_atual
    st.session_state["ec_resultado"] = None
    guessed = guess_month(detected_files)
    if guessed:
        st.session_state["ec_ref_ano"] = guessed[0]
        st.session_state["ec_ref_mes_idx"] = guessed[1] - 1

hoje = date.today()
if "ec_ref_ano" not in st.session_state:
    st.session_state["ec_ref_ano"] = hoje.year
if "ec_ref_mes_idx" not in st.session_state:
    st.session_state["ec_ref_mes_idx"] = hoje.month - 1

ready_to_generate = bool(
    ("getnet" in detected_files)
    or (("gnParc" in detected_files) and ("gnRec" in detected_files))
    or (("pgVen" in detected_files) and ("pgRec" in detected_files))
    or (("stVen" in detected_files) and ("stRec" in detected_files))
)

etapa_atual = 1
if st.session_state["ec_resultado"] is not None:
    etapa_atual = 4
elif ready_to_generate:
    etapa_atual = 2

renderizar_stepper_sin(
    etapas=[
        "1. Carregar Extratos",
        "2. Validar Slots & Mês",
        "3. Conferir Totais & Alertas",
        "4. Baixar Planilha Geral",
    ],
    etapa_ativa=etapa_atual,
)

# Renderização visual dos Slots (idêntico aos 6/7 cartões da bandeja original)
slots_to_render = (
    [{"k": "getnet", "acq": "Getnet", "t": "Extrato antigo “O que vendi” (.xlsx)"}, *SLOTS]
    if "getnet" in detected_files
    else SLOTS
)
slots_html_parts = ['<div class="ec-slots-grid">']
for s in slots_to_render:
    is_on = s["k"] in detected_files
    cls_on = " on" if is_on else ""
    fname_label = esc_html(detected_files[s["k"]]["name"]) if is_on else "aguardando arquivo"
    slots_html_parts.append(
        f'<div class="ec-slot{cls_on}">'
        f'<span class="ec-slot-acq">{esc_html(s["acq"])}</span>'
        f'<span class="ec-slot-title">{esc_html(s["t"])}</span>'
        f'<span class="ec-slot-file">{fname_label}</span>'
        f"</div>"
    )
slots_html_parts.append("</div>")
st.markdown("".join(slots_html_parts), unsafe_allow_html=True)

if unrecognized_files:
    st.error(f"Não reconheci: {', '.join(unrecognized_files)}")
elif detected_files:
    st.success(f"{len(detected_files)} extrato(s) reconhecido(s) automaticamente.")
else:
    st.caption("Ou solte os arquivos acima (CSV ou XLSX, em qualquer ordem).")

st.markdown("<div style='height: 0.6rem;'></div>", unsafe_allow_html=True)

# Controles: Mês das vendas + Ano + Botão Gerar planilha
c_mes, c_ano, c_btn = st.columns([2, 1.2, 2.8], gap="medium")
with c_mes:
    mes_selecionado = st.selectbox(
        "Mês das vendas",
        options=MESES,
        index=int(st.session_state["ec_ref_mes_idx"]),
        key="ec_sel_mes",
    )
    st.session_state["ec_ref_mes_idx"] = MESES.index(mes_selecionado)
with c_ano:
    ano_selecionado = st.number_input(
        "Ano",
        min_value=2018,
        max_value=2099,
        value=int(st.session_state["ec_ref_ano"]),
        step=1,
        key="ec_inp_ano",
    )
    st.session_state["ec_ref_ano"] = int(ano_selecionado)
salvar_contexto_execucao({
    "extratos_cartoes_ano": int(ano_selecionado),
    "extratos_cartoes_mes_idx": int(MESES.index(mes_selecionado)),
})
with c_btn:
    st.markdown("<div style='height: 1.72rem;'></div>", unsafe_allow_html=True)
    gerar_clicado = st.button(
        "Gerar planilha",
        type="primary",
        disabled=not ready_to_generate,
        use_container_width=True,
        key="ec_btn_gerar",
    )

if gerar_clicado and ready_to_generate:
    try:
        mes_num = MESES.index(mes_selecionado) + 1
        res = gerar_planilha_adquirentes(detected_files, int(ano_selecionado), mes_num)
        st.session_state["ec_resultado"] = res
        salvar_artefato(
            "extratos_cartoes", "extratos_cartoes_planilha", res["out_name"],
            res["xlsx_bytes"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        salvar_contexto_execucao({
            "extratos_cartoes_resultado_sig": repr(sig_atual),
            "extratos_cartoes_ano": int(ano_selecionado),
            "extratos_cartoes_mes_idx": int(mes_num - 1),
        })
        st.rerun()
    except Exception as exc:
        st.error(f"Erro ao processar: {exc}. Confira se são os extratos certos.")

# ==============================================================================
# RESULTADOS: RESUMO POR ABA, CONFERÊNCIAS E DOWNLOAD DO EXCEL
# ==============================================================================
resultado = st.session_state.get("ec_resultado")
if resultado is None:
    contexto_resultado_ec = contexto_execucao()
    artefato_ec = recuperar_artefato("extratos_cartoes_planilha")
    if artefato_ec and contexto_resultado_ec.get("extratos_cartoes_resultado_sig") == repr(sig_atual):
        nome_ec, bytes_ec = artefato_ec
        st.info("A planilha gerada anteriormente foi recuperada do backup. Os arquivos de origem também permanecem disponíveis para reprocessamento.")
        st.download_button(
            "Baixar planilha recuperada",
            data=bytes_ec,
            file_name=nome_ec,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key="ec_btn_download_recuperado",
        )
if resultado:
    st.markdown("---")
    st.subheader("Resumo por aba")

    summary = resultado["summary"]
    alerts = resultado["alerts"]

    tbl_rows = []
    for s in summary:
        tr_cls = ' class="neg"' if "ant" in s["n"] else ""
        linhas_fmt = f"{s['l']:,}".replace(",", ".")
        tbl_rows.append(
            f"<tr{tr_cls}>"
            f"<td>{esc_html(s['n'])}</td>"
            f"<td>{linhas_fmt}</td>"
            f"<td>{fmt_br(s['L'])}</td>"
            f"<td>{fmt_br(s['M'])}</td>"
            f"<td>{fmt_br(s['N'])}</td>"
            f"<td>{s['c']}</td>"
            f"</tr>"
        )

    table_html = (
        '<div style="overflow-x:auto;">'
        '<table class="ec-summary-table">'
        "<thead><tr>"
        "<th>Aba</th>"
        "<th>Linhas</th>"
        "<th>Valor bruto</th>"
        "<th>Tarifa</th>"
        "<th>Valor líquido</th>"
        "<th>Cancel.</th>"
        "</tr></thead>"
        f"<tbody>{''.join(tbl_rows)}</tbody>"
        "</table>"
        "</div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)

    st.subheader("Conferências")
    msg_items = []
    for s in summary:
        if "ant" not in s["n"]:
            linhas_fmt = f"{s['l']:,}".replace(",", ".")
            msg_items.append(
                f'<li class="ec-msg-item ok">{esc_html(s["n"])}: {linhas_fmt} linhas, '
                f"bruto R$ {fmt_br(s['L'])}</li>"
            )
    for a in alerts:
        msg_items.append(f'<li class="ec-msg-item warn">{esc_html(a)}</li>')

    st.markdown(f'<ul class="ec-msg-list">{"".join(msg_items)}</ul>', unsafe_allow_html=True)

    if resultado.get("sheets_preview"):
        with st.expander("Pré-visualizar linhas geradas por aba (amostra)", expanded=False):
            abas_nomes = list(resultado["sheets_preview"].keys())
            tabs = st.tabs(abas_nomes)
            for tab_obj, aba_nome in zip(tabs, abas_nomes):
                with tab_obj:
                    linhas_aba = resultado["sheets_preview"][aba_nome]
                    if not linhas_aba:
                        st.info("Nenhuma linha gerada nesta aba para o período selecionado.")
                    else:
                        prev_data = []
                        for d in linhas_aba[:200]:
                            c_str = (
                                fmt_dbr(d["C"])
                                if isinstance(d["C"], dict)
                                else str(d["C"] or "")
                            )
                            j_str = (
                                f"{fmt_dbr(d['J'])} {d['J']['h']:02d}:{d['J']['mi']:02d}"
                                if isinstance(d["J"], dict)
                                else str(d["J"] or "")
                            )
                            t_str = (
                                fmt_dbr(d["T"])
                                if isinstance(d.get("T"), dict)
                                else ""
                            )
                            prev_data.append(
                                {
                                    "Adquirente": d["A"],
                                    "Estabelecimento": d["B"],
                                    "Vencimento": c_str,
                                    "Mês Recebimento": d["D"],
                                    "Produto": d["E"],
                                    "Nº Parcela": d["F"],
                                    "Qtd Parcela": d["G"],
                                    "Nº Cartão": d["H"],
                                    "Data da Venda": j_str,
                                    "Mês Venda": d["K"],
                                    "Valor Bruto": d["L"],
                                    "Tarifa": d["M"],
                                    "Valor Líquido": d["N"],
                                    "Bandeira": d["O"],
                                    "Cancelamento": d.get("R") or "",
                                    "Data Ref. Cancel/Venda": t_str,
                                }
                            )
                        st.dataframe(
                            pd.DataFrame(prev_data),
                            use_container_width=True,
                            hide_index=True,
                        )
                        if len(linhas_aba) > 200:
                            st.caption(
                                f"Exibindo as primeiras 200 de {len(linhas_aba)} linhas. "
                                "O arquivo Excel completo contém todas as linhas."
                            )

    c_dl, c_fn = st.columns([2, 3], gap="medium")
    with c_dl:
        st.download_button(
            label="Baixar Excel",
            data=resultado["xlsx_bytes"],
            file_name=resultado["out_name"],
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
            use_container_width=True,
            key="ec_btn_download",
        )
    with c_fn:
        st.markdown(
            f"<div style='padding-top: 0.75rem; font-size: 13.5px; color: #545860;'>"
            f"Arquivo pronto: <b>{esc_html(resultado['out_name'])}</b></div>",
            unsafe_allow_html=True,
        )

    st.caption(
        "Abas GETNET, PAGARME e STONE com os dados a partir da linha 3, como no modelo. "
        "As colunas de Antecipação, Cancelamento, Status e Data ficam para preenchimento de vocês, "
        "exceto nos cancelamentos, que já vêm marcados."
    )

with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()

renderizar_rodape_sin("S.I.N. Implant System • Contas a Receber • Extratos de Cartões")