# web/chamados/services/cancelamento.py
from __future__ import annotations

from django.core.exceptions import ValidationError

from chamados.models import Chamado
from chamados.services.transicoes import STATUS_CANCELAVEIS, transicionar

__all__ = ["STATUS_CANCELAVEIS", "cancelar_chamado"]


def cancelar_chamado(chamado: Chamado, user, motivo: str) -> None:
    """
    Cancela um chamado com motivo obrigatório, pela máquina de estados (ADR-078).
    - Não cancela FINALIZADO nem já CANCELADO.
    - Registra quem cancelou, quando e por quê (no Chamado e no evento de status).
    """
    if chamado.status == Chamado.Status.FINALIZADO:
        raise ValidationError("Chamado finalizado não pode ser cancelado.")

    if chamado.status == Chamado.Status.CANCELADO:
        raise ValidationError("Chamado já está cancelado.")

    transicionar(chamado, Chamado.Status.CANCELADO, user, observacao=motivo or "")
