"""ADR-072 — opções de chave de item de rede para o cadastro de tipos (dropdown)."""

from __future__ import annotations

from pathlib import Path

import pytest
from django.test import override_settings

EXEMPLO = str(
    Path(__file__).resolve().parents[1] / "regras" / "regras-rede.example.json"
)

pytestmark = pytest.mark.xfail(
    strict=True, reason="ADR-072: opções de chave ainda não existem"
)


def test_quando_listar_opcoes_entao_uma_por_chave_com_itens_da_planilha() -> None:
    from redes.services.regras_rede import carregar_regras

    opcoes = carregar_regras(EXEMPLO).opcoes_chave()

    assert opcoes == [
        ("EST", "EST — Estação Exemplo"),
        ("PEND", "PEND — Item Pendente"),
        ("PERIF", "PERIF — Periférico Exemplo"),
        ("SRV", "SRV — Servidor Exemplo / Servidor Exemplo 2"),
    ]


@override_settings(REDES_REGRAS_ARQUIVO=EXEMPLO)
def test_quando_arquivo_configurado_entao_devolve_opcoes_sem_aviso() -> None:
    from redes.services.regras_rede import opcoes_chave_item_rede

    opcoes, aviso = opcoes_chave_item_rede()

    assert [chave for chave, _ in opcoes] == ["EST", "PEND", "PERIF", "SRV"]
    assert aviso is None


@override_settings(REDES_REGRAS_ARQUIVO="")
def test_quando_arquivo_nao_configurado_entao_sem_opcoes_e_com_aviso() -> None:
    from redes.services.regras_rede import opcoes_chave_item_rede

    opcoes, aviso = opcoes_chave_item_rede()

    assert opcoes == []
    assert "REDES_REGRAS_ARQUIVO" in aviso


@override_settings(REDES_REGRAS_ARQUIVO="/caminho/que/nao/existe.json")
def test_quando_arquivo_nao_encontrado_entao_sem_opcoes_e_com_aviso() -> None:
    from redes.services.regras_rede import opcoes_chave_item_rede

    opcoes, aviso = opcoes_chave_item_rede()

    assert opcoes == []
    assert "não encontrado" in aviso
