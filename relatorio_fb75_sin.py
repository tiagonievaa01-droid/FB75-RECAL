import io
import hashlib
import os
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
        return xlsm_bytes, {
            "alteradas": 0,
            "credito_manual": 0,
            "credito_internacional": 0,
            "sem_id_sap": 0,
            "baixa_automatica_preservadas": 0,
            "outros_status_preservados": 0,
        }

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
    sem_id_sap = 0
    alteradas = 0
    baixa_automatica_preservadas = 0
    outros_status_preservados = 0
    for row_el in sheet_data.findall(f"{{{NS}}}row"):
        try:
            numero_linha = int(row_el.attrib.get("r", "0"))
        except Exception:
            continue
        if numero_linha not in linhas:
            continue
        cells = {re.sub(r"\d", "", c.attrib.get("r", "")).upper(): c for c in row_el.findall(f"{{{NS}}}c")}
        status_atual = _normalizar_coluna(cell_value(cells.get(idx_status)))
        # Regra de proteção: somente CREDITAR pode ser alterado nesta etapa.
        # BAIXA AUTOMATICA (da semana atual ou anterior) e qualquer outro status
        # permanecem exatamente como estão, mesmo que a linha apareça na seleção.
        if status_atual != "CREDITAR":
            if status_atual == "BAIXA AUTOMATICA":
                baixa_automatica_preservadas += 1
            elif status_atual:
                outros_status_preservados += 1
            continue
        sap_id = _normalizar_id_sap_cliente(cell_value(cells.get(idx_sap)))
        # ID SAP ausente nao deve ser classificado artificialmente como credito manual.
        if not sap_id:
            sem_id_sap += 1
            continue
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
        "sem_id_sap": sem_id_sap,
        "baixa_automatica_preservadas": baixa_automatica_preservadas,
        "outros_status_preservados": outros_status_preservados,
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
        if esperado.get("_Erro_XLSM"):
            motivo = _texto_seguro(esperado.get("_Erro_XLSM"))
        elif log is None:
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


def _normalizar_id_sap_cliente(valor) -> str:
    """Normaliza o ID SAP do cliente preservando seu primeiro algarismo, inclusive notação científica."""
    texto = _texto_seguro(valor)
    if not texto:
        return ""
    candidato = texto.replace(",", ".")
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[eE][+-]?\d+", candidato):
        try:
            texto = format(Decimal(candidato).quantize(Decimal("1")), "f")
        except Exception:
            pass
    if texto.endswith(".0"):
        texto = texto[:-2]
    return re.sub(r"\D", "", texto)


def _normalizar_bandeira_relatorio(valor) -> str:
    texto = _normalizar_coluna(valor)
    compacto = re.sub(r"[^A-Z0-9]", "", texto)
    if "AMEX" in compacto or "AMERICAN" in compacto:
        return "AMEX"
    if "VISA" in compacto:
        return "VISA"
    if "MASTER" in compacto or "MAESTRO" in compacto:
        return "MASTER"
    if "ELO" in compacto:
        return "ELO"
    if "HIPER" in compacto:
        return "HIPERCARD"
    return compacto


def _ler_metadados_xlsm_por_linha(xlsm_bytes: bytes) -> dict[int, dict]:
    """Lê os dados da aba Dados_Adquirentes indexados pela linha física do Excel.

    O robô grava Linha_Excel com o índice físico do DataFrame criado a partir do
    cabeçalho detectado no XLSM; por isso a chave coincide com o número real da linha.
    """
    if not xlsm_bytes:
        return {}
    wb = openpyxl.load_workbook(io.BytesIO(xlsm_bytes), read_only=True, data_only=True, keep_vba=True)
    try:
        ws = next((sh for sh in wb.worksheets if _normalizar_coluna(sh.title) == "DADOS_ADQUIRENTES"), None)
        if ws is None:
            raise ValueError("A aba Dados_Adquirentes não foi localizada no XLSM.")
        header_row = None
        headers = None
        for row_num, row in enumerate(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 30), values_only=True), start=1):
            norm = [_normalizar_coluna(v) for v in row]
            present = set(norm)
            if {"STATUS", "SAP", "PEDIDOS", "VALOR"}.issubset(present):
                header_row = row_num
                headers = norm
                break
        if header_row is None or headers is None:
            raise ValueError("Não foi possível identificar SAP, STATUS, PEDIDOS e VALOR no cabeçalho de Dados_Adquirentes.")

        idx = {}
        aliases = {
            "SAP": {"SAP", "ID SAP"},
            "STATUS": {"STATUS"},
            "PEDIDOS": {"PEDIDOS", "PEDIDO"},
            "VALOR": {"VALOR"},
            "BANDEIRA": {"BANDEIRA"},
            "ADQUIRENTE": {"ADQUIRENTE"},
            "PARCELAS": {"PARCELAS", "PARCELA"},
            "TRANSACAO": {"TRANSACAO", "DATA DA VENDA", "DATA VENDA"},
        }
        for key, options in aliases.items():
            idx[key] = next((i for i, h in enumerate(headers) if h in options), None)

        resultado = {}
        for row_num, row in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1):
            if not any(v is not None and str(v).strip() for v in row):
                continue
            def get(key):
                pos = idx.get(key)
                return row[pos] if pos is not None and pos < len(row) else ""
            resultado[row_num] = {
                "SAP": get("SAP"),
                "STATUS": get("STATUS"),
                "PEDIDOS": get("PEDIDOS"),
                "VALOR": get("VALOR"),
                "BANDEIRA": get("BANDEIRA"),
                "ADQUIRENTE": get("ADQUIRENTE"),
                "PARCELAS": get("PARCELAS"),
                "TRANSACAO": get("TRANSACAO"),
            }
        return resultado
    finally:
        wb.close()


