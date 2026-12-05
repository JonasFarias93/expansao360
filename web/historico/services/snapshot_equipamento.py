# web/historico/services/snapshot_equipamento.py
"""
ADR-064 — refina o nome retroativo do snapshot usando o histórico já consolidado.

`HistoricoExecucao.itens_snapshot` guarda o nome do equipamento no momento da
finalização/cancelamento do Chamado — aproximação melhor que o valor atual do cadastro.

Recebe as classes de model para poder ser executado pela migração com os models
históricos (`apps.get_model`). Não importar models diretamente aqui.
"""
from __future__ import annotations


def refinar_nome_snapshot_equipamento(instalacao_item_model, historico_execucao_model) -> int:
    """
    Para itens com `snapshot_aproximado=True` cujo Chamado possui HistoricoExecucao,
    substitui `equipamento_nome` pelo nome gravado em `itens_snapshot` (match por id do item).

    - `snapshot_aproximado` permanece True (continua sendo aproximação).
    - `equipamento_configuravel` não é alterado (não há fonte histórica).
    - Itens ausentes do `itens_snapshot` mantêm o valor atual.

    Retorna a quantidade de itens alterados.
    """
    itens = list(instalacao_item_model.objects.filter(snapshot_aproximado=True))
    if not itens:
        return 0

    chamado_ids = {item.chamado_id for item in itens}
    nomes_por_item: dict[int, str] = {}
    for itens_snapshot in historico_execucao_model.objects.filter(
        chamado_id__in=chamado_ids
    ).values_list("itens_snapshot", flat=True):
        for registro in itens_snapshot or []:
            item_id = registro.get("id")
            nome = (registro.get("equipamento") or "").strip()
            if item_id is not None and nome:
                nomes_por_item[item_id] = nome

    alterados = []
    for item in itens:
        nome = nomes_por_item.get(item.pk)
        if nome and nome != item.equipamento_nome:
            item.equipamento_nome = nome
            alterados.append(item)

    instalacao_item_model.objects.bulk_update(alterados, ["equipamento_nome"], batch_size=500)
    return len(alterados)
