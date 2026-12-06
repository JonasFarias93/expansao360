# web/historico/services/ativos.py
"""
Regras comuns de ativo para a Central de Histórico (RF-11).
docs/historico/CONTRATO_DADOS_HISTORICO.md §3

- Identidade do ativo: código sem espaços, maiúsculo — a mesma chave do domínio (ADR-076).
- Só Chamado FINALIZADO move o ativo:
    ENVIO → loja do Chamado
    RETORNO com item RETORNADO → MATRIZ
    RETORNO com item NAO_RETORNADO → não move
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from chamados.models import Chamado, InstalacaoItem
from django.db.models import QuerySet
from django.db.models.functions import Trim, Upper

MATRIZ = "MATRIZ"


def chave_ativo(codigo: str | None) -> str:
    return (codigo or "").strip().upper()


def itens_rastreaveis() -> QuerySet[InstalacaoItem]:
    """Itens com ativo, anotados com a chave normalizada (`_chave`)."""
    return (
        InstalacaoItem.objects.filter(tem_ativo=True)
        .exclude(ativo__regex=r"^\s*$")
        .annotate(_chave=Upper(Trim("ativo")))
    )


def destino_efetivo(item: InstalacaoItem, chamado: Chamado) -> str | None:
    """Para onde o item moveu o ativo. None = não move."""
    if chamado.status != Chamado.Status.FINALIZADO:
        return None
    if chamado.tipo == Chamado.Tipo.ENVIO:
        return chamado.loja.codigo
    if item.status_retorno == InstalacaoItem.StatusRetorno.RETORNADO:
        return MATRIZ
    return None


def ordem_do_chamado(chamado: Chamado) -> tuple[datetime, int]:
    """Ordem cronológica de uma movimentação (empate: maior id)."""
    return (chamado.finalizado_em or chamado.criado_em, chamado.pk)


@dataclass(frozen=True)
class Localizacao:
    destino: str  # código da loja ou MATRIZ
    chamado_id: int
    desde: datetime


def localizacoes_atuais(chaves: Iterable[str]) -> dict[str, Localizacao]:
    """Localização efetiva atual de cada ativo (por chave), considerando todas as lojas."""
    chaves = {chave_ativo(c) for c in chaves if chave_ativo(c)}
    if not chaves:
        return {}

    itens = (
        itens_rastreaveis()
        .filter(_chave__in=chaves, chamado__status=Chamado.Status.FINALIZADO)
        .select_related("chamado", "chamado__loja")
    )

    melhor: dict[str, tuple[tuple, Localizacao]] = {}
    for item in itens:
        destino = destino_efetivo(item, item.chamado)
        if destino is None:
            continue
        ordem = ordem_do_chamado(item.chamado)
        atual = melhor.get(item._chave)
        if atual is None or ordem > atual[0]:
            melhor[item._chave] = (
                ordem,
                Localizacao(
                    destino=destino, chamado_id=item.chamado_id, desde=ordem[0]
                ),
            )
    return {chave: loc for chave, (_, loc) in melhor.items()}
