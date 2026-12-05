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
