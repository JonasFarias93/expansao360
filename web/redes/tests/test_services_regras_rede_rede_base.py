# web/redes/tests/test_services_regras_rede_rede_base.py
"""ADR-068 — rede base da loja calculada por bandeira + código (valores do exemplo fictício)."""

from __future__ import annotations

from pathlib import Path

import pytest

from redes.services.regras_rede import carregar_regras

EXEMPLO = Path(__file__).resolve().parents[1] / "regras" / "regras-rede.example.json"


@pytest.fixture(scope="module")
def regras():
    return carregar_regras(EXEMPLO)


@pytest.mark.parametrize(
    "codigo,esperado",
    [
        (1, "10.100.1.0"),  # primeiro bloco
        (199, "10.100.199.0"),
        (200, "10.100.0.0"),  # último código do bloco: código % bloco = 0
        (201, "10.101.1.0"),  # próximo bloco
        (457, "10.102.57.0"),
    ],
)
def test_quando_bandeira_conhecida_entao_calcula_rede_base(
    regras, codigo, esperado
) -> None:
    assert regras.rede_base("BANDEIRA_A", codigo) == esperado


def test_quando_bandeira_em_caixa_diferente_entao_calcula(regras) -> None:
    assert regras.rede_base("bandeira_a", 1) == "10.100.1.0"


def test_quando_ultrapassa_limite_do_segundo_octeto_entao_none(regras) -> None:
    # BANDEIRA_B: inicial 200, limite 210 → blocos 0..10 → códigos até 2200
    assert regras.rede_base("BANDEIRA_B", 2200) == "10.210.0.0"
    assert regras.rede_base("BANDEIRA_B", 2201) is None


@pytest.mark.parametrize("codigo", [0, -5, None])
def test_quando_codigo_invalido_entao_none(regras, codigo) -> None:
    assert regras.rede_base("BANDEIRA_A", codigo) is None


def test_quando_bandeira_desconhecida_entao_none(regras) -> None:
    assert regras.rede_base("OUTRA", 10) is None


# ------------------- contexto da loja a partir do cadastro -------------------
# O consumidor (ex.: chamados) passa os valores da Loja: perfil, bandeira (logomarca)
# e Cód. Histórico (hist, texto no cadastro). `redes` não importa `cadastro`.


def test_quando_dados_da_loja_validos_entao_monta_contexto(regras) -> None:
    contexto = regras.contexto_loja(
        perfil="SEGMENTADO", bandeira="BANDEIRA_A", codigo_historico="457"
    )

    assert contexto.perfil == "SEGMENTADO"
    assert contexto.rede_base == "10.102.57.0"


def test_quando_hist_vem_como_texto_com_espacos_entao_converte(regras) -> None:
    contexto = regras.contexto_loja(
        perfil="SEGMENTADO", bandeira="bandeira_a", codigo_historico=" 1 "
    )

    assert contexto.rede_base == "10.100.1.0"


@pytest.mark.parametrize("codigo_historico", ["", "abc", "12a", None, "0"])
def test_quando_hist_invalido_entao_rede_base_vazia(regras, codigo_historico) -> None:
    contexto = regras.contexto_loja(
        perfil="SEGMENTADO", bandeira="BANDEIRA_A", codigo_historico=codigo_historico
    )

    assert contexto.rede_base == ""


def test_quando_perfil_nao_definido_entao_contexto_sem_perfil(regras) -> None:
    contexto = regras.contexto_loja(
        perfil="", bandeira="BANDEIRA_A", codigo_historico="1"
    )

    assert contexto.perfil is None
    assert contexto.rede_base == "10.100.1.0"
