# web/historico/services/perfil_loja.py
"""
Perfil histórico da Loja (RF-09) — serviço de leitura.

Consolida, sem escrever nada:
- identificação da loja (cadastro/)
- Chamados da loja, inclusive em andamento (chamados/, ao vivo)
- contexto de projeto preservado do encerramento (historico.HistoricoExecucao)
- sessões de execução (execucao/)
- ativos enviados, retornados, na loja e em trânsito

Regras: docs/historico/CONTRATO_DADOS_HISTORICO.md
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from cadastro.models import Loja
from chamados.models import Chamado, ChamadoStatusLog, EvidenciaChamado, InstalacaoItem
from django.db.models import Prefetch
from django.utils import timezone
from execucao.models import ExecutionSession, ExecutionSessionLog

from historico.models import HistoricoExecucao
from historico.services.eventos import (
    EventoHistorico,
    TipoEvento,
    nome_usuario,
    ordenar_eventos,
)

MATRIZ = "MATRIZ"
PROJETO_AVULSO = "Avulso"
ULTIMAS_MOVIMENTACOES = 10

_STATUS_ENCERRADOS = (Chamado.Status.FINALIZADO, Chamado.Status.CANCELADO)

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


# =========================
# estruturas de leitura
# =========================
@dataclass(frozen=True)
class ChamadoResumo:
    id: int
    protocolo: str
    tipo: str
    tipo_label: str
    status: str
    status_label: str
    criado_em: datetime
    finalizado_em: datetime | None
    cancelado_em: datetime | None
    projeto_codigo: str
    projeto_nome: str
    subprojeto_nome: str
    nf_saida_numero: str
    origem_id: int | None
    origem_protocolo: str
    contexto_do_encerramento: bool  # projeto veio do snapshot do encerramento

    @property
    def finalizado(self) -> bool:
        return self.status == Chamado.Status.FINALIZADO

    @property
    def em_andamento(self) -> bool:
        return self.status not in _STATUS_ENCERRADOS


@dataclass(frozen=True)
class MovimentoAtivo:
    ativo: str
    numero_serie: str
    equipamento: str
    tipo_equipamento: str
    direcao: str  # ENVIO | RETORNO
    chamado_id: int
    protocolo: str
    data: datetime | None
    status_chamado_label: str = ""


@dataclass
class ProjetoAtendimento:
    codigo: str
    nome: str
    chamados: list[ChamadoResumo] = field(default_factory=list)

    @property
    def total_chamados(self) -> int:
        return len(self.chamados)

    @property
    def _datas_atendimento(self) -> list[datetime]:
        return [
            c.finalizado_em for c in self.chamados if c.finalizado and c.finalizado_em
        ]

    @property
    def primeiro_atendimento(self) -> datetime | None:
        datas = self._datas_atendimento
        return min(datas) if datas else None

    @property
    def ultimo_atendimento(self) -> datetime | None:
        datas = self._datas_atendimento
        return max(datas) if datas else None


@dataclass(frozen=True)
class IndicadoresLoja:
    total_chamados: int
    finalizados: int
    em_andamento: int
    cancelados: int
    total_projetos: int
    primeiro_atendimento: datetime | None
    ultimo_atendimento: datetime | None
    dias_desde_ultimo: int | None


@dataclass(frozen=True)
class EquipamentosLoja:
    enviados: list[MovimentoAtivo]
    retornados: list[MovimentoAtivo]
    na_loja: list[MovimentoAtivo]  # última movimentação efetiva = ENVIO para esta loja
    em_transito: list[MovimentoAtivo]
    ultimas_movimentacoes: list[MovimentoAtivo]


@dataclass(frozen=True)
class PerfilLoja:
    loja: Loja
    indicadores: IndicadoresLoja
    chamados: list[ChamadoResumo]
    projetos: list[ProjetoAtendimento]
    equipamentos: EquipamentosLoja
    eventos: list[EventoHistorico]


# =========================
# API
# =========================
def montar_perfil_loja(loja: Loja, *, agora: datetime | None = None) -> PerfilLoja:
    """Monta o perfil histórico da loja. Somente leitura."""
    agora = agora or timezone.now()

    chamados = _carregar_chamados(loja)
    snapshots = {
        h.chamado_id: h
        for h in HistoricoExecucao.objects.filter(
            chamado_id__in=[c.pk for c in chamados]
        )
    }

    resumos = [_resumir(c, snapshots.get(c.pk)) for c in chamados]
    projetos = _agrupar_projetos(resumos)

    return PerfilLoja(
        loja=loja,
        indicadores=_indicadores(resumos, projetos, agora),
        chamados=resumos,
        projetos=projetos,
        equipamentos=_equipamentos(loja, chamados),
        eventos=ordenar_eventos(_eventos(loja, chamados)),
    )


# =========================
# carga
# =========================
def _carregar_chamados(loja: Loja) -> list[Chamado]:
    return list(
        Chamado.objects.filter(loja=loja)
        .select_related(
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


def _resumir(chamado: Chamado, snapshot: HistoricoExecucao | None) -> ChamadoResumo:
    if snapshot is not None:
        projeto_codigo = snapshot.projeto_codigo
        projeto_nome = snapshot.projeto_nome
        subprojeto_nome = snapshot.subprojeto_nome
    else:
        projeto_codigo = chamado.projeto.codigo if chamado.projeto else ""
        projeto_nome = chamado.projeto.nome if chamado.projeto else ""
        subprojeto_nome = chamado.subprojeto.nome if chamado.subprojeto else ""

    origem = chamado.chamado_origem
    return ChamadoResumo(
        id=chamado.pk,
        protocolo=chamado.protocolo,
        tipo=chamado.tipo,
        tipo_label=chamado.get_tipo_display(),
        status=chamado.status,
        status_label=chamado.get_status_display(),
        criado_em=chamado.criado_em,
        finalizado_em=chamado.finalizado_em,
        cancelado_em=chamado.cancelado_em,
        projeto_codigo=projeto_codigo,
        projeto_nome=projeto_nome or PROJETO_AVULSO,
        subprojeto_nome=subprojeto_nome,
        nf_saida_numero=chamado.nf_saida_numero or "",
        origem_id=origem.pk if origem else None,
        origem_protocolo=origem.protocolo if origem else "",
        contexto_do_encerramento=snapshot is not None,
    )


# =========================
# projetos e indicadores
# =========================
def _agrupar_projetos(resumos: list[ChamadoResumo]) -> list[ProjetoAtendimento]:
    grupos: dict[str, ProjetoAtendimento] = {}
    # resumos vêm do mais recente para o mais antigo: o primeiro nome visto é o mais recente
    for r in resumos:
        chave = r.projeto_codigo or PROJETO_AVULSO
        if chave not in grupos:
            grupos[chave] = ProjetoAtendimento(
                codigo=r.projeto_codigo, nome=r.projeto_nome
            )
        grupos[chave].chamados.append(r)

    def ordem(p: ProjetoAtendimento):
        ultimo = p.ultimo_atendimento or max(c.criado_em for c in p.chamados)
        return ultimo

    return sorted(grupos.values(), key=ordem, reverse=True)


def _indicadores(
    resumos: list[ChamadoResumo], projetos: list[ProjetoAtendimento], agora: datetime
) -> IndicadoresLoja:
    finalizados = [r for r in resumos if r.finalizado and r.finalizado_em]
    datas = [r.finalizado_em for r in finalizados]
    ultimo = max(datas) if datas else None
    return IndicadoresLoja(
        total_chamados=len(resumos),
        finalizados=len(finalizados),
        em_andamento=sum(1 for r in resumos if r.em_andamento),
        cancelados=sum(1 for r in resumos if r.status == Chamado.Status.CANCELADO),
        total_projetos=sum(1 for p in projetos if p.codigo),
        primeiro_atendimento=min(datas) if datas else None,
        ultimo_atendimento=ultimo,
        dias_desde_ultimo=(agora - ultimo).days if ultimo else None,
    )


# =========================
# equipamentos
# =========================
def _movimento(item: InstalacaoItem, chamado: Chamado) -> MovimentoAtivo:
    return MovimentoAtivo(
        ativo=item.ativo.strip(),
        numero_serie=item.numero_serie or "",
        equipamento=item.equipamento_nome,
        tipo_equipamento=item.tipo,
        direcao=chamado.tipo,
        chamado_id=chamado.pk,
        protocolo=chamado.protocolo,
        data=chamado.finalizado_em,
        status_chamado_label=chamado.get_status_display(),
    )


def _destino_efetivo(item: InstalacaoItem, chamado: Chamado) -> str | None:
    """
    Para onde o item moveu o ativo (CONTRATO §3). None = não move.
    Só Chamado FINALIZADO move ativo.
    """
    if chamado.status != Chamado.Status.FINALIZADO:
        return None
    if chamado.tipo == Chamado.Tipo.ENVIO:
        return chamado.loja.codigo
    if item.status_retorno == InstalacaoItem.StatusRetorno.RETORNADO:
        return MATRIZ
    return None


def _equipamentos(loja: Loja, chamados: list[Chamado]) -> EquipamentosLoja:
    enviados: list[MovimentoAtivo] = []
    retornados: list[MovimentoAtivo] = []
    em_transito: list[MovimentoAtivo] = []

    for chamado in chamados:
        for item in chamado.itens.all():
            if not (item.tem_ativo and (item.ativo or "").strip()):
                continue
            mov = _movimento(item, chamado)
            if chamado.status == Chamado.Status.FINALIZADO:
                if chamado.tipo == Chamado.Tipo.ENVIO:
                    enviados.append(mov)
                elif item.status_retorno == InstalacaoItem.StatusRetorno.RETORNADO:
                    retornados.append(mov)
            elif chamado.status != Chamado.Status.CANCELADO:
                em_transito.append(mov)

    na_loja = _ativos_na_loja(loja, enviados)

    def por_data(m: MovimentoAtivo):
        return (m.data or timezone.now(), m.chamado_id)

    return EquipamentosLoja(
        enviados=enviados,
        retornados=retornados,
        na_loja=na_loja,
        em_transito=em_transito,
        ultimas_movimentacoes=sorted(enviados + retornados, key=por_data, reverse=True)[
            :ULTIMAS_MOVIMENTACOES
        ],
    )


def _ativos_na_loja(loja: Loja, enviados: list[MovimentoAtivo]) -> list[MovimentoAtivo]:
    """
    Ativos cuja última movimentação efetiva, em qualquer loja, é o ENVIO para esta loja.
    """
    codigos = {m.ativo for m in enviados}
    if not codigos:
        return []

    itens = InstalacaoItem.objects.filter(
        ativo__in=codigos,
        tem_ativo=True,
        chamado__status=Chamado.Status.FINALIZADO,
    ).select_related("chamado", "chamado__loja")

    ultimo: dict[str, tuple[tuple, str, int]] = {}
    for item in itens:
        destino = _destino_efetivo(item, item.chamado)
        if destino is None:
            continue
        chave = (item.chamado.finalizado_em or item.chamado.criado_em, item.chamado_id)
        codigo = item.ativo.strip()
        atual = ultimo.get(codigo)
        if atual is None or chave > atual[0]:
            ultimo[codigo] = (chave, destino, item.chamado_id)

    resultado = []
    vistos: set[str] = set()
    for mov in sorted(enviados, key=lambda m: (m.data, m.chamado_id), reverse=True):
        if mov.ativo in vistos:
            continue
        registro = ultimo.get(mov.ativo)
        if registro and registro[1] == loja.codigo and registro[2] == mov.chamado_id:
            resultado.append(mov)
            vistos.add(mov.ativo)
    return resultado


# =========================
# linha do tempo
# =========================
def _autor_da_abertura(chamado: Chamado) -> str:
    for log in chamado.status_logs.all():
        if not log.de_status:
            return nome_usuario(log.usuario)
    return ""


def _eventos(loja: Loja, chamados: list[Chamado]) -> list[EventoHistorico]:
    eventos: list[EventoHistorico] = []
    for c in chamados:
        base = {
            "chamado_id": c.pk,
            "protocolo": c.protocolo,
            "loja_codigo": loja.codigo,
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
