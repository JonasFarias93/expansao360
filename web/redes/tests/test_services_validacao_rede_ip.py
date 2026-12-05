# web/redes/tests/test_services_validacao_rede_ip.py
"""ADR-066/067 — campo IP do motor de validação de rede (valores de fixture)."""

from __future__ import annotations

import pytest

from redes.services.validacao_rede import (
    Campo,
    ConfiguracaoInformada,
    StatusCampo,
    validar_configuracao_rede,
)

from ._regras_fixture import (
    LOJA_LEGADO,
    LOJA_SEGMENTADA,
    regra_faixa,
    regra_offset_fixo,
    regra_sequencial,
)


def _ip(contexto, regra, ip, numero_logico=None):
    resultado = validar_configuracao_rede(
        contexto,
        regra,
        ConfiguracaoInformada(ip=ip, mascara="/24", gateway="10.20.30.1"),
        numero_logico=numero_logico,
    )
    return resultado.campo(Campo.IP)


# ------------------------------- OFFSET_FIXO -------------------------------


def test_quando_offset_fixo_e_ip_igual_entao_valido_com_esperado() -> None:
    campo = _ip(LOJA_LEGADO, regra_offset_fixo(), "10.20.30.11")

    assert campo.status == StatusCampo.VALIDO
    assert campo.informado == "10.20.30.11"
    assert campo.esperado == "10.20.30.11"


def test_quando_offset_fixo_e_ip_diferente_entao_divergente_com_esperado() -> None:
    campo = _ip(LOJA_LEGADO, regra_offset_fixo(), "10.20.30.15")

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.esperado == "10.20.30.11"
    assert campo.motivo == "IP_DIVERGENTE"


def test_quando_final_tem_digito_repetido_entao_aviso_com_esperado() -> None:
    campo = _ip(LOJA_LEGADO, regra_offset_fixo(), "10.20.30.111")

    assert campo.status == StatusCampo.AVISO
    assert campo.motivo == "TYPO_WARNING"
    assert campo.esperado == "10.20.30.11"
    assert campo.sugestao == "Você quis dizer 10.20.30.11?"


def test_quando_final_tem_digito_omitido_entao_divergente_e_nao_aviso() -> None:
    # `.1` costuma ser outro endereço (ex.: gateway): não é tratado como typo
    campo = _ip(LOJA_LEGADO, regra_offset_fixo(), "10.20.30.1")

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo == "IP_DIVERGENTE"


# ---------------------------------- FAIXA ----------------------------------


@pytest.mark.parametrize("informado", ["10.20.30.134", "10.20.30.140", "10.20.30.150"])
def test_quando_faixa_e_ip_dentro_entao_valido(informado) -> None:
    campo = _ip(LOJA_SEGMENTADA, regra_faixa(), informado)

    assert campo.status == StatusCampo.VALIDO
    assert campo.esperado == "10.20.30.134–150"


@pytest.mark.parametrize("informado", ["10.20.30.133", "10.20.30.151", "10.20.30.11"])
def test_quando_faixa_e_ip_fora_entao_divergente(informado) -> None:
    campo = _ip(LOJA_SEGMENTADA, regra_faixa(), informado)

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo == "IP_FORA_DA_FAIXA"


def test_quando_ip_reservado_entao_divergente_mesmo_dentro_da_faixa() -> None:
    campo = _ip(
        LOJA_SEGMENTADA, regra_faixa(reservados=frozenset({140})), "10.20.30.140"
    )

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo == "IP_RESERVADO"


# -------------------------------- SEQUENCIAL -------------------------------


@pytest.mark.parametrize(
    "numero_logico,informado", [(1, "10.20.30.21"), (3, "10.20.30.23")]
)
def test_quando_sequencial_entao_esperado_deriva_do_numero_logico(
    numero_logico, informado
) -> None:
    campo = _ip(LOJA_LEGADO, regra_sequencial(), informado, numero_logico=numero_logico)

    assert campo.status == StatusCampo.VALIDO
    assert campo.esperado == informado


def test_quando_sequencial_e_ip_de_outro_numero_entao_divergente() -> None:
    campo = _ip(LOJA_LEGADO, regra_sequencial(), "10.20.30.22", numero_logico=3)

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.esperado == "10.20.30.23"


def test_quando_sequencial_sem_numero_logico_entao_divergente_com_motivo() -> None:
    campo = _ip(LOJA_LEGADO, regra_sequencial(), "10.20.30.21")

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo == "NUMERO_LOGICO_AUSENTE"


def test_quando_sequencial_ultrapassa_a_faixa_entao_regra_inexistente() -> None:
    campo = _ip(LOJA_LEGADO, regra_sequencial(), "10.20.30.26", numero_logico=6)

    assert campo.status == StatusCampo.REGRA_INEXISTENTE
    assert campo.motivo == "FAIXA_ESGOTADA"


# ------------------------------ regras globais ------------------------------


def test_quando_ip_fora_da_rede_da_loja_entao_divergente_prefix_mismatch() -> None:
    campo = _ip(LOJA_LEGADO, regra_offset_fixo(), "10.20.31.11")

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo == "PREFIX_MISMATCH"
    assert campo.esperado == "10.20.30.11"


@pytest.mark.parametrize("informado", ["10.20.30", "abc", "10.20.30.256", ""])
def test_quando_ip_em_formato_invalido_entao_divergente(informado) -> None:
    campo = _ip(LOJA_LEGADO, regra_offset_fixo(), informado)

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo in {"INVALID_IP_FORMAT", "CAMPO_NAO_INFORMADO"}
