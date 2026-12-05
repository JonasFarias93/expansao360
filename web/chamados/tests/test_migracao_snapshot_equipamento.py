# web/chamados/tests/test_migracao_snapshot_equipamento.py
"""
ADR-064 — preenchimento retroativo do snapshot (migração de `chamados/`).

Bloco A: T-A9 (parte chamados).

Contrato esperado da migração:
- módulo: chamados/migrations/0004_instalacaoitem_snapshot_equipamento.py
- função RunPython: preencher_snapshot_equipamento(apps, schema_editor)
- alvo: itens sem snapshot (equipamento_nome == "")
- efeito: copia nome/configuravel ATUAIS do Equipamento e marca snapshot_aproximado=True
"""
from __future__ import annotations

import importlib

import pytest
from cadastro.models import Equipamento
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import ChamadoBaseTestCase
from django.apps import apps as django_apps

pytestmark = pytest.mark.xfail(
    strict=True,
    reason="ADR-064 pendente — Etapa 04 (A-S2) da edição de Equipamentos",
)

MIGRACAO = "chamados.migrations.0004_instalacaoitem_snapshot_equipamento"


def _preencher() -> None:
    modulo = importlib.import_module(MIGRACAO)
    modulo.preencher_snapshot_equipamento(django_apps, None)


class TestPreenchimentoRetroativo(ChamadoBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.eq = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        self.chamado = Chamado.objects.create(loja=self.loja, is_avulso=True)
        self.item = InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=self.eq,
            tipo="PDV",
            quantidade=1,
            tem_ativo=True,
        )
        # Simula item criado antes da migração (sem snapshot)
        InstalacaoItem.objects.filter(pk=self.item.pk).update(
            equipamento_nome="",
            equipamento_configuravel=False,
            snapshot_aproximado=False,
        )
        # Cadastro mudou depois da criação do item
        Equipamento.objects.filter(pk=self.eq.pk).update(
            nome="MicroComputador", configuravel=True
        )

    def test_quando_item_sem_snapshot_entao_preenche_com_valores_atuais(self) -> None:
        _preencher()

        self.item.refresh_from_db()
        self.assertEqual(self.item.equipamento_nome, "MicroComputador")
        self.assertTrue(self.item.equipamento_configuravel)

    def test_quando_preenchido_retroativamente_entao_marca_aproximado(self) -> None:
        _preencher()

        self.item.refresh_from_db()
        self.assertTrue(self.item.snapshot_aproximado)

    def test_quando_item_ja_tem_snapshot_entao_nao_altera(self) -> None:
        outro = InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=self.eq,
            tipo="PDV",
            quantidade=1,
            tem_ativo=True,
            equipamento_nome="Micro",
            equipamento_configuravel=False,
        )

        _preencher()

        outro.refresh_from_db()
        self.assertEqual(outro.equipamento_nome, "Micro")
        self.assertFalse(outro.equipamento_configuravel)
        self.assertFalse(outro.snapshot_aproximado)
