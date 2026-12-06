# web/historico/services/rastreio_ativo.py
"""
Rastreabilidade por ativo (RF-11) — serviço de leitura.

Reconstrói a vida operacional de um ativo a partir dos itens de Chamado:
identificação, localização efetiva, trânsito, participações, ciclos ENVIO→RETORNO,
lojas por onde passou, documentos e inconsistências. Nada é gravado.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from chamados.models import Chamado, EvidenciaChamado, InstalacaoItem
from django.db.models import Prefetch, Q

from historico.services.ativos import (
    MATRIZ,
    chave_ativo,
    destino_efetivo,
    itens_rastreaveis,
)

LIMITE_BUSCA = 20

_ENCERRADOS = (Chamado.Status.FINALIZADO, Chamado.Status.CANCELADO)


# =========================
# estruturas
# =========================
@dataclass(frozen=True)
class Documento:
    tipo_label: str
    criado_em: datetime
    url: str
    descricao: str = ""


@dataclass(frozen=True)
class Participacao:
    """Uma presença do ativo num Chamado."""

    chamado_id: int
    protocolo: str
    tipo: str
    loja_codigo: str
    loja_nome: str
    status: str
    status_label: str
    data: datetime
    desfecho: str
    efetiva: bool
    destino: str  # loja, MATRIZ ou "" (não move)
    numero_serie: str
    mac: str
    equipamento: str
    tipo_equipamento: str
    nf_saida_numero: str
    origem_protocolo: str
    documentos: tuple[Documento, ...] = ()

    @property
    def em_andamento(self) -> bool:
        return self.status not in _ENCERRADOS


@dataclass
class Ciclo:
    loja_codigo: str
    loja_nome: str
    envio: Participacao
    retorno: Participacao | None = None
    encerrado_sem_retorno: bool = False  # saiu da loja sem RETORNO registrado

    @property
    def aberto(self) -> bool:
        return self.retorno is None and not self.encerrado_sem_retorno


@dataclass(frozen=True)
class PassagemLoja:
    loja_codigo: str
    loja_nome: str
    ciclos: int
    primeira_entrada: datetime
    ultima_saida: datetime | None
    ainda_esta: bool


@dataclass(frozen=True)
class LocalizacaoAtivo:
    na_matriz: bool
    loja_codigo: str
    loja_nome: str
    desde: datetime | None
    protocolo: str
    sem_movimentacao: bool  # nenhuma movimentação efetiva registrada


@dataclass
class RastreioAtivo:
    codigo: str
    equipamento: str
    tipo_equipamento: str
    numeros_serie: list[str]
    macs: list[str]
    localizacao: LocalizacaoAtivo
    em_transito: list[Participacao]
    participacoes: list[Participacao]  # mais recente primeiro
    ciclos: list[Ciclo]  # mais recente primeiro
    lojas: list[PassagemLoja]
    alertas: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ResultadoBuscaAtivo:
    codigo: str
    numero_serie: str
    equipamento: str
    ultima_loja: str
    ultimo_protocolo: str


# =========================
# busca
# =========================
def buscar_ativos(
    termo: str, *, limite: int = LIMITE_BUSCA, por: str = "ambos"
) -> list[ResultadoBuscaAtivo]:
    """
    Ativos cujo código e/ou nº de série contém o termo. Um resultado por ativo.
    `por`: "codigo", "serie" ou "ambos".
    """
    termo = (termo or "").strip()
    if not termo:
        return []

    filtro = Q()
    if por in ("codigo", "ambos"):
        filtro |= Q(_chave__contains=termo.upper())
    if por in ("serie", "ambos"):
        filtro |= Q(numero_serie__icontains=termo)

    itens = (
        itens_rastreaveis()
        .filter(filtro)
        .select_related("chamado", "chamado__loja")
        .order_by("-chamado__criado_em", "-chamado_id")
    )

    vistos: dict[str, ResultadoBuscaAtivo] = {}
    for item in itens.iterator():
        if item._chave in vistos:
            continue
        vistos[item._chave] = ResultadoBuscaAtivo(
            codigo=item._chave,
            numero_serie=item.numero_serie or "",
            equipamento=f"{item.equipamento_nome} {item.tipo}".strip(),
            ultima_loja=f"{item.chamado.loja.codigo} — {item.chamado.loja.nome}",
            ultimo_protocolo=item.chamado.protocolo,
        )
        if len(vistos) >= limite:
            break
    return list(vistos.values())


# =========================
# rastreio
# =========================
def montar_rastreio_ativo(codigo: str) -> RastreioAtivo | None:
    """Vida operacional do ativo. None se o ativo nunca apareceu em um Chamado."""
    chave = chave_ativo(codigo)
    if not chave:
        return None

    itens = list(
        itens_rastreaveis()
        .filter(_chave=chave)
        .select_related("chamado", "chamado__loja", "chamado__chamado_origem")
        .prefetch_related(
            Prefetch(
                "chamado__evidencias",
                queryset=EvidenciaChamado.objects.order_by("criado_em", "id"),
            )
        )
    )
    if not itens:
        return None

    participacoes = sorted(
        (_participacao(item) for item in itens),
        key=lambda p: (p.data, p.chamado_id),
        reverse=True,
    )
    cronologico = list(reversed(participacoes))
    efetivas = [p for p in cronologico if p.efetiva]

    ciclos, alertas = _ciclos(efetivas)
    em_transito = [p for p in participacoes if p.em_andamento]
    if len(em_transito) > 1:
        alertas.append(
            "Ativo em mais de um Chamado em andamento: "
            + ", ".join(p.protocolo for p in em_transito)
            + "."
        )

    numeros_serie = _distintos(p.numero_serie for p in participacoes)
    if len(numeros_serie) > 1:
        alertas.append("Mais de um número de série registrado para este ativo.")

    referencia = participacoes[0]
    return RastreioAtivo(
        codigo=chave,
        equipamento=referencia.equipamento,
        tipo_equipamento=referencia.tipo_equipamento,
        numeros_serie=numeros_serie,
        macs=_distintos(p.mac for p in participacoes),
        localizacao=_localizacao(efetivas),
        em_transito=em_transito,
        participacoes=participacoes,
        ciclos=list(reversed(ciclos)),
        lojas=_lojas(ciclos),
        alertas=alertas,
    )


# =========================
# internos
# =========================
def _desfecho(item: InstalacaoItem, chamado: Chamado) -> str:
    if chamado.status == Chamado.Status.CANCELADO:
        return "Cancelado — não movimentou"
    if chamado.status != Chamado.Status.FINALIZADO:
        destino = "a loja" if chamado.tipo == Chamado.Tipo.ENVIO else "a Matriz"
        return f"Em trânsito para {destino}"
    if chamado.tipo == Chamado.Tipo.ENVIO:
        return "Instalado na loja"
    if item.status_retorno == InstalacaoItem.StatusRetorno.NAO_RETORNADO:
        motivo = (item.motivo_nao_retorno or "").strip()
        return "Não retornado — permaneceu na loja" + (f" ({motivo})" if motivo else "")
    return "Retornado à Matriz"


def _participacao(item: InstalacaoItem) -> Participacao:
    chamado = item.chamado
    destino = destino_efetivo(item, chamado)
    data = chamado.finalizado_em or chamado.cancelado_em or chamado.criado_em
    origem = chamado.chamado_origem
    return Participacao(
        chamado_id=chamado.pk,
        protocolo=chamado.protocolo,
        tipo=chamado.tipo,
        loja_codigo=chamado.loja.codigo,
        loja_nome=chamado.loja.nome,
        status=chamado.status,
        status_label=chamado.get_status_display(),
        data=data,
        desfecho=_desfecho(item, chamado),
        efetiva=destino is not None,
        destino=destino or "",
        numero_serie=(item.numero_serie or "").strip(),
        mac=(item.mac or "").strip(),
        equipamento=item.equipamento_nome,
        tipo_equipamento=item.tipo,
        nf_saida_numero=chamado.nf_saida_numero or "",
        origem_protocolo=origem.protocolo if origem else "",
        documentos=tuple(
            Documento(
                tipo_label=ev.get_tipo_display(),
                criado_em=ev.criado_em,
                url=ev.arquivo.url if ev.arquivo else "",
                descricao=ev.descricao,
            )
            for ev in chamado.evidencias.all()
        ),
    )


def _ciclos(efetivas: list[Participacao]) -> tuple[list[Ciclo], list[str]]:
    """Pareia ENVIO → RETORNO em ordem cronológica e aponta inconsistências."""
    ciclos: list[Ciclo] = []
    alertas: list[str] = []
    aberto: Ciclo | None = None

    for p in efetivas:
        if p.destino == MATRIZ:
            if aberto is None:
                alertas.append(f"{p.protocolo}: retorno sem envio anterior registrado.")
                continue
            aberto.retorno = p
            aberto = None
            continue

        if aberto is not None:
            aberto.encerrado_sem_retorno = True
            alertas.append(
                f"{p.protocolo}: enviado para {p.loja_codigo} sem retorno registrado "
                f"de {aberto.loja_codigo} ({aberto.envio.protocolo})."
            )
        aberto = Ciclo(loja_codigo=p.loja_codigo, loja_nome=p.loja_nome, envio=p)
        ciclos.append(aberto)
    return ciclos, alertas


def _localizacao(efetivas: list[Participacao]) -> LocalizacaoAtivo:
    if not efetivas:
        return LocalizacaoAtivo(
            na_matriz=True,
            loja_codigo="",
            loja_nome="",
            desde=None,
            protocolo="",
            sem_movimentacao=True,
        )
    ultima = max(efetivas, key=lambda p: (p.data, p.chamado_id))
    na_matriz = ultima.destino == MATRIZ
    return LocalizacaoAtivo(
        na_matriz=na_matriz,
        loja_codigo="" if na_matriz else ultima.loja_codigo,
        loja_nome="" if na_matriz else ultima.loja_nome,
        desde=ultima.data,
        protocolo=ultima.protocolo,
        sem_movimentacao=False,
    )


def _lojas(ciclos: list[Ciclo]) -> list[PassagemLoja]:
    por_loja: dict[str, list[Ciclo]] = {}
    for c in ciclos:
        por_loja.setdefault(c.loja_codigo, []).append(c)

    passagens = []
    for codigo, cs in por_loja.items():
        saidas = [c.retorno.data for c in cs if c.retorno]
        ainda_la = any(c.aberto for c in cs)
        passagens.append(
            PassagemLoja(
                loja_codigo=codigo,
                loja_nome=cs[-1].loja_nome,
                ciclos=len(cs),
                primeira_entrada=min(c.envio.data for c in cs),
                ultima_saida=max(saidas) if saidas else None,
                ainda_esta=ainda_la,
            )
        )
    return sorted(passagens, key=lambda p: p.primeira_entrada, reverse=True)


def _distintos(valores) -> list[str]:
    vistos: list[str] = []
    for v in valores:
        if v and v not in vistos:
            vistos.append(v)
    return vistos
