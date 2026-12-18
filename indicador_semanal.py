"""Indicador Semanal — visão histórica, fechamento e aprovações por período."""
from __future__ import annotations

import datetime as dt
from typing import Any

import pandas as pd
import streamlit as st

from auth_supabase import verificar_autenticacao, renderizar_controle_usuario_sidebar
from fechamento_central import (
    APROVADORES_SEMANAIS,
    avaliar_fechamento_semanal,
    gerar_pdf_aprovacao_semanal,
    assinar_fechamento_semanal,
    baixar_pacote,
)
from historico_central import _date_iso, consultar_eventos_periodo, consultar_transacoes_periodo
from historico_relatorio_semanal import (
    baixar_relatorio_historico,
    consultar_historico,
    hoje_sao_paulo,
    periodo_semanal_mes,
)
from tema_sin import (
    aplicar_tema_sin,
    renderizar_cabecalho_sin,
    renderizar_logo_sidebar,
    renderizar_rodape_sin,
)

MESES = {
    1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
    5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
    9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro",
}

ETAPAS_HISTORICO = (
    ("montar_dados", "Montar Dados Adquirentes", "montagem_concluida_snapshot", "snapshot_registrado"),
    ("validacao_equals", "Validação Equals", "resultado_validacao_equals", ("conciliado_100", "liberado_com_ressalvas")),
    ("validacao_baixa_automatica", "Validação de Baixa Automática (FBL5N)", "resultado_validacao_fbl5n", "baixa_automatica_confirmada"),
    ("fb75", "Lançamento SAP (FB75)", "validacao_pre_lancamento_fb75", "validado_para_execucao"),
    ("validacao_sap", "Check das Baixas SAP (FBL3N + FBL5N)", "check_baixas_sap_concluido", "conciliado_100"),
    ("fechamento", "Fechamento semanal", "fechamento_semanal_check", "fechamento_concluido"),
    ("recalendarizacao", "Recalendarização", "recalendarizacao_confirmada", "confirmada_pelo_operador"),
    ("validacao_sap_adq", "Validação SAP x ADQ", "resultado_validacao_sap_adq", "conciliado_100"),
)


def _moeda(valor: Any) -> str:
    try:
        numero = float(valor or 0)
    except Exception:
        numero = 0.0
    return "R$ " + f"{numero:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _valor_num(valor: Any) -> float:
    texto = str(valor or "").replace("R$", "").replace(" ", "")
    if not texto:
        return 0.0
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        return float(texto)
    except Exception:
        return 0.0


def _periodos_intervalo(inicio: dt.date, fim: dt.date) -> list[tuple[dt.date, dt.date, int]]:
    """Expande o intervalo escolhido para todas as semanas que ele intercepta."""
    saida: dict[tuple[str, str], tuple[dt.date, dt.date, int]] = {}
    cursor = inicio
    while cursor <= fim:
        ini, final, semana = periodo_semanal_mes(cursor)
        saida[(ini.isoformat(), final.isoformat())] = (ini, final, semana)
        cursor = final + dt.timedelta(days=1)
    return list(sorted(saida.values(), key=lambda x: x[0]))


def _carregar_transacoes(inicio: dt.date, fim: dt.date) -> list[dict[str, Any]]:
    try:
        registros = consultar_transacoes_periodo(inicio, fim)
        if registros:
            return registros
    except Exception:
        pass
    # Compatibilidade com semanas antigas cujo histórico disponível era apenas o XLSM.
    try:
        historicos = consultar_historico(data_ref=inicio, abrangencia="Semana")
        historicos = [h for h in historicos if str(h.get("data_inicio"))[:10] == inicio.isoformat()
                      and str(h.get("data_fim"))[:10] == fim.isoformat()]
        historicos.sort(key=lambda h: str(h.get("gerado_em") or ""), reverse=True)
        if historicos and historicos[0].get("storage_path"):
            arquivo = baixar_relatorio_historico(historicos[0]["storage_path"])
            from historico_central import _ler_xml_planilha
            linhas = _ler_xml_planilha(arquivo, "Dados_Adquirentes")
            saida = []
            for linha in linhas:
                data = _date_iso(linha.get("TRANSACAO") or linha.get("DATA VENDA") or linha.get("DATA DA VENDA"))
                if data and inicio.isoformat() <= data <= fim.isoformat():
                    saida.append({"payload": linha, "status_atual": linha.get("STATUS", "")})
            return saida
    except Exception:
        pass
    return []


