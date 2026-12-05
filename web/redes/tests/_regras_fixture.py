# web/redes/tests/_regras_fixture.py
"""
Regras de FIXTURE para os testes do motor de validação de rede (ADR-066/067).

⚠️ Os valores aqui são arbitrários e servem só para exercitar o motor.
NÃO representam regras reais — as regras reais vêm da planilha (docs/redes/planilha-regras-contrato.md).
"""

from __future__ import annotations

from redes.services.validacao_rede import (
    ContextoLoja,
    OrigemRegra,
    PoliticaIp,
    RegraEndereco,
)

ORIGEM = OrigemRegra(planilha="fixture-regras.xlsx", aba="C", linha_id="END-001")

LOJA_LEGADO = ContextoLoja(perfil="LEGACY_FLAT", rede_base="10.20.30.0")
LOJA_SEGMENTADA = ContextoLoja(perfil="SEGMENTADO", rede_base="10.20.30.0")
LOJA_SEM_PERFIL = ContextoLoja(perfil=None, rede_base="10.20.30.0")


def regra_offset_fixo(**override) -> RegraEndereco:
    dados = {
        "grupo": "GRUPO_FIXTURE",
        "item": "ItemFixo",
        "hostname": "ITEM01",
        "perfil": "LEGACY_FLAT",
        "politica": PoliticaIp.OFFSET_FIXO,
        "final": 17,
        "prefixo_mascara": 24,
        "gateway_final": 1,
        "origem": ORIGEM,
    }
    dados.update(override)
    return RegraEndereco(**dados)


def regra_faixa(**override) -> RegraEndereco:
    dados = {
        "grupo": "GRUPO_FIXTURE",
        "item": "ItemFaixa",
        "hostname": "FAIXA01",
        "perfil": "SEGMENTADO",
        "politica": PoliticaIp.FAIXA,
        "faixa_inicio": 40,
        "faixa_fim": 55,
        "prefixo_mascara": 26,
        "gateway_final": 62,
        "origem": OrigemRegra(
            planilha="fixture-regras.xlsx", aba="C", linha_id="END-002"
        ),
    }
    dados.update(override)
    return RegraEndereco(**dados)


def regra_sequencial(**override) -> RegraEndereco:
    dados = {
        "grupo": "GRUPO_FIXTURE",
        "item": "ItemSequencial",
        "hostname": "SEQ{nn}",
        "perfil": "LEGACY_FLAT",
        "politica": PoliticaIp.SEQUENCIAL,
        "faixa_inicio": 21,
        "faixa_fim": 25,
        "prefixo_mascara": 24,
        "gateway_final": 1,
        "origem": OrigemRegra(
            planilha="fixture-regras.xlsx", aba="C", linha_id="END-003"
        ),
    }
    dados.update(override)
    return RegraEndereco(**dados)