def _montar_expected_lancamentos_xlsm(
    final_df: pd.DataFrame,
    xlsm_bytes: bytes | None,
    mapa_contas: dict | None,
) -> tuple[list[dict], dict[int, dict]]:
    """Reconstrói a lista esperada pela linha do XLSM, sem depender da sessão da validação FB75."""
    metadados = _ler_metadados_xlsm_por_linha(xlsm_bytes or b"") if xlsm_bytes else {}
    mapa = {_normalizar_bandeira_relatorio(k): _normalizar_conta(v) for k, v in (mapa_contas or {}).items()}
    esperados = []
    if final_df is None or final_df.empty:
        return esperados, metadados
    for _, log in final_df.iterrows():
        try:
            linha = int(log.get("Linha_Excel_Num", 0) or 0)
        except Exception:
            linha = 0
        meta = metadados.get(linha, {})
        bandeira = _normalizar_bandeira_relatorio(meta.get("BANDEIRA", ""))
        conta = mapa.get(bandeira, "")
        erro = ""
        if not meta:
            erro = "Linha informada no log não localizada na aba Dados_Adquirentes do XLSM"
        elif not _normalizar_id_sap_cliente(meta.get("SAP")):
            erro = "ID SAP do cliente ausente no XLSM"
        elif not bandeira:
            erro = "Bandeira ausente no XLSM"
        elif not conta:
            erro = f"Conta do Razão não mapeada para a bandeira {bandeira}"
        valor = meta.get("VALOR", "") if meta else ""
        esperados.append({
            "Linha_Excel": linha,
            "Cliente_SAP": _normalizar_id_sap_cliente(meta.get("SAP")) or _texto_seguro(log.get("Cliente")),
            "Referencia": _texto_seguro(meta.get("PEDIDOS")) or _texto_seguro(log.get("Referencia_Pedido")),
            "Valor_Total": valor if _texto_seguro(valor) else log.get("Valor_Num"),
            "Conta_Razao": conta,
            "Bandeira": bandeira,
            "Adquirente": _normalizar_coluna(meta.get("ADQUIRENTE", "")),
            "Parcelas": meta.get("PARCELAS", log.get("Parcelas_Num", 0)),
            "_Erro_XLSM": erro,
        })
    return esperados, metadados


