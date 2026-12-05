# web/redes/tests/test_services_validacao_rede_mascara_gateway.py
"""ADR-066/067 — campos Máscara e Gateway do motor de validação de rede (valores de fixture)."""

from __future__ import annotations

import pytest

from redes.services.validacao_rede import (
    Campo,
    ConfiguracaoInformada,
    StatusCampo,
    validar_configuracao_rede,
)

from ._regras_fixture import LOJA_SEGMENTADA, regra_faixa


def _validar(mascara="/25", gateway="10.20.30.129", regra=None):
    return validar_configuracao_rede(
        LOJA_SEGMENTADA,
        regra or regra_faixa(),
        ConfiguracaoInformada(ip="10.20.30.140", mascara=mascara, gateway=gateway),
    )


# --------------------------------- MÁSCARA ---------------------------------


@pytest.mark.parametrize("informado", ["/25", "25", "255.255.255.128", " /25 "])
def test_quando_mascara_igual_em_qualquer_notacao_entao_valida(informado) -> None:
    campo = _validar(mascara=informado).campo(Campo.MASCARA)

    assert campo.status == StatusCampo.VALIDO
    assert campo.informado == informado
    assert campo.esperado == "/25"


def test_quando_mascara_diferente_entao_divergente() -> None:
    campo = _validar(mascara="/24").campo(Campo.MASCARA)

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo == "MASCARA_DIVERGENTE"
    assert campo.esperado == "/25"


@pytest.mark.parametrize("informado", ["/33", "255.0.255.0", "abc"])
def test_quando_mascara_invalida_entao_divergente_formato(informado) -> None:
    campo = _validar(mascara=informado).campo(Campo.MASCARA)

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo == "INVALID_MASCARA_FORMAT"


def test_quando_regra_sem_mascara_entao_regra_inexistente() -> None:
    campo = _validar(regra=regra_faixa(prefixo_mascara=None)).campo(Campo.MASCARA)

    assert campo.status == StatusCampo.REGRA_INEXISTENTE
    assert campo.esperado is None


# --------------------------------- GATEWAY ---------------------------------


def test_quando_gateway_igual_entao_valido() -> None:
    campo = _validar(gateway="10.20.30.129").campo(Campo.GATEWAY)

    assert campo.status == StatusCampo.VALIDO
    assert campo.esperado == "10.20.30.129"


def test_quando_gateway_diferente_entao_divergente() -> None:
    campo = _validar(gateway="10.20.30.222").campo(Campo.GATEWAY)

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo == "GATEWAY_DIVERGENTE"
    assert campo.esperado == "10.20.30.129"


def test_quando_gateway_fora_da_rede_da_loja_entao_divergente() -> None:
    campo = _validar(gateway="10.20.31.129").campo(Campo.GATEWAY)

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo == "PREFIX_MISMATCH"


def test_quando_gateway_nao_informado_entao_divergente() -> None:
    campo = _validar(gateway="").campo(Campo.GATEWAY)

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo == "CAMPO_NAO_INFORMADO"


def test_quando_regra_sem_gateway_entao_regra_inexistente() -> None:
    campo = _validar(regra=regra_faixa(gateway_final=None)).campo(Campo.GATEWAY)

    assert campo.status == StatusCampo.REGRA_INEXISTENTE


# ------------------------- independência dos campos ------------------------


def test_quando_um_campo_invalido_entao_os_demais_continuam_avaliados() -> None:
    resultado = _validar(mascara="abc", gateway="10.20.30.129")

    assert resultado.campo(Campo.MASCARA).status == StatusCampo.DIVERGENTE
    assert resultado.campo(Campo.GATEWAY).status == StatusCampo.VALIDO
    assert resultado.campo(Campo.IP).status == StatusCampo.VALIDO
