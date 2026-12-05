"""
ADR-075 — serviço central: números permitidos e configuração gerada a partir do número.

Regras fictícias de `regras-rede.example.json`; loja BANDEIRA_A, hist 1 → rede 10.100.1.0.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from redes.services.regras_rede import carregar_regras
from redes.services.validacao_rede import (
    ConfiguracaoInformada,
    ContextoLoja,
    StatusCampo,
    validar_configuracao_rede,
)

EXEMPLO = Path(__file__).resolve().parents[1] / "regras" / "regras-rede.example.json"


@pytest.fixture
def regras():
    return carregar_regras(EXEMPLO)


@pytest.fixture
def contexto(regras):
    return regras.contexto_loja(
        perfil="SEGMENTADO", bandeira="BANDEIRA_A", codigo_historico="1"
    )


def _svc():
    from redes.services import configuracao_rede

    return configuracao_rede


def test_quando_item_fixo_com_duas_linhas_entao_numeros_sao_as_instancias(
    regras,
) -> None:
    assert _svc().numeros_permitidos(regras, "SRV", "SEGMENTADO") == [1, 2]


def test_quando_item_sequencial_entao_numeros_das_linhas_sem_reservados(regras) -> None:
    # END-002: 1..10 → finais 10..19, reservado 15 (nº 6); END-005: 11..20
    esperado = [1, 2, 3, 4, 5, 7, 8, 9, 10, *range(11, 21)]

    assert _svc().numeros_permitidos(regras, "est", "segmentado") == esperado


def test_quando_regra_pendente_ou_sem_regra_ou_sem_perfil_entao_sem_numeros(
    regras,
) -> None:
    svc = _svc()

    assert svc.numeros_permitidos(regras, "PEND", "SEGMENTADO") == []
    assert svc.numeros_permitidos(regras, "NAO_EXISTE", "SEGMENTADO") == []
    assert svc.numeros_permitidos(regras, "SRV", "LEGACY_FLAT") == []
    assert svc.numeros_permitidos(regras, "SRV", "") == []


def test_quando_gerar_item_fixo_entao_ip_mascara_gateway_hostname_e_origem(
    regras, contexto
) -> None:
    cfg = _svc().gerar_configuracao(regras, contexto, "SRV", 2)

    assert (cfg.numero, cfg.ip, cfg.mascara, cfg.gateway, cfg.hostname) == (
        2,
        "10.100.1.6",
        "255.255.255.192",
        "10.100.1.62",
        "SRV02",
    )
    assert cfg.regra_id == "END-006"
    assert cfg.versao_regras == "exemplo"


def test_quando_gerar_item_sequencial_entao_ip_pelo_numero_e_hostname_com_dois_digitos(
    regras, contexto
) -> None:
    svc = _svc()

    cfg3 = svc.gerar_configuracao(regras, contexto, "EST", 3)
    cfg12 = svc.gerar_configuracao(regras, contexto, "EST", 12)

    assert (cfg3.ip, cfg3.hostname, cfg3.regra_id) == (
        "10.100.1.12",
        "EST03",
        "END-002",
    )
    assert (cfg12.ip, cfg12.hostname, cfg12.regra_id) == (
        "10.100.1.31",
        "EST12",
        "END-005",
    )


def test_quando_gerar_entao_configuracao_passa_no_motor_de_validacao(
    regras, contexto
) -> None:
    svc = _svc()
    for chave in ("SRV", "EST"):
        for numero in svc.numeros_permitidos(regras, chave, "SEGMENTADO"):
            cfg = svc.gerar_configuracao(regras, contexto, chave, numero)
            regra = regras.regra_para(chave, "SEGMENTADO", numero)
            informado = ConfiguracaoInformada(
                cfg.ip, cfg.mascara, cfg.gateway, cfg.hostname
            )

            resultado = validar_configuracao_rede(
                contexto, regra, informado, numero_logico=numero
            )

            assert resultado.status_geral == StatusCampo.VALIDO, (
                chave,
                numero,
                resultado,
            )


@pytest.mark.parametrize(
    ("chave", "numero", "motivo"),
    [
        ("EST", 6, "NUMERO_LOGICO_FORA_DA_REGRA"),  # final reservado
        ("EST", 21, "NUMERO_LOGICO_FORA_DA_REGRA"),
        ("NAO_EXISTE", 1, "SEM_REGRA"),
        ("PEND", 1, "REGRA_PENDENTE"),
        ("", 1, "TIPO_SEM_CHAVE_REDE"),
        ("PERIF", 1, "IP_POR_FAIXA_NAO_SUPORTADO"),
    ],
)
def test_quando_nao_ha_configuracao_entao_erro_com_motivo(
    regras, contexto, chave, numero, motivo
) -> None:
    svc = _svc()

    with pytest.raises(svc.ConfiguracaoIndisponivel) as erro:
        svc.gerar_configuracao(regras, contexto, chave, numero)

    assert erro.value.motivo == motivo
    assert erro.value.mensagem


def test_quando_loja_sem_perfil_ou_sem_rede_base_entao_erro(regras) -> None:
    svc = _svc()

    with pytest.raises(svc.ConfiguracaoIndisponivel) as sem_perfil:
        svc.gerar_configuracao(
            regras, ContextoLoja(perfil=None, rede_base="10.100.1.0"), "SRV", 1
        )
    with pytest.raises(svc.ConfiguracaoIndisponivel) as sem_rede:
        svc.gerar_configuracao(
            regras, ContextoLoja(perfil="SEGMENTADO", rede_base=""), "SRV", 1
        )

    assert sem_perfil.value.motivo == "PERFIL_LOJA_NAO_DEFINIDO"
    assert sem_rede.value.motivo == "REDE_BASE_NAO_DEFINIDA"


def test_quando_pedir_mapa_entao_uma_configuracao_por_numero_permitido(
    regras, contexto
) -> None:
    mapa = _svc().mapa_configuracoes(regras, contexto, "SRV")

    assert sorted(mapa) == [1, 2]
    assert mapa[1].ip == "10.100.1.5"
