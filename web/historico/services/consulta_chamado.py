# web/historico/services/consulta_chamado.py
"""
Consulta por Chamado e por NF (Plano Fase 5) — serviço de leitura.

Chamado: identificação, contexto (projeto preservado do encerramento), itens e ativos,
técnicos e sessões, documento fiscal (NF / Declaração de Conteúdo), evidências,
linha do tempo de status (ADR-078) e Chamados relacionados (origem / retornos).
NF: número de NF de saída → o Chamado dela (o número é único no domínio).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from chamados.models import Chamado, ChamadoStatusLog, EvidenciaChamado, InstalacaoItem
from django.db.models import Q

from historico.models import HistoricoExecucao
from historico.services.ativos import chave_ativo
from historico.services.eventos import EventoHistorico, nome_usuario, ordenar_eventos
from historico.services.linha_do_tempo import (
    chamados_para_historico,
    eventos_de_chamados,
)

LIMITE_BUSCA = 20

TIPOS_NF = (EvidenciaChamado.Tipo.NF_SAIDA, EvidenciaChamado.Tipo.NF_RETORNO)
TIPO_DEC = EvidenciaChamado.Tipo.CARTA_CONTEUDO


# =========================
# estruturas
# =========================
@dataclass(frozen=True)
class ItemConsulta:
    equipamento: str
    tipo: str
    quantidade: int
    rastreavel: bool
    ativo: str
    numero_serie: str
    mac: str
    ip: str
    configuracao: str
    configurado_por: str
    configurado_em: datetime | None
    desfecho_retorno: str
    motivo_nao_retorno: str


@dataclass(frozen=True)
class SessaoConsulta:
    tecnico: str
    inicio: datetime
    fim: datetime | None
    motivo_fim: str

    @property
    def duracao(self) -> timedelta | None:
        return (self.fim - self.inicio) if self.fim else None


@dataclass(frozen=True)
class EvidenciaConsulta:
    tipo: str
    tipo_label: str
    descricao: str
    criado_em: datetime
    criado_por: str
    url: str


@dataclass(frozen=True)
class TransicaoConsulta:
    de_label: str
    para_label: str
    ocorrido_em: datetime
    usuario: str
    origem: str


@dataclass(frozen=True)
class DocumentoFiscal:
    situacao: str  # NF | DEC | PENDENTE
    descricao: str
    nf_numero: str
    contabil_numero: str
    contabil_informado_em: datetime | None
    nf_informada_em: datetime | None


@dataclass(frozen=True)
class ChamadoRelacionado:
    id: int
    protocolo: str
    tipo: str
    status_label: str
    criado_em: datetime


@dataclass
class ConsultaChamado:
    chamado: Chamado
    projeto_nome: str
    subprojeto_nome: str
    kit_nome: str
    contexto_do_encerramento: bool
    imutavel: bool
    itens: list[ItemConsulta]
    tecnicos: list[str]
    sessoes: list[SessaoConsulta]
    fiscal: DocumentoFiscal
    evidencias: list[EvidenciaConsulta]
    transicoes: list[TransicaoConsulta]
    eventos: list[EventoHistorico]
    origem: ChamadoRelacionado | None
    retornos: list[ChamadoRelacionado]

    @property
    def total_ativos(self) -> int:
        return sum(1 for i in self.itens if i.ativo)


@dataclass(frozen=True)
class ResultadoBuscaNF:
    nf_numero: str
    contabil_numero: str
    chamado_id: int
    protocolo: str
    tipo: str
    loja: str
    status_label: str


# =========================
# API
# =========================
def montar_consulta_chamado(chamado_id: int) -> ConsultaChamado | None:
    chamado = chamados_para_historico(Chamado.objects.filter(pk=chamado_id)).first()
    if chamado is None:
        return None

    snapshot = HistoricoExecucao.objects.filter(chamado_id=chamado.pk).first()
    if snapshot is not None:
        projeto_nome, subprojeto_nome, kit_nome = (
            snapshot.projeto_nome,
            snapshot.subprojeto_nome,
            snapshot.kit_nome,
        )
    else:
        projeto_nome = chamado.projeto.nome if chamado.projeto else ""
        subprojeto_nome = chamado.subprojeto.nome if chamado.subprojeto else ""
        kit_nome = chamado.kit.nome if chamado.kit else ""

    itens = list(
        InstalacaoItem.objects.filter(chamado=chamado)
        .select_related("configurado_por")
        .order_by("id")
    )
    sessoes = sorted(
        (
            SessaoConsulta(
                tecnico=nome_usuario(s.usuario),
                inicio=s.started_at,
                fim=s.ended_at,
                motivo_fim=_motivo_fim(s),
            )
            for s in chamado.execution_sessions.all()
        ),
        key=lambda s: s.inicio,
    )
    logs = list(chamado.status_logs.all())

    return ConsultaChamado(
        chamado=chamado,
        projeto_nome=projeto_nome or ("Avulso" if chamado.is_avulso else ""),
        subprojeto_nome=subprojeto_nome,
        kit_nome=kit_nome,
        contexto_do_encerramento=snapshot is not None,
        imutavel=chamado.status == Chamado.Status.FINALIZADO,
        itens=[_item(i) for i in itens],
        tecnicos=_distintos(s.tecnico for s in sessoes),
        sessoes=sessoes,
        fiscal=_fiscal(chamado, logs),
        evidencias=[
            _evidencia(ev) for ev in sorted(chamado.evidencias.all(), key=_ordem_ev)
        ],
        transicoes=[_transicao(log) for log in logs],
        eventos=ordenar_eventos(eventos_de_chamados([chamado])),
        origem=_relacionado(chamado.chamado_origem) if chamado.chamado_origem else None,
        retornos=[
            _relacionado(r) for r in chamado.retornos.order_by("criado_em", "pk")
        ],
    )


def chamado_da_nf(numero: str) -> Chamado | None:
    """Chamado cuja NF de saída é este número (normalizado como no domínio)."""
    numero = normalizar_nf(numero)
    if not numero:
        return None
    return Chamado.objects.filter(nf_saida_numero=numero).first()


def buscar_nf(termo: str, *, limite: int = LIMITE_BUSCA) -> list[ResultadoBuscaNF]:
    """NF de saída ou chamado contábil que contém o termo."""
    termo = (termo or "").strip()
    if not termo:
        return []
    filtro = Q(contabilidade_numero__icontains=termo)
    nf = normalizar_nf(termo)
    if nf:
        filtro |= Q(nf_saida_numero__contains=nf)

    chamados = (
        Chamado.objects.filter(filtro)
        .select_related("loja")
        .order_by("-criado_em", "-pk")[:limite]
    )
    return [
        ResultadoBuscaNF(
            nf_numero=c.nf_saida_numero or "",
            contabil_numero=c.contabilidade_numero or "",
            chamado_id=c.pk,
            protocolo=c.protocolo,
            tipo=c.tipo,
            loja=f"{c.loja.codigo} — {c.loja.nome}",
            status_label=c.get_status_display(),
        )
        for c in chamados
    ]


def normalizar_nf(valor: str | None) -> str:
    """Como o domínio grava a NF de saída: sem espaços; só dígitos são aceitos."""
    texto = "".join((valor or "").split())
    return texto if texto.isdigit() else ""


# =========================
# internos
# =========================
def _item(item: InstalacaoItem) -> ItemConsulta:
    return ItemConsulta(
        equipamento=item.equipamento_nome,
        tipo=item.tipo,
        quantidade=item.quantidade,
        rastreavel=item.tem_ativo,
        ativo=chave_ativo(item.ativo) if item.tem_ativo else "",
        numero_serie=(item.numero_serie or "").strip(),
        mac=(item.mac or "").strip(),
        ip=str(item.ip) if item.ip else "",
        configuracao=item.get_status_configuracao_display()
        if item.deve_configurar
        else "",
        configurado_por=nome_usuario(item.configurado_por),
        configurado_em=item.configurado_em,
        desfecho_retorno=item.get_status_retorno_display()
        if item.status_retorno
        else "",
        motivo_nao_retorno=(item.motivo_nao_retorno or "").strip(),
    )


def _motivo_fim(sessao) -> str:
    if not sessao.ended_reason:
        return "" if sessao.ended_at else "Em andamento"
    if sessao.ended_reason == "FINALIZE":  # valor gravado pela tela de finalização
        return "Finalização"
    return sessao.get_ended_reason_display()


def _ordem_ev(ev: EvidenciaChamado):
    return (ev.criado_em, ev.pk)


def _evidencia(ev: EvidenciaChamado) -> EvidenciaConsulta:
    return EvidenciaConsulta(
        tipo=ev.tipo,
        tipo_label=ev.get_tipo_display(),
        descricao=ev.descricao,
        criado_em=ev.criado_em,
        criado_por=nome_usuario(ev.criado_por),
        url=ev.arquivo.url if ev.arquivo else "",
    )


def _transicao(log: ChamadoStatusLog) -> TransicaoConsulta:
    return TransicaoConsulta(
        de_label=log.de_status_label,
        para_label=log.get_para_status_display(),
        ocorrido_em=log.ocorrido_em,
        usuario=nome_usuario(log.usuario),
        origem=log.origem,
    )


def _fiscal(chamado: Chamado, logs: list[ChamadoStatusLog]) -> DocumentoFiscal:
    """RF-07: NF prevalece; Declaração de Conteúdo substitui quando não há NF."""
    tipos = {ev.tipo for ev in chamado.evidencias.all()}
    nf = (chamado.nf_saida_numero or "").strip()

    if nf or tipos & set(TIPOS_NF):
        situacao = "NF"
        descricao = f"NF {nf}" if nf else "PDF de NF anexado (sem número registrado)"
    elif TIPO_DEC in tipos:
        situacao = "DEC"
        descricao = "Sem NF — Declaração de Conteúdo anexada"
    else:
        situacao = "PENDENTE"
        descricao = "Nenhum documento fiscal registrado"

    def quando(para: str) -> datetime | None:
        datas = [log.ocorrido_em for log in logs if log.para_status == para]
        return datas[-1] if datas else None

    return DocumentoFiscal(
        situacao=situacao,
        descricao=descricao,
        nf_numero=nf,
        contabil_numero=(chamado.contabilidade_numero or "").strip(),
        contabil_informado_em=quando(Chamado.Status.AGUARDANDO_NF),
        nf_informada_em=quando(Chamado.Status.AGUARDANDO_COLETA),
    )


def _relacionado(c: Chamado) -> ChamadoRelacionado:
    return ChamadoRelacionado(
        id=c.pk,
        protocolo=c.protocolo,
        tipo=c.tipo,
        status_label=c.get_status_display(),
        criado_em=c.criado_em,
    )


def _distintos(valores) -> list[str]:
    vistos: list[str] = []
    for v in valores:
        if v and v not in vistos:
            vistos.append(v)
    return vistos
