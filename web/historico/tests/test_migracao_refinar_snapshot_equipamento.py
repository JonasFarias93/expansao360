# web/historico/tests/test_migracao_refinar_snapshot_equipamento.py
"""
ADR-064 — refinamento do nome retroativo a partir do histórico (migração de `historico/`).

Bloco A: T-A9 (parte historico).

Contrato esperado da migração:
- módulo: historico/migrations/0002_refinar_snapshot_equipamento_nome.py
- dependência: chamados 0004_instalacaoitem_snapshot_equipamento
- função RunPython: refinar_equipamento_nome(apps, schema_editor)
- alvo: itens com snapshot_aproximado=True cujo Chamado possui HistoricoExecucao
- efeito: equipamento_nome ← itens_snapshot[*]["equipamento"] (match por id do item);
  snapshot_aproximado permanece True; equipamento_configuravel não é alterado.
"""
from __future__ import annotations

import importlib

import pytest
from cadastro.models import Equipamento
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import ChamadoBaseTestCase
from django.apps import apps as django_apps
from django.utils import timezone
from historico.models import HistoricoExecucao

pytestmark = pytest.mark.xfail(
    strict=True,
    reason="ADR-064 pendente — Etapa 04 (A-S3) da edição de Equipamentos",
)

MIGRACAO = "historico.migrations.0002_refinar_snapshot_equipamento_nome"


def _refinar() -> None:
    modulo = importlib.import_module(MIGRACAO)
    modulo.refinar_equipamento_nome(django_apps, None)


class TestRefinamentoPeloHistorico(ChamadoBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.eq = Equipamento.objects.create(
            nome="MicroComputador", categoria=self.categoria, tem_ativo=True
        )
        self.chamado = Chamado.objects.create(loja=self.loja, is_avulso=True)
        self.item = InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=self.eq,
            tipo="PDV",
            quantidade=1,
            tem_ativo=True,
            equipamento_nome="MicroComputador",
            equipamento_configuravel=True,
            snapshot_aproximado=True,
        )
        HistoricoExecucao.objects.update_or_create(
            chamado_id=self.chamado.pk,
            defaults={
                "protocolo": "P-1",
                "tipo": "ENVIO",
                "status_final": "FINALIZADO",
                "loja_codigo": self.loja.codigo,
                "loja_nome": self.loja.nome,
                "projeto_codigo": "",
                "projeto_nome": "",
                "subprojeto_codigo": "",
                "subprojeto_nome": "",
                "kit_nome": "",
                "criado_em": timezone.now(),
                "itens_snapshot": [{"id": self.item.pk, "equipamento": "Micro"}],
            },
        )

    def test_quando_ha_historico_entao_usa_nome_gravado_na_finalizacao(self) -> None:
        _refinar()

        self.item.refresh_from_db()
        self.assertEqual(self.item.equipamento_nome, "Micro")
        self.assertTrue(self.item.snapshot_aproximado)
        self.assertTrue(self.item.equipamento_configuravel)

    def test_quando_item_nao_aproximado_entao_nao_altera(self) -> None:
        InstalacaoItem.objects.filter(pk=self.item.pk).update(snapshot_aproximado=False)

        _refinar()

        self.item.refresh_from_db()
        self.assertEqual(self.item.equipamento_nome, "MicroComputador")

    def test_quando_item_ausente_no_historico_entao_mantem_valor(self) -> None:
        HistoricoExecucao.objects.filter(chamado_id=self.chamado.pk).update(
            itens_snapshot=[{"id": 999999, "equipamento": "Outro"}]
        )

        _refinar()

        self.item.refresh_from_db()
        self.assertEqual(self.item.equipamento_nome, "MicroComputador")