def _montar_detalhamento_fechamento(
    final_df: pd.DataFrame,
    esperados: list[dict],
    conferencia: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    esperado_por_linha = {int(x.get("Linha_Excel", 0) or 0): x for x in esperados}
    conf_por_linha = {}
    if conferencia is not None and not conferencia.empty:
        for _, row in conferencia.iterrows():
            try:
                conf_por_linha[int(row.get("Linha XLSM", 0) or 0)] = row.to_dict()
            except Exception:
                continue
    linhas = []
    if final_df is not None:
        for _, log in final_df.iterrows():
            try:
                linha = int(log.get("Linha_Excel_Num", 0) or 0)
            except Exception:
                linha = 0
            esperado = esperado_por_linha.get(linha, {})
            conf = conf_por_linha.get(linha, {})
            cliente = _normalizar_id_sap_cliente(esperado.get("Cliente_SAP"))
            if not cliente:
                tipo_credito = "ID SAP ausente"
            elif cliente.startswith("3"):
                tipo_credito = "Crédito Internacional"
            else:
                tipo_credito = "Crédito Manual"
            conferido = str(conf.get("Conferido", "NÃO")).upper() == "SIM"
            status_log = _texto_seguro(log.get("Status")).upper()
            linhas.append({
                "Linha XLSM": linha,
                "Cliente SAP": cliente,
                "Referência": _texto_seguro(esperado.get("Referencia")) or _texto_seguro(log.get("Referencia_Pedido")),
                "Adquirente": _texto_seguro(esperado.get("Adquirente")),
                "Bandeira": _texto_seguro(esperado.get("Bandeira")),
                "Conta Razão": _texto_seguro(esperado.get("Conta_Razao")),
                "Valor total (R$)": float(log.get("Valor_Num", 0) or 0),
                "Parcelas": int(log.get("Parcelas_Num", 0) or 0),
                "Documento SAP": _texto_seguro(log.get("Numero_Documento_SAP")),
                "Status robô": status_log,
                "Status para XLSM": tipo_credito,
                "Conferência FBL3N": "OK" if conferido else "PENDENTE",
                "Valor FBL3N (centavos)": conf.get("Valor FBL3N (centavos)"),
                "Linhas FBL3N": conf.get("Linhas FBL3N", 0),
                "Divergência": _texto_seguro(conf.get("Divergência")) or _texto_seguro(esperado.get("_Erro_XLSM")),
            })
    detalhe = pd.DataFrame(linhas)
    if detalhe.empty:
        return detalhe, pd.DataFrame(columns=["Adquirente", "Bandeira", "Valor total (R$)", "Parcelas", "Vendas", "STATUS"])
    base_ok = detalhe[(detalhe["Status robô"] == "SUCESSO") & (detalhe["Conferência FBL3N"] == "OK") & detalhe["Cliente SAP"].ne("")].copy()
    if base_ok.empty:
        resumo = pd.DataFrame(columns=["Adquirente", "Bandeira", "Valor total (R$)", "Parcelas", "Vendas", "STATUS"])
    else:
        resumo = base_ok.groupby(["Adquirente", "Bandeira", "Status para XLSM"], dropna=False).agg(
            **{"Valor total (R$)": ("Valor total (R$)", "sum"), "Parcelas": ("Parcelas", "sum"), "Vendas": ("Linha XLSM", "count")}
        ).reset_index().rename(columns={"Status para XLSM": "STATUS"})
    return detalhe, resumo


def _valor_fmt_brl(valor) -> str:
    try:
        n = float(valor)
    except Exception:
        n = 0.0
    return f"R$ {n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _pdf_text(valor) -> str:
    texto = _texto_seguro(valor)
    # As fontes base do FPDF suportam Latin-1; manter os acentos que fazem parte do português.
    texto = texto.encode("latin-1", errors="replace").decode("latin-1")
    return texto.replace("\r", " ").replace("\n", " ")


def _gerar_pdf_fechamento_fb75(
    final_df: pd.DataFrame,
    fbl3n_df: pd.DataFrame,
    resumo: pd.DataFrame,
    usuario_portal: str,
    data_execucao: datetime,
    periodo_execucao: str,
    conferencia: pd.DataFrame,
    col_doc: str,
    col_conta: str,
    col_valor: str,
) -> bytes:
    """Gera PDF executivo compacto: apenas documentos, contas, valores e resumo.

    O XLSX permanece completo. No PDF são omitidos os campos extensos do log,
    os detalhes técnicos de conferência e as colunas auxiliares da FBL3N.
    Todas as linhas da FBL3N são mantidas no detalhamento resumido.
    """
    class PDFRelatorioSIN(FPDF):
        def footer(self):
            self.set_y(-9)
            self.set_font("Helvetica", "I", 6.5)
            self.set_text_color(100, 116, 139)
            self.cell(0, 4, _pdf_text(
                f"S.I.N. Implant System | Relatório de lançamentos SAP | Uso interno | Página {self.page_no()}/{{nb}}"
            ), align="C")

    pdf = PDFRelatorioSIN(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False, margin=12)
    pdf.set_margins(10, 10, 10)
    pdf.alias_nb_pages()

    page_width = 190.0
    top_table = 36.0
    bottom_limit = 285.0

    def cabecalho(titulo: str, subtitulo: str = ""):
        pdf.set_fill_color(35, 39, 48)
        pdf.rect(10, 8, page_width, 17, "F")
        pdf.set_fill_color(240, 138, 0)
        pdf.rect(10, 25, page_width, 1.4, "F")
        pdf.set_xy(14, 10)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.cell(0, 6, _pdf_text(titulo), ln=True)
        pdf.set_x(14)
        pdf.set_font("Helvetica", "", 7.1)
        pdf.cell(0, 5, _pdf_text(subtitulo), ln=True)
        try:
            logo_path = os.path.join(os.path.dirname(__file__), "s.i.n.-logo-rgb-colorido.png")
            if os.path.exists(logo_path):
                pdf.image(logo_path, x=181, y=10, w=15)
        except Exception:
            pass

    def nova_pagina(titulo: str, subtitulo: str = ""):
        pdf.add_page()
        cabecalho(titulo, subtitulo)
        pdf.set_y(top_table)

    def fmt_celula(coluna: str, valor) -> str:
        normal = _normalizar_coluna(coluna)
        if any(k in normal for k in ("VALOR", "MONTANTE", "AMOUNT", "DMBTR")):
            centavos = _valor_centavos(valor)
            if centavos is not None:
                return _valor_fmt_brl(centavos / 100.0)
        return _pdf_text(valor)

    def quebrar(texto: str, largura: float, tamanho: float = 7.0) -> list[str]:
        texto = _pdf_text(texto)
        if not texto:
            return [""]
        pdf.set_font("Helvetica", "", tamanho)
        palavras = texto.split()
        linhas: list[str] = []
        atual = ""
        for palavra in palavras:
            tentativa = palavra if not atual else atual + " " + palavra
            if pdf.get_string_width(tentativa) <= largura:
                atual = tentativa
                continue
            if atual:
                linhas.append(atual)
                atual = ""
            parte = ""
            for char in palavra:
                if pdf.get_string_width(parte + char) <= largura:
                    parte += char
                else:
                    if parte:
                        linhas.append(parte)
                    parte = char
            atual = parte
        if atual:
            linhas.append(atual)
        return linhas or [""]

    def tabela_compacta(df: pd.DataFrame, titulo: str, colunas: list[str], larguras: list[float],
                        formatadores: dict[str, object] | None = None, subtitulo: str = ""):
        formatadores = formatadores or {}
        if pdf.get_y() > 245:
            nova_pagina(titulo, subtitulo)
        else:
            pdf.ln(3)
            pdf.set_font("Helvetica", "B", 9)
            pdf.set_text_color(0, 98, 157)
            pdf.cell(page_width, 6, _pdf_text(titulo), ln=True)
            if subtitulo:
                pdf.set_font("Helvetica", "", 6.8)
                pdf.set_text_color(90, 100, 110)
                pdf.multi_cell(page_width, 3.8, _pdf_text(subtitulo))

        def desenhar_cabecalho():
            y = pdf.get_y()
            x = 10.0
            pdf.set_font("Helvetica", "B", 7)
            for nome, largura in zip(colunas, larguras):
                pdf.set_fill_color(0, 98, 157)
                pdf.set_draw_color(0, 98, 157)
                pdf.rect(x, y, largura, 7, "DF")
                pdf.set_xy(x + 1, y + 1.5)
                pdf.set_text_color(255, 255, 255)
                pdf.cell(largura - 2, 4, _pdf_text(nome), align="C")
                x += largura
            pdf.set_y(y + 7)

        desenhar_cabecalho()
        if df is None or df.empty:
            pdf.set_font("Helvetica", "", 7)
            pdf.set_text_color(35, 39, 48)
            pdf.cell(page_width, 7, _pdf_text("Nenhum registro disponível."), border=1, ln=True)
            return

        for indice, (_, row) in enumerate(df.iterrows()):
            textos = []
            for coluna in colunas:
                valor = row.get(coluna, "")
                if coluna in formatadores:
                    try:
                        valor = formatadores[coluna](valor)
                    except Exception:
                        valor = _pdf_text(valor)
                elif coluna == "Valor total (R$)":
                    valor = _valor_fmt_brl(valor)
                else:
                    valor = _pdf_text(valor)
                textos.append(str(valor))
            wraps = [quebrar(txt, largura - 2, 6.8) for txt, largura in zip(textos, larguras)]
            altura = max(6.5, max(len(w) for w in wraps) * 3.5 + 2)
            if pdf.get_y() + altura > bottom_limit:
                nova_pagina(titulo, (subtitulo + " | Continuação").strip(" |"))
                desenhar_cabecalho()
            y = pdf.get_y()
            x = 10.0
            for largura, linhas in zip(larguras, wraps):
                pdf.set_fill_color(255, 255, 255) if indice % 2 == 0 else pdf.set_fill_color(247, 249, 251)
                pdf.set_draw_color(208, 215, 222)
                pdf.rect(x, y, largura, altura, "DF")
                pdf.set_font("Helvetica", "", 6.8)
                pdf.set_text_color(35, 39, 48)
                for numero, linha in enumerate(linhas):
                    pdf.text(x + 1.2, y + 3.9 + numero * 3.5, linha)
                x += largura
            pdf.set_y(y + altura)

    # Página executiva e indicadores
    nova_pagina(
        "S.I.N. IMPLANT SYSTEM | RELATÓRIO DE LANÇAMENTOS SAP",
        f"FB75 x FBL3N | Usuário: {usuario_portal or 'Não identificado'} | Execução: {data_execucao:%d/%m/%Y %H:%M:%S} | {periodo_execucao or 'Período não informado'}",
    )
    total_log = len(final_df) if final_df is not None else 0
    sucessos = int((final_df["Status"].astype(str).str.upper() == "SUCESSO").sum()) if total_log and "Status" in final_df else 0
    valor_log_cent = sum((_valor_centavos(v) or 0) for v in final_df.loc[
        final_df["Status"].astype(str).str.upper() == "SUCESSO", "Valor_Num"
    ].tolist()) if sucessos and "Valor_Num" in final_df else 0
    parcelas = int(final_df.loc[final_df["Status"].astype(str).str.upper() == "SUCESSO", "Parcelas_Num"].sum()) if sucessos and "Parcelas_Num" in final_df else 0
    linhas_fbl = len(fbl3n_df) if fbl3n_df is not None else 0
    valor_fbl_cent = sum((_valor_centavos(v) or 0) for v in fbl3n_df[col_valor].tolist()) if fbl3n_df is not None and col_valor in fbl3n_df else 0
    qtd_conf = int((conferencia["Conferido"] == "SIM").sum()) if conferencia is not None and not conferencia.empty else 0
    qtd_total_conf = len(conferencia) if conferencia is not None else 0
    percentual = (qtd_conf / qtd_total_conf * 100.0) if qtd_total_conf else 0.0

    cards = [
        ("DOCUMENTOS SAP", str(sucessos)),
        ("LINHAS FBL3N", str(linhas_fbl)),
        ("PARCELAS", str(parcelas)),
        ("VALOR NO LOG", _valor_fmt_brl(valor_log_cent / 100)),
        ("VALOR FBL3N", _valor_fmt_brl(valor_fbl_cent / 100)),
    ]
    gap = 2.0
    card_w = (page_width - gap * (len(cards) - 1)) / len(cards)
    for i, (rotulo, valor) in enumerate(cards):
        x = 10 + i * (card_w + gap)
        pdf.set_fill_color(235, 243, 249)
        pdf.set_draw_color(0, 98, 157)
        pdf.rect(x, 37, card_w, 16, "FD")
        pdf.set_xy(x + 2, 39)
        pdf.set_font("Helvetica", "B", 5.8)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(card_w - 4, 3.5, _pdf_text(rotulo), align="C")
        pdf.set_xy(x + 2, 44)
        pdf.set_font("Helvetica", "B", 8.1)
        pdf.set_text_color(0, 98, 157)
        pdf.cell(card_w - 4, 6, _pdf_text(valor), align="C")

    pdf.set_xy(10, 57)
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_text_color(0, 98, 157)
    if qtd_total_conf:
        linha_status = f"CONFERÊNCIA DOCUMENTAL: {qtd_conf}/{qtd_total_conf} ({percentual:.1f}%)"
    else:
        linha_status = "CONFERÊNCIA DOCUMENTAL: PENDENTE"
    pdf.cell(page_width, 5, _pdf_text(linha_status), ln=True)
    pdf.set_x(10)
    pdf.set_font("Helvetica", "", 7)
    pdf.set_text_color(35, 39, 48)
    pdf.multi_cell(page_width, 4, _pdf_text(
        "Detalhamento resumido da FBL3N com os campos essenciais: número do documento SAP, conta do Razão e montante. "
        "O relatório Excel mantém todas as colunas e abas completas da auditoria."
    ))

    # Detalhamento essencial da FBL3N: todas as linhas, somente os três campos-chave.
    fbl_resumida = pd.DataFrame()
    if fbl3n_df is not None and not fbl3n_df.empty:
        fbl_resumida = pd.DataFrame({
            "Documento SAP": fbl3n_df[col_doc].apply(_pdf_text),
            "Conta do Razão": fbl3n_df[col_conta].apply(_pdf_text),
            "Valor (R$)": fbl3n_df[col_valor].apply(lambda v: fmt_celula(col_valor, v)),
        })
    tabela_compacta(
        fbl_resumida,
        "DETALHAMENTO FBL3N - DOCUMENTO, CONTA E VALOR",
        ["Documento SAP", "Conta do Razão", "Valor (R$)"],
        [52.0, 78.0, 60.0],
        subtitulo=f"Todas as {linhas_fbl} linhas da exportação FBL3N, sem omitir registros.",
    )

    # Resumo por adquirente/bandeira: valores, parcelas, quantidade e classificação do crédito.
    resumo_pdf = resumo.copy() if resumo is not None else pd.DataFrame()
    colunas_resumo = ["Adquirente", "Bandeira", "Valor total (R$)", "Parcelas", "Vendas", "STATUS"]
    if resumo_pdf.empty:
        resumo_pdf = pd.DataFrame(columns=colunas_resumo)
    else:
        for col in colunas_resumo:
            if col not in resumo_pdf.columns:
                resumo_pdf[col] = ""
        resumo_pdf = resumo_pdf[colunas_resumo]
    tabela_compacta(
        resumo_pdf,
        "RESUMO POR ADQUIRENTE E BANDEIRA",
        colunas_resumo,
        [34.0, 29.0, 35.0, 21.0, 18.0, 53.0],
        subtitulo="Consolidação dos lançamentos confirmados por adquirente, bandeira e tipo de crédito.",
    )

    # Rodapé executivo adicional: total de linhas e valores da FBL3N.
    if pdf.get_y() + 18 > bottom_limit:
        nova_pagina("FECHAMENTO DO RELATÓRIO")
    pdf.ln(3)
    pdf.set_fill_color(235, 243, 249)
    pdf.set_draw_color(0, 98, 157)
    pdf.rect(10, pdf.get_y(), page_width, 13, "FD")
    y_final = pdf.get_y()
    pdf.set_xy(13, y_final + 2)
    pdf.set_font("Helvetica", "B", 7.2)
    pdf.set_text_color(35, 39, 48)
    pdf.cell(page_width - 6, 4, _pdf_text(
        f"FECHAMENTO FBL3N: {linhas_fbl} linhas | Total informado: {_valor_fmt_brl(valor_fbl_cent / 100)} | "
        f"Documentos SAP com SUCESSO: {sucessos} | Parcelas: {parcelas}"
    ))
    pdf.set_y(y_final + 14)

    return bytes(pdf.output())

def _gerar_excel_fechamento_fb75(
    final_df: pd.DataFrame,
    hist_df: pd.DataFrame,
    fbl3n_df: pd.DataFrame,
    detalhe: pd.DataFrame,
    resumo: pd.DataFrame,
    conferencia: pd.DataFrame,
    usuario_portal: str,
    data_execucao: datetime,
    status_auditoria: str,
    periodo_execucao: str,
) -> bytes:
    base = gerar_excel_sin_fb75(final_df, hist_df)
    base = _enriquecer_excel_auditoria(base, usuario_portal, data_execucao, conferencia, status_auditoria,
                                       data_registro_portal=_agora_sao_paulo(), periodo_execucao=periodo_execucao)
    wb = openpyxl.load_workbook(io.BytesIO(base))
    fill_header = PatternFill("solid", fgColor=COR_AZUL_SIN)
    font_header = Font(name="Trebuchet MS", bold=True, color="FFFFFF")
    thin = Side(style="thin", color=COR_BORDA)

    def escrever_df(nome, df, widths=None):
        if nome in wb.sheetnames:
            del wb[nome]
        ws = wb.create_sheet(nome)
        if df is None or df.empty:
            ws.append(["Sem registros disponíveis."])
            return
        ws.append([str(c) for c in df.columns])
        for cell in ws[1]:
            cell.font = font_header
            cell.fill = fill_header
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = Border(bottom=thin)
        for row in df.itertuples(index=False, name=None):
            vals = []
            for val in row:
                try:
                    if pd.isna(val):
                        vals.append(None)
                        continue
                except Exception:
                    pass
                if hasattr(val, "item"):
                    try:
                        val = val.item()
                    except Exception:
                        pass
                vals.append(val if isinstance(val, (str, int, float, datetime)) or val is None else str(val))
            ws.append(vals)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        ws.row_dimensions[1].height = 30
        for i, col in enumerate(df.columns, start=1):
            if widths and i <= len(widths):
                width = widths[i - 1]
            else:
                sample = [len(str(col))] + [len(str(v)) for v in df[col].head(100).fillna("").tolist()]
                width = min(max(max(sample) + 2, 12), 42)
            ws.column_dimensions[get_column_letter(i)].width = width
            if any(k in _normalizar_coluna(col) for k in ["VALOR", "MONTANTE"]):
                for r in range(2, ws.max_row + 1):
                    ws.cell(r, i).number_format = 'R$ #,##0.00'
        return ws

    escrever_df("Resumo_Adquirente_Bandeira", resumo, [24, 18, 22, 14, 12, 28])
    escrever_df("Detalhamento_FBL3N", fbl3n_df)
    escrever_df("Conferencia_Documentos", conferencia)
    escrever_df("Detalhamento_FB75", detalhe)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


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
    """Fechamento pós-execução: reconstrói a lista pelo XLSM, confere log × FBL3N e gera PDF/XLSX."""
    st.markdown("---")
    st.subheader("Relatório final e atualização do Relatório Semanal Consolidado")
    st.caption(
        "A validação prévia da FB75 não é repetida. O fechamento utiliza o log final do VBScript, "
        "a linha correspondente no Relatório Semanal Consolidado e a exportação FBL3N para conferir "
        "documento, conta e valor exato. Ao final, disponibiliza relatório PDF/Excel e a atualização seletiva do STATUS."
    )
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
            help="Arquivo resultado_fb75_AAAAMMDD_HHMMSS.txt gerado pelo robô ao finalizar a execução.",
        )
        logs = registrar_upload("fb75", "uploader_logs_fb75_sin", log_widget, aceitar_multiplos=True) or []
    with col_fbl3n:
        st.markdown("**2. Exportação SAP FBL3N**")
        fbl3n_widget = st.file_uploader(
            "Exportação FBL3N (.xlsx ou .csv)", type=["xlsx", "csv"],
            key="fb75_fbl3n_export_upload",
            help="Exportação SAP com todos os documentos e contas Razão das bandeiras executadas, contendo número do documento, conta e montante.",
        )
        fbl3n_file = registrar_upload("fb75", "fb75_fbl3n_export_upload", fbl3n_widget)
    with col_print:
        st.markdown("**3. Evidência visual da FBL3N**")
        print_widget = st.file_uploader(
            "Capturas de tela do SAP (.png ou .jpg)", type=["png", "jpg", "jpeg"],
            accept_multiple_files=True, key="fb75_print_fbl3n_upload",
            help="Anexe a(s) tela(s) da FBL3N após concluir o robô. Inclua todas as telas necessárias para evidenciar as bandeiras/contas.",
        )
        print_files = registrar_upload("fb75", "fb75_print_fbl3n_upload", print_widget, aceitar_multiplos=True) or []

    for idx_print, print_file in enumerate(print_files, start=1):
        try:
            st.image(print_file.getvalue(), caption=f"Evidência FBL3N {idx_print} — {user_now}", use_container_width=True)
        except Exception:
            pass

    if not logs:
        st.info("Após concluir o robô SAP, carregue o arquivo resultado_fb75_*.txt para iniciar o fechamento.")
        return

    lista_logs = [(arq.name, arq.getvalue()) for arq in logs]
    try:
        final_df, hist_df = consolidar_logs_fb75(lista_logs)
    except Exception as exc:
        st.error(f"Não foi possível ler o log do robô: {exc}")
        return
    if final_df.empty:
        st.warning("O arquivo de log não contém registros de execução.")
        return

    data_execucao = _data_hora_execucao_logs(logs) or agora
    xlsm_mapa_ok = bool(arquivo_xlsm_bytes)
    try:
        esperados, metadados_xlsm = _montar_expected_lancamentos_xlsm(final_df, arquivo_xlsm_bytes, mapa_contas)
    except Exception as exc:
        esperados, metadados_xlsm = [], {}
        st.error(f"Não foi possível recuperar os dados de identificação do XLSM: {exc}")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Vendas no log", f"{len(final_df)}")
    c2.metric("SUCESSO", f"{int((final_df['Status'].astype(str).str.upper() == 'SUCESSO').sum())}")
    c3.metric("Erros / bloqueios", f"{int((final_df['Status'].astype(str).str.upper() != 'SUCESSO').sum())}")
    c4.metric("Valor no log", _valor_fmt_brl(final_df.loc[final_df["Status"].astype(str).str.upper() == "SUCESSO", "Valor_Num"].sum()))
    st.dataframe(final_df.drop(columns=[c for c in ["Execucao_Lote", "Arquivo_Origem", "Origem_Consolidacao"] if c in final_df.columns]),
                 use_container_width=True, hide_index=True)

    fbl3n_df = None
    conferencia = pd.DataFrame()
    col_doc = col_conta = col_valor = None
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

        if not xlsm_mapa_ok:
            st.warning("O XLSM consolidado não está disponível nesta etapa. O relatório poderá ser exportado, mas não será possível atualizar STATUS com segurança.")
        elif not esperados:
            st.warning("Não foi possível reconstruir as linhas lançadas a partir do log e da coluna SAP do XLSM.")
        else:
            conferencia = _comparar_execucao_fbl3n(final_df, esperados, fbl3n_df, col_doc, col_conta, col_valor)
            if not conferencia.empty:
                qtd_ok = int((conferencia["Conferido"] == "SIM").sum())
                qtd_total = len(conferencia)
                pct = (qtd_ok / qtd_total * 100.0) if qtd_total else 0.0
                st.markdown("### Correspondência documental com a FBL3N")
                k1, k2, k3 = st.columns(3)
                k1.metric("Documentos conferidos", f"{qtd_ok} / {qtd_total}")
                k2.metric("Divergências", f"{qtd_total - qtd_ok}")
                k3.metric("Aderência", f"{pct:.1f}%")
                st.dataframe(conferencia, use_container_width=True, hide_index=True)
                if qtd_ok == qtd_total:
                    st.success("Todos os documentos do log foram localizados na FBL3N com conta e valor idênticos. A validação prévia da FB75 não precisou ser repetida.")
                else:
                    st.error("Existem documentos ausentes ou divergências na FBL3N. O XLSM permanecerá intacto.")
    elif fbl3n_file:
        st.warning("A exportação FBL3N não contém linhas legíveis.")
    else:
        st.info("Carregue a exportação FBL3N para confrontar número do documento, conta do Razão e valor.")

    logs_todos_sucesso = bool(len(final_df)) and bool((final_df["Status"].astype(str).str.upper() == "SUCESSO").all())
    docs_presentes = bool((final_df["Numero_Documento_SAP"].astype(str).str.strip() != "").all())
    conferencia_100 = bool(not conferencia.empty and len(conferencia) == len(final_df) and (conferencia["Conferido"] == "SIM").all())
    captura_ok = bool(print_files)
    auditoria_documental_100 = bool(logs_todos_sucesso and docs_presentes and conferencia_100)
    auditoria_100 = bool(auditoria_documental_100 and xlsm_mapa_ok)
    if auditoria_documental_100 and not captura_ok:
        st.info("Log e FBL3N conferem 100%. A captura de tela é evidência complementar e pode ser anexada, mas não bloqueia o relatório nem a atualização seletiva do XLSM.")
    elif not auditoria_documental_100:
        st.warning("A auditoria documental ainda não atingiu 100%. O PDF/XLSX poderá ser emitido com o status real da conferência, mas o XLSM não será atualizado.")

    detalhe, resumo = _montar_detalhamento_fechamento(final_df, esperados, conferencia)
    # O relatório final reproduz a exportação FBL3N completa, sem eliminar linhas extras.
    # A conferência documento a documento permanece na aba/tabela "Conferencia_Documentos".
    fbl3n_relatorio = fbl3n_df.copy() if fbl3n_df is not None else pd.DataFrame()

    if fbl3n_df is not None and not fbl3n_df.empty and col_doc and col_conta and col_valor:
        status_auditoria = "100% CONFERIDA" if auditoria_100 else ("100% DOCUMENTAL - EVIDÊNCIA VISUAL PENDENTE" if auditoria_documental_100 else "PENDENTE — NÃO ATUALIZAR XLSM")
        xlsx_bytes = _gerar_excel_fechamento_fb75(
            final_df, hist_df, fbl3n_relatorio, detalhe, resumo, conferencia,
            user_now, data_execucao, status_auditoria, periodo_execucao,
        )
        pdf_bytes = _gerar_pdf_fechamento_fb75(
            final_df, fbl3n_relatorio, resumo, user_now, data_execucao, periodo_execucao,
            conferencia, col_doc, col_conta, col_valor,
        )
        stamp = data_execucao.strftime("%Y%m%d_%H%M%S")
        nome_xlsx = f"Relatorio_FB75_FBL3N_{usuario_nome}_{stamp}.xlsx"
        nome_pdf = f"Relatorio_FB75_FBL3N_{usuario_nome}_{stamp}.pdf"
        st.markdown("### Relatório final dos lançamentos")
        st.caption(f"Usuário do Portal: **{user_now}** • Execução: **{data_execucao:%d/%m/%Y %H:%M:%S}** • Documentos: **{len(final_df)}** • Linhas FBL3N: **{len(fbl3n_relatorio)}**.")
        bpdf, bxlsx = st.columns(2)
        with bpdf:
            st.download_button("📄 Baixar relatório PDF — padrão S.I.N.", data=pdf_bytes, file_name=nome_pdf,
                               mime="application/pdf", key=f"fb75_relatorio_pdf_{stamp}", use_container_width=True)
        with bxlsx:
            st.download_button("📊 Baixar relatório Excel (.xlsx)", data=xlsx_bytes, file_name=nome_xlsx,
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                               key=f"fb75_relatorio_xlsx_{stamp}", use_container_width=True)
        try:
            salvar_artefato("fb75", f"fb75_relatorio_pdf_{stamp}", nome_pdf, pdf_bytes, "application/pdf")
            salvar_artefato("fb75", f"fb75_relatorio_xlsx_{stamp}", nome_xlsx, xlsx_bytes,
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        except Exception:
            pass

        if auditoria_100 and arquivo_xlsm_bytes:
            st.success("✅ Auditoria documental 100%: log e FBL3N conferidos. A atualização seletiva do XLSM está liberada.")
            assinatura_fechamento = hashlib.sha256(
                arquivo_xlsm_bytes + b"\0" + b"".join(arq.getvalue() for arq in logs) + b"\0" + fbl3n_file.getvalue()
            ).hexdigest()[:16]
            if st.button("🔄 ATUALIZAR STATUS NO RELATÓRIO SEMANAL CONSOLIDADO", key=f"fb75_atualizar_status_{assinatura_fechamento}", type="primary", use_container_width=True):
                try:
                    linhas_confirmadas = sorted({
                        int(x.get("Linha XLSM", 0) or 0)
                        for _, x in conferencia.iterrows()
                        if str(x.get("Conferido", "")).upper() == "SIM"
                        and int(x.get("Linha XLSM", 0) or 0) > 0
                    })
                    xlsm_final, contagem_status = atualizar_status_xlsm_pos_fb75(arquivo_xlsm_bytes, linhas_confirmadas)
                    if contagem_status.get("alteradas", 0) <= 0:
                        st.session_state.pop("fb75_xlsm_atualizado_resultado", None)
                        st.warning("Nenhuma linha com STATUS = Creditar foi atualizada. Confira se o XLSM carregado ainda é a versão anterior à baixa manual.")
                    else:
                        nome_xlsm = f"Relatorio_Semanal_Consolidado_FB75_{usuario_nome}_{stamp}.xlsm"
                        st.session_state["fb75_xlsm_atualizado_resultado"] = {
                            "assinatura": assinatura_fechamento,
                            "nome": nome_xlsm,
                            "bytes": xlsm_final,
                            "contagem": contagem_status,
                        }
                        salvar_artefato("fb75", f"fb75_xlsm_pos_execucao_{stamp}", nome_xlsm, xlsm_final,
                                        "application/vnd.ms-excel.sheet.macroEnabled.12")
                except Exception as exc:
                    st.error(f"Não foi possível atualizar o XLSM: {exc}")

            resultado_xlsm = st.session_state.get("fb75_xlsm_atualizado_resultado", {}) or {}
            if resultado_xlsm.get("assinatura") == assinatura_fechamento and resultado_xlsm.get("bytes"):
                cont = resultado_xlsm.get("contagem", {})
                st.success(
                    f"STATUS atualizado somente nas linhas que estavam como Creditar: "
                    f"{cont.get('credito_manual', 0)} Crédito Manual e "
                    f"{cont.get('credito_internacional', 0)} Crédito Internacional. "
                    f"Baixa Automática preservadas: {cont.get('baixa_automatica_preservadas', 0)}; "
                    f"outros status preservados: {cont.get('outros_status_preservados', 0)}; "
                    f"IDs SAP ausentes preservados: {cont.get('sem_id_sap', 0)}."
                )
                st.download_button("⬇️ BAIXAR RELATÓRIO SEMANAL CONSOLIDADO ATUALIZADO (.XLSM)",
                                   data=resultado_xlsm["bytes"], file_name=resultado_xlsm["nome"],
                                   mime="application/vnd.ms-excel.sheet.macroEnabled.12",
                                   key=f"fb75_download_xlsm_atualizado_{assinatura_fechamento}",
                                   use_container_width=True)
                # A atualização do XLSM só chega aqui após auditoria documental 100%
                # (log de sucesso + conferência exata dos documentos/contas/valores na FBL3N).
                try:
                    datas_periodo = re.findall(r"(\d{2}/\d{2}/\d{4})", str(periodo_execucao or ""))
                    if len(datas_periodo) >= 2:
                        data_inicio_hist = datetime.strptime(datas_periodo[0], "%d/%m/%Y").date()
                        data_fim_hist = datetime.strptime(datas_periodo[1], "%d/%m/%Y").date()
                        from historico_central import sincronizar_snapshot_xlsm, registrar_evento_etapa
                        token_auditoria = assinatura_fechamento
                        sincronizar_snapshot_xlsm(
                            xlsm_bytes=resultado_xlsm["bytes"], data_inicio=data_inicio_hist, data_fim=data_fim_hist,
                            run_token=token_auditoria, usuario=user_now, nome_arquivo=resultado_xlsm["nome"],
                            etapa="fb75_auditoria", evento="snapshot_pos_fb75_auditoria",
                        )
                        registrar_evento_etapa(
                            etapa="fb75_auditoria", evento="baixa_manual_confirmada",
                            status="baixa_manual_confirmada", data_inicio=data_inicio_hist, data_fim=data_fim_hist,
                            run_token=token_auditoria, usuario=user_now, arquivo_nome=resultado_xlsm["nome"],
                            detalhe="Créditos manuais atualizados somente após log de sucesso e conferência exata na FBL3N.",
                            dados={"credito_manual": int(cont.get("credito_manual", 0) or 0),
                                   "credito_internacional": int(cont.get("credito_internacional", 0) or 0),
                                   "baixa_automatica_preservadas": int(cont.get("baixa_automatica_preservadas", 0) or 0),
                                   "alteradas": int(cont.get("alteradas", 0) or 0)},
                        )
                except Exception as exc_historico:
                    st.caption(f"Histórico central da auditoria FB75 não atualizado: {exc_historico}")
        else:
            st.warning("A atualização do XLSM está bloqueada até que todos os documentos tenham SUCESSO e correspondência exata na FBL3N.")

        st.info(
            "PDF e Excel ficam disponíveis para download e são registrados no repositório de recuperação do portal (Supabase, quando configurado). "
            "O link do SharePoint abre a pasta corporativa; o envio direto exige integração autenticada Microsoft Graph, ainda não configurada neste projeto."
        )
        from instrucoes_uso import SHAREPOINT_MANUAIS_EQUALS_URL
        st.link_button("📂 Abrir pasta de manuais/evidências no SharePoint", url=SHAREPOINT_MANUAIS_EQUALS_URL,
                       help="Abra a pasta corporativa para armazenar os relatórios e as evidências FBL3N.", use_container_width=True)
    else:
        st.info("Para gerar os relatórios PDF/XLSX, disponibilize a exportação FBL3N e o mapeamento de documento, conta e valor.")