def _data_transacao(registro: dict[str, Any]) -> str:
    payload = registro.get("payload") if isinstance(registro.get("payload"), dict) else {}
    valor = registro.get("data_venda") or payload.get("TRANSACAO") or payload.get("DATA VENDA") or payload.get("DATA DA VENDA") or ""
    data = _date_iso(valor)
    if data:
        return data
    try:
        return dt.date.fromisoformat(str(valor)[:10]).isoformat()
    except Exception:
        return ""


def _resumo_transacoes(registros: list[dict[str, Any]]) -> dict[str, Any]:
    valor_centavos = 0
    status: dict[str, int] = {}
    por_adquirente: dict[str, dict[str, Any]] = {}
    linhas = []
    dias_com_venda: set[str] = set()
    dias_cred = set()
    for registro in registros:
        payload = registro.get("payload") if isinstance(registro.get("payload"), dict) else {}
        centavos = registro.get("valor_centavos")
        try:
            centavos = int(centavos) if centavos is not None else int(round(_valor_num(payload.get("VALOR", registro.get("valor", 0))) * 100))
        except Exception:
            centavos = 0
        valor_centavos += centavos
        st_atual = str(registro.get("status_atual") or payload.get("STATUS") or "Não informado").strip()
        status[st_atual] = status.get(st_atual, 0) + 1
        st_norm = "".join(ch for ch in st_atual.upper() if ch.isalnum())
        adquirente = str(registro.get("adquirente") or payload.get("ADQUIRENTE") or "Não informado")
        grupo = por_adquirente.setdefault(adquirente, {"quantidade": 0, "valor_centavos": 0})
        grupo["quantidade"] += 1
        grupo["valor_centavos"] += centavos
        data = _data_transacao(registro)
        if data:
            dias_com_venda.add(data)
            if st_norm == "CREDITAR":
                dias_cred.add(data)
        linha = dict(payload)
        linha.setdefault("STATUS", st_atual)
        linha.setdefault("VALOR", centavos / 100)
        linha.setdefault("ADQUIRENTE", adquirente)
        linhas.append(linha)
    return {
        "quantidade": len(registros), "valor_centavos": valor_centavos,
        "valor_total": valor_centavos / 100, "status": status,
        "por_adquirente": por_adquirente, "dias_com_venda": sorted(dias_com_venda),
        "dias_cred": sorted(dias_cred), "linhas": linhas,
    }


def _evento_mais_recente(eventos: list[dict[str, Any]], nome: str, etapa: str | None = None) -> dict[str, Any] | None:
    candidatos = [e for e in eventos if e.get("evento") == nome and (etapa is None or e.get("etapa") == etapa)]
    candidatos.sort(key=lambda e: str(e.get("criado_em") or ""))
    return candidatos[-1] if candidatos else None


def _etapas_semana(eventos: list[dict[str, Any]], avaliacao: dict[str, Any]) -> list[dict[str, Any]]:
    saida = []
    if avaliacao.get("excecao_historica"):
        evento_exc = next((e for e in reversed(eventos) if e.get("evento") == "excecao_historica_semana_reconhecida" and e.get("status") == "reconhecida"), {})
        dados_exc = evento_exc.get("dados") if isinstance(evento_exc.get("dados"), dict) else {}
        usuario_exc = dados_exc.get("importado_por") or evento_exc.get("usuario", "")
        data_exc = dados_exc.get("importado_em") or evento_exc.get("criado_em", "")
        for chave, titulo, nome_evento, status_ok in ETAPAS_HISTORICO:
            saida.append({
                "etapa": titulo, "status": "Reconhecida por exceção histórica",
                "usuario": usuario_exc, "data_hora": data_exc,
                "detalhe": "Etapa declarada como executada pelo responsável e recuperada por importação excepcional. Consulte as ressalvas e os documentos de origem no dossiê.",
            })
        return saida
    for chave, titulo, nome_evento, status_ok in ETAPAS_HISTORICO:
        etapa = "validacao_sap" if chave in {"validacao_sap", "fechamento"} else chave
        evento = _evento_mais_recente(eventos, nome_evento, etapa)
        atual = str((evento or {}).get("status") or "")
        if chave == "fechamento":
            ok = bool(avaliacao.get("fechamento_ok"))
        else:
            aceitos = status_ok if isinstance(status_ok, tuple) else (status_ok,)
            ok = atual in aceitos
            if chave == "validacao_baixa_automatica" and evento:
                dados = evento.get("dados") if isinstance(evento.get("dados"), dict) else {}
                ok = ok and bool(dados.get("baixa_100"))
        # Execução e resultado de conciliação são estados diferentes. Um motor
        # que rodou e encontrou divergências não deve aparecer como "Pendente",
        # mas também não pode ser confundido com validação aprovada.
        if ok:
            status_exibicao = "Concluída"
        elif not evento:
            status_exibicao = "Pendente — sem registro de execução"
        elif atual in {"com_divergencias", "divergencias", "divergencia"}:
            status_exibicao = "Executada com divergências"
        elif atual in {"liberado_com_ressalvas", "excecao_historica_reconhecida", "evidencia_arquivada_com_pendencias"}:
            status_exibicao = "Executada com ressalvas"
        elif atual in {"falhou", "erro", "cancelado", "cancelada"}:
            status_exibicao = "Execução com falha registrada"
        else:
            status_exibicao = "Registro localizado — revisar status"
        saida.append({
            "etapa": titulo, "status": status_exibicao,
            "usuario": (evento or {}).get("usuario", ""),
            "data_hora": (evento or {}).get("criado_em", ""),
            "detalhe": (evento or {}).get("detalhe", ""),
        })
    return saida


