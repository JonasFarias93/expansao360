from __future__ import annotations

from chamados.models import Chamado

# Ordem de progressão (nunca regride)
_STATUS_ORDER = (
    "ABERTO",
    "EM_EXECUCAO",
    "AGUARDANDO_NF",
    "AGUARDANDO_COLETA",
    "FINALIZADO",
)


def _rank(status_value: str) -> int:
    try:
        return _STATUS_ORDER.index(status_value)
    except ValueError:
        # Status desconhecido: não arrisca mexer
        return -1


def _promote(current: str, target: str) -> str:
    rc = _rank(current)
    rt = _rank(target)
    if rc == -1 or rt == -1:
        return current
    return target if rt > rc else current


def recalcular_status(chamado: Chamado) -> Chamado.Status:
    """
    Recalcula status no gatilho 'Salvar' (fora Finalizar).
    - Idempotente
    - Nunca regride
    - Não mexe em EM_ABERTURA (contrato)
    - Avança um gate por vez, em ordem: nenhum gate é pulado (B1). NF preenchida só
      promove quando o Chamado já passou pelo Gate 2 (AGUARDANDO_NF).
    """
    atual = str(chamado.status)

    if atual == "EM_ABERTURA":
        return chamado.status

    novo = atual
    contabil_ok = bool((chamado.contabilidade_numero or "").strip())
    nf_ok = bool((chamado.nf_saida_numero or "").strip())

    # Gate 1 (regra atual): primeiro save após abertura => EM_EXECUCAO
    if novo == "ABERTO":
        novo = _promote(novo, "EM_EXECUCAO")

    # Gate 2 (regra atual): itens bipados/confirmados + contábil => AGUARDANDO_NF
    if novo == "EM_EXECUCAO" and contabil_ok and chamado.pode_liberar_nf():
        novo = _promote(novo, "AGUARDANDO_NF")

    # Gate 3 (regra atual): contábil + NF de saída => AGUARDANDO_COLETA
    if novo == "AGUARDANDO_NF" and contabil_ok and nf_ok:
        novo = _promote(novo, "AGUARDANDO_COLETA")

    return Chamado.Status(novo)


def aceita_nf_saida(status: str) -> bool:
    """A NF de saída só é registrada a partir de AGUARDANDO_NF (depois do Gate 2)."""
    return _rank(str(status)) >= _rank("AGUARDANDO_NF")
