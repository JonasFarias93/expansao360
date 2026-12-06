# web/historico/services.py
from __future__ import annotations

from chamados.models import Chamado, InstalacaoItem

from historico.models import HistoricoAtivoTimeline, HistoricoExecucao


def gerar_historico_execucao(
    chamado: Chamado, finalizado_por=None
) -> HistoricoExecucao:
    """
    Gera snapshot imutável consolidado de um Chamado.
    Idempotente: atualiza os dados da operação se já existir; o contexto do cadastro
    (loja, projeto, kit) fica o do primeiro encerramento.
    """
    itens = list(chamado.itens.all())

    itens_snapshot = [
        {
            "id": item.id,
            "equipamento": item.equipamento_nome,
            "tipo": item.tipo,
            "quantidade": item.quantidade,
            "tem_ativo": item.tem_ativo,
            "ativo": item.ativo or "",
            "numero_serie": item.numero_serie or "",
            "mac": item.mac or "",
            "confirmado": item.confirmado,
            "deve_configurar": item.deve_configurar,
            "ip": str(item.ip) if item.ip else "",
            "status_configuracao": item.status_configuracao,
            "configurado_em": item.configurado_em.isoformat()
            if item.configurado_em
            else None,
        }
        for item in itens
    ]

    evidencias = list(chamado.evidencias.all())
    evidencias_snapshot = [
        {
            "tipo": ev.tipo,
            "descricao": ev.descricao,
            "arquivo": ev.arquivo.name if ev.arquivo else "",
            "criado_em": ev.criado_em.isoformat(),
        }
        for ev in evidencias
    ]

    # Dados da operação: sempre refletem o Chamado (itens e evidências não mudam após o encerramento).
    dados_operacao = {
        "protocolo": chamado.protocolo,
        "tipo": chamado.tipo,
        "status_final": chamado.status,
        "contabilidade_numero": chamado.contabilidade_numero or "",
        "nf_saida_numero": chamado.nf_saida_numero or "",
        "criado_em": chamado.criado_em,
        "finalizado_em": chamado.finalizado_em,
        "cancelado_em": chamado.cancelado_em,
        "finalizado_por": finalizado_por or chamado.finalizado_por,
        "itens_snapshot": itens_snapshot,
        "evidencias_snapshot": evidencias_snapshot,
    }
    # Contexto do Registry: congelado no primeiro encerramento (H-09) — renomear loja ou
    # projeto no cadastro não reescreve o passado.
    contexto_registry = {
        "loja_codigo": chamado.loja.codigo,
        "loja_nome": chamado.loja.nome,
        "projeto_codigo": chamado.projeto.codigo if chamado.projeto else "",
        "projeto_nome": chamado.projeto.nome if chamado.projeto else "",
        "subprojeto_codigo": chamado.subprojeto.codigo if chamado.subprojeto else "",
        "subprojeto_nome": chamado.subprojeto.nome if chamado.subprojeto else "",
        "kit_nome": chamado.kit.nome if chamado.kit else "",
    }

    historico = HistoricoExecucao.objects.filter(chamado_id=chamado.pk).first()
    if historico is None:
        historico = HistoricoExecucao.objects.create(
            chamado_id=chamado.pk, **dados_operacao, **contexto_registry
        )
    else:
        for campo, valor in dados_operacao.items():
            setattr(historico, campo, valor)
        historico.save(update_fields=list(dados_operacao))

    # gera timeline de ativos rastreáveis
    _gerar_timeline_ativos(chamado, itens)

    return historico


def tipo_evento_do_item(chamado: Chamado, item) -> str:
    """
    Tipo do evento do ativo na timeline (RF-11).

    - Chamado CANCELADO → CANCELADO (qualquer tipo de Chamado)
    - ENVIO FINALIZADO → INSTALADO
    - RETORNO FINALIZADO → RETORNADO, ou NAO_RETORNADO conforme o desfecho do item
    """
    Tipo = HistoricoAtivoTimeline.TipoEvento
    if chamado.status != Chamado.Status.FINALIZADO:
        return Tipo.CANCELADO
    if chamado.tipo != Chamado.Tipo.RETORNO:
        return Tipo.INSTALADO
    if item.status_retorno == InstalacaoItem.StatusRetorno.NAO_RETORNADO:
        return Tipo.NAO_RETORNADO
    return Tipo.RETORNADO


def ocorrido_em_do_chamado(chamado: Chamado):
    return chamado.finalizado_em or chamado.cancelado_em or chamado.criado_em


def _gerar_timeline_ativos(chamado: Chamado, itens: list) -> None:
    """
    Registra evento na timeline para cada ativo rastreável.
    Idempotente por (ativo, chamado_id).
    """
    ocorrido_em = ocorrido_em_do_chamado(chamado)

    for item in itens:
        if not item.tem_ativo:
            continue
        if not (item.ativo or "").strip():
            continue

        HistoricoAtivoTimeline.objects.get_or_create(
            ativo=item.ativo,
            chamado_id=chamado.pk,
            defaults={
                "numero_serie": item.numero_serie or "",
                "mac": item.mac or "",
                "tipo_evento": tipo_evento_do_item(chamado, item),
                "loja_codigo": chamado.loja.codigo,
                "loja_nome": chamado.loja.nome,
                "protocolo": chamado.protocolo,
                "equipamento_nome": item.equipamento_nome,
                "tipo_equipamento": item.tipo,
                "ocorrido_em": ocorrido_em,
            },
        )