def _salvar_periodo_para_retomada(inicio: dt.date, fim: dt.date, etapa: str) -> None:
    ref = inicio
    st.session_state["montagem_relatorio_semana_data_ref"] = ref
    st.session_state["sin_montagem_periodo_global_inicializado"] = True
    st.session_state["sin_montagem_periodo_global_seen"] = ref.isoformat()
    st.session_state["check_baixas_data_ref"] = ref
    st.session_state["sin_check_periodo_global_inicializado"] = True
    st.session_state["vsxadq_data_ref"] = ref
    st.session_state["vsxadq_periodo_inicializado"] = True
    st.session_state["sin_retomada_por_periodo"] = {
        "periodo_inicio": inicio.isoformat(), "periodo_fim": fim.isoformat(), "etapa": etapa,
    }
    st.session_state["sin_indicador_retomar_etapa"] = etapa


def _renderizar_botao_retomar(inicio: dt.date, fim: dt.date, proxima_etapa: tuple[str, str], chave: str) -> None:
    etapa, nome_etapa = proxima_etapa
    rotas = {
        "montar_dados": "app.py",
        "validacao_equals": "pages/2_Conciliacao_Multi_Base.py",
        "validacao_baixa_automatica": "app.py",
        "fb75": "fb75_page.py",
        "validacao_sap": "pages/3_Validacao_Baixa_FBL3N_FBL5N.py",
        "recalendarizacao": "validacao_recalendarizacao_page.py",
        "validacao_sap_adq": "Validacao_SAP_X_ADQ.py",
    }
    if st.button(f"▶️ Retomar processo — {nome_etapa}", key=f"indicador_retomar_{chave}", type="primary", use_container_width=True):
        _salvar_periodo_para_retomada(inicio, fim, etapa)
        st.switch_page(rotas.get(etapa, "app.py"))


