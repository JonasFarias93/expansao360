"""
Configuração do item do Chamado (ADR-077).

`status_configuracao` é a fonte da verdade. `configurado_em` / `configurado_por` são a autoria da
passagem para CONFIGURADO e só existem enquanto o status é CONFIGURADO. Toda mudança passa por aqui
e gera `ItemConfiguracaoLog`.
"""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.utils import timezone

from chamados.models import InstalacaoItem, ItemConfiguracaoLog, StatusConfiguracao

_CAMPOS = ["status_configuracao", "configurado_em", "configurado_por"]


def _usuario(user):
    return user if getattr(user, "is_authenticated", False) else None


def definir_status(
    item: InstalacaoItem, user, status: str, motivo: str = ""
) -> InstalacaoItem:
    """Muda o status do item mantendo a autoria coerente. Sair de CONFIGURADO exige motivo."""
    if status not in StatusConfiguracao.values:
        raise ValidationError("Status de configuração inválido.")

    motivo = (motivo or "").strip()
    atual = item.status_configuracao
    if status == atual:
        return item
    if atual == StatusConfiguracao.CONFIGURADO and not motivo:
        raise ValidationError("Informe o motivo para desfazer a configuração do item.")

    item.status_configuracao = status
    if status == StatusConfiguracao.CONFIGURADO:
        item.configurado_em = timezone.now()
        item.configurado_por = _usuario(user)
    else:
        item.configurado_em = None
        item.configurado_por = None
    item.save(update_fields=_CAMPOS)

    ItemConfiguracaoLog.objects.create(
        item=item,
        de_status=atual,
        para_status=status,
        motivo=motivo[:255],
        criado_por=_usuario(user),
    )
    return item


def marcar_configurado(item: InstalacaoItem, user) -> InstalacaoItem:
    """Idempotente: item já configurado mantém a autoria original."""
    return definir_status(item, user, StatusConfiguracao.CONFIGURADO)


def desfazer_configuracao(item: InstalacaoItem, user, motivo: str) -> InstalacaoItem:
    if item.status_configuracao != StatusConfiguracao.CONFIGURADO:
        raise ValidationError("O item não está configurado.")
    if not (motivo or "").strip():
        raise ValidationError("Informe o motivo para desfazer a configuração do item.")
    return definir_status(item, user, StatusConfiguracao.AGUARDANDO, motivo)
