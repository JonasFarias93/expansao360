"""
Gates do fluxo do Chamado (ADR-078).

Cada gate responde "o Chamado pode passar para a próxima etapa?" devolvendo a lista de
pendências (vazia = liberado). Os gates não mudam estado: quem muda é
`chamados.services.transicoes.transicionar`, que consulta o gate da transição.

Regras conforme o doc do fluxo (Fase 2 do plano de ação).
"""

from __future__ import annotations

from chamados.models import Chamado
from chamados.services.finalizacao import (
    Pendencia,
    PendenciaItem,
    validar_finalizacao,
)
from chamados.services.validacao_rede_abertura import validar_rede_abertura

Pendencias = list[Pendencia | PendenciaItem]

MSG_ITENS_PENDENTES = (
    "Só é possível informar o contábil após todos os itens estarem OK (bipados/confirmados)."
)


def _so_envio(chamado: Chamado) -> Pendencias:
    if chamado.tipo != Chamado.Tipo.ENVIO:
        return [
            Pendencia(
                code="TIPO_NAO_ENVIO",
                message="Ação disponível apenas para chamados do tipo ENVIO.",
                field="tipo",
            )
        ]
    return []


def _preenchido(valor) -> bool:
    return bool((valor or "").strip())


def _itens_sem_configuracao(chamado: Chamado) -> list[PendenciaItem]:
    pend: list[PendenciaItem] = []
    for item in chamado.itens.filter(deve_configurar=True, equipamento_configuravel=True).order_by("id"):
        if not item.configurado:
            pend.append(
                PendenciaItem(
                    item_id=item.id,
                    equipamento=item.equipamento_nome,
                    code="ITEM_NAO_CONFIGURADO",
                    message=f"'{item.equipamento_nome} {item.tipo}' exige configuração e ainda não está configurado.",
                    field="status_configuracao",
                )
            )
    return pend


# ------------------------------------------------------------------ abertura
def gate_abertura(chamado: Chamado) -> Pendencias:
    """EM_ABERTURA → ABERTO: rede dos itens configuráveis conforme as regras (ADR-071)."""
    gate = validar_rede_abertura(chamado)
    return [
        Pendencia(code=b.motivo, message=b.mensagem, field=b.campo or None)
        for b in gate.bloqueios
    ]


# ------------------------------------------------------------------ gate 1
def gate_1(chamado: Chamado) -> Pendencias:
    """
    ABERTO → EM_EXECUCAO (§5.2): o Chamado tem ao menos 1 item.
    A sessão ativa do usuário é exigida pelas views que disparam esta transição
    (salvar execução e atualizar itens): `chamados/` não conhece `execucao/`.
    """
    if not chamado.itens.exists():
        return [
            Pendencia(
                code="CHAMADO_SEM_ITENS",
                message="O Chamado não tem itens: inclua ao menos um item antes de executar.",
            )
        ]
    return []


# ------------------------------------------------------------------ gate 2
def gate_2(chamado: Chamado) -> Pendencias:
    """
    EM_EXECUCAO → AGUARDANDO_NF (§6.1):
    - itens rastreáveis bipados (Ativo + série) e contáveis confirmados;
    - itens que exigem configuração (marcados e de equipamento configurável) CONFIGURADOS;
    - ticket externo (C.EQUIPAMENTO) preenchido;
    - chamado contábil ("Chamado NF", D3) informado.
    O MAC não bloqueia (ADR-076).
    """
    pend = _so_envio(chamado)
    if pend:
        return pend
    if not chamado.pode_liberar_nf():
        pend.append(Pendencia(code="ITENS_PENDENTES", message=MSG_ITENS_PENDENTES))
    pend.extend(_itens_sem_configuracao(chamado))
    if not (_preenchido(chamado.ticket_externo_sistema) and _preenchido(chamado.ticket_externo_id)):
        pend.append(
            Pendencia(
                code="TICKET_EXTERNO_AUSENTE",
                message="Informe o ticket externo (C.EQUIPAMENTO: sistema e número).",
                field="ticket_externo_id",
            )
        )
    if not _preenchido(chamado.contabilidade_numero):
        pend.append(
            Pendencia(
                code="FISCAL_FALTA_CONTABIL",
                message="Informe o número do chamado contábil.",
                field="contabilidade_numero",
            )
        )
    return pend


