"""
Máquina de estados do Chamado (ADR-078).

Único lugar que muda `Chamado.status`. Cada transição permitida tem um gate
(`chamados.services.gates`); `transicionar` trava a linha, confere a origem no banco,
consulta o gate, grava o novo status e registra um `ChamadoEventoStatus`.

Capability fica na view: `chamados/` não importa `iam/`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from chamados.models import Chamado, ChamadoEventoStatus
from chamados.services import gates
from chamados.services.finalizacao import (
    Pendencia,
    ValidacaoFinalizacao,
    validar_finalizacao,
)

S = Chamado.Status

GateFn = Callable[[Chamado, str], gates.Pendencias]


def _sem_observacao(gate: Callable[[Chamado], gates.Pendencias]) -> GateFn:
    return lambda chamado, _obs: gate(chamado)


def _finalizar_retorno(chamado: Chamado, _obs: str) -> gates.Pendencias:
    # RETORNO não passa por NF/coleta de saída: finaliza a partir da execução
    if chamado.tipo != Chamado.Tipo.RETORNO:
        return [
            Pendencia(
                code="FLUXO_ENVIO_EXIGE_COLETA",
                message="Chamado de ENVIO só finaliza a partir de Aguardando coleta.",
            )
        ]
    return gates.gate_finalizacao(chamado)


STATUS_CANCELAVEIS = (
    S.EM_ABERTURA,
    S.ABERTO,
    S.EM_EXECUCAO,
    S.AGUARDANDO_NF,
    S.AGUARDANDO_COLETA,
)

TRANSICOES: dict[tuple[str, str], GateFn] = {
    (S.EM_ABERTURA, S.ABERTO): _sem_observacao(gates.gate_abertura),
    (S.ABERTO, S.EM_EXECUCAO): _sem_observacao(gates.gate_1),
    (S.EM_EXECUCAO, S.AGUARDANDO_NF): _sem_observacao(gates.gate_2),
    (S.AGUARDANDO_NF, S.AGUARDANDO_COLETA): _sem_observacao(gates.gate_3),
    (S.AGUARDANDO_COLETA, S.FINALIZADO): _sem_observacao(gates.gate_finalizacao),
    (S.EM_EXECUCAO, S.FINALIZADO): _finalizar_retorno,
    **{(origem, S.CANCELADO): gates.gate_cancelamento for origem in STATUS_CANCELAVEIS},
}


# ------------------------------------------------------------------ erros
class TransicaoBloqueada(ValidationError):
    """O gate da transição devolveu pendências."""

    def __init__(self, pendencias: gates.Pendencias):
        self.pendencias = list(pendencias)
        super().__init__([p.message for p in self.pendencias])


class TransicaoInvalida(ValidationError):
    """Não existe transição da origem para o destino."""


class ChamadoEncerrado(ValidationError):
    """Chamado FINALIZADO ou CANCELADO: não aceita alteração (§10.1)."""


# ------------------------------------------------------------------ API
def garantir_editavel(chamado: Chamado) -> None:
    """Guard único para views de escrita: levanta ChamadoEncerrado em FINALIZADO/CANCELADO."""
    if chamado.encerrado:
        raise ChamadoEncerrado(
            f"Chamado {chamado.get_status_display().lower()}. Não é possível alterar."
        )


def pendencias_da_transicao(chamado: Chamado, destino: str, observacao: str = "") -> gates.Pendencias:
    """Consulta o gate sem mudar nada (para a tela mostrar o que falta)."""
    gate = TRANSICOES.get((str(chamado.status), str(destino)))
    if gate is None:
        return [
            Pendencia(
                code="TRANSICAO_INVALIDA",
                message=f"Não há transição de {chamado.status} para {destino}.",
            )
        ]
    return gate(chamado, observacao)


@transaction.atomic
def transicionar(
    chamado: Chamado,
    destino: str,
    usuario=None,
    *,
    observacao: str = "",
    campos: Iterable[str] = (),
) -> ChamadoEventoStatus:
    """
    Leva o Chamado para `destino` se a transição existir e o gate liberar.

    - Trava a linha e lê o status atual do banco (a origem é a do banco, não a da memória).
    - O gate avalia o objeto em memória: dados ainda não salvos (ex.: contábil digitado)
      contam, e são gravados junto quando listados em `campos`.
    - Grava status (+ datas de finalização/cancelamento) e um ChamadoEventoStatus.
    """
    atual = (
        Chamado.objects.select_for_update().values_list("status", flat=True).get(pk=chamado.pk)
    )
    chamado.status = atual
    garantir_editavel(chamado)

    gate = TRANSICOES.get((str(atual), str(destino)))
    if gate is None:
        raise TransicaoInvalida(f"Não há transição de {atual} para {destino}.")

    pendencias = gate(chamado, observacao)
    if pendencias:
        raise TransicaoBloqueada(pendencias)

    update_fields = ["status", *campos]
    agora = timezone.now()
    chamado.status = destino
    if destino == S.FINALIZADO:
        chamado.finalizado_em = agora
        update_fields.append("finalizado_em")
    elif destino == S.CANCELADO:
        chamado.cancelado_em = agora
        chamado.cancelado_por = usuario
        chamado.motivo_cancelamento = observacao.strip()
        update_fields += ["cancelado_em", "cancelado_por", "motivo_cancelamento"]

    chamado.save(update_fields=list(dict.fromkeys(update_fields)))

    return ChamadoEventoStatus.objects.create(
        chamado=chamado,
        de_status=atual,
        para_status=destino,
        usuario=usuario if getattr(usuario, "pk", None) else None,
        observacao=observacao.strip()[:255],
    )


def finalizar_chamado(chamado: Chamado, usuario=None) -> ValidacaoFinalizacao:
    """
    Finalização (D1: ação própria, depois de confirmar a coleta).
    Devolve a validação estruturada (gerais/fiscais/coleta/itens) para a tela; sem
    pendências, transiciona para FINALIZADO (grava finalizado_em e o evento).
    Levanta TransicaoInvalida se a origem não permite finalizar.
    """
    result = validar_finalizacao(chamado)
    if result.ok:
        transicionar(chamado, S.FINALIZADO, usuario)
    return result


def aceita_nf_saida(status: str) -> bool:
    """A NF de saída só é registrada a partir de AGUARDANDO_NF (depois do Gate 2)."""
    return str(status) in {S.AGUARDANDO_NF, S.AGUARDANDO_COLETA, S.FINALIZADO}


def avancar_no_salvar(chamado: Chamado, usuario=None) -> list[ChamadoEventoStatus]:
    """
    "Salvar execução" (ADR-078, substitui recalcular_status/ADR-044).

    Tenta as transições do fluxo ENVIO em ordem, cada uma pelo seu gate, e para no
    primeiro bloqueio — nenhum gate é pulado:
      ABERTO → EM_EXECUCAO (sempre, no primeiro salvar)
      EM_EXECUCAO → AGUARDANDO_NF (se o contábil foi informado)
      AGUARDANDO_NF → AGUARDANDO_COLETA (se a NF foi informada, ou há DEC sem NF — D2)
    Contábil/NF em memória entram no gate e são gravados com a transição.
    EM_ABERTURA, encerrados e status posteriores não mudam. Devolve os eventos gravados.
    """
    eventos: list[ChamadoEventoStatus] = []
    if chamado.encerrado or chamado.status == S.EM_ABERTURA:
        return eventos

    passos = (
        (S.ABERTO, S.EM_EXECUCAO, True, ()),
        (S.EM_EXECUCAO, S.AGUARDANDO_NF, bool((chamado.contabilidade_numero or "").strip()),
         ("contabilidade_numero",)),
        (S.AGUARDANDO_NF, S.AGUARDANDO_COLETA,
         bool((chamado.nf_saida_numero or "").strip()) or gates.usa_dec(chamado),
         ("contabilidade_numero", "nf_saida_numero")),
    )
    for origem, destino, informado, campos in passos:
        if chamado.status != origem or not informado:
            continue
        try:
            eventos.append(transicionar(chamado, destino, usuario, campos=campos))
        except TransicaoBloqueada:
            break
    return eventos


@transaction.atomic
def confirmar_coleta(chamado: Chamado, usuario=None) -> None:
    """D1: registra quem/quando confirmou a coleta; a finalização é outra ação."""
    Chamado.objects.select_for_update().filter(pk=chamado.pk).exists()
    garantir_editavel(chamado)
    pendencias = gates.gate_confirmar_coleta(chamado)
    if pendencias:
        raise TransicaoBloqueada(pendencias)
    chamado.coleta_confirmada = True
    chamado.coleta_confirmada_em = timezone.now()
    chamado.coleta_confirmada_por = usuario if getattr(usuario, "pk", None) else None
    chamado.save(update_fields=["coleta_confirmada", "coleta_confirmada_em", "coleta_confirmada_por"])


# Próxima etapa do fluxo principal, para a tela mostrar o que falta (RF-06)
_PROXIMA_ETAPA = {
    S.ABERTO: S.EM_EXECUCAO,
    S.EM_EXECUCAO: S.AGUARDANDO_NF,
    S.AGUARDANDO_NF: S.AGUARDANDO_COLETA,
    S.AGUARDANDO_COLETA: S.FINALIZADO,
}


def proxima_etapa(chamado: Chamado) -> tuple[str | None, gates.Pendencias]:
    """(destino, pendências do gate). Encerrado ou em abertura: (None, [])."""
    destino = _PROXIMA_ETAPA.get(str(chamado.status))
    if destino is None:
        return None, []
    if chamado.tipo == Chamado.Tipo.RETORNO and destino == S.AGUARDANDO_NF:
        destino = S.FINALIZADO
    return destino, pendencias_da_transicao(chamado, destino)
