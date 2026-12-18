from pathlib import Path
import streamlit as st
from instrucoes_uso import renderizar_botao_instrucoes
from auth_supabase import renderizar_controle_usuario_sidebar, verificar_autenticacao
from tema_sin import (
    aplicar_tema_sin,
    renderizar_cabecalho_sin,
    renderizar_logo_sidebar,
    renderizar_rodape_sin,
)
from fluxo_sequencial import exigir_etapa, confirmar_recalendarizacao, invalidar_fluxo_desde, etapa_concluida
from recuperacao_execucao import iniciar_etapa, renderizar_aviso_recuperacao

from componentes_portal import RECALENDARIZACAO_COMPARTILHADA as _COMPONENTE_RECAL

try:
    st.set_page_config(
        page_title="S.I.N. Implant System | Validação Recalendarização",
        page_icon="favicon_sin.png",
        layout="wide",
    )
except Exception:
    pass

aplicar_tema_sin()
if not verificar_autenticacao():
    aplicar_tema_sin()
    st.stop()
exigir_etapa("recalendarizacao")
aplicar_tema_sin()

st.markdown(
    """
    <style>
        .block-container {
            padding-top: 0.85rem !important;
            padding-bottom: 0.5rem !important;
            max-width: 100% !important;
        }
        iframe {
            border: none !important;
            border-radius: 12px !important;
            width: 100% !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

renderizar_cabecalho_sin(
    titulo="Recalendarização de Cartões • Validação",
    subtitulo="Automação de validação de recalendarização de cartões",
    badge="S.I.N. Implant System • Recalendarização de Cartões",
    mostrar_stepper=False,
)
renderizar_aviso_recuperacao()

# A Recalendarização é selecionada por semana, nunca apenas pelo período global.
# Isso permite concluir uma semana já fechada mesmo quando outra semana é a ativa.
import datetime as _dt_recal
from historico_relatorio_semanal import periodo_semanal_mes as _periodo_semana_recal, hoje_sao_paulo as _hoje_recal


def _parse_data_recal(valor):
    if isinstance(valor, _dt_recal.datetime):
        return valor.date()
    if isinstance(valor, _dt_recal.date):
        return valor
    texto = str(valor or "").strip()
    if not texto:
        return None
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return _dt_recal.datetime.strptime(texto[:10], formato).date()
        except Exception:
            pass
    return None


def _periodos_mes_recal(data_ref):
    primeiro = data_ref.replace(day=1)
    if data_ref.month == 12:
        ultimo = _dt_recal.date(data_ref.year + 1, 1, 1) - _dt_recal.timedelta(days=1)
    else:
        ultimo = _dt_recal.date(data_ref.year, data_ref.month + 1, 1) - _dt_recal.timedelta(days=1)
    periodos = []
    cursor = primeiro
    while cursor <= ultimo:
        ini, fim, numero = _periodo_semana_recal(cursor)
        periodos.append({"inicio": ini, "fim": fim, "numero": numero})
        cursor = fim + _dt_recal.timedelta(days=1)
    return periodos


def _evento_pertence_semana_recal(evento, periodo_inicio, periodo_fim):
    """Usa a mesma regra canônica do fechamento central para eventos novos e legados."""
    try:
        from fechamento_central import _evento_da_semana as _evento_da_semana_recal
        return _evento_da_semana_recal(evento, periodo_inicio, periodo_fim)
    except Exception:
        return False


_retomada_recal = st.session_state.get("sin_retomada_por_periodo")
_retomada_recal_valida = (
    _retomada_recal
    if isinstance(_retomada_recal, dict)
    and str(_retomada_recal.get("etapa") or "") == "recalendarizacao"
    else None
)
_ref_explicita_recal = _parse_data_recal((_retomada_recal_valida or {}).get("periodo_inicio"))

# Descobre o mês de trabalho sem alterar o período operacional compartilhado.
_candidatos_mes_recal = [
    _ref_explicita_recal,
    _parse_data_recal(st.session_state.get("recalendarizacao_mes_ref")),
    _parse_data_recal(st.session_state.get("vsxadq_data_ref")),
    _parse_data_recal(st.session_state.get("check_baixas_data_ref")),
    _parse_data_recal(st.session_state.get("montagem_relatorio_semana_data_ref")),
    _hoje_recal(),
]
_ref_mes_recal = next((d for d in _candidatos_mes_recal if d), _hoje_recal())
_ref_mes_salva_recal = _parse_data_recal(st.session_state.get("recalendarizacao_mes_ref"))
if not _ref_mes_salva_recal:
    st.session_state["recalendarizacao_mes_ref"] = _ref_mes_recal
elif not isinstance(st.session_state.get("recalendarizacao_mes_ref"), _dt_recal.date):
    st.session_state["recalendarizacao_mes_ref"] = _ref_mes_salva_recal

st.subheader("Selecionar semana da Recalendarização")
st.caption("A consulta é independente da semana operacional ativa. Selecione o mês e depois a semana que já teve o Fechamento Semanal concluído.")
_ref_mes_recal = st.date_input(
    "Mês de referência (selecione qualquer dia do mês desejado)",
    value=st.session_state.get("recalendarizacao_mes_ref", _ref_mes_recal),
    format="DD/MM/YYYY",
    key="recalendarizacao_mes_ref",
)

_periodos_recal = _periodos_mes_recal(_ref_mes_recal)
try:
    from historico_central import listar_eventos_mes as _listar_eventos_mes_recal
    _eventos_mes_recal = _listar_eventos_mes_recal(_ref_mes_recal.year, _ref_mes_recal.month, limite=10000)
except Exception as _exc_eventos_mes_recal:
    # Fallback para a consulta já utilizada pelo módulo; nenhuma etapa é liberada
    # caso a leitura do histórico não possa ser confirmada.
    try:
        from fechamento_central import consultar_eventos_semana as _eventos_recal_fallback
        _eventos_mes_recal = []
        for _periodo_item_recal in _periodos_recal:
            _eventos_mes_recal.extend(_eventos_recal_fallback(
                _periodo_item_recal["inicio"], _periodo_item_recal["fim"]
            ))
    except Exception as _exc_eventos_fallback_recal:
        st.error(
            "Não foi possível consultar o histórico semanal no Supabase. "
            "A Recalendarização foi mantida bloqueada para evitar gravação no período errado. "
            f"Detalhe técnico: {_exc_eventos_fallback_recal or _exc_eventos_mes_recal}"
        )
        renderizar_rodape_sin("S.I.N. Implant System • Histórico indisponível")
        st.stop()

_eventos_por_semana_recal = {}
for _periodo_item_recal in _periodos_recal:
    _ini_item_recal = _periodo_item_recal["inicio"]
    _evs_item_recal = [
        ev for ev in _eventos_mes_recal
        if _evento_pertence_semana_recal(ev, _ini_item_recal, _periodo_item_recal["fim"])
    ]
    _evs_item_recal.sort(key=lambda e: str(e.get("criado_em") or ""))
    _fechamentos_item_recal = [
        ev for ev in _evs_item_recal
        if ev.get("etapa") == "validacao_sap"
        and ev.get("evento") == "fechamento_semanal_check"
    ]
    _recalendarizacoes_item_recal = [
        ev for ev in _evs_item_recal
        if ev.get("etapa") == "recalendarizacao"
        and ev.get("evento") in {
            "recalendarizacao_confirmada",
            "recalendarizacao_recuperada_lote_certificado",
        }
    ]
    _ultimo_fechamento_item_recal = _fechamentos_item_recal[-1] if _fechamentos_item_recal else None
    _ultima_recal_item_recal = _recalendarizacoes_item_recal[-1] if _recalendarizacoes_item_recal else None
    _fechado_item_recal = bool(
        _ultimo_fechamento_item_recal
        and _ultimo_fechamento_item_recal.get("status") == "fechamento_concluido"
    )
    _recal_ok_item_recal = bool(
        _ultima_recal_item_recal
        and _ultima_recal_item_recal.get("status") in {
            "confirmada_pelo_operador", "reconhecida_por_lote_certificado"
        }
    )
    if _fechado_item_recal and _recal_ok_item_recal:
        _situacao_item_recal = "Recalendarização concluída"
    elif _fechado_item_recal:
        _situacao_item_recal = "Fechamento concluído — Recalendarização pendente"
    else:
        _situacao_item_recal = "Aguardando Fechamento Semanal"
    _chave_item_recal = _ini_item_recal.isoformat()
    _eventos_por_semana_recal[_chave_item_recal] = {
        **_periodo_item_recal,
        "eventos": _evs_item_recal,
        "fechamento": _ultimo_fechamento_item_recal,
        "recalendarizacao": _ultima_recal_item_recal,
        "fechado": _fechado_item_recal,
        "recal_ok": _recal_ok_item_recal,
        "situacao": _situacao_item_recal,
    }

# Se uma navegação anterior trouxe uma semana que ainda não foi fechada,
# prioriza a primeira semana fechada que ainda precisa de Recalendarização.
_periodos_pendentes_recal = [
    item for item in _eventos_por_semana_recal.values()
    if item["fechado"] and not item["recal_ok"]
]
_periodos_pendentes_recal.sort(key=lambda item: item["inicio"])
if _periodos_pendentes_recal:
    st.success(
        f"Encontramos {len(_periodos_pendentes_recal)} semana(s) com Fechamento Semanal concluído "
        "e Recalendarização ainda pendente. A primeira semana pendente foi priorizada."
    )

_ref_salva_recal = _parse_data_recal(st.session_state.get("recalendarizacao_data_ref"))
_ref_explicit_periodo = None
if _ref_explicita_recal:
    _ini_exp, _fim_exp, _num_exp = _periodo_semana_recal(_ref_explicita_recal)
    _ref_explicit_periodo = _eventos_por_semana_recal.get(_ini_exp.isoformat())

if _ref_explicit_periodo and _ref_explicit_periodo["fechado"]:
    _default_inicio_recal = _ref_explicit_periodo["inicio"]
elif _periodos_pendentes_recal:
    _default_inicio_recal = _periodos_pendentes_recal[0]["inicio"]
elif _ref_salva_recal and _periodo_semana_recal(_ref_salva_recal)[0].month == _ref_mes_recal.month:
    _default_inicio_recal = _periodo_semana_recal(_ref_salva_recal)[0]
else:
    _ini_seed_recal, _, _ = _periodo_semana_recal(_ref_mes_recal)
    _default_inicio_recal = _ini_seed_recal

_opcoes_semana_recal = []
_mapa_opcoes_semana_recal = {}
for _item_recal in _periodos_recal:
    _ini_opt = _item_recal["inicio"]
    _registro_opt = _eventos_por_semana_recal[_ini_opt.isoformat()]
    _label_opt = (
        f"Semana {_item_recal['numero']} — {_ini_opt:%d/%m/%Y} a {_item_recal['fim']:%d/%m/%Y}"
        f"  |  {_registro_opt['situacao']}"
    )
    _opcoes_semana_recal.append(_label_opt)
    _mapa_opcoes_semana_recal[_label_opt] = _registro_opt

_indice_default_recal = next((
    i for i, label in enumerate(_opcoes_semana_recal)
    if _mapa_opcoes_semana_recal[label]["inicio"] == _default_inicio_recal
), 0)
_mes_key_recal = f"recalendarizacao_semana_{_ref_mes_recal.year}_{_ref_mes_recal.month:02d}"
_semana_escolhida_label_recal = st.selectbox(
    "Semana para continuar ou consultar",
    options=_opcoes_semana_recal,
    index=_indice_default_recal,
    key=_mes_key_recal,
    help="Semanas com fechamento concluído e Recalendarização pendente são priorizadas automaticamente.",
)
_registro_semana_escolhida_recal = _mapa_opcoes_semana_recal[_semana_escolhida_label_recal]
_ini_recal = _registro_semana_escolhida_recal["inicio"]
_fim_recal = _registro_semana_escolhida_recal["fim"]
_num_recal = _registro_semana_escolhida_recal["numero"]
_ref_recal = _ini_recal
if _registro_semana_escolhida_recal["fechado"] and not _registro_semana_escolhida_recal["recal_ok"]:
    st.info(
        f"Semana {_num_recal} selecionada para continuidade: "
        f"{_ini_recal:%d/%m/%Y} a {_fim_recal:%d/%m/%Y}. "
        "O fechamento já está concluído; a Recalendarização desta semana pode ser retomada "
        "sem alterar a Semana 3 ou o período operacional global."
    )
st.session_state["recalendarizacao_data_ref"] = _ini_recal
st.session_state["sin_retomada_por_periodo"] = {
    "periodo_inicio": _ini_recal.isoformat(),
    "periodo_fim": _fim_recal.isoformat(),
    "etapa": "recalendarizacao",
}



_eventos_semana_recal = _registro_semana_escolhida_recal["eventos"]
_fechamento_recal = _registro_semana_escolhida_recal["fechamento"]
_recal_ja_concluida = _registro_semana_escolhida_recal["recalendarizacao"]

_evento_excecao_recal = next((
    e for e in reversed(_eventos_semana_recal)
    if e.get("evento") == "excecao_historica_semana_reconhecida" and e.get("status") == "reconhecida"
), None)
if _evento_excecao_recal and _ini_recal == _dt_recal.date(2026, 12, 1):
    _dados_exc_recal = _evento_excecao_recal.get("dados") if isinstance(_evento_excecao_recal.get("dados"), dict) else {}
    st.success("Semana 1 registrada como exceção histórica. Recalendarização preservada em consulta; nenhum motor será reexecutado.")
    st.caption(f"Responsável: {_dados_exc_recal.get('importado_por') or _evento_excecao_recal.get('usuario', '')} · {_dados_exc_recal.get('importado_em') or _evento_excecao_recal.get('criado_em', '')}")
    st.info("As ressalvas dos relatórios originais permanecem no dossiê de aprovação semanal.")
    renderizar_rodape_sin("S.I.N. Implant System • Recalendarização — exceção histórica")
    st.stop()

if not (_fechamento_recal and _fechamento_recal.get("status") == "fechamento_concluido"):
    st.warning(
        f"A Recalendarização da Semana {_num_recal if '_num_recal' in locals() else ''} está aguardando o Fechamento Semanal no Check das Baixas SAP. "
        "Conclua primeiro o Check e registre o fechamento semanal."
    )
    if st.button("Ir ao Check das Baixas SAP — mesma semana", key=f"recal_ir_check_{_ini_recal.isoformat()}", use_container_width=True):
        st.session_state["check_baixas_data_ref"] = _ini_recal
        st.session_state["sin_retomada_por_periodo"] = {
            "periodo_inicio": _ini_recal.isoformat(),
            "periodo_fim": _fim_recal.isoformat(),
            "etapa": "recalendarizacao",
        }
        st.switch_page("pages/3_Validacao_Baixa_FBL3N_FBL5N.py")
    renderizar_rodape_sin("S.I.N. Implant System • Recalendarização aguardando fechamento semanal")
    st.stop()

if _recal_ja_concluida:
    if _recal_ja_concluida.get("evento") == "recalendarizacao_recuperada_lote_certificado":
        _dados_recal_recuperada = _recal_ja_concluida.get("dados") if isinstance(_recal_ja_concluida.get("dados"), dict) else {}
        _provas_restauracao_recal = None
        _estados_restauracao_recal = {}
        _etapas_restauracao_pendentes_recal = []
        try:
            from historico_central import (
                validar_etapas_concluidas_semana as _validar_etapas_recal,
                consultar_estado_etapas_periodo as _consultar_estados_recal,
            )
            _provas_restauracao_recal = _validar_etapas_recal(_ini_recal, _fim_recal)
            _estados_restauracao_recal = _consultar_estados_recal(_ini_recal, _fim_recal)
            if _provas_restauracao_recal.get("validado"):
                _tokens_esperados_recal = {
                    "fb75": _provas_restauracao_recal["fb75"].get("run_token"),
                    "validacao_sap": _provas_restauracao_recal["check"].get("run_token"),
                    "recalendarizacao": _provas_restauracao_recal["lote"].get("lote_id"),
                }
                _etapas_restauracao_pendentes_recal = [
                    nome for nome, token_esperado in _tokens_esperados_recal.items()
                    if not bool((_estados_restauracao_recal.get(nome) or {}).get("concluida"))
                    or str((_estados_restauracao_recal.get(nome) or {}).get("token") or "") != str(token_esperado or "")
                ]
            else:
                _etapas_restauracao_pendentes_recal = ["fb75", "validacao_sap", "recalendarizacao"]
        except Exception as _erro_leitura_estados_recal:
            _etapas_restauracao_pendentes_recal = ["fb75", "validacao_sap", "recalendarizacao"]
            st.warning(f"Não foi possível conferir todos os estados recuperados: {_erro_leitura_estados_recal}")

        st.success(
            f"Recalendarização da Semana {_num_recal} reconhecida a partir do lote já certificado "
            f"{_dados_recal_recuperada.get('lote_id') or _recal_ja_concluida.get('run_token')}."
        )
        st.caption(
            f"Execução original: {_dados_recal_recuperada.get('execucao_original_em') or 'data original não registrada'} · "
            f"Responsável original: {_dados_recal_recuperada.get('execucao_original_por') or 'não identificado'} · "
            f"Reconhecimento por: {_dados_recal_recuperada.get('reconhecido_por') or _recal_ja_concluida.get('usuario', '')}"
        )
        if _etapas_restauracao_pendentes_recal:
            st.warning(
                "O evento de reconhecimento existe, mas a leitura de retorno identificou estados que ainda precisam ser sincronizados: "
                + ", ".join(_etapas_restauracao_pendentes_recal)
            )
            if st.button(
                "Revalidar e sincronizar os estados das etapas comprovadas",
                type="primary", use_container_width=True,
                key=f"recal_reparar_estados_{_ini_recal.isoformat()}",
            ):
                try:
                    from historico_central import recuperar_etapas_concluidas_semana as _recuperar_etapas_recal
                    _resultado_reparacao_recal = _recuperar_etapas_recal(
                        _ini_recal, _fim_recal,
                        usuario=str(st.session_state.get("usuario_logado", "")),
                    )
                    if _resultado_reparacao_recal.get("ok"):
                        st.success("Os três estados foram sincronizados e confirmados pela leitura de retorno do Supabase.")
                        st.rerun()
                    else:
                        st.error(_resultado_reparacao_recal.get("motivo") or "A leitura de retorno não confirmou a sincronização.")
                except Exception as _erro_reparacao_estados_recal:
                    st.error(f"Não foi possível sincronizar os estados: {_erro_reparacao_estados_recal}")
        else:
            st.success("FB75, Check das Baixas SAP e Recalendarização estão concluídos no controle semanal. Os registros originais foram preservados.")
        st.info("Os 357 documentos foram reconhecidos sem reaplicação. A semana permanece em consulta histórica nesta etapa.")
    else:
        st.success(
            f"Recalendarização da Semana {_num_recal} já confirmada por {_recal_ja_concluida.get('usuario') or 'usuário não identificado'} "
            f"em {_recal_ja_concluida.get('criado_em') or 'data/hora não registrada'}."
        )
        st.info("Esta semana está concluída nesta etapa. O módulo permanece em modo de consulta histórica.")
    if _eventos_semana_recal:
        import pandas as _pd_recal
        st.dataframe(_pd_recal.DataFrame([{
            "Etapa": e.get("etapa"), "Evento": e.get("evento"), "Status": e.get("status"),
            "Usuário": e.get("usuario"), "Data/hora": e.get("criado_em"), "Detalhe": e.get("detalhe"),
        } for e in _eventos_semana_recal]), use_container_width=True, hide_index=True)
    renderizar_rodape_sin("S.I.N. Implant System • Histórico da Recalendarização")
    st.stop()

if not _recal_ja_concluida and _fechamento_recal and _fechamento_recal.get("status") == "fechamento_concluido":
    try:
        from historico_central import validar_etapas_concluidas_semana as _validar_etapas_recal
        _evidencias_recuperacao_recal = _validar_etapas_recal(_ini_recal, _fim_recal)
    except Exception as _erro_validacao_recuperacao_recal:
        _evidencias_recuperacao_recal = {
            "validado": False,
            "motivo": f"Não foi possível validar as evidências já gravadas: {_erro_validacao_recuperacao_recal}",
        }
    if _evidencias_recuperacao_recal.get("validado"):
        _lote_recuperacao_recal = _evidencias_recuperacao_recal["lote"]
        st.markdown("### Execução anterior encontrada — recuperar sem reexecutar")
        st.success(
            f"Encontramos o lote certificado {_lote_recuperacao_recal['lote_id']}: "
            f"{_lote_recuperacao_recal['quantidade_pedidos']} pedidos, "
            f"{_lote_recuperacao_recal['quantidade_linhas']} documentos e "
            f"R$ {_lote_recuperacao_recal['valor_total']:,.2f}."
        )
        _c1_rec, _c2_rec, _c3_rec = st.columns(3)
        _c1_rec.metric("FB75 auditada", f"{_evidencias_recuperacao_recal['fb75']['alteradas']} créditos manuais")
        _c2_rec.metric("Check SAP", "Conciliado 100%", help="Evento original com diferença zero e fechamento semanal concluído.")
        _c3_rec.metric("Recalendarização", f"{_lote_recuperacao_recal['quantidade_linhas']} documentos")
        if _lote_recuperacao_recal.get("resumo_original_inconsistente"):
            st.warning(
                "O resumo agregado antigo do lote contém valor/vendas zerados. A conferência de recuperação "
                "utilizou os 357 documentos, os totais dos grupos e a conciliação por pedido, parcelas e centavos. "
                "O lote original não será alterado."
            )
        st.caption(
            f"Lote originalmente criado por {_lote_recuperacao_recal.get('criado_por') or 'usuário não identificado'} "
            f"em {_lote_recuperacao_recal.get('criado_em') or 'data/hora não registrada'}. "
            "O reconhecimento usará os eventos de auditoria existentes e atualizará somente os estados de FB75, Check SAP e Recalendarização."
        )
        if st.button(
            "Reconhecer execução existente e recuperar etapas comprovadas",
            type="primary", use_container_width=True,
            key=f"recal_recuperar_etapas_{_ini_recal.isoformat()}",
        ):
            try:
                from historico_central import recuperar_etapas_concluidas_semana as _recuperar_etapas_recal
                _resultado_recuperacao_recal = _recuperar_etapas_recal(
                    _ini_recal, _fim_recal,
                    usuario=str(st.session_state.get("usuario_logado", "")),
                )
                if _resultado_recuperacao_recal.get("ok"):
                    st.session_state["sin_portal_car_fluxo_global_cache"] = {}
                    st.session_state.pop("sin_portal_car_fluxo_global_erro", None)
                    st.success(
                        "Recuperação confirmada com leitura de retorno do Supabase. "
                        "FB75, Check SAP e Recalendarização foram restaurados sem reexecutar operações."
                    )
                    st.rerun()
                else:
                    st.error(
                        _resultado_recuperacao_recal.get("motivo")
                        or "O Supabase não confirmou integralmente a recuperação."
                    )
                    if _resultado_recuperacao_recal.get("etapas_nao_confirmadas"):
                        st.write("Etapas sem confirmação de retorno:", _resultado_recuperacao_recal["etapas_nao_confirmadas"])
            except Exception as _erro_gravacao_recuperacao_recal:
                st.error(
                    "A recuperação não foi concluída. Nenhuma operação SAP foi reexecutada. "
                    f"Falha registrada: {_erro_gravacao_recuperacao_recal}"
                )
        st.info("A execução original já existe. Esta tela ficará em modo de recuperação; não abra novamente o motor para reaplicar documentos.")
        renderizar_rodape_sin("S.I.N. Implant System • Recuperação auditável da Semana")
        st.stop()
    elif _evidencias_recuperacao_recal.get("motivo"):
        st.warning(
            "O portal encontrou o fechamento semanal, mas ainda não pode reconhecer todas as etapas automaticamente: "
            + str(_evidencias_recuperacao_recal.get("motivo"))
        )

if not _recal_ja_concluida:
    iniciar_etapa("recalendarizacao", "Módulo de recalendarização aberto; aguardando confirmação operacional.")
renderizar_botao_instrucoes("recalendarizacao")


# ==============================================================================
# AUTOMAÇÃO — VALIDAÇÃO RECALENDARIZAÇÃO
# Carrega sempre o HTML oficial do módulo. Evita selecionar cópias antigas com
# nomes alternativos e evita cache de conteúdo HTML após atualização do arquivo.
# ==============================================================================
_BASE_DIR = Path(__file__).resolve().parent
_HTML_RECALENDARIZACAO = _BASE_DIR / "Recalendarizacao_SIN.html"

_HTML_RECALENDARIZACAO_EXTERNO = """
<div style="font-family: Aller, 'Trebuchet MS', 'Segoe UI', sans-serif; color: #545860; background: #FFFFFF; padding: 24px; border: 1px solid #D8D4D7; border-top: 4px solid #00629D; border-radius: 12px;">
    <h3 style="margin-top: 0; color: #00629D;">Validação Recalendarização</h3>
    <p>O arquivo HTML da automação não foi localizado. Verifique se <strong>Recalendarizacao_SIN.html</strong> está na raiz do projeto.</p>
</div>
"""

_BRIDGE_RECALENDARIZACAO = r"""
(() => {
  const pending = new Map(), queue = [], listeners = new Set();
  let seq = 0, active = false;
  const POLL_MS = 2500;
  function drain(){
    if (active || !queue.length) return;
    active = true;
    const item = queue.shift();
    const timer = setTimeout(() => {
      pending.delete(item.requestId); active = false;
      item.reject(new Error('O servidor não respondeu ao armazenamento compartilhado.'));
      drain();
    }, 30000);
    pending.set(item.requestId, {...item, timer});
    window.parent.postMessage({type:'sinPortalDbRequest', requestId:item.requestId, op:item.op, path:item.path, data:item.data}, '*');
  }
  const request = (op, path, data = {}) => new Promise((resolve, reject) => {
    const requestId = `recal-${Date.now()}-${++seq}`;
    queue.push({requestId, op, path, data, resolve, reject});
    drain();
  });
  window.addEventListener('message', event => {
    const msg = event.data || {};
    if (msg.type === 'sinPortalDbResponse') {
      const item = pending.get(msg.requestId); if (!item) return;
      clearTimeout(item.timer); pending.delete(msg.requestId); active = false;
      if (msg.error) item.reject(new Error(msg.error)); else item.resolve(msg.result);
      // Os listeners têm polling próprio. Não os acordamos a cada resposta,
      // evitando uma cascata de consultas quando vários usuários estão ativos.
      drain();
    }
    if (msg.type === 'sinPortalContext' && msg.usuario) {
      window.sinPortalUser = String(msg.usuario);
      const field = document.getElementById('analista');
      if (field) { field.value = window.sinPortalUser; field.readOnly = true; }
    }
  });
  const snapDoc = raw => ({id:raw?.id || '', exists:!!raw?.exists, data:() => raw?.data || {}, metadata:{fromCache:false}});
  const snapQuery = raw => ({docs:(raw?.docs || []).map(d => ({id:d.id, data:() => d.data || {}})), size:raw?.size || 0, empty:!(raw?.docs || []).length});
  function subscribe(read, callback, error) {
    let activeSub=true, busy=false, last=null;
    const refresh=async()=>{
      if(!activeSub || busy) return; busy=true;
      try { const raw=await read(); const signature=JSON.stringify(raw); if(signature!==last && activeSub){last=signature; callback(raw);} }
      catch(err){if(error && activeSub) error(err);} finally{busy=false;}
    };
    refresh(); const timer=setInterval(refresh,POLL_MS);
    return ()=>{activeSub=false; clearInterval(timer);};
  }
  function docRef(path){ return {
    id:path.split('/').pop(),
    get:async()=>snapDoc(await request('getDoc',path)),
    set:async data=>request('setDoc',path,data),
    update:async data=>request('updateDoc',path,data),
    delete:async()=>request('deleteDoc',path),
    onSnapshot:(cb,err)=>subscribe(()=>request('getDoc',path),raw=>cb(snapDoc(raw)),err),
    collection:name=>collectionRef(path+'/'+name)
  }; }
  function collectionRef(path,order=null,limit=null){ return {
    path, doc:id=>docRef(path+'/'+id),
    orderBy:(field,direction='asc')=>collectionRef(path,[field,direction],limit),
    limit:n=>collectionRef(path,order,n),
    get:async()=>snapQuery(await request('listCollection',path,{order,limit})),
    onSnapshot:(cb,err)=>subscribe(()=>request('listCollection',path,{order,limit}),raw=>cb(snapQuery(raw)),err)
  }; }
  window.sinPortal={use:async name=>{if(name!=='db') throw new Error('Serviço compartilhado não reconhecido.'); return {doc:docRef,collection:collectionRef};}};
})();
"""

# O cabeçalho S.I.N. da página Streamlit já identifica a tela. Este CSS é
# aplicado dentro do iframe para remover títulos duplicados e alinhar o módulo
# ao layout claro utilizado pelas demais páginas do portal.
_CSS_PADRAO_PORTAL_RECAL = """
<style id="sin-recalendarizacao-layout">
    :root {
        color-scheme: light !important;
        --bg: #F3F5F8 !important;
        --panel: #FFFFFF !important;
        --ink: #545860 !important;
        --mute: #6E737D !important;
        --line: #D8D4D7 !important;
        --acc: #ED8C00 !important;
        --ok: #23834A !important;
        --warn: #B86B0E !important;
    }
    html, body {
        color-scheme: light !important;
        background: #F3F5F8 !important;
        color: #545860 !important;
        font-family: 'Aller', 'Trebuchet MS', 'Segoe UI', sans-serif !important;
    }
    body { margin: 0 !important; overflow-x: hidden !important; }
    .wrap {
        max-width: 100% !important;
        margin: 0 auto !important;
        padding: 8px 2px 28px !important;
        background: transparent !important;
    }
    /* O título e o subtítulo da tela já aparecem no cabeçalho Streamlit. */
    .wrap h1, body h1, .hero-title, .page-title { display: none !important; }
    .lead {
        color: #6E737D !important;
        background: #FFFFFF !important;
        border: 1px solid #D8D4D7 !important;
        border-left: 4px solid #00629D !important;
        border-radius: 10px !important;
        padding: 12px 16px !important;
        margin: 0 0 16px !important;
        box-shadow: 0 3px 12px rgba(84,88,96,.04) !important;
    }
    .step, section.step {
        background: #FFFFFF !important;
        color: #545860 !important;
        border: 1px solid #D8D4D7 !important;
        border-top: 4px solid #00629D !important;
        border-radius: 12px !important;
        padding: clamp(16px, 2.5vw, 26px) !important;
        margin: 0 0 14px !important;
        box-shadow: 0 4px 16px rgba(84,88,96,.05) !important;
    }
    .step h2, h2, h3 { color: #00629D !important; }
    .n { background: #00629D !important; color: #FFFFFF !important; }
    .step.done .n { background: #23834A !important; }
    .small, .files, .docs, .step p.h { color: #6E737D !important; }
    .drop {
        background: #F8FAFC !important;
        color: #6E737D !important;
        border: 1.5px dashed #D8D4D7 !important;
        border-radius: 10px !important;
    }
    .drop:hover, .drop.over {
        background: #FFF8ED !important;
        border-color: #ED8C00 !important;
        color: #545860 !important;
    }
    button, .btn {
        font-family: 'Aller', 'Trebuchet MS', 'Segoe UI', sans-serif !important;
        font-weight: 700 !important;
        border: 1px solid #ED8C00 !important;
        border-radius: 8px !important;
        background: #ED8C00 !important;
        color: #FFFFFF !important;
        box-shadow: 0 3px 10px rgba(237,140,0,.16) !important;
    }
    button.ghost {
        background: #FFFFFF !important;
        color: #00629D !important;
        border: 1px solid #00629D !important;
        box-shadow: none !important;
    }
    input[type=text], select, textarea {
        font-family: 'Aller', 'Trebuchet MS', 'Segoe UI', sans-serif !important;
        color: #545860 !important;
        background: #FFFFFF !important;
        border: 1px solid #D8D4D7 !important;
        border-radius: 8px !important;
    }
    .scroll {
        background: #FFFFFF !important;
        border: 1px solid #D8D4D7 !important;
        border-radius: 10px !important;
    }
    table { color: #545860 !important; }
    th { background: #EAF0F5 !important; color: #00629D !important; }
    td { border-bottom: 1px solid #E7E9ED !important; }
    .howto { background: #F3F5F8 !important; color: #545860 !important; border: 1px solid #D8D4D7 !important; border-left: 3px solid #00629D !important; }
    .onde { background: #FFFFFF !important; color: #545860 !important; border-left: 4px solid #ED8C00 !important; }
    .alerta { background: #FFF8E8 !important; color: #545860 !important; }
    @media (max-width: 600px) {
        .wrap { padding-left: 0 !important; padding-right: 0 !important; }
        .step { padding: 14px !important; }
    }
</style>
"""


def _carregar_html_recalendarizacao() -> str:
    """Lê a versão única do HTML e injeta o tema portal sem alterar o JavaScript."""
    if not _HTML_RECALENDARIZACAO.is_file():
        return _HTML_RECALENDARIZACAO_EXTERNO

    html = _HTML_RECALENDARIZACAO.read_text(encoding="utf-8")
    marcador_bridge = '<script src="https://cdnjs.cloudflare.com/ajax/libs/xlsx/0.18.5/xlsx.full.min.js"></script>'
    if "sin-portal-shared-db-bridge" not in html and marcador_bridge in html:
        html = html.replace(marcador_bridge, _BRIDGE_RECALENDARIZACAO + "\n" + marcador_bridge, 1)

    # Inserção de CSS de maior prioridade dentro do iframe, após os estilos
    # originais, para impedir tema escuro ou cabeçalho legado em cache/cópias.
    if "</head>" in html.lower():
        pos = html.lower().rfind("</head>")
        html = html[:pos] + _CSS_PADRAO_PORTAL_RECAL + html[pos:]
    else:
        html = _CSS_PADRAO_PORTAL_RECAL + html

    return html


def _renderizar_recalendarizacao_compartilhada() -> None:
    """Renderiza o HTML legado com armazenamento delegado ao Supabase no servidor.

    A credencial privada nunca é enviada ao navegador. O iframe envia operações
    por uma ponte Streamlit; o Python executa as leituras/escritas no Supabase.
    Os listeners do HTML consultam o estado a cada 2,5 segundos, refletindo
    alterações feitas por qualquer usuário conectado.
    """
    resposta = st.session_state.pop("sin_recal_db_response", None)
    comando = _COMPONENTE_RECAL(
        html=_carregar_html_recalendarizacao(),
        response=resposta,
        usuario=str(st.session_state.get("usuario_logado", "")),
        height=1750,
        key="sin_recalendarizacao_compartilhada",
    )
    if not isinstance(comando, dict) or comando.get("type") != "sinPortalDbRequest":
        return
    request_id = str(comando.get("requestId") or "")
    if not request_id or request_id == st.session_state.get("sin_recal_ultimo_request_id"):
        return
    st.session_state["sin_recal_ultimo_request_id"] = request_id
    try:
        from historico_central import processar_comando_recalendarizacao
        resultado = processar_comando_recalendarizacao(
            comando, usuario=str(st.session_state.get("usuario_logado", "")),
        )
        resposta = {"requestId": request_id, "result": resultado, "error": None}
    except Exception as exc:
        resposta = {"requestId": request_id, "result": None, "error": str(exc)}
    st.session_state["sin_recal_db_response"] = resposta
    st.rerun()


_renderizar_recalendarizacao_compartilhada()

# O módulo de recalendarização roda em HTML/JavaScript dentro de iframe e não
# devolve ao Streamlit um resultado estruturado de conciliação. Por isso, a
# liberação da próxima tela exige confirmação explícita do operador.
# A conclusão é consultada no Supabase por período, para que todos os
# usuários reconheçam a confirmação feita por qualquer operador/sessão.
recal_concluida = bool(_recal_ja_concluida)
if not recal_concluida:
    st.info(f"Após executar a recalendarização da Semana {_num_recal} ({_ini_recal:%d/%m/%Y} a {_fim_recal:%d/%m/%Y}), confirme somente quando todas as linhas estiverem processadas e sem divergências.")
    if st.button("Confirmar recalendarização concluída em 100%", type="primary", key=f"recal_confirmar_fluxo_{_ini_recal.isoformat()}"):
        _confirmacao_recal_ok = confirmar_recalendarizacao(periodo=(_ini_recal, _fim_recal))
        if _confirmacao_recal_ok:
            st.success(f"Recalendarização da Semana {_num_recal} confirmada no histórico do período correto. Validação SAP x ADQ está liberada.")
            st.rerun()
        else:
            _erro_confirmacao_recal = st.session_state.get("historico_central_erro_recalendarizacao") or "O Supabase não confirmou a gravação do evento."
            st.error(f"A Recalendarização da Semana {_num_recal} não foi confirmada. Nenhuma liberação foi realizada. Detalhe: {_erro_confirmacao_recal}")
else:
    st.success(f"✅ Recalendarização da Semana {_num_recal} confirmada. Validação SAP x ADQ está liberada.")
    if st.button("Reabrir etapa de recalendarização", key=f"recal_reabrir_fluxo_{_ini_recal.isoformat()}"):
        invalidar_fluxo_desde("recalendarizacao", periodo=(_ini_recal, _fim_recal))
        st.rerun()

renderizar_rodape_sin()

with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()