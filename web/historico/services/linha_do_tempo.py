# web/historico/services/linha_do_tempo.py
"""
Linha do tempo de Chamados — usada pelo perfil da loja e pela consulta do Chamado.
Contrato do evento: historico.services.eventos. Só fatos com data registrada.
"""

from __future__ import annotations

from collections.abc import Iterable

from chamados.models import Chamado, ChamadoStatusLog, EvidenciaChamado
from django.db.models import Prefetch, QuerySet
from execucao.models import ExecutionSession, ExecutionSessionLog

from historico.services.eventos import EventoHistorico, TipoEvento, nome_usuario

# ADR-078: transições com evento próprio já aparecem como abertura, finalização e cancelamento
_TRANSICOES_COM_EVENTO_PROPRIO = (
    Chamado.Status.EM_ABERTURA,
    Chamado.Status.FINALIZADO,
    Chamado.Status.CANCELADO,
)
_TITULO_TRANSICAO = {
    Chamado.Status.ABERTO: "Liberado para execução (entrou na fila)",
    Chamado.Status.EM_CONFIGURACAO: "Em configuração",
    Chamado.Status.EM_EXECUCAO: "Execução em andamento",
    Chamado.Status.AGUARDANDO_NF: "Liberação de NF (chamado contábil informado)",
    Chamado.Status.AGUARDANDO_COLETA: "NF de saída informada — aguardando coleta",
}


def chamados_para_historico(queryset: QuerySet[Chamado]) -> QuerySet[Chamado]:
    """Carrega o que a linha do tempo e as consultas leem, sem N+1."""
    return (
        queryset.select_related(
            "loja",
            "kit",
            "projeto",
            "subprojeto",
            "chamado_origem",
            "coleta_confirmada_por",
            "cancelado_por",
            "finalizado_por",
        )
        .prefetch_related(
            "itens",
            Prefetch(
                "evidencias",
                queryset=EvidenciaChamado.objects.select_related("criado_por"),
            ),
            Prefetch(
                "status_logs",
                queryset=ChamadoStatusLog.objects.select_related("usuario"),
            ),
            Prefetch(
                "execution_sessions",
                queryset=ExecutionSession.objects.select_related("usuario"),
            ),
            Prefetch(
                "session_logs",
                queryset=ExecutionSessionLog.objects.select_related(
                    "previous_usuario", "new_usuario"
                ),
            ),
        )
        .order_by("-criado_em", "-pk")
    )


def _autor_da_abertura(chamado: Chamado) -> str:
    for log in chamado.status_logs.all():
        if not log.de_status:
            return nome_usuario(log.usuario)
    return ""


