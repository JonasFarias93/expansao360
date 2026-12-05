# web/redes/tests/test_services_validacao_rede_hostname.py
"""
Campo HOSTNAME do motor de validação de rede (valores de fixture).

Padrão em dado (`RegraEndereco.hostname`):
- item numerado (SEQUENCIAL): modelo com `{nn}` → número lógico com 2 dígitos (ex.: `SEQ{nn}` → `SEQ03`);
- item fixo: hostname literal (ex.: `ITEM01`).
"""

from __future__ import annotations

import pytest

from redes.services.validacao_rede import (
    Campo,
    ConfiguracaoInformada,
    StatusCampo,
    validar_configuracao_rede,
)

from ._regras_fixture import LOJA_LEGADO, regra_offset_fixo, regra_sequencial


def _hostname(regra, hostname, numero_logico=None):
    resultado = validar_configuracao_rede(
        LOJA_LEGADO,
        regra,
        ConfiguracaoInformada(
            ip="10.20.30.21", mascara="/24", gateway="10.20.30.1", hostname=hostname
        ),
        numero_logico=numero_logico,
    )
    return resultado.campo(Campo.HOSTNAME)


@pytest.mark.parametrize(
    "numero_logico,esperado", [(1, "SEQ01"), (3, "SEQ03"), (12, "SEQ12")]
)
def test_quando_item_numerado_entao_esperado_usa_numero_com_dois_digitos(
    numero_logico, esperado
) -> None:
    campo = _hostname(regra_sequencial(), esperado, numero_logico=numero_logico)

    assert campo.status == StatusCampo.VALIDO
    assert campo.esperado == esperado


def test_quando_item_fixo_entao_esperado_e_o_literal() -> None:
    campo = _hostname(regra_offset_fixo(), "ITEM01")

    assert campo.status == StatusCampo.VALIDO
    assert campo.esperado == "ITEM01"


@pytest.mark.parametrize("informado", ["item01", " ITEM01 ", "Item01"])
def test_quando_hostname_difere_so_em_caixa_ou_espacos_entao_valido(informado) -> None:
    campo = _hostname(regra_offset_fixo(), informado)

    assert campo.status == StatusCampo.VALIDO
    assert campo.informado == informado


@pytest.mark.parametrize("informado", ["ITEM02", "ITEM1", "XITEM01"])
def test_quando_hostname_diferente_entao_divergente(informado) -> None:
    campo = _hostname(regra_offset_fixo(), informado)

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo == "HOSTNAME_DIVERGENTE"
    assert campo.esperado == "ITEM01"


def test_quando_numero_do_hostname_nao_bate_com_a_instancia_entao_divergente() -> None:
    campo = _hostname(regra_sequencial(), "SEQ02", numero_logico=3)

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.esperado == "SEQ03"


def test_quando_hostname_nao_informado_entao_divergente() -> None:
    campo = _hostname(regra_offset_fixo(), "")

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo == "CAMPO_NAO_INFORMADO"


def test_quando_item_numerado_sem_numero_logico_entao_divergente() -> None:
    campo = _hostname(regra_sequencial(), "SEQ01")

    assert campo.status == StatusCampo.DIVERGENTE
    assert campo.motivo == "NUMERO_LOGICO_AUSENTE"


def test_quando_regra_sem_hostname_entao_regra_inexistente() -> None:
    campo = _hostname(regra_offset_fixo(hostname=None), "QUALQUER01")

    assert campo.status == StatusCampo.REGRA_INEXISTENTE
    assert campo.esperado is None


def test_quando_validar_entao_hostname_e_o_quarto_campo() -> None:
    resultado = validar_configuracao_rede(
        LOJA_LEGADO,
        regra_offset_fixo(),
        ConfiguracaoInformada(ip="10.20.30.17", mascara="/24", gateway="10.20.30.1"),
    )

    assert [c.campo for c in resultado.campos] == [
        Campo.IP,
        Campo.MASCARA,
        Campo.GATEWAY,
        Campo.HOSTNAME,
    ]