def _renderizar_assinaturas_semanais(inicio: dt.date, fim: dt.date, avaliacao: dict[str, Any], chave: str, usuario: str) -> None:
    st.markdown("#### Aprovação da semana")
    if not avaliacao.get("pronto_assinatura"):
        st.warning("PDF e assinaturas bloqueados até haver fechamento semanal concluído, Check SAP em 100%, Recalendarização confirmada e SAP x ADQ em 100%.")
        return
    try:
        pdf = gerar_pdf_aprovacao_semanal(inicio, fim, usuario)
        st.download_button(
            "📄 Baixar PDF de aprovação semanal", data=pdf["bytes"], file_name=pdf["nome"],
            mime="application/pdf", key=f"indicador_pdf_semana_{chave}", use_container_width=True,
        )
    except Exception as exc:
        st.error(f"Não foi possível gerar o PDF semanal: {exc}")
        return

    assinaturas = avaliacao.get("assinaturas") or {}
    proximo = next((x for x in APROVADORES_SEMANAIS if x["etapa"] not in assinaturas), None)
    if proximo is None:
        st.success("✅ As três assinaturas semanais foram registradas. A semana está apta para compor o fechamento mensal.")
    elif usuario == proximo["email"]:
        if st.button(f"✍️ Registrar assinatura — {proximo['nome']}", key=f"indicador_assinar_{proximo['etapa']}_{chave}", type="primary", use_container_width=True):
            try:
                retorno = assinar_fechamento_semanal(inicio, fim, usuario)
                st.session_state[f"indicador_pdf_assinado_{chave}"] = retorno["bytes"]
                st.session_state[f"indicador_pdf_assinado_nome_{chave}"] = retorno["nome"]
                st.success(f"Assinatura de {proximo['nome']} registrada.")
                st.rerun()
            except Exception as exc:
                st.error(f"Não foi possível registrar a assinatura: {exc}")
    else:
        st.info(f"Próxima assinatura: **{proximo['nome']} — {proximo['cargo']}**. A ação aparecerá no login autorizado.")

    pdf_assinado_sessao = st.session_state.get(f"indicador_pdf_assinado_{chave}")
    nome_assinado = st.session_state.get(f"indicador_pdf_assinado_nome_{chave}")
    if pdf_assinado_sessao and nome_assinado:
        st.download_button("⬇️ Baixar PDF atualizado com a assinatura", data=pdf_assinado_sessao,
                           file_name=nome_assinado, mime="application/pdf", key=f"indicador_dl_pdf_assinado_{chave}", use_container_width=True)
    elif assinaturas:
        # O PDF assinado permanece recuperável para qualquer aprovador autenticado.
        evento_ultima = sorted(assinaturas.values(), key=lambda e: str(e.get("criado_em") or ""))[-1]
        dados_ultima = evento_ultima.get("dados") if isinstance(evento_ultima.get("dados"), dict) else {}
        caminho = str(dados_ultima.get("storage_path") or "")
        if caminho:
            try:
                conteudo = baixar_pacote(caminho)
                nome = str(dados_ultima.get("arquivo_nome") or evento_ultima.get("arquivo_nome") or "Aprovacao_Semanal_Assinada.pdf")
                st.download_button("⬇️ Baixar última versão assinada", data=conteudo, file_name=nome, mime="application/pdf", key=f"indicador_dl_pdf_assinado_hist_{chave}", use_container_width=True)
            except Exception as exc:
                st.caption(f"O histórico da assinatura foi localizado, mas o PDF não pôde ser recuperado agora: {exc}")


