# web/cadastro/tests/test_models_loja_segmentacao.py
"""ADR-074 — Segmentação da loja: característica do cadastro (substitui o perfil_rede do ADR-069)."""

from __future__ import annotations

import importlib

import pytest
from django.core.exceptions import ValidationError
from django.test import TestCase

from cadastro.models import Loja


class TestLojaSegmentacao(TestCase):
    def test_quando_loja_criada_entao_fica_padrao(self) -> None:
        loja = Loja.objects.create(codigo="1", nome="LOJA TESTE")

        self.assertEqual(loja.segmentacao, "PADRAO")
        self.assertEqual(loja.get_segmentacao_display(), "Padrão")

    def test_quando_ler_opcoes_entao_padrao_segmentada_e_nao_segmentada(self) -> None:
        self.assertEqual(
            list(Loja.Segmentacao.choices),
            [
                ("PADRAO", "Padrão"),
                ("SEGMENTADO", "Segmentada"),
                ("NAO_SEGMENTADO", "Não segmentada"),
            ],
        )

    def test_quando_valor_fora_das_opcoes_entao_recusa(self) -> None:
        loja = Loja(codigo="2", nome="LOJA TESTE", segmentacao="LEGACY_FLAT")

        with pytest.raises(ValidationError) as erro:
            loja.full_clean()

        self.assertIn("segmentacao", erro.value.message_dict)


class TestMigracaoSegmentacao(TestCase):
    """A migração converte os valores antigos sem perder classificação."""

    def test_quando_migrar_entao_converte_valores_antigos(self) -> None:
        migracao = importlib.import_module("cadastro.migrations.0005_segmentacao_loja")

        self.assertEqual(
            migracao.SEGMENTACAO_POR_PERFIL,
            {"": "PADRAO", "LEGACY_FLAT": "NAO_SEGMENTADO", "SEGMENTADO": "SEGMENTADO"},
        )
        self.assertEqual(
            migracao.PERFIL_POR_SEGMENTACAO,
            {"PADRAO": "", "NAO_SEGMENTADO": "LEGACY_FLAT", "SEGMENTADO": "SEGMENTADO"},
        )
