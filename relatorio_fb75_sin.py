import io
import re
import zipfile
import posixpath
import xml.etree.ElementTree as ET
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from fpdf import FPDF

# Paleta Oficial Brandbook S.I.N. Implant System
COR_GRAFITE = "232730"
COR_AZUL_SIN = "00629D"
COR_LARANJA_SIN = "F08A00"
COR_AZUL_CLARO = "EBF3F9"
COR_CINZA_CLARO = "F7F9FB"
COR_BORDA = "D0D7DE"
COR_VERDE_BG = "E6F4EA"
COR_VERDE_TXT = "137333"
COR_VERM_BG = "FCE8E6"
COR_VERM_TXT = "C5221F"


def _parse_valor_brl(valor_str: str) -> float:
    if pd.isna(valor_str) or str(valor_str).strip() == "":
        return 0.0
    limpo = str(valor_str).strip().replace(".", "").replace(",", ".")
    try:
        return float(limpo)
    except ValueError:
        return 0.0


def _extrair_metadados_nome(nome_arquivo: str, idx: int):
    match = re.search(r"(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})", nome_arquivo)
    if match:
        ano, mes, dia, hh, mm, ss = match.groups()
        data_fmt = f"{dia}/{mes}/{ano}"
        hora_fmt = f"{hh}:{mm}:{ss}"
        lote_lbl = f"Lote {idx} ({dia}/{mes} {hh}:{mm})"
        return lote_lbl, data_fmt, hora_fmt
    agora = datetime.now()
    return f"Lote {idx}", agora.strftime("%d/%m/%Y"), agora.strftime("%H:%M:%S")


