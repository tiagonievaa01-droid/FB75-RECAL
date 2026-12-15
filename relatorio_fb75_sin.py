import io
import re
from datetime import datetime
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


def gerar_pdf_sin_fb75(final_df: pd.DataFrame) -> bytes:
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
    pdf.cell(0, 5, f"Departamento Financeiro - Contas a Receber  |  Consolidacao Gerada em {datetime.now().strftime('%d/%m/%Y %H:%M')}", ln=True)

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


def renderizar_central_relatorios_fb75():
    st.markdown("---")
    st.subheader("Relatórios Consolidados Padrão S.I.N. (.xlsx e .pdf)")
    st.caption("Carregue um ou mais logs gerados pelo robô (`resultado_fb75_*.txt`) para consolidar automaticamente sem duplicidades.")

    from recuperacao_execucao import registrar_upload
    arquivos_widget = st.file_uploader(
        "Selecione os relatórios de execução do robô (.txt)",
        type=["txt"],
        accept_multiple_files=True,
        key="uploader_logs_fb75_sin",
    )
    arquivos = registrar_upload(
        "fb75", "uploader_logs_fb75_sin", arquivos_widget,
        aceitar_multiplos=True,
    )

    if arquivos:
        lista_logs = [(arq.name, arq.getvalue()) for arq in arquivos]
        final_df, hist_df = consolidar_logs_fb75(lista_logs)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Lançamentos Únicos", f"{len(final_df)}")
        c2.metric("Contabilizados (Sucesso)", f"{int((final_df['Status'] == 'SUCESSO').sum())}")
        c3.metric("Valor Consolidado", f"R$ {final_df['Valor_Num'].sum():,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
        c4.metric("Total Parcelas SAP", f"{int(final_df['Parcelas_Num'].sum())}")

        xlsx_bytes = gerar_excel_sin_fb75(final_df, hist_df)
        pdf_bytes = gerar_pdf_sin_fb75(final_df)
        stamp = datetime.now().strftime("%Y%m%d_%H%M")

        col_d1, col_d2 = st.columns(2)
        with col_d1:
            st.download_button(
                label="Baixar Relatório Consolidado (.xlsx Padrão S.I.N.)",
                data=xlsx_bytes,
                file_name=f"Relatorio_FB75_SIN_{stamp}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
        with col_d2:
            st.download_button(
                label="Baixar Relatório Consolidado (.pdf Padrão S.I.N.)",
                data=pdf_bytes,
                file_name=f"Relatorio_FB75_SIN_{stamp}.pdf",
                mime="application/pdf",
                use_container_width=True,
            )