# ------------------------------------------------------------------ gate 3
def tem_evidencia(chamado: Chamado, tipo: str) -> bool:
    return chamado.evidencias.filter(tipo=tipo).exists()


def usa_dec(chamado: Chamado) -> bool:
    """D2: sem Nº de NF e com Declaração de Conteúdo anexada, a DEC substitui a NF."""
    from chamados.models import EvidenciaChamado

    return not _preenchido(chamado.nf_saida_numero) and tem_evidencia(
        chamado, EvidenciaChamado.Tipo.CARTA_CONTEUDO
    )


def gate_3(chamado: Chamado) -> Pendencias:
    """
    AGUARDANDO_NF → AGUARDANDO_COLETA (§8.1; D2/D3):
    - "Chamado NF" = chamado contábil informado;
    - evidência obrigatória: PDF da NF de saída, ou a DEC quando não houver NF;
    - Nº da NF obrigatório só quando a evidência é a NF.
    """
    from chamados.models import EvidenciaChamado

    pend = _so_envio(chamado)
    if pend:
        return pend
    if not _preenchido(chamado.contabilidade_numero):
        pend.append(
            Pendencia(
                code="FISCAL_FALTA_CONTABIL",
                message="Informe o chamado contábil antes da NF de saída.",
                field="contabilidade_numero",
            )
        )

    tem_nf = tem_evidencia(chamado, EvidenciaChamado.Tipo.NF_SAIDA)
    if _preenchido(chamado.nf_saida_numero):
        if not tem_nf:
            pend.append(
                Pendencia(
                    code="EVIDENCIA_NF_OBRIGATORIA",
                    message="Anexe o PDF da NF de saída.",
                    field="evidencias",
                )
            )
    elif tem_nf:
        pend.append(
            Pendencia(
                code="FISCAL_FALTA_NF_SAIDA",
                message="Informe o número da NF de saída anexada.",
                field="nf_saida_numero",
            )
        )
    elif not usa_dec(chamado):
        pend.append(
            Pendencia(
                code="EVIDENCIA_OBRIGATORIA",
                message=(
                    "Informe a NF de saída (número + PDF) ou anexe a "
                    "Declaração de Conteúdo (DEC) quando não houver NF."
                ),
                field="evidencias",
            )
        )
    return pend


# ------------------------------------------------------------------ coleta (D1)
def gate_confirmar_coleta(chamado: Chamado) -> Pendencias:
    """
    Confirmar a coleta (D1: ação própria, não finaliza): só ENVIO em AGUARDANDO_COLETA,
    ou seja, depois do Gate 3 (NF ou DEC já validadas) — não depende do Nº da NF.
    """
    pend = _so_envio(chamado)
    if pend:
        return pend
    if chamado.status != Chamado.Status.AGUARDANDO_COLETA:
        return [
            Pendencia(
                code="COLETA_FORA_DE_ETAPA",
                message="A coleta só pode ser confirmada com o Chamado em Aguardando coleta.",
            )
        ]
    if chamado.coleta_confirmada_em is not None:
        return [Pendencia(code="COLETA_JA_CONFIRMADA", message="Coleta já confirmada.")]
    return []


# ------------------------------------------------------------------ gate 4 / finalização
def gate_finalizacao(chamado: Chamado) -> Pendencias:
    """AGUARDANDO_COLETA → FINALIZADO (D1: confirmar coleta e finalizar são duas ações)."""
    return validar_finalizacao(chamado).pendencias


# gate_4 é o nome do doc do fluxo para a mesma regra
gate_4 = gate_finalizacao


# ------------------------------------------------------------------ cancelamento
def gate_cancelamento(chamado: Chamado, motivo: str = "") -> Pendencias:
    if not (motivo or "").strip():
        return [
            Pendencia(
                code="CANCELAMENTO_SEM_MOTIVO",
                message="Informe o motivo do cancelamento.",
                field="motivo",
            )
        ]
    return []
