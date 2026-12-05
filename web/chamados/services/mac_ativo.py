"""
Coleta de MAC de ativos com IP manual (ADR-076).

- Quem coleta: item rastreável, marcado para configurar, de equipamento configurável e com
  item de rede no snapshot (Tipo com regra de rede = IP manual, monitorado via NAC).
- O MAC é opcional, fica no item do Chamado (dono: `chamados/`) junto do Ativo e da Série.
- "Mesmo ativo" entre Chamados = mesmo código de Ativo (sem diferenciar maiúsculas/espaços).
- Um MAC já registrado para outro Ativo é recusado; MAC diferente para o mesmo Ativo é aceito.
- Uma interface por ativo nesta etapa.

Este serviço é o único ponto de gravação de Ativo/Série/MAC usado pelas telas de execução.
"""

from __future__ import annotations

import re

from django.db.models.functions import Trim, Upper

from chamados.models import InstalacaoItem

_SEPARADORES = re.compile(r"[\s:\-.]")
_HEX12 = re.compile(r"^[0-9A-F]{12}$")


class MacInvalido(ValueError):
    pass


def normalizar_mac(valor: str | None) -> str:
    """'aa-bb-cc-dd-ee-ff', 'aabb.ccdd.eeff', 'AABBCCDDEEFF' → 'AA:BB:CC:DD:EE:FF'; vazio → ''."""
    texto = _SEPARADORES.sub("", (valor or "").strip()).upper()
    if not texto:
        return ""
    if not _HEX12.match(texto):
        raise MacInvalido(
            f"MAC '{(valor or '').strip()}' inválido (use 12 dígitos hexadecimais, ex.: AA:BB:CC:DD:EE:FF)."
        )
    return ":".join(texto[i : i + 2] for i in range(0, 12, 2))


def _chave_ativo(ativo: str | None) -> str:
    return (ativo or "").strip().upper()


def _itens_com_chave():
    """Itens anotados com o código do Ativo normalizado (sem espaços, maiúsculo)."""
    return InstalacaoItem.objects.select_related("chamado").annotate(
        _chave=Upper(Trim("ativo"))
    )


def item_coleta_mac(item: InstalacaoItem) -> bool:
    """Item com IP manual: rastreável, no escopo de rede do Chamado e com item de rede no snapshot."""
    return bool(
        item.tem_ativo
        and item.deve_configurar
        and item.equipamento_configuravel
        and (item.chave_item_rede or "").strip()
    )


def mac_registrado(item: InstalacaoItem) -> InstalacaoItem | None:
    """Item mais recente de outro registro do mesmo Ativo que já tem MAC (ou None)."""
    chave = _chave_ativo(item.ativo)
    if not chave:
        return None
    return (
        _itens_com_chave()
        .filter(_chave=chave)
        .exclude(mac="")
        .exclude(pk=item.pk)
        .order_by("-id")
        .first()
    )


def _item_com_mac_de_outro_ativo(
    mac: str, ativo: str, excluir_pk
) -> InstalacaoItem | None:
    return (
        _itens_com_chave()
        .filter(mac=mac)
        .exclude(pk=excluir_pk)
        .exclude(_chave=_chave_ativo(ativo))
        .order_by("-id")
        .first()
    )


def _rotulo(item: InstalacaoItem) -> str:
    return f"{item.equipamento_nome} — {item.tipo}".strip(" —")


def preparar_dados_ativo(
    item: InstalacaoItem,
    *,
    ativo: str | None = None,
    serie: str | None = None,
    mac: str | None = None,
) -> list[str]:
    """
    Aplica Ativo/Série/MAC no item (sem salvar). `None` = campo não enviado (mantém o atual).
    Retorna erros; com erro, o chamador não deve salvar nada.
    """
    if ativo is not None:
        item.ativo = ativo.strip()
    if serie is not None:
        item.numero_serie = serie.strip()
    if mac is None or not item_coleta_mac(item):
        return []

    try:
        normalizado = normalizar_mac(mac)
    except MacInvalido as exc:
        return [f"Item '{_rotulo(item)}': {exc}"]

    if normalizado and not _chave_ativo(item.ativo):
        return [
            f"Item '{_rotulo(item)}': informe o Ativo antes do MAC (o MAC fica vinculado ao Ativo)."
        ]

    if normalizado:
        conflito = _item_com_mac_de_outro_ativo(normalizado, item.ativo, item.pk)
        if conflito is not None:
            return [
                (
                    f"Item '{_rotulo(item)}': o MAC {normalizado} já está registrado para o ativo "
                    f"'{conflito.ativo}' (Chamado {conflito.chamado.protocolo}). Confira o MAC ou o Ativo."
                )
            ]

    item.mac = normalizado
    return []


def anotar_coleta_mac(itens) -> None:
    """Marca em cada item se o campo MAC aparece e qual o MAC já registrado do mesmo Ativo."""
    for item in itens:
        item.coleta_mac = item_coleta_mac(item)
        item.mac_anterior = mac_registrado(item) if item.coleta_mac else None
