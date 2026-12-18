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

# A Recalendarização só abre depois do fechamento no Check das Baixas. A seleção
# local da semana é usada para não gravar a conclusão na semana global de outro operador.
try:
    import datetime as _dt_recal
    from historico_relatorio_semanal import periodo_semanal_mes as _periodo_semana_recal, hoje_sao_paulo as _hoje_recal
    _ref_recal = None
    _retomada_recal = st.session_state.get("sin_retomada_por_periodo")
    _retomada_recal_valida = (
        _retomada_recal
        if isinstance(_retomada_recal, dict)
        and str(_retomada_recal.get("etapa") or "") == "recalendarizacao"
        else None
    )
    _candidatos_ref_recal = [
        # Só uma navegação explicitamente destinada à Recalendarização tem precedência.
        (_retomada_recal_valida or {}).get("periodo_inicio") if _retomada_recal_valida else None,
        st.session_state.get("vsxadq_data_ref"),
        st.session_state.get("check_baixas_data_ref"),
        st.session_state.get("montagem_relatorio_semana_data_ref"),
    ]
    for _candidato_recal in _candidatos_ref_recal:
        if not _candidato_recal:
            continue
        try:
            _ref_recal = _candidato_recal if isinstance(_candidato_recal, _dt_recal.date) else _dt_recal.date.fromisoformat(str(_candidato_recal)[:10])
            break
        except Exception:
            continue
    _ref_recal = _ref_recal or _hoje_recal()
    _ini_recal, _fim_recal, _num_recal = _periodo_semana_recal(_ref_recal)
    from fechamento_central import consultar_fechamento_semanal as _consultar_fechamento_recal, consultar_eventos_semana as _eventos_recal
    _fechamento_recal = _consultar_fechamento_recal(_ini_recal, _fim_recal)
    _eventos_semana_recal = _eventos_recal(_ini_recal, _fim_recal)
    _recal_ja_concluida = next((
        e for e in reversed(_eventos_semana_recal)
        if e.get("etapa") == "recalendarizacao" and e.get("evento") == "recalendarizacao_confirmada"
        and e.get("status") == "confirmada_pelo_operador"
    ), None)
except Exception as _exc_status_recal:
    _fechamento_recal = None
    _eventos_semana_recal = []
    _recal_ja_concluida = None
    st.warning(f"Não foi possível consultar o estado semanal da Recalendarização: {_exc_status_recal}")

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
    st.page_link("pages/3_Validacao_Baixa_FBL3N_FBL5N.py", label="Ir ao Check das Baixas SAP", icon=":material/checklist:")
    renderizar_rodape_sin("S.I.N. Implant System • Recalendarização aguardando fechamento semanal")
    st.stop()

if _recal_ja_concluida:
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
        confirmar_recalendarizacao(periodo=(_ini_recal, _fim_recal))
        st.success(f"Recalendarização da Semana {_num_recal} confirmada no histórico do período correto. Validação SAP x ADQ está liberada.")
        st.rerun()
else:
    st.success(f"✅ Recalendarização da Semana {_num_recal} confirmada. Validação SAP x ADQ está liberada.")
    if st.button("Reabrir etapa de recalendarização", key=f"recal_reabrir_fluxo_{_ini_recal.isoformat()}"):
        invalidar_fluxo_desde("recalendarizacao", periodo=(_ini_recal, _fim_recal))
        st.rerun()

renderizar_rodape_sin()

with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()