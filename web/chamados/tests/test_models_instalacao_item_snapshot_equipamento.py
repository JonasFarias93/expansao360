# web/chamados/tests/test_models_instalacao_item_snapshot_equipamento.py
"""
ADR-064 — Snapshot completo do Equipamento no InstalacaoItem.

Bloco A (domínio): T-A1, T-A3, T-A4, T-A6.
"""
from __future__ import annotations

import pytest
from cadastro.models import Equipamento, ItemKit, TipoEquipamento
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import ChamadoBaseTestCase
from django.core.exceptions import ValidationError

PENDENTE_CONSUMIDORES = pytest.mark.xfail(
    strict=True,
    reason="ADR-064 pendente — Etapa 04 (A-S4) da edição de Equipamentos",
)


class SnapshotEquipamentoBase(ChamadoBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.tipo = TipoEquipamento.objects.create(categoria=self.categoria, nome="PDV")
        self.eq_rastreavel = Equipamento.objects.create(
            nome="Micro",
            categoria=self.categoria,
            tem_ativo=True,
            configuravel=True,
        )
        self.eq_contavel = Equipamento.objects.create(
            nome="Cabo",
            categoria=self.categoria,
            tem_ativo=False,
            configuravel=False,
        )
        ItemKit.objects.create(
            kit=self.kit,
            equipamento=self.eq_rastreavel,
            tipo=self.tipo,
            quantidade=2,
            requer_configuracao=True,
        )
        ItemKit.objects.create(
            kit=self.kit, equipamento=self.eq_contavel, tipo=self.tipo, quantidade=5
        )
        self.chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.EM_ABERTURA,
        )
        self.chamado.gerar_itens_de_instalacao()


class TestSnapshotNaCriacao(SnapshotEquipamentoBase):
    """T-A1 — itens gerados pelo kit gravam o snapshot do Equipamento."""

    def test_quando_gerar_itens_do_kit_entao_grava_nome_e_configuravel(self) -> None:
        for item in self.chamado.itens.filter(equipamento=self.eq_rastreavel):
            self.assertEqual(item.equipamento_nome, "Micro")
            self.assertTrue(item.equipamento_configuravel)

        item_contavel = self.chamado.itens.get(equipamento=self.eq_contavel)
        self.assertEqual(item_contavel.equipamento_nome, "Cabo")
        self.assertFalse(item_contavel.equipamento_configuravel)

    def test_quando_snapshot_capturado_na_criacao_entao_nao_e_aproximado(self) -> None:
        self.assertFalse(self.chamado.itens.filter(snapshot_aproximado=True).exists())


class TestSnapshotExplicito(SnapshotEquipamentoBase):
    """T-A3 — valores informados na criação (ex.: importação legada) são respeitados."""

    def test_quando_snapshot_informado_entao_nao_sobrescreve_com_equipamento(self) -> None:
        item = InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=self.eq_rastreavel,
            tipo="PDV",
            quantidade=1,
            tem_ativo=True,
            equipamento_nome="Micro Legado",
            equipamento_configuravel=False,
            snapshot_aproximado=True,
        )
        item.refresh_from_db()

        self.assertEqual(item.equipamento_nome, "Micro Legado")
        self.assertFalse(item.equipamento_configuravel)
        self.assertTrue(item.snapshot_aproximado)


class TestSnapshotImuneAEdicaoDoCadastro(SnapshotEquipamentoBase):
    """T-A4 — editar o Equipamento não altera itens já criados."""

    def test_quando_renomear_equipamento_entao_item_mantem_nome_original(self) -> None:
        self.eq_rastreavel.nome = "MicroComputador"
        self.eq_rastreavel.save()

        for item in self.chamado.itens.filter(equipamento=self.eq_rastreavel):
            item.refresh_from_db()
            self.assertEqual(item.equipamento_nome, "Micro")

    def test_quando_desmarcar_configuravel_entao_item_mantem_configuracao_original(
        self,
    ) -> None:
        self.eq_rastreavel.configuravel = False
        self.eq_rastreavel.save()

        for item in self.chamado.itens.filter(equipamento=self.eq_rastreavel):
            item.refresh_from_db()
            self.assertTrue(item.equipamento_configuravel)

    def test_quando_item_salvo_novamente_entao_snapshot_nao_e_recapturado(self) -> None:
        self.eq_rastreavel.nome = "MicroComputador"
        self.eq_rastreavel.configuravel = False
        self.eq_rastreavel.save()

        item = self.chamado.itens.filter(equipamento=self.eq_rastreavel).first()
        item.ativo = "AT-1"
        item.save()
        item.refresh_from_db()

        self.assertEqual(item.equipamento_nome, "Micro")
        self.assertTrue(item.equipamento_configuravel)

    def test_quando_converter_para_str_entao_usa_nome_do_snapshot(self) -> None:
        self.eq_rastreavel.nome = "MicroComputador"
        self.eq_rastreavel.save()

        item = self.chamado.itens.filter(equipamento=self.eq_rastreavel).first()
        item.refresh_from_db()

        self.assertIn("Micro", str(item))
        self.assertNotIn("MicroComputador", str(item))


@PENDENTE_CONSUMIDORES
class TestMensagensDeValidacaoUsamSnapshot(SnapshotEquipamentoBase):
    """T-A6 — mensagens de finalização citam o nome do snapshot."""

    def test_quando_finalizar_com_pendencias_entao_mensagem_usa_nome_original(
        self,
    ) -> None:
        self.eq_rastreavel.nome = "MicroComputador"
        self.eq_rastreavel.save()

        with self.assertRaises(ValidationError) as ctx:
            self.chamado.finalizar()

        mensagens = " ".join(ctx.exception.messages)
        self.assertIn("'Micro PDV'", mensagens)
        self.assertNotIn("MicroComputador", mensagens)
