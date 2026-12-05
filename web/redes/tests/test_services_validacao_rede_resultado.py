# web/redes/tests/test_services_validacao_rede_resultado.py
"""ADR-066/067 — resultado agregado, status geral, perfil da loja e origem da regra."""

from __future__ import annotations

from redes.services.validacao_rede import (
    Campo,
    ConfiguracaoInformada,
    StatusCampo,
    validar_configuracao_rede,
)

from ._regras_fixture import (
    LOJA_LEGADO,
    LOJA_SEGMENTADA,
    LOJA_SEM_PERFIL,
    regra_faixa,
    regra_offset_fixo,
)

INFORMADO_OK = ConfiguracaoInformada(
    ip="10.20.30.17", mascara="/24", gateway="10.20.30.1", hostname="ITEM01"
)


def test_quando_todos_os_campos_validos_entao_status_geral_valido() -> None:
    resultado = validar_configuracao_rede(
        LOJA_LEGADO, regra_offset_fixo(), INFORMADO_OK
    )

    assert resultado.status_geral == StatusCampo.VALIDO
    assert [c.campo for c in resultado.campos] == [
        Campo.IP,
        Campo.MASCARA,
        Campo.GATEWAY,
        Campo.HOSTNAME,
    ]


def test_quando_ha_divergente_e_aviso_entao_status_geral_divergente() -> None:
    informado = ConfiguracaoInformada(
        ip="10.20.30.177", mascara="/26", gateway="10.20.30.1", hostname="ITEM01"
    )

    resultado = validar_configuracao_rede(LOJA_LEGADO, regra_offset_fixo(), informado)

    assert resultado.campo(Campo.IP).status == StatusCampo.AVISO
    assert resultado.status_geral == StatusCampo.DIVERGENTE


def test_quando_ha_regra_inexistente_e_aviso_entao_status_geral_regra_inexistente() -> (
    None
):
    informado = ConfiguracaoInformada(
        ip="10.20.30.177", mascara="/24", gateway="10.20.30.1", hostname="ITEM01"
    )

    resultado = validar_configuracao_rede(
        LOJA_LEGADO, regra_offset_fixo(gateway_final=None), informado
    )

    assert resultado.status_geral == StatusCampo.REGRA_INEXISTENTE


def test_quando_so_aviso_entao_status_geral_aviso() -> None:
    informado = ConfiguracaoInformada(
        ip="10.20.30.177", mascara="/24", gateway="10.20.30.1", hostname="ITEM01"
    )

    resultado = validar_configuracao_rede(LOJA_LEGADO, regra_offset_fixo(), informado)

    assert resultado.status_geral == StatusCampo.AVISO


def test_quando_sem_regra_entao_todos_os_campos_regra_inexistente() -> None:
    resultado = validar_configuracao_rede(LOJA_LEGADO, None, INFORMADO_OK)

    assert resultado.status_geral == StatusCampo.REGRA_INEXISTENTE
    assert {c.status for c in resultado.campos} == {StatusCampo.REGRA_INEXISTENTE}
    assert all(c.informado for c in resultado.campos)


def test_quando_loja_sem_perfil_entao_regra_inexistente_com_motivo() -> None:
    resultado = validar_configuracao_rede(
        LOJA_SEM_PERFIL, regra_offset_fixo(), INFORMADO_OK
    )

    assert resultado.status_geral == StatusCampo.REGRA_INEXISTENTE
    assert resultado.campo(Campo.IP).motivo == "PERFIL_LOJA_NAO_DEFINIDO"


def test_quando_regra_de_outro_perfil_entao_nao_aplica() -> None:
    # Loja segmentada não segue regra de não segmentação (decisão 2026-12-04)
    resultado = validar_configuracao_rede(
        LOJA_SEGMENTADA, regra_offset_fixo(), INFORMADO_OK
    )

    assert resultado.status_geral == StatusCampo.REGRA_INEXISTENTE
    assert resultado.campo(Campo.IP).motivo == "REGRA_DE_OUTRO_PERFIL"


def test_quando_resultado_entao_cada_campo_identifica_a_regra_e_a_origem() -> None:
    resultado = validar_configuracao_rede(LOJA_SEGMENTADA, regra_faixa(), INFORMADO_OK)

    for campo in resultado.campos:
        assert "GRUPO_FIXTURE/ItemFaixa" in campo.regra
        assert "SEGMENTADO" in campo.regra
        assert "fixture-regras.xlsx/C/END-002" in campo.regra


def test_quando_rede_base_da_loja_invalida_entao_ip_e_gateway_regra_inexistente() -> (
    None
):
    from redes.services.validacao_rede import ContextoLoja

    loja = ContextoLoja(perfil="LEGACY_FLAT", rede_base="")
    resultado = validar_configuracao_rede(loja, regra_offset_fixo(), INFORMADO_OK)

    assert resultado.campo(Campo.IP).status == StatusCampo.REGRA_INEXISTENTE
    assert resultado.campo(Campo.IP).motivo == "REDE_BASE_NAO_DEFINIDA"
    assert resultado.campo(Campo.GATEWAY).status == StatusCampo.REGRA_INEXISTENTE
    assert resultado.campo(Campo.MASCARA).status == StatusCampo.VALIDO


def test_quando_regra_pendente_entao_regra_inexistente_citando_a_pendencia() -> None:
    resultado = validar_configuracao_rede(
        LOJA_LEGADO, regra_offset_fixo(pendencia="PEN-001"), INFORMADO_OK
    )

    assert resultado.status_geral == StatusCampo.REGRA_INEXISTENTE
    for campo in resultado.campos:
        assert campo.motivo == "REGRA_PENDENTE"
        assert "PEN-001" in (campo.sugestao or "")


def test_quando_loja_sem_perfil_e_sem_regra_entao_motivo_e_perfil_nao_definido() -> (
    None
):
    # Sem perfil, a busca da regra não acha nada; o motivo útil é o perfil (ADR-069)
    resultado = validar_configuracao_rede(LOJA_SEM_PERFIL, None, INFORMADO_OK)

    assert resultado.status_geral == StatusCampo.REGRA_INEXISTENTE
    assert resultado.campo(Campo.IP).motivo == "PERFIL_LOJA_NAO_DEFINIDO"
