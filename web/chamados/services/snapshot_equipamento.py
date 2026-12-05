# web/chamados/services/snapshot_equipamento.py
"""
ADR-064 — preenchimento retroativo do snapshot do Equipamento no InstalacaoItem.

Recebe a classe do model para poder ser executado pela migração com o model
histórico (`apps.get_model`). Não importar models diretamente aqui.
"""
from __future__ import annotations


def preencher_snapshot_equipamento(instalacao_item_model) -> int:
    """
    Preenche o snapshot dos itens que ainda não o possuem (`equipamento_nome == ""`)
    com os valores ATUAIS do Equipamento e marca `snapshot_aproximado=True`.

    Não é uma recuperação histórica: o valor vigente na criação do item não foi registrado.
    Idempotente: itens já preenchidos não são alterados.

    Retorna a quantidade de itens preenchidos.
    """
    itens = list(
        instalacao_item_model.objects.filter(equipamento_nome="").select_related(
            "equipamento"
        )
    )
    for item in itens:
        item.equipamento_nome = item.equipamento.nome
        item.equipamento_configuravel = item.equipamento.configuravel
        item.snapshot_aproximado = True

    instalacao_item_model.objects.bulk_update(
        itens,
        ["equipamento_nome", "equipamento_configuravel", "snapshot_aproximado"],
        batch_size=500,
    )
    return len(itens)