def eventos_de_chamados(chamados: Iterable[Chamado]) -> list[EventoHistorico]:
    """Eventos com data registrada dos Chamados (já carregados com chamados_para_historico)."""
    eventos: list[EventoHistorico] = []
    for c in chamados:
        base = {
            "chamado_id": c.pk,
            "protocolo": c.protocolo,
            "loja_codigo": c.loja.codigo,
        }

        eventos.append(
            EventoHistorico(
                id=f"{TipoEvento.CHAMADO_ABERTO.value}:chamado:{c.pk}",
                tipo=TipoEvento.CHAMADO_ABERTO,
                ocorrido_em=c.criado_em,
                titulo=f"Chamado de {c.get_tipo_display().split(' ')[0]} aberto",
                usuario=_autor_da_abertura(c),
                descricao=(
                    f"Retorno de {c.chamado_origem.protocolo}"
                    if c.chamado_origem
                    else ""
                ),
                **base,
            )
        )

        for log in c.status_logs.all():
            if log.para_status in _TRANSICOES_COM_EVENTO_PROPRIO:
                continue
            para = Chamado.Status(log.para_status)
            eventos.append(
                EventoHistorico(
                    id=f"{TipoEvento.STATUS_ALTERADO.value}:statuslog:{log.pk}",
                    tipo=TipoEvento.STATUS_ALTERADO,
                    ocorrido_em=log.ocorrido_em,
                    titulo=_TITULO_TRANSICAO.get(para, f"Status: {para.label}"),
                    descricao=(
                        f"{log.de_status_label} → {para.label}"
                        if log.de_status
                        else para.label
                    ),
                    usuario=nome_usuario(log.usuario),
                    **base,
                )
            )

        for s in c.execution_sessions.all():
            eventos.append(
                EventoHistorico(
                    id=f"{TipoEvento.EXECUCAO_INICIADA.value}:sessao:{s.pk}",
                    tipo=TipoEvento.EXECUCAO_INICIADA,
                    ocorrido_em=s.started_at,
                    titulo="Execução iniciada",
                    usuario=nome_usuario(s.usuario),
                    **base,
                )
            )
            if s.ended_at:
                eventos.append(
                    EventoHistorico(
                        id=f"{TipoEvento.EXECUCAO_ENCERRADA.value}:sessao:{s.pk}",
                        tipo=TipoEvento.EXECUCAO_ENCERRADA,
                        ocorrido_em=s.ended_at,
                        titulo="Sessão de execução encerrada",
                        descricao=s.get_ended_reason_display()
                        if s.ended_reason
                        else "",
                        usuario=nome_usuario(s.usuario),
                        **base,
                    )
                )

        for log in c.session_logs.all():
            anterior = nome_usuario(log.previous_usuario)
            eventos.append(
                EventoHistorico(
                    id=f"{TipoEvento.SESSAO_TRANSFERIDA.value}:sessaolog:{log.pk}",
                    tipo=TipoEvento.SESSAO_TRANSFERIDA,
                    ocorrido_em=log.created_at,
                    titulo="Sessão transferida",
                    descricao=(f"De {anterior}. " if anterior else "")
                    + log.get_reason_display(),
                    usuario=nome_usuario(log.new_usuario),
                    **base,
                )
            )

        for ev in c.evidencias.all():
            eventos.append(
                EventoHistorico(
                    id=f"{TipoEvento.EVIDENCIA_ANEXADA.value}:evidencia:{ev.pk}",
                    tipo=TipoEvento.EVIDENCIA_ANEXADA,
                    ocorrido_em=ev.criado_em,
                    titulo=f"Evidência anexada: {ev.get_tipo_display()}",
                    descricao=ev.descricao,
                    usuario=nome_usuario(ev.criado_por),
                    **base,
                )
            )

        if c.coleta_confirmada_em:
            eventos.append(
                EventoHistorico(
                    id=f"{TipoEvento.COLETA_CONFIRMADA.value}:chamado:{c.pk}",
                    tipo=TipoEvento.COLETA_CONFIRMADA,
                    ocorrido_em=c.coleta_confirmada_em,
                    titulo="Coleta confirmada",
                    usuario=nome_usuario(c.coleta_confirmada_por),
                    **base,
                )
            )

        if c.status == Chamado.Status.FINALIZADO and c.finalizado_em:
            retorno = c.tipo == Chamado.Tipo.RETORNO
            tipo = (
                TipoEvento.RETORNO_FINALIZADO
                if retorno
                else TipoEvento.CHAMADO_FINALIZADO
            )
            eventos.append(
                EventoHistorico(
                    id=f"{tipo.value}:chamado:{c.pk}",
                    tipo=tipo,
                    ocorrido_em=c.finalizado_em,
                    titulo=(
                        "Retorno de equipamentos finalizado"
                        if retorno
                        else "Chamado finalizado"
                    ),
                    descricao=f"NF {c.nf_saida_numero}" if c.nf_saida_numero else "",
                    usuario=nome_usuario(c.finalizado_por),
                    **base,
                )
            )

        if c.status == Chamado.Status.CANCELADO and c.cancelado_em:
            eventos.append(
                EventoHistorico(
                    id=f"{TipoEvento.CHAMADO_CANCELADO.value}:chamado:{c.pk}",
                    tipo=TipoEvento.CHAMADO_CANCELADO,
                    ocorrido_em=c.cancelado_em,
                    titulo="Chamado cancelado",
                    descricao=c.motivo_cancelamento,
                    usuario=nome_usuario(c.cancelado_por),
                    **base,
                )
            )
    return eventos