def consolidar_logs_fb75(arquivos_logs: list) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Recebe lista de tuplas (nome_arquivo, bytes_ou_stream) e retorna:
    - final_df: Base unica reconciliada (sem duplicidades de reprocessamento)
    - hist_df: Historico integral de todas as execucoes
    """
    frames = []
    for idx, (nome_arq, conteudo) in enumerate(arquivos_logs, start=1):
        if isinstance(conteudo, bytes):
            buf = io.BytesIO(conteudo)
        else:
            conteudo.seek(0)
            buf = conteudo

        try:
            df = pd.read_csv(buf, sep=";", dtype=str, encoding="cp1252")
        except UnicodeDecodeError:
            buf.seek(0)
            df = pd.read_csv(buf, sep=";", dtype=str, encoding="utf-8-sig")

        lote_lbl, dt_exec, hr_exec = _extrair_metadados_nome(nome_arq, idx)
        df["Execucao_Lote"] = lote_lbl
        df["Data_Execucao"] = dt_exec
        df["Hora_Execucao"] = hr_exec
        df["Arquivo_Origem"] = nome_arq
        df["Linha_Excel_Num"] = pd.to_numeric(df["Linha_Excel"], errors="coerce").fillna(0).astype(int)
        df["Valor_Num"] = df["Valor_Total"].apply(_parse_valor_brl)
        df["Parcelas_Num"] = pd.to_numeric(df["Parcelas"], errors="coerce").fillna(0).astype(int)
        df["Numero_Documento_SAP"] = df["Numero_Documento_SAP"].fillna("").astype(str).str.strip()
        df["Status"] = df["Status"].fillna("").astype(str).str.strip()
        df["Detalhe_SAP"] = df["Detalhe_SAP"].fillna("").astype(str).str.strip()
        frames.append(df)

    hist_df = pd.concat(frames, ignore_index=True)

    # Reconciliacao inteligente: se uma chave falhou em lote anterior e teve SUCESSO depois, prevalece o SUCESSO
    hist_df["_chave"] = (
        hist_df["Linha_Excel"].astype(str) + "|" +
        hist_df["Cliente"].astype(str) + "|" +
        hist_df["Referencia_Pedido"].astype(str)
    )
    hist_df["_prioridade"] = hist_df["Status"].apply(lambda s: 1 if s == "SUCESSO" else 0)
    hist_df["_ordem_lote"] = range(len(hist_df))

    final_df = (
        hist_df.sort_values(["_prioridade", "_ordem_lote"], ascending=[True, True])
        .drop_duplicates(subset=["_chave"], keep="last")
        .sort_values("Linha_Excel_Num")
        .reset_index(drop=True)
    )

    primeira_exec = hist_df.groupby("_chave")["Execucao_Lote"].first().to_dict()
    final_df["Origem_Consolidacao"] = final_df.apply(
        lambda r: "1ª Execução" if r["Execucao_Lote"] == primeira_exec.get(r["_chave"]) else f"Reprocessado ({r['Execucao_Lote']})",
        axis=1,
    )

    hist_df = hist_df.drop(columns=["_chave", "_prioridade", "_ordem_lote"])
    final_df = final_df.drop(columns=["_chave", "_prioridade", "_ordem_lote"])
    return final_df, hist_df


def gerar_excel_sin_fb75(final_df: pd.DataFrame, hist_df: pd.DataFrame) -> bytes:
    wb = openpyxl.Workbook()
    font_name = "Trebuchet MS"

    f_banner = Font(name=font_name, size=13, bold=True, color="FFFFFF")
    f_sub = Font(name=font_name, size=9, color="E2E8F0")
    f_sec = Font(name=font_name, size=11, bold=True, color=COR_AZUL_SIN)
    f_kpi_l = Font(name=font_name, size=8.5, bold=True, color="475569")
    f_kpi_v = Font(name=font_name, size=14, bold=True, color=COR_GRAFITE)
    f_hdr = Font(name=font_name, size=9.5, bold=True, color="FFFFFF")
    f_data = Font(name=font_name, size=9.5, color="1E293B")
    f_tot = Font(name=font_name, size=10, bold=True, color=COR_GRAFITE)

    fill_graf = PatternFill("solid", fgColor=COR_GRAFITE)
    fill_azul = PatternFill("solid", fgColor=COR_AZUL_SIN)
    fill_laranja = PatternFill("solid", fgColor=COR_LARANJA_SIN)
    fill_kpi = PatternFill("solid", fgColor=COR_AZUL_CLARO)
    fill_zebra = PatternFill("solid", fgColor=COR_CINZA_CLARO)
    fill_tot = PatternFill("solid", fgColor="E2E8F0")
    fill_ok = PatternFill("solid", fgColor=COR_VERDE_BG)
    fill_err = PatternFill("solid", fgColor=COR_VERM_BG)

    thin = Side(style="thin", color=COR_BORDA)
    med_b = Side(style="medium", color=COR_AZUL_SIN)
    dbl = Side(style="double", color=COR_GRAFITE)
    b_cell = Border(left=thin, right=thin, top=thin, bottom=thin)
    b_kpi = Border(left=med_b, right=thin, top=thin, bottom=thin)
    b_tot = Border(left=thin, right=thin, top=med_b, bottom=dbl)

    def banner(ws, cols, titulo, subtitulo):
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=cols)
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=cols)
        ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=cols)
        ws.cell(1, 1, titulo).font = f_banner
        ws.cell(1, 1).alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws.cell(2, 1, subtitulo).font = f_sub
        ws.cell(2, 1).alignment = Alignment(horizontal="left", vertical="center", indent=1)
        for r in (1, 2):
            for c in range(1, cols + 1):
                ws.cell(r, c).fill = fill_graf
        for c in range(1, cols + 1):
            ws.cell(3, c).fill = fill_laranja
        ws.row_dimensions[1].height = 26
        ws.row_dimensions[2].height = 18
        ws.row_dimensions[3].height = 4

    # Aba 1: Resumo Executivo
    ws1 = wb.active
    ws1.title = "Resumo Executivo"
    banner(
        ws1, 6,
        "S.I.N. IMPLANT SYSTEM  |  RELATÓRIO CONSOLIDADO SAP ECC • FB75",
        f"Departamento Financeiro • Contas a Receber  |  Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    )

    n_fin = len(final_df)
    last_r = 4 + n_fin
    ws1.cell(5, 1, "INDICADORES EXECUTIVOS CONSOLIDADOS").font = f_sec
    kpis = [
        ("A", "B", "LANÇAMENTOS ÚNICOS", f"=COUNTA(Consolidado_Final!E5:E{last_r})", "#,##0"),
        ("C", "D", "CONTABILIZADOS (SUCESSO)", f'=COUNTIF(Consolidado_Final!K5:K{last_r},"SUCESSO")', "#,##0"),
        ("E", "F", "VALOR TOTAL CONTABILIZADO", f"=SUM(Consolidado_Final!H5:H{last_r})", "R$ #,##0.00"),
    ]
    ws1.row_dimensions[6].height = 18
    ws1.row_dimensions[7].height = 26
    for cs, ce, lbl, form, fmt in kpis:
        ws1.merge_cells(f"{cs}6:{ce}6")
        ws1.merge_cells(f"{cs}7:{ce}7")
        ws1[f"{cs}6"].value = lbl
        ws1[f"{cs}6"].font = f_kpi_l
        ws1[f"{cs}7"].value = form
        ws1[f"{cs}7"].font = f_kpi_v
        ws1[f"{cs}7"].number_format = fmt
        for r in (6, 7):
            for ci in range(openpyxl.utils.column_index_from_string(cs), openpyxl.utils.column_index_from_string(ce) + 1):
                ws1.cell(r, ci).fill = fill_kpi
                ws1.cell(r, ci).border = b_kpi

    for idx, w in enumerate([22, 22, 22, 22, 24, 24], 1):
        ws1.column_dimensions[get_column_letter(idx)].width = w

    # Aba 2: Consolidado_Final
    ws2 = wb.create_sheet("Consolidado_Final")
    banner(ws2, 13, "S.I.N. IMPLANT SYSTEM  |  BASE ÚNICA CONSOLIDADA (FB75)", "Registros Reconciliados sem Duplicidade")
    cols_f = [
        "Data_Execucao", "Hora_Execucao", "Usuario_SAP", "Ambiente_SAP",
        "Linha_Excel", "Cliente", "Referencia_Pedido", "Valor_Total",
        "Parcelas", "Numero_Documento_SAP", "Status", "Detalhe_SAP", "Origem_Consolidacao"
    ]
    ws2.row_dimensions[4].height = 24
    for idx, h in enumerate(cols_f, 1):
        c = ws2.cell(4, idx, h)
        c.font = f_hdr
        c.fill = fill_azul
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = b_cell

    for i, row in final_df.iterrows():
        r = 5 + i
        rf = PatternFill("solid", fgColor="FFFFFF") if i % 2 == 0 else fill_zebra
        vals = [
            row["Data_Execucao"], row["Hora_Execucao"], row["Usuario_SAP"], row["Ambiente_SAP"],
            int(row["Linha_Excel_Num"]), str(row["Cliente"]), str(row["Referencia_Pedido"]),
            float(row["Valor_Num"]), int(row["Parcelas_Num"]), str(row["Numero_Documento_SAP"]),
            str(row["Status"]), str(row["Detalhe_SAP"]), str(row["Origem_Consolidacao"])
        ]
        for ci, v in enumerate(vals, 1):
            cell = ws2.cell(r, ci, v)
            cell.font = f_data
            cell.fill = rf
            cell.border = b_cell
            if ci == 8:
                cell.number_format = "R$ #,##0.00"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif ci == 11:
                cell.alignment = Alignment(horizontal="center", vertical="center")
                ok = str(v) == "SUCESSO"
                cell.fill = fill_ok if ok else fill_err
                cell.font = Font(name=font_name, size=9, bold=True, color=COR_VERDE_TXT if ok else COR_VERM_TXT)

    tot_r = 5 + len(final_df)
    for ci in range(1, 14):
        ws2.cell(tot_r, ci).fill = fill_tot
        ws2.cell(tot_r, ci).border = b_tot
        ws2.cell(tot_r, ci).font = f_tot
    ws2.cell(tot_r, 1, "TOTAL CONSOLIDADO")
    ws2.cell(tot_r, 5, f"=COUNTA(E5:E{tot_r-1})").number_format = "#,##0"
    ws2.cell(tot_r, 8, f"=SUM(H5:H{tot_r-1})").number_format = "R$ #,##0.00"
    ws2.cell(tot_r, 9, f"=SUM(I5:I{tot_r-1})").number_format = "#,##0"
    ws2.freeze_panes = "A5"
    ws2.auto_filter.ref = f"A4:M{tot_r-1}"

    # Aba 3: Historico_Execucoes
    ws3 = wb.create_sheet("Historico_Execucoes")
    banner(ws3, 14, "S.I.N. IMPLANT SYSTEM  |  TRILHA DE AUDITORIA INTEGRAL (FB75)", "Todos os Registros Brutos dos Lotes Executados")
    cols_h = [
        "Execucao_Lote", "Data_Execucao", "Hora_Execucao", "Arquivo_Origem",
        "Usuario_SAP", "Ambiente_SAP", "Linha_Excel", "Cliente",
        "Referencia_Pedido", "Valor_Total", "Parcelas", "Numero_Documento_SAP",
        "Status", "Detalhe_SAP"
    ]
    ws3.row_dimensions[4].height = 24
    for idx, h in enumerate(cols_h, 1):
        c = ws3.cell(4, idx, h)
        c.font = f_hdr
        c.fill = fill_graf
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = b_cell

    for i, row in hist_df.iterrows():
        r = 5 + i
        vals = [
            row["Execucao_Lote"], row["Data_Execucao"], row["Hora_Execucao"], row["Arquivo_Origem"],
            row["Usuario_SAP"], row["Ambiente_SAP"], int(row["Linha_Excel_Num"]),
            str(row["Cliente"]), str(row["Referencia_Pedido"]), float(row["Valor_Num"]),
            int(row["Parcelas_Num"]), str(row["Numero_Documento_SAP"]),
            str(row["Status"]), str(row["Detalhe_SAP"])
        ]
        for ci, v in enumerate(vals, 1):
            cell = ws3.cell(r, ci, v)
            cell.font = f_data
            cell.border = b_cell
            if ci == 10:
                cell.number_format = "R$ #,##0.00"

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def gerar_pdf_sin_fb75(final_df: pd.DataFrame, usuario_portal: str = "", data_execucao: datetime | None = None) -> bytes:
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()

    # Cabecalho Institucional S.I.N.
    pdf.set_fill_color(35, 39, 48)   # #232730
    pdf.rect(10, 8, 277, 16, "F")
    pdf.set_fill_color(240, 138, 0)  # #F08A00
    pdf.rect(10, 24, 277, 1.5, "F")

    pdf.set_xy(14, 10)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 6, "S.I.N. IMPLANT SYSTEM  |  RELATORIO DE AUDITORIA SAP ECC - FB75", ln=True)
    pdf.set_x(14)
    pdf.set_font("Helvetica", "", 8.5)
    dt_local = data_execucao or _agora_sao_paulo()
    pdf.cell(0, 5, f"Departamento Financeiro - Contas a Receber  |  Portal: {usuario_portal or 'Não identificado'}  |  Execução: {dt_local:%d/%m/%Y %H:%M:%S}", ln=True)

    # KPIs
    total_docs = len(final_df)
    sucessos = int((final_df["Status"] == "SUCESSO").sum())
    valor_total = float(final_df["Valor_Num"].sum())
    total_parcelas = int(final_df["Parcelas_Num"].sum())

    pdf.set_y(29)
    kpis = [
        ("LANCAMENTOS UNICOS", f"{total_docs}"),
        ("CONTABILIZADOS (SUCESSO)", f"{sucessos}"),
        ("VALOR TOTAL CONTABILIZADO", f"R$ {valor_total:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")),
        ("TOTAL PARCELAS SAP", f"{total_parcelas}"),
    ]
    for idx, (titulo, valor) in enumerate(kpis):
        x = 10 + idx * 70
        pdf.set_fill_color(235, 243, 249)
        pdf.set_draw_color(0, 98, 157)
        pdf.rect(x, 29, 67, 14, "FD")
        pdf.set_xy(x + 3, 30.5)
        pdf.set_text_color(71, 85, 105)
        pdf.set_font("Helvetica", "B", 7)
        pdf.cell(60, 4, titulo)
        pdf.set_xy(x + 3, 35.5)
        pdf.set_text_color(0, 98, 157)
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(60, 6, valor)

    # Tabela Consolidada
    pdf.set_y(47)
    headers = ["Data", "Linha", "Cliente", "Pedido/Ref", "Valor (R$)", "Parc.", "Doc. SAP", "Status", "Detalhe SAP"]
    widths = [22, 14, 20, 26, 28, 13, 28, 26, 100]

    pdf.set_fill_color(0, 98, 157)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 8)
    for h, w in zip(headers, widths):
        pdf.cell(w, 7, h, border=1, align="C", fill=True)
    pdf.ln()

    pdf.set_font("Helvetica", "", 7.5)
    for idx, row in final_df.iterrows():
        if idx % 2 == 0:
            pdf.set_fill_color(255, 255, 255)
        else:
            pdf.set_fill_color(247, 249, 251)
        pdf.set_text_color(30, 41, 59)

        val_fmt = f"{row['Valor_Num']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        cells = [
            str(row["Data_Execucao"]),
            str(row["Linha_Excel_Num"]),
            str(row["Cliente"]),
            str(row["Referencia_Pedido"]),
            val_fmt,
            str(row["Parcelas_Num"]),
            str(row["Numero_Documento_SAP"]),
            str(row["Status"]),
            str(row["Detalhe_SAP"])[:58],
        ]
        aligns = ["C", "C", "C", "C", "R", "C", "C", "C", "L"]
        for txt, w, al in zip(cells, widths, aligns):
            pdf.cell(w, 6, txt, border=1, align=al, fill=True)
        pdf.ln()

    return bytes(pdf.output())


def _agora_sao_paulo() -> datetime:
    try:
        return datetime.now(ZoneInfo("America/Sao_Paulo"))
    except Exception:
        return datetime.now()


def _texto_seguro(valor) -> str:
    if valor is None:
        return ""
    try:
        if pd.isna(valor):
            return ""
    except Exception:
        pass
    texto = str(valor).strip()
    return "" if texto.lower() in {"nan", "none", "null", "<na>"} else texto


def _normalizar_doc(valor) -> str:
    texto = _texto_seguro(valor)
    if texto.endswith(".0"):
        texto = texto[:-2]
    if re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?[eE][+-]?\d+", texto.replace(",", ".")):
        try:
            texto = format(Decimal(texto.replace(",", ".")).quantize(Decimal("1")), "f")
        except Exception:
            pass
    digitos = re.sub(r"\D", "", texto)
    return digitos.lstrip("0") or ("0" if digitos else "")


def _normalizar_conta(valor) -> str:
    texto = _texto_seguro(valor)
    if texto.endswith(".0"):
        texto = texto[:-2]
    digitos = re.sub(r"\D", "", texto)
    return digitos.lstrip("0") or ("0" if digitos else "")


def _valor_centavos(valor) -> int | None:
    texto = _texto_seguro(valor)
    if not texto:
        return None
    negativo = False
    if texto.startswith("(") and texto.endswith(")"):
        negativo = True
        texto = texto[1:-1]
    texto = texto.replace("R$", "").replace("\u00a0", "").replace(" ", "")
    if texto.endswith("-"):
        negativo = True
        texto = texto[:-1]
    if texto.startswith("-"):
        negativo = True
        texto = texto[1:]
    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        valor_decimal = Decimal(texto)
        centavos = int((valor_decimal * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return -centavos if negativo else centavos
    except Exception:
        return None


def _normalizar_coluna(valor) -> str:
    import unicodedata
    texto = unicodedata.normalize("NFKD", _texto_seguro(valor)).encode("ASCII", "ignore").decode("ASCII")
    return re.sub(r"\s+", " ", texto).strip().upper()


def _ler_exportacao_fbl3n(arquivo) -> pd.DataFrame:
    conteudo = arquivo.getvalue()
    nome = getattr(arquivo, "name", "FBL3N.xlsx").lower()
    if nome.endswith(".csv"):
        texto = None
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
            try:
                texto = conteudo.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if texto is None:
            texto = conteudo.decode("latin1", errors="replace")
        amostra = "\n".join(texto.splitlines()[:10])
        sep = ";" if amostra.count(";") >= amostra.count(",") else ","
        df = pd.read_csv(io.StringIO(texto), sep=sep, dtype=str)
    else:
        df = pd.read_excel(io.BytesIO(conteudo), dtype=object)
    df.columns = [_normalizar_coluna(c) for c in df.columns]
    return df.dropna(how="all")


def _atualizar_celula_inline(row_el, col_ref: str, texto: str, ns_main: str) -> None:
    cell = next((c for c in row_el.findall(f"{{{ns_main}}}c") if re.sub(r"\d", "", c.attrib.get("r", "")).upper() == col_ref), None)
    if cell is None:
        cell = ET.SubElement(row_el, f"{{{ns_main}}}c", {"r": f"{col_ref}{row_el.attrib.get('r', '')}"})
    for child in list(cell):
        cell.remove(child)
    cell.attrib["t"] = "inlineStr"
    inline = ET.SubElement(cell, f"{{{ns_main}}}is")
    t_el = ET.SubElement(inline, f"{{{ns_main}}}t")
    if texto != texto.strip():
        t_el.attrib["{http://www.w3.org/XML/1998/namespace}space"] = "preserve"
    t_el.text = texto


def atualizar_status_xlsm_pos_fb75(
    xlsm_bytes: bytes,
    linhas_confirmadas: list[int],
) -> tuple[bytes, dict]:
    """Atualiza apenas STATUS=Creditar das linhas confirmadas; preserva VBA e demais arquivos do XLSM."""
    if not xlsm_bytes:
        raise ValueError("O XLSM original não está disponível para atualização.")
    linhas = {int(x) for x in linhas_confirmadas if str(x).strip().isdigit()}
    if not linhas:
        return xlsm_bytes, {"alteradas": 0, "credito_manual": 0, "credito_internacional": 0}

    NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
    ET.register_namespace("", NS)
    ET.register_namespace("r", REL_NS)

    origem = zipfile.ZipFile(io.BytesIO(xlsm_bytes), "r")
    nomes = set(origem.namelist())
    if "xl/workbook.xml" not in nomes or "xl/_rels/workbook.xml.rels" not in nomes:
        origem.close()
        raise ValueError("O arquivo não possui a estrutura interna esperada de um XLSM.")

    workbook_root = ET.fromstring(origem.read("xl/workbook.xml"))
    rel_root = ET.fromstring(origem.read("xl/_rels/workbook.xml.rels"))
    rels = {el.attrib.get("Id"): el.attrib.get("Target") for el in rel_root.findall(f"{{{PKG_REL_NS}}}Relationship")}
    target = None
    sheets = workbook_root.find(f"{{{NS}}}sheets")
    if sheets is not None:
        for sheet in sheets.findall(f"{{{NS}}}sheet"):
            if _normalizar_coluna(sheet.attrib.get("name", "")) == "DADOS_ADQUIRENTES":
                rel_id = sheet.attrib.get(f"{{{REL_NS}}}id")
                target = rels.get(rel_id)
                break
    if not target:
        origem.close()
        raise ValueError("A aba Dados_Adquirentes não foi localizada no XLSM.")
    target_limpo = str(target).replace("\\", "/").lstrip("/")
    caminho_planilha = posixpath.normpath(target_limpo if target_limpo.startswith("xl/") else posixpath.join("xl", target_limpo))
    if caminho_planilha not in nomes:
        origem.close()
        raise ValueError("O XML da aba Dados_Adquirentes não foi localizado no XLSM.")

    shared = []
    if "xl/sharedStrings.xml" in nomes:
        ss_root = ET.fromstring(origem.read("xl/sharedStrings.xml"))
        for si in ss_root.findall(f"{{{NS}}}si"):
            shared.append("".join(t.text or "" for t in si.iter(f"{{{NS}}}t")))

    sheet_root = ET.fromstring(origem.read(caminho_planilha))
    sheet_data = sheet_root.find(f"{{{NS}}}sheetData")
    if sheet_data is None:
        origem.close()
        raise ValueError("A planilha Dados_Adquirentes está sem dados legíveis.")

    def cell_value(cell):
        if cell is None:
            return ""
        if cell.attrib.get("t") == "inlineStr":
            return "".join(t.text or "" for t in cell.iter(f"{{{NS}}}t"))
        value_el = cell.find(f"{{{NS}}}v")
        raw = value_el.text if value_el is not None and value_el.text is not None else ""
        if cell.attrib.get("t") == "s":
            try:
                return shared[int(raw)]
            except Exception:
                return raw
        return raw

    linha_cabecalho = None
    idx_status = None
    idx_sap = None
    for row_el in sheet_data.findall(f"{{{NS}}}row"):
        valores = {}
        for cell in row_el.findall(f"{{{NS}}}c"):
            col = re.sub(r"\d", "", cell.attrib.get("r", "")).upper()
            valores[col] = _normalizar_coluna(cell_value(cell))
        if "STATUS" in valores.values() and ("SAP" in valores.values() or "ID SAP" in valores.values()):
            linha_cabecalho = row_el
            for col, val in valores.items():
                if val == "STATUS":
                    idx_status = col
                if val in {"SAP", "ID SAP"}:
                    idx_sap = col
            break
    if linha_cabecalho is None or not idx_status or not idx_sap:
        origem.close()
        raise ValueError("Não foi possível identificar as colunas SAP e STATUS na aba Dados_Adquirentes.")

    credito_manual = 0
    credito_internacional = 0
    alteradas = 0
    for row_el in sheet_data.findall(f"{{{NS}}}row"):
        try:
            numero_linha = int(row_el.attrib.get("r", "0"))
        except Exception:
            continue
        if numero_linha not in linhas:
            continue
        cells = {re.sub(r"\d", "", c.attrib.get("r", "")).upper(): c for c in row_el.findall(f"{{{NS}}}c")}
        status_atual = _normalizar_coluna(cell_value(cells.get(idx_status)))
        if status_atual != "CREDITAR":
            continue
        sap_id = re.sub(r"\D", "", _texto_seguro(cell_value(cells.get(idx_sap))))
        novo_status = "Crédito Internacional" if sap_id.startswith("3") else "Crédito Manual"
        _atualizar_celula_inline(row_el, idx_status, novo_status, NS)
        alteradas += 1
        if sap_id.startswith("3"):
            credito_internacional += 1
        else:
            credito_manual += 1

    planilha_atualizada = ET.tostring(sheet_root, encoding="utf-8", xml_declaration=True)
    destino = io.BytesIO()
    with zipfile.ZipFile(destino, "w", compression=zipfile.ZIP_DEFLATED) as nova:
        for info in origem.infolist():
            dados = planilha_atualizada if info.filename == caminho_planilha else origem.read(info.filename)
            nova.writestr(info, dados)
    origem.close()
    return destino.getvalue(), {
        "alteradas": alteradas,
        "credito_manual": credito_manual,
        "credito_internacional": credito_internacional,
    }


def _enriquecer_excel_auditoria(xlsx_bytes: bytes, usuario_portal: str, data_execucao: datetime,
                                conferencia: pd.DataFrame, status_auditoria: str,
                                data_registro_portal: datetime | None = None,
                                periodo_execucao: str = "") -> bytes:
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    if "Metadados_Execucao" in wb.sheetnames:
        del wb["Metadados_Execucao"]
    ws = wb.create_sheet("Metadados_Execucao", 0)
    ws.append(["Campo", "Valor"])
    ws.append(["Usuário do Portal", usuario_portal or "Não identificado"])
    ws.append(["Data da Execução", data_execucao.strftime("%d/%m/%Y")])
    ws.append(["Horário do Log do Robô", data_execucao.strftime("%H:%M:%S")])
    if periodo_execucao:
        ws.append(["Período das Vendas", periodo_execucao])
    if data_registro_portal:
        ws.append(["Data/Hora de Recebimento no Portal", data_registro_portal.strftime("%d/%m/%Y %H:%M:%S")])
    ws.append(["Auditoria", status_auditoria])
    ws.append(["Evidência FBL3N", "Arquivo de exportação e captura de tela anexados na página"])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=COR_AZUL_SIN)
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 64
    if "Conferencia_FBL3N" in wb.sheetnames:
        del wb["Conferencia_FBL3N"]
    ws2 = wb.create_sheet("Conferencia_FBL3N")
    if conferencia is None or conferencia.empty:
        ws2.append(["A conferência FBL3N ainda não foi executada."])
    else:
        ws2.append(list(conferencia.columns))
        for row in conferencia.itertuples(index=False, name=None):
            ws2.append(list(row))
        for c in ws2[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor=COR_AZUL_SIN)
        ws2.freeze_panes = "A2"
        ws2.auto_filter.ref = ws2.dimensions
        for col in ws2.columns:
            letter = col[0].column_letter
            ws2.column_dimensions[letter].width = min(max(len(str(x.value or "")) for x in col) + 3, 48)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _comparar_execucao_fbl3n(final_df: pd.DataFrame, expected_lancamentos: list[dict], fbl3n_df: pd.DataFrame,
                             col_doc: str, col_conta: str, col_valor: str) -> pd.DataFrame:
    if final_df is None or final_df.empty or not expected_lancamentos or fbl3n_df is None or fbl3n_df.empty:
        return pd.DataFrame()
    df_fbl = fbl3n_df.copy()
    df_fbl["_DOC_NORM"] = df_fbl[col_doc].apply(_normalizar_doc)
    df_fbl["_CONTA_NORM"] = df_fbl[col_conta].apply(_normalizar_conta)
    df_fbl["_VAL_CENT"] = df_fbl[col_valor].apply(_valor_centavos)
    df_fbl["_VAL_CENT"] = df_fbl["_VAL_CENT"].fillna(0).astype(int)
    agregado = df_fbl.groupby(["_DOC_NORM", "_CONTA_NORM"], dropna=False).agg(
        Valor_FBL3N_Centavos=("_VAL_CENT", "sum"), Linhas_FBL3N=("_DOC_NORM", "size")
    ).reset_index()
    log_por_linha = {}
    for _, log in final_df.iterrows():
        try:
            linha = int(log.get("Linha_Excel_Num", 0) or 0)
        except Exception:
            linha = 0
        if linha:
            log_por_linha[linha] = log

    saida = []
    documentos_contas_utilizados = set()
    for esperado in expected_lancamentos:
        linha = int(esperado.get("Linha_Excel", 0) or 0)
        log = log_por_linha.get(linha)
        cliente = _texto_seguro(esperado.get("Cliente_SAP"))
        referencia = _texto_seguro(esperado.get("Referencia"))
        valor_esperado = _valor_centavos(esperado.get("Valor_Total"))
        conta_esperada = _normalizar_conta(esperado.get("Conta_Razao"))
        bandeira = _texto_seguro(esperado.get("Bandeira"))
        motivo = ""
        doc = ""
        status_log = "Não localizado"
        valor_fbl_cent = None
        qtd_linhas_fbl = 0
        if log is None:
            motivo = "Linha não encontrada no log do robô"
        else:
            status_log = _texto_seguro(log.get("Status")).upper()
            doc = _texto_seguro(log.get("Numero_Documento_SAP"))
            doc_norm = _normalizar_doc(doc)
            if status_log != "SUCESSO":
                motivo = f"Robô não confirmou SUCESSO (status: {status_log or 'vazio'})"
            elif not doc_norm:
                motivo = "Log sem número de documento SAP"
            elif not conta_esperada:
                motivo = "Conta do Razão não mapeada para a bandeira"
            elif valor_esperado is None or _valor_centavos(log.get("Valor_Num")) != valor_esperado:
                valor_log = _valor_centavos(log.get("Valor_Num"))
                motivo = f"Valor do log do robô divergente (esperado {valor_esperado} centavos; log {valor_log} centavos)"
            else:
                hit = agregado[(agregado["_DOC_NORM"] == doc_norm) & (agregado["_CONTA_NORM"] == conta_esperada)]
                if hit.empty:
                    motivo = "Documento SAP/Conta Razão não encontrado na exportação FBL3N"
                else:
                    chave_documento_conta = (doc_norm, conta_esperada)
                    if chave_documento_conta in documentos_contas_utilizados:
                        motivo = "Documento SAP/Conta Razão já utilizado para conferir outra venda; verifique possível duplicidade no log ou na FBL3N"
                    else:
                        documentos_contas_utilizados.add(chave_documento_conta)
                        valor_fbl_cent = int(hit.iloc[0]["Valor_FBL3N_Centavos"])
                        qtd_linhas_fbl = int(hit.iloc[0]["Linhas_FBL3N"])
                        if valor_esperado is None or valor_fbl_cent != valor_esperado:
                            dif = None if valor_esperado is None else valor_fbl_cent - valor_esperado
                            motivo = f"Valor FBL3N divergente (esperado {valor_esperado} centavos; encontrado {valor_fbl_cent} centavos; diferença {dif})"
        conferido = not motivo
        saida.append({
            "Linha XLSM": linha, "Cliente SAP": cliente, "Referência": referencia,
            "Bandeira": bandeira, "Conta Razão esperada": conta_esperada,
            "Documento SAP (log)": doc, "Status robô": status_log,
            "Valor esperado (centavos)": valor_esperado,
            "Valor FBL3N (centavos)": valor_fbl_cent, "Linhas FBL3N": qtd_linhas_fbl,
            "Conferido": "SIM" if conferido else "NÃO", "Divergência": motivo,
        })
    return pd.DataFrame(saida)


def _data_hora_execucao_logs(arquivos) -> datetime | None:
    """Extrai o horário de início registrado no nome resultado_fb75_AAAAMMDD_HHMMSS.txt."""
    encontrados = []
    for arquivo in arquivos or []:
        nome = getattr(arquivo, "name", "")
        match = re.search(r"(\d{8})_(\d{6})", nome)
        if not match:
            continue
        try:
            dt = datetime.strptime("".join(match.groups()), "%Y%m%d%H%M%S")
            try:
                dt = dt.replace(tzinfo=ZoneInfo("America/Sao_Paulo"))
            except Exception:
                pass
            encontrados.append(dt)
        except Exception:
            continue
    return max(encontrados) if encontrados else None


def _nome_seguro_usuario(usuario: str) -> str:
    base = _texto_seguro(usuario).split("@")[0]
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", base).strip("_")
    return base or "usuario_nao_identificado"


def renderizar_central_relatorios_fb75(
    usuario_portal: str = "",
    expected_lancamentos: list[dict] | None = None,
    arquivo_xlsm_bytes: bytes | None = None,
    mapa_contas: dict | None = None,
    periodo_execucao: str = "",
):
    """Auditoria pós-execução: log do robô × FBL3N, evidência visual e atualização controlada do XLSM."""
    st.markdown("---")
    st.subheader("Auditoria pós-execução SAP — FB75 × FBL3N")
    st.caption("Depois de concluir o VBScript, carregue o log gerado pelo robô, a exportação FBL3N com todas as bandeiras/contas e a(s) captura(s) da tela do SAP. A página confronta documentos, contas e valores antes de atualizar STATUS no XLSM. O horário de execução é extraído do nome do log; o horário de envio das evidências também fica registrado.")
    from recuperacao_execucao import registrar_upload, salvar_artefato

    user_now = usuario_portal or "usuário não identificado"
    agora = _agora_sao_paulo()
    usuario_nome = _nome_seguro_usuario(user_now)

    col_log, col_fbl3n, col_print = st.columns(3, gap="medium")
    with col_log:
        st.markdown("**1. Arquivo de auditoria do robô**")
        log_widget = st.file_uploader(
            "Log do VBScript (.txt)", type=["txt"], accept_multiple_files=True,
            key="uploader_logs_fb75_sin",
            help="Arquivo resultado_fb75_AAAAMMDD_HHMMSS.txt gerado pelo próprio robô ao finalizar a execução.",
        )
        logs = registrar_upload("fb75", "uploader_logs_fb75_sin", log_widget, aceitar_multiplos=True)
    with col_fbl3n:
        st.markdown("**2. Exportação SAP FBL3N**")
        fbl3n_widget = st.file_uploader(
            "Exportação FBL3N (.xlsx ou .csv)", type=["xlsx", "csv"],
            key="fb75_fbl3n_export_upload",
            help="Exporte da FBL3N todas as contas Razão das bandeiras relacionadas aos lançamentos executados, incluindo número do documento, conta e montante.",
        )
        fbl3n_file = registrar_upload("fb75", "fb75_fbl3n_export_upload", fbl3n_widget)
    with col_print:
        st.markdown("**3. Evidência visual da FBL3N**")
        print_widget = st.file_uploader(
            "Capturas de tela do SAP (.png ou .jpg)", type=["png", "jpg", "jpeg"],
            accept_multiple_files=True, key="fb75_print_fbl3n_upload",
            help="Anexe as capturas feitas depois de finalizar o robô, com a consulta FBL3N carregada. Inclua todas as telas necessárias para evidenciar todas as bandeiras/contas.",
        )
        print_files = registrar_upload("fb75", "fb75_print_fbl3n_upload", print_widget, aceitar_multiplos=True)

    print_files = print_files or []
    # Usa o timestamp do log do robô para nomear as capturas, nunca o horário do clique de download.
    data_execucao = _data_hora_execucao_logs(logs) or agora
    if print_files:
        for idx_print, print_file in enumerate(print_files, start=1):
            st.image(print_file.getvalue(), caption=f"Evidência FBL3N {idx_print} — {user_now} — execução {data_execucao:%d/%m/%Y %H:%M:%S}", use_container_width=True)
            print_bytes = print_file.getvalue()
            nome_original = getattr(print_file, "name", "captura.jpg")
            ext_print = ".png" if nome_original.lower().endswith(".png") else ".jpg"
            nome_print = f"Comprovante_FBL3N_{usuario_nome}_{data_execucao:%Y%m%d_%H%M%S}_{idx_print:02d}{ext_print}"
            st.download_button("⬇️ Baixar comprovante FBL3N " + str(idx_print), data=print_bytes, file_name=nome_print,
                               mime="image/png" if ext_print == ".png" else "image/jpeg", key=f"fb75_download_print_{idx_print}")
            try:
                salvar_artefato("fb75", f"fb75_print_{agora:%Y%m%d_%H%M%S}_{idx_print:02d}", nome_print, print_bytes,
                               "image/png" if ext_print == ".png" else "image/jpeg")
            except Exception:
                pass

    if logs:
        lista_logs = [(arq.name, arq.getvalue()) for arq in logs]
        try:
            final_df, hist_df = consolidar_logs_fb75(lista_logs)
        except Exception as exc:
            st.error(f"Não foi possível ler o log do robô: {exc}")
            return
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Registros no log consolidado", f"{len(final_df)}")
        c2.metric("SUCESSO", f"{int((final_df['Status'].astype(str).str.upper() == 'SUCESSO').sum())}")
        c3.metric("Erros/bloqueios", f"{int((final_df['Status'].astype(str).str.upper() != 'SUCESSO').sum())}")
        c4.metric("Valor registrado no log", f"R$ {final_df['Valor_Num'].sum():,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
        st.dataframe(final_df.drop(columns=[c for c in ["Execucao_Lote", "Arquivo_Origem", "Origem_Consolidacao"] if c in final_df.columns]),
                     use_container_width=True, hide_index=True)

        fbl3n_df = None
        conferencia = pd.DataFrame()
        if fbl3n_file:
            try:
                fbl3n_df = _ler_exportacao_fbl3n(fbl3n_file)
            except Exception as exc:
                st.error(f"Não foi possível ler a exportação FBL3N: {exc}")

        if fbl3n_df is not None and not fbl3n_df.empty:
            cols = list(fbl3n_df.columns)
            auto_doc = next((c for c in cols if any(x in c for x in ["NUMERO DOCUMENTO", "N DOCUMENTO", "DOCUMENTO SAP", "BELNR", "DOCUMENTO"])), cols[0])
            auto_conta = next((c for c in cols if any(x in c for x in ["CONTA RAZAO", "CONTA DO RAZAO", "CONTA", "HKONT", "G L ACCOUNT"])), cols[min(1, len(cols)-1)])
            auto_valor = next((c for c in cols if any(x in c for x in ["MONTANTE EM MOEDA LOCAL", "VALOR EM MOEDA LOCAL", "MONTANTE", "VALOR", "DMBTR", "AMOUNT"])), cols[min(2, len(cols)-1)])
            st.markdown("**Mapeamento das colunas FBL3N**")
            m1, m2, m3 = st.columns(3)
            with m1:
                col_doc = st.selectbox("Número do documento SAP", cols, index=cols.index(auto_doc), key="fb75_fbl3n_col_doc")
            with m2:
                col_conta = st.selectbox("Conta do Razão", cols, index=cols.index(auto_conta), key="fb75_fbl3n_col_conta")
            with m3:
                col_valor = st.selectbox("Montante / valor", cols, index=cols.index(auto_valor), key="fb75_fbl3n_col_valor")

            if expected_lancamentos:
                conferencia = _comparar_execucao_fbl3n(final_df, expected_lancamentos, fbl3n_df, col_doc, col_conta, col_valor)
                if not conferencia.empty:
                    qtd_ok = int((conferencia["Conferido"] == "SIM").sum())
                    qtd_total = len(conferencia)
                    st.markdown("### Conferência dos lançamentos com a FBL3N")
                    k1, k2, k3 = st.columns(3)
                    k1.metric("Documentos conferidos", f"{qtd_ok} / {qtd_total}")
                    k2.metric("Divergências", f"{qtd_total - qtd_ok}")
                    k3.metric("Aderência", f"{(qtd_ok / qtd_total * 100):.1f}%" if qtd_total else "0,0%")
                    st.dataframe(conferencia, use_container_width=True, hide_index=True)
                    if qtd_ok == qtd_total:
                        st.success("Todas as linhas previstas foram localizadas na FBL3N, com conta e valor idênticos.")
                    else:
                        st.error("Existem documentos ausentes ou divergências na conferência FBL3N. O XLSM não será atualizado.")
            else:
                st.warning("O resultado atual da validação FB75 não está disponível nesta sessão; não é possível confrontar a auditoria com a lista prevista.")

        elif fbl3n_file:
            st.warning("A exportação FBL3N não contém linhas legíveis.")
        else:
            st.info("Carregue a exportação FBL3N com todas as contas Razão das bandeiras para executar a conferência documental.")

        total_esperado = len(expected_lancamentos or [])
        logs_todos_sucesso = bool(total_esperado) and len(final_df) >= total_esperado
        if logs_todos_sucesso:
            # Confronta o conjunto esperado com as linhas finais consolidadas, sem aprovar logs incompletos.
            log_por_linha = {int(r["Linha_Excel_Num"]): str(r["Status"]).upper() for _, r in final_df.iterrows()}
            logs_todos_sucesso = all(log_por_linha.get(int(item["Linha_Excel"]), "") == "SUCESSO" for item in expected_lancamentos)
        fbl3n_100 = bool(not conferencia.empty and len(conferencia) == total_esperado and (conferencia["Conferido"] == "SIM").all())
        captura_ok = bool(print_files)
        auditoria_100 = bool(total_esperado and logs_todos_sucesso and fbl3n_100 and captura_ok)

        status_auditoria = "100% CONFERIDA" if auditoria_100 else "PENDENTE — NÃO ATUALIZAR XLSM"
        xlsx_bytes = gerar_excel_sin_fb75(final_df, hist_df)
        xlsx_bytes = _enriquecer_excel_auditoria(
            xlsx_bytes, user_now, data_execucao, conferencia, status_auditoria,
            data_registro_portal=agora,
            periodo_execucao=periodo_execucao,
        )
        pdf_bytes = gerar_pdf_sin_fb75(final_df, usuario_portal=user_now, data_execucao=data_execucao)
        stamp = data_execucao.strftime("%Y%m%d_%H%M%S")
        nome_xlsx = f"Auditoria_FB75_{usuario_nome}_{stamp}.xlsx"
        nome_pdf = f"Auditoria_FB75_{usuario_nome}_{stamp}.pdf"
        nome_txt = f"Log_FB75_{usuario_nome}_{stamp}.txt"
        st.download_button("⬇️ Baixar auditoria Excel", data=xlsx_bytes, file_name=nome_xlsx,
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="fb75_auditoria_xlsx")
        st.download_button("⬇️ Baixar auditoria PDF", data=pdf_bytes, file_name=nome_pdf,
                           mime="application/pdf", key="fb75_auditoria_pdf")
        try:
            salvar_artefato("fb75", f"fb75_auditoria_xlsx_{stamp}", nome_xlsx, xlsx_bytes,
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            salvar_artefato("fb75", f"fb75_auditoria_pdf_{stamp}", nome_pdf, pdf_bytes, "application/pdf")
        except Exception:
            pass

        if auditoria_100 and arquivo_xlsm_bytes:
            try:
                linhas_ok = [int(item["Linha_Excel"]) for item in expected_lancamentos]
                xlsm_final, contagem_status = atualizar_status_xlsm_pos_fb75(arquivo_xlsm_bytes, linhas_ok)
                nome_xlsm = f"Relatorio_Semanal_Consolidado_Pos_FB75_{usuario_nome}_{stamp}.xlsm"
                st.success(
                    f"Auditoria 100% concluída. XLSM atualizado: {contagem_status['credito_manual']} Crédito Manual e "
                    f"{contagem_status['credito_internacional']} Crédito Internacional."
                )
                st.download_button("⬇️ Baixar Relatório Semanal Consolidado atualizado (.xlsm)",
                                   data=xlsm_final, file_name=nome_xlsm,
                                   mime="application/vnd.ms-excel.sheet.macroEnabled.12", key="fb75_xlsm_final_download")
                salvar_artefato("fb75", f"fb75_xlsm_pos_execucao_{stamp}", nome_xlsm, xlsm_final,
                               "application/vnd.ms-excel.sheet.macroEnabled.12")
            except Exception as exc:
                st.error(f"A auditoria foi conferida, mas não foi possível atualizar o XLSM: {exc}")
        elif auditoria_100:
            st.warning("A auditoria está 100%, mas o XLSM original não está disponível para atualizar STATUS nesta sessão.")
        else:
            st.warning("A auditoria ainda não está 100%. O XLSM permanecerá intacto e os STATUS não serão alterados.")

        st.info(
            "Os arquivos e imagens são guardados no repositório de recuperação do portal (Supabase, quando configurado). "
            "O projeto possui o link para abrir a pasta de manuais no SharePoint, mas ainda não possui credenciais/API Microsoft Graph para gravar diretamente nessa pasta. "
            "A cópia no SharePoint deverá ser feita após a integração autenticada ser configurada."
        )
        from instrucoes_uso import SHAREPOINT_MANUAIS_EQUALS_URL
        st.link_button("📂 Abrir pasta de manuais/evidências no SharePoint", url=SHAREPOINT_MANUAIS_EQUALS_URL,
                       help="Abra a pasta corporativa para armazenar a auditoria e o comprovante FBL3N.", use_container_width=True)
    else:
        st.info("Depois que o robô terminar, carregue o arquivo resultado_fb75_*.txt e a exportação FBL3N. Anexe também a captura da tela do SAP para fechar a trilha de auditoria.")
