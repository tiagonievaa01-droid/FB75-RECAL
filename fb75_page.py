import base64
import hashlib
import io
import os
import re
import unicodedata
from datetime import datetime, date
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
from instrucoes_uso import renderizar_botao_instrucoes
from tratamento_divergencias import (
    renderizar_resumo_operacional, renderizar_painel_tratamento, obter_correcoes, obter_campos_correcao, consumir_reprocessamento,
)
from fluxo_sequencial import exigir_etapa, registrar_etapa, gerar_token_execucao, invalidar_fluxo_desde
from historico_relatorio_semanal import periodo_semanal_mes
from recuperacao_execucao import (
    registrar_upload, iniciar_etapa, salvar_artefato, renderizar_aviso_recuperacao,
    recuperar_upload_artefato, recuperar_artefato, contexto_execucao, salvar_contexto_execucao, limpar_upload_persistido, estado_recuperacao,
)

# No topo do fb75_page.py (junto aos imports):
from relatorio_fb75_sin import renderizar_central_relatorios_fb75
from historico_fb75 import consultar_historico_fb75, registrar_historico_fb75, renderizar_historico_fb75

from auth_supabase import renderizar_controle_usuario_sidebar, verificar_autenticacao

try:
    st.set_page_config(
        page_title="S.I.N. Implant System | Lançamento SAP (FB75)",
        page_icon="favicon_sin.png",
        layout="wide",
    )
except Exception:
    pass

from tema_sin import (
    aplicar_tema_sin,
    renderizar_cabecalho_sin,
    renderizar_logo_sidebar,
    renderizar_rodape_sin,
)

aplicar_tema_sin()
if not verificar_autenticacao():
    aplicar_tema_sin()
    st.stop()
exigir_etapa("fb75")
aplicar_tema_sin()

renderizar_cabecalho_sin(
    titulo="Lançamento SAP (FB75)",
    subtitulo="Lançamento do crédito no cadastro do cliente SAP, com a contrapartida de débito na conta do Razão (FBL3N), por bandeira e previsão de pagamento.",
    badge="S.I.N. Implant System • Contas a Receber",
)
renderizar_aviso_recuperacao()
renderizar_botao_instrucoes("fb75")
renderizar_resumo_operacional(
    "O Relatório Semanal Consolidado aprovado na Validação de Baixa Automática e o Arquivo Equals Consolidado são recuperados automaticamente. Selecione o período de vendas, confira o cruzamento e trate todas as divergências. O robô VBScript só é liberado quando 100% dos registros do período estiverem conciliados, sem diferença de nenhum centavo."
)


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
    if "MASTER" in b or "MAESTRO" in b:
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