def renderizar_indicador_semanal() -> None:
    try:
        st.set_page_config(page_title="S.I.N. | Indicador Semanal", page_icon="favicon_sin.png", layout="wide")
    except Exception:
        pass
    aplicar_tema_sin()
    if not verificar_autenticacao():
        st.stop()

    renderizar_cabecalho_sin(
        titulo="Indicador Semanal",
        subtitulo="Acompanhamento de semanas, fechamento, aprovações e consolidação mensal.",
        badge="S.I.N. Implant System • Gestão e Fechamento",
        mostrar_stepper=False,
    )
    st.caption("Escolha qualquer intervalo. O portal agrupa automaticamente as semanas tocadas pelo período e soma somente as semanas com Fechamento Semanal Concluído.")

    hoje = hoje_sao_paulo()
    primeiro_mes = hoje.replace(day=1)
    selecionado = st.date_input(
        "Período para consulta",
        value=(primeiro_mes, hoje),
        format="DD/MM/YYYY",
        key="indicador_intervalo_datas",
        help="Selecione uma semana ou um intervalo com duas ou mais semanas. Cada semana será verificada separadamente.",
    )
    if isinstance(selecionado, (tuple, list)):
        if len(selecionado) == 2 and selecionado[0] and selecionado[1]:
            inicio_selecao, fim_selecao = selecionado[0], selecionado[1]
        elif len(selecionado) == 1 and selecionado[0]:
            inicio_selecao = fim_selecao = selecionado[0]
        else:
            st.info("Selecione a data inicial e a data final para consultar o indicador.")
            return
    else:
        inicio_selecao = fim_selecao = selecionado
    if fim_selecao < inicio_selecao:
        st.error("A data final não pode ser anterior à data inicial.")
        return

    periodos = _periodos_intervalo(inicio_selecao, fim_selecao)
    st.info(
        f"**Intervalo selecionado:** {inicio_selecao:%d/%m/%Y} a {fim_selecao:%d/%m/%Y} · "
        f"**Semanas incluídas:** {len(periodos)}. A consulta expande cada data até o início e fim da semana correspondente."
    )

    usuario = str(st.session_state.get("usuario_logado", "")).strip().lower()
    cards = []
    transacoes_fechadas: list[dict[str, Any]] = []
    total_fechadas_centavos = 0
    total_vendas_fechadas = 0
    semanas_fechadas = 0
    semanas_pendentes = 0
    semanas_aprovadas = 0

    for inicio, fim, semana in periodos:
        chave = f"{inicio:%Y%m%d}_{fim:%Y%m%d}"
        try:
            avaliacao = avaliar_fechamento_semanal(inicio, fim)
        except Exception as exc:
            st.error(f"Não foi possível consultar a Semana {semana} ({inicio:%d/%m} a {fim:%d/%m}): {exc}")
            continue
        eventos = avaliacao.get("eventos") or []
        registros = _carregar_transacoes(inicio, fim)
        resumo = _resumo_transacoes(registros)
        avaliacao["resumo"] = resumo
        fechamento_ok = bool(avaliacao.get("fechamento_ok"))
        if fechamento_ok:
            semanas_fechadas += 1
            total_fechadas_centavos += int(resumo.get("valor_centavos") or 0)
            total_vendas_fechadas += int(resumo.get("quantidade") or 0)
            transacoes_fechadas.extend(registros)
        else:
            semanas_pendentes += 1
        if avaliacao.get("assinaturas_ok"):
            semanas_aprovadas += 1
        cards.append((inicio, fim, semana, chave, avaliacao, registros, resumo, eventos))

    if not cards:
        st.warning("Não foi possível recuperar os períodos selecionados. Verifique a conexão com o histórico central.")
        return

    st.markdown("### Resumo do intervalo")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Valor das semanas encerradas", _moeda(total_fechadas_centavos / 100))
    c2.metric("Vendas incluídas na soma", f"{total_vendas_fechadas:,}".replace(",", "."))
    c3.metric("Semanas encerradas", f"{semanas_fechadas} de {len(periodos)}")
    c4.metric("Semanas pendentes", str(semanas_pendentes))
    if semanas_pendentes:
        st.warning("As semanas pendentes não entram na soma do intervalo e não liberam PDF de aprovação.")

    st.markdown("### Acompanhamento por semana")
    for inicio, fim, semana, chave, avaliacao, registros, resumo, eventos in cards:
        fechado = bool(avaliacao.get("fechamento_ok"))
        assinaturas_ok = bool(avaliacao.get("assinaturas_ok"))
        pronto_assinatura = bool(avaliacao.get("pronto_assinatura"))
        if fechado and pronto_assinatura and assinaturas_ok:
            status_titulo = ("FECHADA POR EXCEÇÃO HISTÓRICA E APROVADA" if avaliacao.get("excecao_historica") else "FECHADA E APROVADA")
            status_color = "success"
        elif fechado and pronto_assinatura:
            status_titulo = ("FECHADA POR EXCEÇÃO HISTÓRICA · APROVAÇÕES EM ANDAMENTO" if avaliacao.get("excecao_historica") else "FECHAMENTO CONCLUÍDO · APROVAÇÕES EM ANDAMENTO")
            status_color = "success"
        elif fechado:
            status_titulo = "FECHAMENTO SEMANAL CONCLUÍDO · ETAPAS FINAIS PENDENTES"
            status_color = "success"
        else:
            status_titulo = "SEMANA EM ANDAMENTO · FECHAMENTO PENDENTE"
            status_color = "warning"

        with st.container(border=True):
            head1, head2 = st.columns([3.2, 1.2])
            with head1:
                st.markdown(f"#### Semana {semana} · {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}")
                if status_color == "success":
                    st.success(status_titulo)
                else:
                    st.warning(status_titulo)
            with head2:
                st.metric("Valor da semana", _moeda(resumo.get("valor_total") if fechado else 0))
                if not fechado:
                    st.caption("Não incluída na soma consolidada")

            v1, v2, v3, v4 = st.columns(4)
            v1.metric("Vendas no histórico", f"{resumo.get('quantidade', 0):,}".replace(",", "."))
            v2.metric("Baixas automáticas", str(sum(v for k, v in resumo.get("status", {}).items() if "BAIXA AUTOMATICA" in k.upper() or "BAIXA AUTOMÁTICA" in k.upper())))
            v3.metric("Pendentes em Creditar", str(sum(v for k, v in resumo.get("status", {}).items() if "".join(ch for ch in k.upper() if ch.isalnum()) == "CREDITAR")))
            v4.metric("Assinaturas semanais", f"{len(avaliacao.get('assinaturas') or {})}/3")

            if avaliacao.get("excecao_historica"):
                st.warning("Esta semana foi recuperada por exceção histórica. O dossiê preserva as diferenças encontradas nos relatórios originais; a assinatura confirma ciência dessas ressalvas, não uma reexecução dos motores.")
            etapas = _etapas_semana(eventos, avaliacao)
            with st.expander("Ver passo a passo do processo", expanded=False):
                st.dataframe(pd.DataFrame(etapas), use_container_width=True, hide_index=True)
                st.caption(
                    "Concluída = etapa validada conforme a regra. Executada com divergências = o motor foi executado e "
                    "registrou resultado, mas a conciliação não foi aprovada. Pendente — sem registro de execução = "
                    "não há evento de execução localizado. Divergências não liberam assinatura automaticamente."
                )
                if avaliacao.get("fechamento"):
                    dados_fech = avaliacao["fechamento"].get("dados") if isinstance(avaliacao["fechamento"].get("dados"), dict) else {}
                    st.caption(
                        f"Fechamento semanal: {dados_fech.get('fechamento') or avaliacao['fechamento'].get('status')} · "
                        f"Responsável: {dados_fech.get('usuario_nome') or avaliacao['fechamento'].get('usuario') or 'não identificado'} · "
                        f"{dados_fech.get('registrado_em') or avaliacao['fechamento'].get('criado_em') or 'data/hora não informada'}"
                    )
                if avaliacao.get("assinaturas"):
                    linhas_ass = []
                    for aprovador in APROVADORES_SEMANAIS:
                        evento_ass = (avaliacao.get("assinaturas") or {}).get(aprovador["etapa"])
                        dados_ass = evento_ass.get("dados") if evento_ass and isinstance(evento_ass.get("dados"), dict) else {}
                        linhas_ass.append({
                            "Aprovador": aprovador["nome"], "Cargo": aprovador["cargo"],
                            "Status": "Assinado" if evento_ass else "Pendente",
                            "Login": dados_ass.get("email_autenticado") or (evento_ass or {}).get("usuario", ""),
                            "Data/hora": dados_ass.get("assinado_em") or (evento_ass or {}).get("criado_em", ""),
                        })
                    st.markdown("##### Registro das aprovações")
                    st.dataframe(pd.DataFrame(linhas_ass), use_container_width=True, hide_index=True)
                if eventos:
                    st.markdown("##### Histórico de eventos")
                    st.dataframe(pd.DataFrame([{
                        "Etapa": ev.get("etapa"), "Evento": ev.get("evento"), "Status": ev.get("status"),
                        "Usuário": ev.get("usuario"), "Data/hora": ev.get("criado_em"), "Detalhe": ev.get("detalhe"),
                    } for ev in eventos]), use_container_width=True, hide_index=True)
                    evento_importacao = _evento_mais_recente(eventos, "importacao_retroativa_registrada", "importacao_historica")
                    if evento_importacao:
                        dados_importacao = evento_importacao.get("dados") if isinstance(evento_importacao.get("dados"), dict) else {}
                        arquivos_importados = dados_importacao.get("arquivos_importados") if isinstance(dados_importacao.get("arquivos_importados"), list) else []
                        if arquivos_importados:
                            st.markdown("##### Documentos arquivados na importação retroativa")
                            st.dataframe(pd.DataFrame([{
                                "Grupo": arq.get("categoria", ""),
                                "Arquivo": arq.get("nome", ""),
                                "Tamanho (MB)": round(int(arq.get("size", 0) or 0) / (1024 * 1024), 2),
                                "SHA-256": str(arq.get("sha256", ""))[:16],
                            } for arq in arquivos_importados]), use_container_width=True, hide_index=True)
                            st.caption(
                                f"Importação registrada por {dados_importacao.get('importado_por') or evento_importacao.get('usuario') or 'usuário não identificado'} · "
                                f"{dados_importacao.get('importado_em') or evento_importacao.get('criado_em') or 'data/hora não informada'}. "
                                "Os horários originais de execução não foram presumidos."
                            )
                else:
                    st.info("Ainda não há eventos históricos persistidos para esta semana.")

            proxima = avaliacao.get("proxima_etapa") or ("montar_dados", "Montar Dados Adquirentes")
            if not fechado:
                dias_totais = []
                cursor = inicio
                while cursor <= fim:
                    dias_totais.append(cursor.isoformat())
                    cursor += dt.timedelta(days=1)
                dias_com_venda = set(resumo.get("dias_com_venda") or [])
                dias_sem_movimento = [dt.date.fromisoformat(d).strftime("%d/%m") for d in dias_totais if d not in dias_com_venda]
                dias_cred = [dt.date.fromisoformat(d).strftime("%d/%m") for d in (resumo.get("dias_cred") or [])]
                if dias_cred:
                    st.warning("Vendas ainda em Creditar no histórico: " + ", ".join(dias_cred) + ". Verifique as baixas desses dias antes de encerrar a semana.")
                if dias_sem_movimento:
                    st.caption("Dias sem transações registradas no histórico: " + ", ".join(dias_sem_movimento) + ". Isso não significa necessariamente falha de download; confirme se houve vendas nesses dias.")
                if registros or eventos:
                    _renderizar_botao_retomar(inicio, fim, proxima, chave)
                else:
                    st.info("Não há execução anterior localizada. Inicie o processo pela página Montar Dados Adquirentes.")
            elif not pronto_assinatura:
                # O fechamento no Check conclui a etapa anterior à Recalendarização.
                # A retomada pós-fechamento fica limitada às duas etapas finais.
                if proxima[0] in {"recalendarizacao", "validacao_sap_adq"}:
                    st.warning(f"Fechamento semanal registrado. Falta concluir: **{proxima[1]}** para liberar as aprovações.")
                    _renderizar_botao_retomar(inicio, fim, proxima, chave)
                else:
                    st.warning("Fechamento semanal registrado, mas há uma etapa anterior inconsistente. Reabra o fechamento no Check das Baixas para corrigir o histórico.")

            if fechado:
                _renderizar_assinaturas_semanais(inicio, fim, avaliacao, chave, usuario)
            else:
                st.caption("O PDF de aprovação semanal aparecerá após o fechamento, a Recalendarização e as validações SAP 100%.")

            if registros:
                with st.expander("Ver transações históricas da semana", expanded=False):
                    df = pd.DataFrame(resumo.get("linhas") or [])
                    if not df.empty:
                        st.dataframe(df, use_container_width=True, hide_index=True)
                    por_adquirente = resumo.get("por_adquirente") or {}
                    if por_adquirente:
                        st.markdown("##### Resumo por adquirente")
                        st.dataframe(pd.DataFrame([
                            {"Adquirente": nome, "Vendas": dados.get("quantidade", 0), "Valor": _moeda(int(dados.get("valor_centavos", 0)) / 100)}
                            for nome, dados in sorted(por_adquirente.items())
                        ]), use_container_width=True, hide_index=True)
            elif fechado:
                st.info("O fechamento está registrado, mas não foram recuperadas transações históricas para apresentar os valores desta semana.")

            # Recuperação excepcional da Semana 1 de dezembro/2026, cujo trabalho
            # ocorreu fora do histórico persistente. O módulo é isolado e não
            # reexecuta nem altera os motores das páginas operacionais.
            if inicio == dt.date(2026, 12, 1) and fim == dt.date(2026, 12, 6):
                from importacao_historica_semana import renderizar_importacao_historica_semana
                renderizar_importacao_historica_semana(
                    inicio, fim, semana, usuario,
                    eventos=eventos, registros=registros,
                )

    st.markdown("---")
    st.markdown("### Regra de consolidação")
    st.caption(
        "Os valores do resumo incluem somente semanas com Fechamento Semanal Concluído. "
        "O PDF de aprovação semanal exige Check SAP em 100%, Recalendarização confirmada e SAP x ADQ em 100%. "
        "O fechamento mensal exige todas as semanas-calendário do mês encerradas e as três aprovações semanais registradas; "
        "a assinatura final mensal é reservada a Fernanda Sousa."
    )

    renderizar_rodape_sin("S.I.N. Implant System • Indicador Semanal")
    with st.sidebar:
        renderizar_logo_sidebar(altura_px=44)
        renderizar_controle_usuario_sidebar()


renderizar_indicador_semanal()