def valor_em_centavos(valor) -> int:
    """Converte valor monetário para centavos inteiros, sem tolerância de arredondamento no batimento."""
    if valor is None:
        return 0
    try:
        if pd.isna(valor):
            return 0
    except Exception:
        pass
    if isinstance(valor, (int, float, Decimal)):
        texto = str(valor).strip()
    else:
        texto = str(valor).strip().replace("R$", "").replace("\u00a0", "").replace(" ", "")
    if not texto:
        return 0
    texto = texto.replace("R$", "").replace("\u00a0", "").replace(" ", "")
    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        dec = Decimal(texto)
        return int((dec * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except Exception:
        return 0


def _agora_sao_paulo() -> datetime:
    try:
        return datetime.now(ZoneInfo("America/Sao_Paulo"))
    except Exception:
        return datetime.now()


def _parse_data_periodo(valor):
    if valor is None or str(valor).strip() == "":
        return None
    try:
        return datetime.strptime(str(valor).strip(), "%d/%m/%Y").date()
    except Exception:
        try:
            return pd.to_datetime(valor, dayfirst=True, errors="coerce").date()
        except Exception:
            return None


def _indice_coluna_automatico(colunas: list[str], candidatos: list[str]):
    norm_cols = [normalizar_chave_coluna(c) for c in colunas]
    for candidato in candidatos:
        alvo = normalizar_chave_coluna(candidato)
        if alvo in norm_cols:
            return norm_cols.index(alvo)
    for candidato in candidatos:
        alvo = normalizar_chave_coluna(candidato)
        for idx, coluna in enumerate(norm_cols):
            if alvo and alvo in coluna:
                return idx
    return None


def _periodo_padrao_fb75(arquivo_xlsm) -> tuple[date, date]:
    """Sugere a semana identificada no STATUS=Creditar do XLSM; usa FBL5N como fallback."""
    try:
        df_ref = carregar_aba_com_cabecalho(arquivo_xlsm, "Dados_Adquirentes")
        col_data = encontrar_coluna_xlsm(list(df_ref.columns), ["TRANSACAO", "DATA DA VENDA", "DATA VENDA"])
        col_status = encontrar_coluna_xlsm(list(df_ref.columns), ["STATUS"])
        col_semana = encontrar_coluna_xlsm(list(df_ref.columns), ["SEMANAS", "SEMANA"])
        df_semana = df_ref.copy()
        if col_status:
            apenas_creditar = df_semana[col_status].apply(normalizar_chave_coluna).eq("CREDITAR")
            if apenas_creditar.any():
                df_semana = df_semana.loc[apenas_creditar]
        if col_data:
            datas = pd.to_datetime(df_semana[col_data], dayfirst=True, errors="coerce").dropna()
            if not datas.empty:
                data_ref = datas.max().date()
                # SEMANAS é a marca de origem do relatório. A função central do projeto
                # expande a data para a semana de segunda a domingo correspondente.
                return periodo_semanal_mes(data_ref)[:2]
    except Exception:
        pass

    resultado_baixa = st.session_state.get("validacao_baixa_auto_ultimo_resultado", {}) or {}
    inicio = _parse_data_periodo(resultado_baixa.get("data_ini"))
    fim = _parse_data_periodo(resultado_baixa.get("data_fim"))
    if inicio and fim and inicio <= fim:
        return inicio, fim

    hoje = _agora_sao_paulo().date()
    return periodo_semanal_mes(hoje)[:2]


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


def calcular_cobertura_semanal_fb75(
    df_periodo: pd.DataFrame,
    df_ok: pd.DataFrame,
    df_div: pd.DataFrame,
    data_inicio: date,
    data_fim: date,
    apenas_confirmadas: bool = True,
) -> dict:
    """Soma vendas já baixadas/creditadas e a fila Creditar validada na FB75.

    A cobertura é semanal, não apenas da fila residual Creditar. Status vazios
    ou desconhecidos não são tratados como concluídos e impedem 100%.
    """
    if df_periodo is None or df_periodo.empty:
        return {
            "total_vendas": 0, "tratadas_antes_fb75": 0, "creditar_elegiveis": 0,
            "novas_conciliadas_fb75": 0, "divergencias_fb75": 0,
            "nao_classificadas": 0, "vendas_cobertas": 0,
            "valor_total_centavos": 0, "valor_coberto_centavos": 0,
            "cobertura_percentual": 0.0, "cobertura_valor_percentual": 0.0,
            "concluida": False,
        }

    col_status = next((c for c in df_periodo.columns if normalizar_chave_coluna(c) == "STATUS"), None)
    col_data = next((c for c in df_periodo.columns if normalizar_chave_coluna(c) in {"TRANSACAO", "DATA DA VENDA", "DATA VENDA"}), None)
    col_valor = next((c for c in df_periodo.columns if normalizar_chave_coluna(c) in {"VALOR", "VALOR BRUTO", "VALOR DA VENDA"}), None)
    col_status_trans = next((c for c in df_periodo.columns if normalizar_chave_coluna(c) == "STATUS TRANSACAO"), None)
    if not col_status or not col_data or not col_valor:
        return {
            "total_vendas": 0, "tratadas_antes_fb75": 0, "creditar_elegiveis": 0,
            "novas_conciliadas_fb75": 0, "divergencias_fb75": len(df_div) if df_div is not None else 0,
            "nao_classificadas": len(df_periodo), "vendas_cobertas": 0,
            "valor_total_centavos": 0, "valor_coberto_centavos": 0,
            "cobertura_percentual": 0.0, "cobertura_valor_percentual": 0.0,
            "concluida": False,
        }

    status_tratados = {"BAIXAAUTOMATICA", "CREDITOMANUAL", "CREDITOINTERNACIONAL"}
    status_excluidos = {"CANCELADA", "CANCELADO", "ESTORNO", "ESTORNOPARCIAL", "ESTORNOTOTAL"}
    qtd_tratadas = 0
    qtd_creditar = 0
    qtd_nao_classificadas = 0
    valor_tratado = 0
    valor_creditar = 0
    valor_nao_classificado = 0

    for _, row in df_periodo.iterrows():
        status = re.sub(r"[^A-Z0-9]", "", normalizar_chave_coluna(row.get(col_status, "")))
        status_trans = normalizar_chave_coluna(row.get(col_status_trans, "")) if col_status_trans else ""
        if apenas_confirmadas and col_status_trans and status_trans != "CONFIRMADA":
            continue
        if status in status_excluidos:
            continue

        data_venda = converter_data_segura(row.get(col_data))
        data_valida = pd.notna(data_venda) and data_inicio <= data_venda.date() <= data_fim
        valor_centavos = valor_em_centavos(row.get(col_valor))

        # Nenhuma venda sem data confiável dentro da semana pode entrar como
        # tratada ou como elegível. Ela permanece no denominador e bloqueia 100%.
        if not data_valida:
            qtd_nao_classificadas += 1
            valor_nao_classificado += valor_centavos
        elif status in status_tratados:
            qtd_tratadas += 1
            valor_tratado += valor_centavos
        elif status == "CREDITAR":
            qtd_creditar += 1
            valor_creditar += valor_centavos
        else:
            # STATUS em branco/desconhecido nunca pode desaparecer do denominador.
            qtd_nao_classificadas += 1
            valor_nao_classificado += valor_centavos

    novas_conciliadas = len(df_ok) if df_ok is not None else 0
    divergencias = len(df_div) if df_div is not None else 0
    avaliadas_creditar = novas_conciliadas + divergencias
    creditars_nao_avaliadas = max(0, qtd_creditar - avaliadas_creditar)
    pendentes = qtd_nao_classificadas + divergencias + creditars_nao_avaliadas

    valor_ok = 0
    if df_ok is not None and not df_ok.empty and "valor_total_num" in df_ok.columns:
        valor_ok = sum(valor_em_centavos(v) for v in df_ok["valor_total_num"].tolist())

    total_vendas = qtd_tratadas + qtd_creditar + qtd_nao_classificadas
    vendas_cobertas = qtd_tratadas + novas_conciliadas
    valor_total = valor_tratado + valor_creditar + valor_nao_classificado
    valor_coberto = valor_tratado + valor_ok
    cobertura = (100.0 * vendas_cobertas / total_vendas) if total_vendas else 0.0
    cobertura_valor = (100.0 * valor_coberto / valor_total) if valor_total else 0.0
    concluida = bool(
        total_vendas > 0
        and pendentes == 0
        and avaliadas_creditar == qtd_creditar
        and divergencias == 0
        and novas_conciliadas == qtd_creditar
        and vendas_cobertas == total_vendas
        and valor_coberto == valor_total
    )

    return {
        "total_vendas": total_vendas,
        "tratadas_antes_fb75": qtd_tratadas,
        "creditar_elegiveis": qtd_creditar,
        "novas_conciliadas_fb75": novas_conciliadas,
        "divergencias_fb75": divergencias,
        "nao_classificadas": qtd_nao_classificadas,
        "vendas_cobertas": vendas_cobertas,
        "valor_total_centavos": valor_total,
        "valor_coberto_centavos": valor_coberto,
        "cobertura_percentual": round(cobertura, 4),
        "cobertura_valor_percentual": round(cobertura_valor, 4),
        "concluida": concluida,
    }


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


def _ler_csv_equals_preservando_formato(arquivo_bytes: bytes):
    """Replica a leitura da página Equals: codificação, separador e valores como texto."""
    encoding = "utf-8-sig"
    separador = ";"
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
        try:
            amostra = arquivo_bytes[:8192].decode(enc)
            primeira = next((linha for linha in amostra.splitlines() if linha.strip()), "")
            encoding = enc
            separador = ";" if primeira.count(";") >= primeira.count(",") else ","
            break
        except Exception:
            continue

    try:
        df = pd.read_csv(
            io.BytesIO(arquivo_bytes), sep=separador, dtype=str,
            keep_default_na=False, encoding=encoding,
        )
    except Exception:
        df = None
        for enc_alt in ("utf-8-sig", "cp1252", "latin1"):
            try:
                df = pd.read_csv(
                    io.BytesIO(arquivo_bytes), sep=None, engine="python",
                    dtype=str, keep_default_na=False, encoding=enc_alt,
                )
                encoding, separador = enc_alt, ";"
                break
            except Exception:
                continue
        if df is None:
            raise ValueError("Não foi possível ler um dos CSVs diários Equals recuperados.")
    if df.empty and len(df.columns) == 0:
        raise ValueError("Um dos CSVs diários Equals não possui cabeçalho legível.")
    return df, encoding, separador


def _recompilar_equals_dos_uploads_salvos(arquivos_equals: list) -> tuple[str, bytes]:
    """Reconstrói o CSV compilado com as mesmas regras da Validação Equals."""
    partes = []
    colunas_referencia = None
    encoding_saida = "utf-8-sig"
    separador_saida = ";"
    for arquivo in arquivos_equals:
        conteudo = arquivo.getvalue()
        df_parte, encoding, separador = _ler_csv_equals_preservando_formato(conteudo)
        if df_parte.empty:
            raise ValueError(f"O arquivo {getattr(arquivo, 'name', 'CSV Equals')} está vazio ou ilegível.")
        if colunas_referencia is None:
            colunas_referencia = list(df_parte.columns)
            encoding_saida, separador_saida = encoding, separador
        elif list(df_parte.columns) != colunas_referencia:
            if set(df_parte.columns) == set(colunas_referencia):
                df_parte = df_parte[colunas_referencia]
            else:
                raise ValueError(
                    f"O arquivo {getattr(arquivo, 'name', 'CSV Equals')} possui cabeçalhos diferentes dos demais."
                )
        partes.append(df_parte)

    if not partes:
        raise ValueError("Nenhum CSV diário Equals foi localizado para recompilar.")
    df_compilado = pd.concat(partes, ignore_index=True)
    bytes_compilados = df_compilado.to_csv(
        index=False, sep=separador_saida, lineterminator="\r\n",
    ).encode(encoding_saida, errors="replace")
    agora = _agora_sao_paulo()
    return f"Equals_Consolidado_recuperado_{agora:%Y%m%d_%H%M%S}.csv", bytes_compilados


def _arquivo_em_memoria(nome: str, conteudo: bytes, mime: str):
    """Cria um objeto BytesIO compatível com UploadedFile do Streamlit."""
    return type("ArquivoMemoria", (), {
        "name": nome, "type": mime, "size": len(conteudo),
        "getvalue": lambda self, b=conteudo: b,
    })()


def _recuperar_equals_consolidado_automatico():
    """Busca o CSV compilado e, como fallback, recompõe os CSVs Equals salvos por semana."""
    resultado_equals = st.session_state.get("mb_ultimo_resultado", {}) or {}
    bytes_equals = resultado_equals.get("csv_compilado_bytes")
    if bytes_equals:
        return _arquivo_em_memoria("Equals_Consolidado.csv", bytes_equals, "text/csv"), "resultado da Validação Equals nesta sessão"

    try:
        artefato = recuperar_artefato("equals_csv_compilado")
        if artefato:
            nome, conteudo = artefato
            return _arquivo_em_memoria(nome, conteudo, "text/csv"), "artefato compilado da Validação Equals"
    except Exception:
        pass

    # A Equals persiste os CSVs diários com chave versionada por semana e geração.
    contexto = contexto_execucao() or {}
    montagem = st.session_state.get("montagem_dados_ultimo_resultado", {}) or {}
    referencia_montagem = "|".join(
        str(montagem.get(chave) or contexto.get(chave, ""))
        for chave in ("periodo_inicio", "periodo_fim", "semana_ref")
    )
    if not referencia_montagem.strip("|"):
        referencia_montagem = "montagem_sem_referencia"
    hash_semana = hashlib.sha1(referencia_montagem.encode("utf-8", errors="replace")).hexdigest()[:12]
    prefixo = f"mb_equals_files_{hash_semana}_"

    meta = estado_recuperacao() or {}
    arquivos_meta = meta.get("arquivos", {}) if isinstance(meta, dict) else {}
    chaves_semana = [
        chave for chave in arquivos_meta
        if str(chave).startswith(prefixo)
    ] if isinstance(arquivos_meta, dict) else []

    def numero_geracao(chave):
        try:
            return int(str(chave).rsplit("_", 1)[-1])
        except Exception:
            return -1

    chaves_semana.sort(key=numero_geracao, reverse=True)
    for chave_upload in chaves_semana:
        try:
            arquivos_salvos = registrar_upload(
                "validacao_equals", chave_upload, None, aceitar_multiplos=True,
            ) or []
            if not arquivos_salvos:
                continue
            nome, conteudo = _recompilar_equals_dos_uploads_salvos(arquivos_salvos)
            # Regrava o artefato canônico para as próximas etapas o recuperarem diretamente.
            salvar_artefato(
                "validacao_equals", "equals_csv_compilado", nome, conteudo, "text/csv",
            )
            return _arquivo_em_memoria(nome, conteudo, "text/csv"), (
                f"CSV recomposto automaticamente dos {len(arquivos_salvos)} arquivo(s) diários Equals da semana {hash_semana}"
            )
        except Exception as exc:
            st.warning(f"Não foi possível recompilar os CSVs Equals da versão {chave_upload}: {exc}")

    return None, "CSV compilado e arquivos diários Equals não localizados na recuperação desta execução"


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
        "    Dim cellObj, c, colObj, cTitle, cName, cId, canEdit",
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
        '            canEdit = False : cName = "" : cId = ""',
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
        '    If SetCellDirect(tbl, "ACGL_ITEM-SGTXT", rowIdx, valText) Then',
        "        SetTextoItemCell = True",
        "        Exit Function",
        "    End If",
        "    On Error Resume Next",
        "    ' Busca pelo titulo exato da coluna 'Texto' (ignorando 'Texto breve') ou pelo sufixo SGTXT",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Err.Clear",
        "        Set cellObj = tbl.GetCell(rowIdx, c)",
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        '            canEdit = False : cName = "" : cId = "" : cTitle = ""',
        "            canEdit = cellObj.Changeable",
        "            cName = cellObj.Name",
        "            cId = cellObj.Id",
        "            Set colObj = tbl.Columns.ElementAt(c)",
        "            If Not colObj Is Nothing Then cTitle = Trim(colObj.Title)",
        '            If canEdit And InStr(1, cName, "TXJCD", vbTextCompare) = 0 And InStr(1, cName, "VALUT", vbTextCompare) = 0 Then',
        '                If InStr(1, cName, "SGTXT", vbTextCompare) > 0 Or InStr(1, cId, "SGTXT", vbTextCompare) > 0 Or LCase(cTitle) = "texto" Then',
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
        '            cName = cellObj.Name : cTitle = ""',
        "            Set colObj = tbl.Columns.ElementAt(c)",
        "            If Not colObj Is Nothing Then cTitle = Trim(colObj.Title)",
        '            If InStr(1, cName, "VALUT", vbTextCompare) > 0 Or InStr(1, LCase(cTitle), "efetiva") > 0 Then',
        "                colDtEfetiva = c",
        "                Exit For",
        "            End If",
        "        End If",
        "    Next",
        "    If colDtEfetiva >= 0 And (colDtEfetiva + 1) < tbl.Columns.Count Then",
        "        Err.Clear",
        "        Set nextCell = tbl.GetCell(rowIdx, colDtEfetiva + 1)",
        "        If Err.Number = 0 And Not nextCell Is Nothing Then",
        '            nCanEdit = False : nName = ""',
        "            nCanEdit = nextCell.Changeable",
        "            nName = nextCell.Name",
        '            If nCanEdit And InStr(1, nName, "TXJCD", vbTextCompare) = 0 And InStr(1, nName, "VALUT", vbTextCompare) = 0 Then',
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
        "    ' 2. Grade de Itens (SAPLFSKBTABLE): Atribuicao = Previsao Pagto | Pula Dt. efetiva | Texto = Operadora CSV",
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


# --- IDENTIFICAÇÃO DO EXECUTOR E CONTROLES DA PÁGINA ---
usuario_portal = str(st.session_state.get("usuario_logado", "")).strip()
if not usuario_portal:
    usuario_portal = "usuário não identificado"

# A limpeza é isolada da etapa FB75: não remove XLSM/CSV gerados nas etapas anteriores.
contexto_fb75 = contexto_execucao()
if "fb75_manual_mode" not in st.session_state:
    st.session_state["fb75_manual_mode"] = bool(contexto_fb75.get("fb75_manual_mode", False))
if "fb75_upload_generation" not in st.session_state:
    st.session_state["fb75_upload_generation"] = int(contexto_fb75.get("fb75_upload_generation", 0) or 0)
manual_mode = bool(st.session_state.get("fb75_manual_mode", False))
upload_generation = int(st.session_state.get("fb75_upload_generation", 0) or 0)

col_limpar, col_automatico = st.columns([1.5, 2.0])
with col_limpar:
    if st.button("🧹 Limpar tudo desta página", key="fb75_limpar_tudo", use_container_width=True):
        st.session_state["fb75_manual_mode"] = True
        st.session_state["fb75_upload_generation"] = upload_generation + 1
        for chave in (
            "fb75_ultimo_resultado", "fb75_run_token", "fb75_periodo_selecionado",
            "fb75_manual_xlsm_bytes", "fb75_manual_csv_bytes", "fb75_export_fbl3n",
            "fb75_print_fbl3n", "fb75_log_upload_signature", "fb75_evidencia_auditoria",
            "fb75_force_reprocess", "fb75_overrides", "fb75_decisoes",
        ):
            st.session_state.pop(chave, None)
        for chave in list(st.session_state.keys()):
            if str(chave).startswith(("fb75_periodo_", "fb75_map_", "fb75_fbl3n_")):
                st.session_state.pop(chave, None)
        for chave in (
            "fb75_manual_xlsm_file", "fb75_manual_csv_file", "uploader_logs_fb75_sin",
            "fb75_fbl3n_export_upload", "fb75_print_fbl3n_upload",
        ):
            try:
                limpar_upload_persistido(chave)
            except Exception:
                pass
        try:
            salvar_contexto_execucao({"fb75_manual_mode": True, "fb75_upload_generation": upload_generation + 1})
        except Exception:
            pass
        invalidar_fluxo_desde("fb75")
        st.rerun()
with col_automatico:
    if manual_mode and st.button("↩ Reutilizar arquivos automáticos das etapas anteriores", key="fb75_reutilizar_automaticos", use_container_width=True):
        st.session_state["fb75_manual_mode"] = False
        st.session_state["fb75_upload_generation"] = upload_generation + 1
        for chave in ("fb75_ultimo_resultado", "fb75_periodo_selecionado"):
            st.session_state.pop(chave, None)
        try:
            salvar_contexto_execucao({"fb75_manual_mode": False, "fb75_upload_generation": upload_generation + 1})
        except Exception:
            pass
        st.rerun()

# --- BARRA LATERAL ---
with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()
    aplicar_tema_sin()
    st.markdown("---")
    st.markdown("### ⚙️ Parâmetros SAP ECC")
    empresa = st.text_input("Empresa", value="1000", key="fb75_empresa")
    filtro_status = "Creditar"
    st.caption("Status elegível para o robô: **Creditar**. Os demais status do XLSM permanecem fora da execução.")
    apenas_confirmadas = st.checkbox(
        "Exigir STATUS TRANSACAO = Confirmada", value=True, key="fb75_apenas_confirmadas"
    )
    modo_acao = st.radio(
        "Ação após semáforo verde",
        ["Gravar definitivo (Ctrl+S)", "Pré-editar (conferência)"],
        key="fb75_modo_acao",
    )
    st.markdown("---")
    st.caption("S.I.N. Implant System\nAutomação Contas a Receber")

# --- DE-PARA FBL3N ---
with st.expander("🏦 Contas do Razão (FBL3N) por Bandeira", expanded=False):
    df_de_para = st.data_editor(
        pd.DataFrame([
            {"BANDEIRA": "AMEX", "CONTA_RAZAO": "112023"},
            {"BANDEIRA": "VISA", "CONTA_RAZAO": "112025"},
            {"BANDEIRA": "MASTER", "CONTA_RAZAO": "112026"},
            {"BANDEIRA": "ELO", "CONTA_RAZAO": "112028"},
        ]),
        num_rows="dynamic", use_container_width=True, key="fb75_de_para_editor",
    )
mapa_contas = {
    normalizar_bandeira(r["BANDEIRA"]): normalizar_id_cliente(r["CONTA_RAZAO"])
    for _, r in df_de_para.iterrows() if normalizar_bandeira(r["BANDEIRA"])
}

# --- DOIS ARQUIVOS DA EXECUÇÃO ---
widget_key_xlsm = f"fb75_manual_xlsm_{upload_generation}"
widget_key_csv = f"fb75_manual_csv_{upload_generation}"
col_up1, col_up2 = st.columns(2)
with col_up1:
    st.markdown("**1. Relatório Semanal Consolidado**")
    if manual_mode:
        upload_xlsm_widget = st.file_uploader(
            "Upload do Relatório Semanal Consolidado (.xlsm)",
            type=["xlsm", "xlsx"], key=widget_key_xlsm,
            help=("Arquivo XLSM consolidado da semana, com clientes SAP, vendas, autorizações, bandeiras, parcelas e STATUS. "
                  "No fluxo normal, a página recupera automaticamente a versão atualizada e aprovada na Validação de Baixa Automática (FBL5N)."),
        )
    else:
        upload_xlsm_widget = None
        st.caption("XLSM da etapa Montar Dados Adquirentes, atualizado e aprovado na Validação de Baixa Automática (FBL5N).")
        st.info("Arquivo recuperado automaticamente. Para substituir manualmente, clique em ‘Limpar tudo desta página’. ")
with col_up2:
    st.markdown("**2. Arquivo Equals Consolidado**")
    if manual_mode:
        upload_csv_widget = st.file_uploader(
            "Upload do Arquivo Equals Consolidado (.csv)",
            type=["csv"], key=widget_key_csv,
            help=("Arquivo CSV consolidado pela página Validação Equals, que reúne os CSVs diários usados no cruzamento. "
                  "Origem/manual: Z:\\Relatorios_SAP\\Conciliadora\\Venda (em Home Office, conecte a VPN corporativa). "
                  "No fluxo normal, o arquivo Equals_Consolidado é recuperado automaticamente do artefato equals_csv_compilado."),
        )
        st.caption(r"Pasta de origem manual: `Z:\Relatorios_SAP\Conciliadora\Venda` • Home Office: conecte a VPN corporativa.")
    else:
        upload_csv_widget = None
        st.caption("CSV compilado pela página Validação Equals, recuperado automaticamente do artefato equals_csv_compilado.")
        st.caption(r"Origem dos CSVs diários: `Z:\Relatorios_SAP\Conciliadora\Venda` • Home Office: VPN corporativa.")

# Uploads manuais só substituem os artefatos automáticos quando selecionados pelo operador.
if upload_xlsm_widget is not None:
    arquivo_xlsm = registrar_upload("fb75", "fb75_manual_xlsm_file", upload_xlsm_widget)
else:
    arquivo_xlsm = None
if upload_csv_widget is not None:
    arquivo_csv = registrar_upload("fb75", "fb75_manual_csv_file", upload_csv_widget)
else:
    arquivo_csv = None

if not manual_mode:
    if arquivo_xlsm is None:
        resultado_baixa = st.session_state.get("validacao_baixa_auto_ultimo_resultado", {}) or {}
        bytes_liberados = resultado_baixa.get("xlsm_final")
        nome_liberado = "Relatorio_Semanal_Consolidado_Atualizado_FBL5N.xlsm"
        if bytes_liberados:
            arquivo_xlsm = type("ArquivoMemoria", (), {
                "name": nome_liberado, "type": "application/vnd.ms-excel.sheet.macroEnabled.12",
                "size": len(bytes_liberados), "getvalue": lambda self, b=bytes_liberados: b,
            })()
        else:
            try:
                item = recuperar_artefato("baixa_automatica_xlsm")
                if item:
                    nome_liberado, bytes_liberados = item
                    arquivo_xlsm = type("ArquivoMemoria", (), {
                        "name": nome_liberado, "type": "application/vnd.ms-excel.sheet.macroEnabled.12",
                        "size": len(bytes_liberados), "getvalue": lambda self, b=bytes_liberados: b,
                    })()
            except Exception:
                arquivo_xlsm = None
    if arquivo_csv is None:
        try:
            arquivo_csv, origem_csv_equals = _recuperar_equals_consolidado_automatico()
            if arquivo_csv is not None:
                st.success(f"Arquivo Equals Consolidado recuperado: **{arquivo_csv.name}** — {origem_csv_equals}.")
            else:
                st.warning(f"Arquivo Equals Consolidado não localizado automaticamente: {origem_csv_equals}. Use ‘Limpar tudo desta página’ para selecionar o CSV manualmente.")
        except Exception as exc:
            arquivo_csv = None
            st.warning(f"Não foi possível recuperar o Arquivo Equals Consolidado automaticamente: {exc}. Use ‘Limpar tudo desta página’ para selecionar o CSV manualmente.")

if arquivo_xlsm:
    st.success(f"Relatório Semanal Consolidado disponível: **{arquivo_xlsm.name}**" + (" (upload manual)" if upload_xlsm_widget else " (recuperado automaticamente)"))
if arquivo_csv:
    st.success(f"Arquivo Equals Consolidado disponível: **{arquivo_csv.name}**" + (" (upload manual)" if upload_csv_widget else " (recuperado automaticamente)"))

expected_lancamentos_auditoria = []
df_adq_para_auditoria = None
periodo_fb75_auditoria = ""
xlsm_bytes_para_auditoria = arquivo_xlsm.getvalue() if arquivo_xlsm else None

if not arquivo_xlsm or not arquivo_csv:
    faltam = []
    if not arquivo_xlsm:
        faltam.append("Relatório Semanal Consolidado")
    if not arquivo_csv:
        faltam.append("Arquivo Equals Consolidado")
    st.info("Disponibilize os dois arquivos para iniciar: " + " e ".join(faltam) + ".")
else:
    iniciar_etapa("fb75", "Cruzamento do Relatório Semanal Consolidado × Arquivo Equals Consolidado.")
    # O arquivo XLSM deve ser exatamente a versão aprovada na Validação de Baixa Automática.
    xlsm_baixa_liberado = st.session_state.get("validacao_baixa_auto_ultimo_resultado", {}).get("xlsm_final")
    if not manual_mode and not xlsm_baixa_liberado:
        try:
            artefato_baixa = recuperar_artefato("baixa_automatica_xlsm")
            xlsm_baixa_liberado = artefato_baixa[1] if artefato_baixa else None
        except Exception:
            xlsm_baixa_liberado = None
    if not manual_mode and xlsm_baixa_liberado and arquivo_xlsm.getvalue() != xlsm_baixa_liberado:
        registrar_etapa("fb75", False, "O XLSM carregado não corresponde ao arquivo aprovado na Validação de Baixa Automática.",
                        gerar_token_execucao(arquivo_xlsm.getvalue(), arquivo_csv.getvalue()))
        st.error("O Relatório Semanal Consolidado não corresponde ao arquivo aprovado na Validação de Baixa Automática. Use 'Limpar tudo desta página' para selecionar manualmente outro arquivo, se necessário.")
        st.stop()

    consumir_reprocessamento("fb75")
    excel = pd.ExcelFile(io.BytesIO(arquivo_xlsm.getvalue()))
    # Resolve o nome da aba removendo separadores, espaços e variações de acentuação.
    # O XLSM oficial utiliza "Dados_Adquirentes" (com underscore), enquanto algumas
    # versões/rotinas podem apresentar "Dados Adquirentes" (com espaço).
    # A seleção continua fixa nesta única aba; não há escolha manual pelo usuário.
    def _chave_nome_aba(valor) -> str:
        return re.sub(r"[^A-Z0-9]", "", normalizar_chave_coluna(valor))

    aba_selecionada = next(
        (nome for nome in excel.sheet_names if _chave_nome_aba(nome) == "DADOSADQUIRENTES"),
        None,
    )
    if not aba_selecionada:
        st.error("O Relatório Semanal Consolidado não contém a aba obrigatória Dados_Adquirentes.")
        st.stop()
    st.caption("Aba de origem fixa: **Dados_Adquirentes**.")
    df_adq = carregar_aba_com_cabecalho(io.BytesIO(arquivo_xlsm.getvalue()), aba_selecionada)
    df_adq_para_auditoria = df_adq.copy()
    df_csv_raw = carregar_csv_inteligente(io.BytesIO(arquivo_csv.getvalue()))

    colunas_obrigatorias_xlsm = {"STATUS", "SAP", "VALOR", "PEDIDOS", "BANDEIRA", "PARCELAS", "TRANSACAO"}
    faltantes_xlsm = colunas_obrigatorias_xlsm - set(df_adq.columns)
    if faltantes_xlsm:
        st.error(f"A aba '{aba_selecionada}' não contém as colunas esperadas: {', '.join(sorted(faltantes_xlsm))}. Selecione Dados_Adquirentes.")
        st.stop()

    # Calendário de período: reutiliza o mesmo período aprovado na etapa FBL5N.
    data_padrao_ini, data_padrao_fim = _periodo_padrao_fb75(io.BytesIO(arquivo_xlsm.getvalue()))
    assinatura_periodo = gerar_token_execucao(arquivo_xlsm.getvalue(), arquivo_csv.getvalue())[:12]
    chave_periodo = f"fb75_periodo_{assinatura_periodo}"
    st.markdown("### 📅 Período de cruzamento")
    periodo_selecionado = st.date_input(
        "Selecione as datas das vendas que serão validadas e preparadas para o robô SAP",
        value=(data_padrao_ini, data_padrao_fim), format="DD/MM/YYYY", key=chave_periodo,
    )
    if isinstance(periodo_selecionado, (tuple, list)) and len(periodo_selecionado) == 2:
        data_inicial, data_final = periodo_selecionado
    elif isinstance(periodo_selecionado, date):
        data_inicial = data_final = periodo_selecionado
    else:
        data_inicial, data_final = data_padrao_ini, data_padrao_fim
    if data_inicial > data_final:
        st.error("A data inicial não pode ser posterior à data final.")
        st.stop()
    semana_ini = periodo_semanal_mes(data_inicial)
    semana_fim = periodo_semanal_mes(data_final)
    if semana_ini[2] == semana_fim[2] and data_inicial.month == data_final.month:
        rotulo_semana = f"Semana {semana_ini[2]}"
    else:
        rotulo_semana = "Período personalizado"
    periodo_fb75_auditoria = f"{rotulo_semana} — {data_inicial:%d/%m/%Y} a {data_final:%d/%m/%Y}"
    st.caption(f"Período aplicado: **{periodo_fb75_auditoria}**. A data de previsão de pagamento continua sendo usada para a atribuição das parcelas no SAP.")
    try:
        salvar_contexto_execucao({
            "fb75_periodo_inicio": data_inicial.isoformat(),
            "fb75_periodo_fim": data_final.isoformat(),
            "portal_periodo_ativo_inicio": data_inicial.isoformat(),
            "portal_periodo_ativo_fim": data_final.isoformat(),
        })
    except Exception:
        pass

    # Consulta histórica independente da sessão corrente. Ao selecionar uma semana
    # anterior, exibe a validação já salva em modo somente leitura.
    historicos_fb75_periodo = []
    try:
        historicos_fb75_periodo = consultar_historico_fb75(data_inicial, data_final)
        if historicos_fb75_periodo:
            renderizar_historico_fb75(historicos_fb75_periodo)
        periodo_fora_dos_arquivos = (
            data_inicial < data_padrao_ini or data_final > data_padrao_fim
        )
        if not manual_mode and periodo_fora_dos_arquivos:
            if historicos_fb75_periodo:
                st.info("O período selecionado possui validação histórica. Esta consulta é somente leitura e não libera um novo robô. Para reprocessar, use Limpar tudo e carregue os arquivos originais dessa semana.")
            else:
                st.warning("Não há histórico FB75 salvo para este período. Para validar uma semana anterior, clique em Limpar tudo e carregue o XLSM e o CSV Equals originais daquela semana. Os arquivos da semana atual não serão cruzados com datas antigas.")
            st.stop()
    except Exception as exc:
        st.warning(f"Histórico FB75 indisponível nesta implantação: {exc}. A validação atual continua normalmente; execute o SQL de histórico para habilitar consultas de semanas anteriores.")

    cols_xlsm_list = list(df_adq.columns)
    col_xlsm_adquirente = encontrar_coluna_xlsm(cols_xlsm_list, ["ADQUIRENTE"])
    col_xlsm_ref_host2 = encontrar_coluna_xlsm(cols_xlsm_list, ["REF. HOST2", "REF HOST2", "REF.HOST2"])

    # Correções direcionadas pelo painel são reaplicadas antes do novo cruzamento.
    mapa_colunas_fb75 = {
        "Autorização XLSM": "PEDIDOS", "Data da venda XLSM": "TRANSACAO",
        "Valor XLSM": "VALOR", "Bandeira XLSM": "BANDEIRA", "Parcelas XLSM": "PARCELAS",
    }
    if col_xlsm_adquirente:
        mapa_colunas_fb75["Adquirente XLSM"] = col_xlsm_adquirente
    if col_xlsm_ref_host2:
        mapa_colunas_fb75["Comprovante XLSM"] = col_xlsm_ref_host2
    correcoes_fb75 = obter_correcoes("fb75")
    for idx_fb75 in df_adq.index:
        id_fb75 = f"XLSM|{idx_fb75 + 1}"
        for campo_fb75, valor_fb75 in obter_campos_correcao("fb75", id_fb75).items():
            coluna_alvo = mapa_colunas_fb75.get(campo_fb75)
            if coluna_alvo in df_adq.columns and str(valor_fb75).strip():
                df_adq.at[idx_fb75, coluna_alvo] = valor_fb75

    # Mapeamento automático contempla os cabeçalhos do CSV Equals compilado, sem alterar a origem.
    cols_csv = list(df_csv_raw.columns)
    if not cols_csv:
        st.error("O Arquivo Equals Consolidado está vazio ou não possui cabeçalhos legíveis.")
        st.stop()
    candidatos = {
        "data": ["DATA DA VENDA", "DATA VENDA", "DATA TRANSACAO", "DATA DA TRANSACAO", "DATA"],
        "adq": ["ADQUIRENTE", "OPERADORA DO CARTAO", "OPERADORA", "REDE ADQUIRENTE"],
        "auth": ["CODIGO DE AUTORIZACAO", "COD AUTORIZACAO", "NUMERO DE AUTORIZACAO", "AUTORIZACAO", "PEDIDOS"],
        "comp": ["N DO COMPROVANTE DE VENDAS", "NUMERO DO COMPROVANTE DE VENDAS", "COMPROVANTE DE VENDAS", "NSU", "NSU HOST", "NSU/TID", "CV", "COMPROVANTE"],
        "parc": ["PARCELA", "PARCELAS", "QTD PARCELAS", "TOTAL PARCELAS"],
        "produto": ["PRODUTO", "BANDEIRA", "ARRANJO"],
        "valor": ["VALOR BRUTO", "VALOR", "VALOR VENDA", "VALOR DA VENDA", "VALOR TOTAL"],
        "prev": ["PREVISAO DE PAGAMENTO", "PREVISAO PAGAMENTO", "DATA DE PAGAMENTO", "DATA PAGAMENTO", "PREVISAO DE RECEBIMENTO", "DATA PREVISTA DE PAGAMENTO"],
    }
    titulos = {
        "data": "Data da venda", "adq": "Adquirente/operadora", "auth": "Número de autorização",
        "comp": "Comprovante/NSU", "parc": "Parcela", "produto": "Produto/bandeira",
        "valor": "Valor bruto", "prev": "Previsão de pagamento",
    }
    indice_map = {k: _indice_coluna_automatico(cols_csv, v) for k, v in candidatos.items()}
    with st.expander("🔗 Conferência do mapeamento do Arquivo Equals Consolidado", expanded=False):
        colunas_ui = {}
        ordem_campos = ["data", "adq", "auth", "comp", "parc", "produto", "valor", "prev"]
        grade = st.columns(4)
        for i, campo in enumerate(ordem_campos):
            opcoes = ["— Não selecionado —"] + cols_csv
            idx_auto = indice_map[campo]
            idx_ui = (idx_auto + 1) if idx_auto is not None else 0
            with grade[i % 4]:
                colunas_ui[campo] = st.selectbox(
                    titulos[campo], opcoes, index=min(idx_ui, len(opcoes)-1),
                    key=f"fb75_map_{campo}_{assinatura_periodo}",
                )
    colunas_map = {k: v for k, v in colunas_ui.items()}
    campos_obrigatorios_csv = ["data", "adq", "auth", "parc", "produto", "valor", "prev"]
    nao_mapeados = [titulos[k] for k in campos_obrigatorios_csv if colunas_map.get(k) == "— Não selecionado —"]
    if nao_mapeados:
        st.error("O CSV Equals precisa apresentar as colunas necessárias ao lançamento FB75. Mapeie: " + ", ".join(nao_mapeados) + ". A previsão de pagamento é obrigatória para atribuir as parcelas; não será substituída pela data da venda.")
        st.stop()
    col_csv_data_venda = colunas_map["data"]
    col_csv_operadora = colunas_map["adq"]
    col_csv_autorizacao = colunas_map["auth"]
    col_csv_comprovante = None if colunas_map["comp"] == "— Não selecionado —" else colunas_map["comp"]
    col_csv_parcela = colunas_map["parc"]
    col_csv_produto = colunas_map["produto"]
    col_csv_valor_bruto = colunas_map["valor"]
    col_csv_prev_pagto = colunas_map["prev"]

    df_csv_proc = df_csv_raw.copy()
    df_csv_proc["_AUTH_EXATA"] = df_csv_proc[col_csv_autorizacao].apply(normalizar_codigo_chave)
    df_csv_proc["_AUTH_SEM_ZERO"] = df_csv_proc[col_csv_autorizacao].apply(chave_sem_zeros)
    if col_csv_comprovante:
        df_csv_proc["_COMP_INFO"] = df_csv_proc[col_csv_comprovante].apply(interpretar_comprovante_10)
    else:
        df_csv_proc["_COMP_INFO"] = [{"raw":"", "prefixo_10":"", "sig_digits":"", "total_len":0, "is_sci_trunc":False}] * len(df_csv_proc)
    df_csv_proc["_COMP_10"] = df_csv_proc["_COMP_INFO"].apply(lambda d: d["prefixo_10"])
    df_csv_proc["_DT_VENDA"] = df_csv_proc[col_csv_data_venda].apply(converter_data_segura)
    df_csv_proc["_DT_PREV"] = df_csv_proc[col_csv_prev_pagto].apply(converter_data_segura)
    df_csv_proc["_VALOR_CENTAVOS"] = df_csv_proc[col_csv_valor_bruto].apply(valor_em_centavos)
    df_csv_proc["_VALOR_NUM"] = df_csv_proc["_VALOR_CENTAVOS"].apply(lambda v: v / 100.0)
    df_csv_proc["_OPERADORA_NORM"] = df_csv_proc[col_csv_operadora].apply(normalizar_adquirente)
    df_csv_proc["_OPERADORA_RAW"] = df_csv_proc[col_csv_operadora].apply(normalizar_texto)
    df_csv_proc["_PRODUTO_NORM"] = df_csv_proc[col_csv_produto].apply(normalizar_bandeira)
    df_csv_proc["_PRODUTO_RAW"] = df_csv_proc[col_csv_produto].apply(normalizar_texto)

    # Aplica calendário somente à data da venda nos dois arquivos. Previsão de pagamento permanece intacta.
    datas_xlsm = df_adq["TRANSACAO"].apply(converter_data_segura)
    mask_periodo_xlsm = datas_xlsm.apply(lambda d: pd.isna(d) or data_inicial <= d.date() <= data_final)
    qtd_xlsm_fora = int(datas_xlsm.apply(lambda d: pd.notna(d) and not (data_inicial <= d.date() <= data_final)).sum())
    df_adq_periodo = df_adq.loc[mask_periodo_xlsm].copy()
    datas_csv = df_csv_proc["_DT_VENDA"]
    mask_periodo_csv = datas_csv.apply(lambda d: pd.isna(d) or data_inicial <= d.date() <= data_final)
    qtd_csv_fora = int(datas_csv.apply(lambda d: pd.notna(d) and not (data_inicial <= d.date() <= data_final)).sum())
    df_csv_proc = df_csv_proc.loc[mask_periodo_csv].copy()
    st.caption(f"Filtro do período aplicado: {len(df_adq_periodo)} linha(s) XLSM e {len(df_csv_proc)} linha(s) Equals dentro das datas selecionadas. Fora do período: {qtd_xlsm_fora} XLSM e {qtd_csv_fora} Equals.")

    # Elegibilidade pelo STATUS solicitado; demais status nunca entram no robô.
    mask = df_adq_periodo["STATUS"].apply(normalizar_chave_coluna) == normalizar_chave_coluna(filtro_status)
    if apenas_confirmadas and "STATUS TRANSACAO" in df_adq_periodo.columns:
        mask = mask & (df_adq_periodo["STATUS TRANSACAO"].apply(normalizar_chave_coluna) == "CONFIRMADA")
    df_filtrado = df_adq_periodo[mask].copy()

    lote_conciliado = []
    lote_divergente = []
    for idx, row in df_filtrado.iterrows():
        linha_excel = idx + 1
        cliente = normalizar_id_cliente(row["SAP"])
        valor_xlsm_centavos = valor_em_centavos(row["VALOR"])
        valor_xlsm = valor_xlsm_centavos / 100.0
        band_xlsm_raw = normalizar_texto(row["BANDEIRA"])
        band_norm = normalizar_bandeira(band_xlsm_raw)
        qtd_parcelas = max(1, int(normalizar_id_cliente(row["PARCELAS"]) or "1"))
        pedido_raw = normalizar_texto(row["PEDIDOS"])
        auth_exata = normalizar_codigo_chave(row["PEDIDOS"])
        auth_sem_zero = chave_sem_zeros(row["PEDIDOS"])
        info_host2 = (interpretar_comprovante_10(row[col_xlsm_ref_host2]) if col_xlsm_ref_host2 else
                      {"raw":"", "prefixo_10":"", "sig_digits":"", "total_len":0, "is_sci_trunc":False})
        ref_host2_10 = info_host2["prefixo_10"]
        dt_venda_xlsm = converter_data_segura(row["TRANSACAO"])
        data_venda_xlsm_br = dt_venda_xlsm.strftime("%d/%m/%Y") if pd.notna(dt_venda_xlsm) else ""
        adq_xlsm_raw = normalizar_texto(row[col_xlsm_adquirente]) if col_xlsm_adquirente else ""
        adq_xlsm_norm = normalizar_adquirente(adq_xlsm_raw) if col_xlsm_adquirente else ""
        conta_razao = mapa_contas.get(band_norm, "")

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
        if valor_xlsm_centavos <= 0:
            motivos.append("Valor inválido ou zerado no XLSM")
        if grupo_auth.empty:
            motivos.append("Autorização não encontrada no Arquivo Equals Consolidado dentro do período")
            lote_divergente.append({
                "__id": f"XLSM|{linha_excel}", "Linha_Excel": linha_excel,
                "Cliente_SAP": cliente, "Pedido_Autorizacao": pedido_raw,
                "Ref_Host2_XLSM_10": ref_host2_10, "Comprovante_CSV_10": "Não encontrado",
                "Adquirente_XLSM": adq_xlsm_raw, "Operadora_CSV": "Não encontrado",
                "Bandeira_XLSM": band_xlsm_raw, "Produto_CSV": "Não encontrado",
                "Data_Venda_XLSM": data_venda_xlsm_br, "Data_Venda_CSV": "Não encontrado",
                "Valor_XLSM": valor_xlsm, "Valor_Somado_CSV": 0.0,
                "Diferenca_Valor": valor_xlsm, "Parcelas_XLSM": qtd_parcelas,
                "Parcelas_CSV": 0, "Datas_Previsao_CSV": "",
                "Motivo_Divergencia": " | ".join(motivos),
            })
            continue

        grupo_csv = grupo_auth.copy()
        validado_por_auth = False
        if col_xlsm_ref_host2 and ref_host2_10 and col_csv_comprovante:
            mask_comp = grupo_auth["_COMP_INFO"].apply(lambda d: comprovantes_batem(info_host2, d))
            sub_comp = grupo_auth[mask_comp].copy()
            if not sub_comp.empty:
                grupo_csv = sub_comp
            else:
                validado_por_auth = True
        comp_csv_10_str = ", ".join(sorted({c for c in grupo_csv["_COMP_10"] if c}))
        datas_csv_validas = grupo_csv["_DT_VENDA"].dropna()
        datas_csv_unicas = sorted({d.strftime("%d/%m/%Y") for d in datas_csv_validas})
        data_venda_csv_str = ", ".join(datas_csv_unicas) if datas_csv_unicas else "Inválida"
        if pd.isna(dt_venda_xlsm) or datas_csv_validas.empty or grupo_csv["_DT_VENDA"].isna().any():
            motivos.append(f"Data da venda ausente ou inválida (XLSM: {data_venda_xlsm_br} | CSV: {data_venda_csv_str})")
        elif len(datas_csv_unicas) > 1 or datas_csv_validas.iloc[0].date() != dt_venda_xlsm.date():
            motivos.append(f"Data da venda divergente (XLSM: {data_venda_xlsm_br} vs CSV: {data_venda_csv_str})")
        operadoras_csv_norm = sorted({op for op in grupo_csv["_OPERADORA_NORM"] if op})
        operadoras_csv_raw = ", ".join(sorted({op for op in grupo_csv["_OPERADORA_RAW"] if op}))
        if col_xlsm_adquirente and adq_xlsm_norm and (not operadoras_csv_norm or any(op != adq_xlsm_norm for op in operadoras_csv_norm)):
            motivos.append(f"Adquirente divergente (XLSM: {adq_xlsm_raw} vs Equals: {operadoras_csv_raw or 'Vazio'})")
        produtos_csv_norm = sorted({pr for pr in grupo_csv["_PRODUTO_NORM"] if pr})
        produtos_csv_raw = ", ".join(sorted({pr for pr in grupo_csv["_PRODUTO_RAW"] if pr}))
        if band_norm and (not produtos_csv_norm or any(pr != band_norm for pr in produtos_csv_norm)):
            motivos.append(f"Produto/Bandeira divergente (XLSM: {band_xlsm_raw} vs Equals: {produtos_csv_raw or 'Vazio'})")

        soma_csv_centavos = int(grupo_csv["_VALOR_CENTAVOS"].sum())
        diferenca_centavos = valor_xlsm_centavos - soma_csv_centavos
        soma_csv = soma_csv_centavos / 100.0
        diferenca_val = diferenca_centavos / 100.0
        if diferenca_centavos != 0:
            motivos.append(
                f"Valor divergente (XLSM: R$ {formatar_valor_brl(valor_xlsm)} vs Soma Equals: R$ {formatar_valor_brl(soma_csv)}; diferença: R$ {formatar_valor_brl(diferenca_val)})"
            )

        grupo_csv = grupo_csv.sort_values(by=["_DT_PREV"], na_position="last")
        datas_prev_dt = list(grupo_csv["_DT_PREV"])
        datas_prev_br = [d.strftime("%d/%m/%Y") if pd.notna(d) else "" for d in datas_prev_dt]
        if any(not d for d in datas_prev_br):
            motivos.append("Existe parcela sem data de PREVISÃO DE PAGAMENTO válida no CSV Equals")
        total_parc_col_csv = extrair_total_parcelas_csv(grupo_csv[col_csv_parcela])
        if len(grupo_csv) != qtd_parcelas:
            motivos.append(f"Quantidade de parcelas divergente (XLSM: {qtd_parcelas}x vs linhas Equals: {len(grupo_csv)}x)")
        elif total_parc_col_csv is not None and total_parc_col_csv != qtd_parcelas:
            motivos.append(f"Coluna PARCELA do Equals ({total_parc_col_csv}x) diverge de PARCELAS do XLSM ({qtd_parcelas}x)")

        if motivos:
            lote_divergente.append({
                "__id": f"XLSM|{linha_excel}", "Linha_Excel": linha_excel,
                "Cliente_SAP": cliente, "Pedido_Autorizacao": pedido_raw,
                "Ref_Host2_XLSM_10": ref_host2_10, "Comprovante_CSV_10": comp_csv_10_str,
                "Adquirente_XLSM": adq_xlsm_raw, "Operadora_CSV": operadoras_csv_raw,
                "Bandeira_XLSM": band_xlsm_raw, "Produto_CSV": produtos_csv_raw,
                "Data_Venda_XLSM": data_venda_xlsm_br, "Data_Venda_CSV": data_venda_csv_str,
                "Valor_XLSM": valor_xlsm, "Valor_Somado_CSV": soma_csv,
                "Diferenca_Valor": diferenca_val, "Parcelas_XLSM": qtd_parcelas,
                "Parcelas_CSV": len(grupo_csv), "Datas_Previsao_CSV": " | ".join(d for d in datas_prev_br if d),
                "Motivo_Divergencia": " | ".join(motivos),
            })
            continue

        # Não ajusta centavos de parcelas. Os valores originais do CSV precisam somar exatamente o XLSM.
        parcelas_csv_centavos = [int(v) for v in grupo_csv["_VALOR_CENTAVOS"].tolist()]
        if sum(parcelas_csv_centavos) != valor_xlsm_centavos:
            st.error("Falha interna: a soma das parcelas do Equals deixou de corresponder exatamente ao valor do XLSM. O registro foi bloqueado.")
            continue
        parcelas_csv_vals = [v / 100.0 for v in parcelas_csv_centavos]
        operadoras_itens_lista = [op if op else adq_xlsm_norm for op in grupo_csv["_OPERADORA_NORM"].tolist()]
        operadora_exibicao = ", ".join(sorted(set(operadoras_itens_lista)))
        texto_cabecalho = f"CRÉDITO {band_norm}"[:50]
        band_atrib = band_norm.title()
        atribuicoes_parcelas_lista = [f"{band_atrib} {d}"[:18] if d else "" for d in datas_prev_br]
        lote_conciliado.append({
            "Linha_Excel": linha_excel, "empresa": empresa, "cliente_sap": cliente,
            "adquirente": operadora_exibicao, "comprovante_10_chars": ref_host2_10 or comp_csv_10_str,
            "data_venda_dt": dt_venda_xlsm, "data_doc_e_lcto": data_venda_xlsm_br,
            "referencia": pedido_raw, "valor_total": formatar_valor_brl(valor_xlsm),
            "valor_total_num": valor_xlsm, "texto_cabecalho": texto_cabecalho,
            "texto": texto_cabecalho, "conta_razao": conta_razao, "dc": "Débito",
            "qtd_parcelas": qtd_parcelas, "valores_parcelas": resumir_parcelas_brl(parcelas_csv_vals),
            "parcelas_lista": parcelas_csv_vals, "atribuicao_parcelas": " | ".join(atribuicoes_parcelas_lista),
            "atribuicoes_lista": atribuicoes_parcelas_lista, "texto_parcelas_csv": operadora_exibicao,
            "textos_itens_lista": operadoras_itens_lista, "frm_pgto": "8",
            "atrib_detalhe": "CONCILIAÇÃO CAR",
            "Status_Conciliacao": "OK - Validado por Autorização" if validado_por_auth else "OK - Batido",
            "Bandeira": band_norm,
        })

    df_ok = pd.DataFrame(lote_conciliado)
    df_div = pd.DataFrame(lote_divergente)
    cobertura_semana_fb75 = calcular_cobertura_semanal_fb75(
        df_adq_periodo, df_ok, df_div, data_inicial, data_final,
        apenas_confirmadas=apenas_confirmadas,
    )
    fb75_100 = bool(cobertura_semana_fb75.get("concluida"))
    fb75_token = gerar_token_execucao(
        arquivo_xlsm.getvalue(), arquivo_csv.getvalue(), aba_selecionada,
        empresa, filtro_status, apenas_confirmadas, modo_acao, mapa_contas,
        data_inicial.isoformat(), data_final.isoformat(), obter_correcoes("fb75"),
    )
    try:
        token_salvo = st.session_state.get("fb75_historico_ultimo_token")
        if token_salvo != fb75_token:
            registrar_historico_fb75(
                run_token=fb75_token,
                data_inicio=data_inicial,
                data_fim=data_final,
                usuario=usuario_portal,
                df_ok=df_ok,
                df_div=df_div,
            )
            st.session_state["fb75_historico_ultimo_token"] = fb75_token
            st.caption("☁️ Resultado da validação FB75 registrado no histórico do período.")
    except Exception as exc:
        st.warning(f"Não foi possível salvar o histórico FB75 no Supabase: {exc}. A validação atual continua disponível nesta sessão.")
    registrar_etapa(
        "fb75", fb75_100,
        detalhe=(
            f"Semana 100% coberta: {cobertura_semana_fb75['tratadas_antes_fb75']} venda(s) já baixadas/creditadas "
            f"+ {cobertura_semana_fb75['novas_conciliadas_fb75']} nova(s) conciliada(s) na FB75; "
            f"cobertura financeira {cobertura_semana_fb75['cobertura_valor_percentual']:.2f}%."
            if fb75_100 else
            f"Semana pendente: {cobertura_semana_fb75['tratadas_antes_fb75']} venda(s) já tratadas, "
            f"{cobertura_semana_fb75['creditar_elegiveis']} elegível(is) para FB75, "
            f"{cobertura_semana_fb75['divergencias_fb75']} divergência(s) e "
            f"{cobertura_semana_fb75['nao_classificadas']} status não classificado(s)."
        ),
        token=fb75_token,
    )
    try:
        from historico_central import registrar_evento_etapa
        registrar_evento_etapa(
            etapa="fb75", evento="validacao_pre_lancamento_fb75",
            status="validado_para_execucao" if fb75_100 else "com_divergencias",
            data_inicio=data_inicial, data_fim=data_final, run_token=str(fb75_token or ""),
            usuario=str(st.session_state.get("usuario_logado", "")),
            detalhe=(
                "Validação prévia do lote FB75. Este evento não representa comprovação de lançamento SAP. "
                f"Cobertura semanal: {cobertura_semana_fb75['vendas_cobertas']}/{cobertura_semana_fb75['total_vendas']} vendas."
            ),
            dados={
                "vendas_conciliadas": len(df_ok), "divergencias": len(df_div), "fb75_100": bool(fb75_100),
                "total_semana": cobertura_semana_fb75["total_vendas"],
                "tratadas_antes_fb75": cobertura_semana_fb75["tratadas_antes_fb75"],
                "novas_conciliadas_fb75": cobertura_semana_fb75["novas_conciliadas_fb75"],
                "nao_classificadas": cobertura_semana_fb75["nao_classificadas"],
                "cobertura_percentual": cobertura_semana_fb75["cobertura_percentual"],
                "cobertura_valor_percentual": cobertura_semana_fb75["cobertura_valor_percentual"],
            },
        )
    except Exception as exc_historico:
        st.caption(f"Histórico central FB75 não atualizado nesta execução: {exc_historico}")
    if fb75_100:
        st.success("✅ Lançamento SAP (FB75) validado em 100%. O robô VBScript está liberado.")
    else:
        st.warning("🔒 Robô SAP bloqueado. É necessário atingir 100% de correspondência e zero divergências; justificativas não substituem a conciliação real.")

    st.markdown("### Cobertura total da semana")
    st.caption(
        "O percentual considera as vendas já baixadas automaticamente, os créditos manuais/internacionais "
        "e a fila Creditar conciliada nesta execução. Estornos são excluídos; STATUS vazio ou desconhecido não conta como concluído."
    )
    c_sem1, c_sem2, c_sem3, c_sem4 = st.columns(4)
    c_sem1.metric("Vendas consideradas na semana", cobertura_semana_fb75["total_vendas"])
    c_sem2.metric("Já baixadas/creditadas", cobertura_semana_fb75["tratadas_antes_fb75"])
    c_sem3.metric("Novas conciliadas na FB75", cobertura_semana_fb75["novas_conciliadas_fb75"])
    c_sem4.metric("Cobertura semanal", f"{cobertura_semana_fb75['cobertura_percentual']:.2f}%")
    st.caption(
        f"Cobertura financeira: {cobertura_semana_fb75['cobertura_valor_percentual']:.2f}% • "
        f"STATUS não classificados: {cobertura_semana_fb75['nao_classificadas']} • "
        f"Divergências FB75: {cobertura_semana_fb75['divergencias_fb75']}"
    )

    total_avaliados = len(df_ok) + len(df_div)
    if total_avaliados == 0:
        if fb75_100:
            st.success(
                "✅ Semana 100% coberta. Todas as vendas elegíveis já estão como Baixa Automática, "
                "Crédito Manual ou Crédito Internacional. Não há novas vendas Creditar para gerar outro robô FB75."
            )
        else:
            st.info(f"Nenhuma linha com STATUS = '{filtro_status}' foi encontrada no período escolhido ({data_inicial:%d/%m/%Y} a {data_final:%d/%m/%Y}). A semana não será considerada concluída porque existem registros sem classificação ou sem comprovação.")
    else:
        soma_ok = float(df_ok["valor_total_num"].sum()) if not df_ok.empty else 0.0
        total_linhas_sap = int(df_ok["qtd_parcelas"].sum()) if not df_ok.empty else 0
        st.markdown("### Indicadores do lote para lançamento na FB75")
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Vendas aprovadas", f"{len(df_ok)} / {total_avaliados}")
        k2.metric("Divergências", f"{len(df_div)}")
        k3.metric("Valor que será lançado", f"R$ {formatar_valor_brl(soma_ok)}")
        k4.metric("Parcelas no robô", f"{total_linhas_sap}")

        if not df_ok.empty:
            st.markdown("#### Resumo por adquirente, bandeira e conta Razão")
            resumo_lote = (
                df_ok.groupby(["adquirente", "Bandeira", "conta_razao"], dropna=False)
                .agg(
                    Vendas=("Linha_Excel", "count"),
                    Parcelas=("qtd_parcelas", "sum"),
                    Valor_Total=("valor_total_num", "sum"),
                )
                .reset_index()
                .rename(columns={
                    "adquirente": "Adquirente", "Bandeira": "Bandeira",
                    "conta_razao": "Conta Razão (FBL3N)", "Valor_Total": "Valor total (R$)",
                })
            )
            resumo_lote["Valor total (R$)"] = resumo_lote["Valor total (R$)"].map(formatar_valor_brl)
            st.dataframe(resumo_lote, use_container_width=True, hide_index=True)

        if fb75_100:
            itens_validos = [r.to_dict() for _, r in df_ok.iterrows()]
            vbs_bytes = gerar_script_vbs(
                itens_validos, pre_editar=modo_acao.startswith("Pré-editar"),
                usuario_painel=usuario_portal,
            )
            agora_local = _agora_sao_paulo()
            usuario_arquivo = re.sub(r"[^A-Za-z0-9_-]+", "_", usuario_portal.split("@")[0]).strip("_") or "usuario"
            nome_vbs = f"executar_fb75_{usuario_arquivo}_{agora_local:%Y%m%d_%H%M%S}.vbs"
            st.success("✅ Conferência concluída: 100% das vendas conciliadas, sem divergências. O robô SAP está liberado.")
            st.download_button(
                label=f"⬇️ BAIXAR ROBÔ SAP (VBScript) — {len(itens_validos)} vendas / {total_linhas_sap} parcelas",
                data=vbs_bytes, file_name=nome_vbs, mime="application/octet-stream",
                type="primary", key=f"fb75_download_vbs_{fb75_token[:12]}",
                use_container_width=True,
            )
            st.caption(
                f"Executor do portal: **{usuario_portal}** • Período: **{data_inicial:%d/%m/%Y} a {data_final:%d/%m/%Y}**."
                " O arquivo baixado contém somente as vendas e parcelas exibidas no resumo acima."
            )
        else:
            st.error("🔒 DOWNLOAD BLOQUEADO: o robô só será liberado com 100% de correspondência e zero divergências.")
            st.info("Corrija as pendências no painel abaixo e use Reprocessar validação. Justificativas não substituem a conciliação real.")

        aba_aprovados, aba_divergencias = st.tabs([
            f"✅ Conciliados — Prontos para SAP ({len(df_ok)})",
            f"⚠️ Divergências — Bloqueadas ({len(df_div)})",
        ])
        with aba_aprovados:
            if df_ok.empty:
                st.info("Nenhuma venda foi aprovada para o robô SAP.")
            else:
                cols_ocultar = {"data_venda_dt", "parcelas_lista", "atribuicoes_lista", "textos_itens_lista", "valor_total_num", "texto"}
                st.dataframe(df_ok[[c for c in df_ok.columns if c not in cols_ocultar]], use_container_width=True, hide_index=True)
        with aba_divergencias:
            if df_div.empty:
                st.success("Nenhuma divergência encontrada. Todas as vendas do período bateram exatamente.")
            else:
                st.error(f"Foram encontradas {len(df_div)} divergência(s). O robô permanece bloqueado.")
                df_div_pendentes = renderizar_painel_tratamento(
                    df_div, chave_pagina="fb75",
                    campos_corrigiveis=[
                        "Autorização XLSM", "Data da venda XLSM", "Valor XLSM",
                        "Bandeira XLSM", "Parcelas XLSM", "Adquirente XLSM", "Comprovante XLSM",
                    ],
                    colunas_resumo=["Linha_Excel", "Pedido_Autorizacao", "Motivo_Divergencia"],
                )
                df_div_exibir = df_div_pendentes.drop(columns=[c for c in df_div_pendentes.columns if c.startswith("__")], errors="ignore")
                if not df_div_exibir.empty:
                    st.dataframe(df_div_exibir, use_container_width=True, hide_index=True)
                    excel_div_bytes = gerar_excel_divergencias(df_div_exibir)
                    st.download_button(
                        label=f"📊 Exportar divergências ({len(df_div_exibir)})",
                        data=excel_div_bytes,
                        file_name=f"Divergencias_FB75_{_agora_sao_paulo():%Y%m%d_%H%M%S}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                if st.button("🔄 Reprocessar validação com os mesmos arquivos", key="fb75_reprocessar", type="primary"):
                    st.session_state["fb75_force_reprocess"] = True
                    st.rerun()

# A auditoria pós-execução recebe o log do VBScript e a evidência/exportação do Razão.
# A captura automática da tela SAP depende de extensão específica do VBScript/SAP GUI; a página aceita os artefatos gerados localmente.
with st.expander("Auditoria pós-execução SAP — FB75 × FBL3N (usar depois de executar o robô)", expanded=False):
    renderizar_central_relatorios_fb75(
        usuario_portal=usuario_portal,
        expected_lancamentos=expected_lancamentos_auditoria,
        arquivo_xlsm_bytes=xlsm_bytes_para_auditoria,
        mapa_contas=mapa_contas,
        periodo_execucao=periodo_fb75_auditoria,
    )
renderizar_rodape_sin("S.I.N. Implant System • Contas a Receber • Lançamento SAP (FB75)")
