# web/historico/tests/test_services_projecao_snapshot_equipamento.py
"""
ADR-064 — a projeção do histórico usa o snapshot do item, não o Equipamento atual.

Bloco A: T-A7.
"""
from __future__ import annotations

import pytest
from cadastro.models import Equipamento, ItemKit, TipoEquipamento
from chamados.models import Chamado
from chamados.tests._base import ChamadoBaseTestCase
from django.utils import timezone
from historico.models import HistoricoAtivoTimeline
from historico.services.projecao import gerar_historico_execucao

pytestmark = pytest.mark.xfail(
    strict=True,
    reason="ADR-064 pendente — Etapa 04 (A-S6) da edição de Equipamentos",
)


class TestProjecaoUsaSnapshot(ChamadoBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        tipo = TipoEquipamento.objects.create(categoria=self.categoria, nome="PDV")
        self.eq = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True
        )
        ItemKit.objects.create(kit=self.kit, equipamento=self.eq, tipo=tipo, quantidade=1)
        self.chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.EM_ABERTURA,
        )
        self.chamado.gerar_itens_de_instalacao()
        self.chamado.itens.update(ativo="AT-1", numero_serie="SN-1")

        self.chamado.status = Chamado.Status.FINALIZADO
        self.chamado.finalizado_em = timezone.now()
        self.chamado.save(update_fields=["status", "finalizado_em"])

        # Cadastro editado depois da finalização
        self.eq.nome = "MicroComputador"
        self.eq.save()

    def test_quando_regenerar_historico_entao_itens_snapshot_usa_nome_original(
        self,
    ) -> None:
        historico = gerar_historico_execucao(self.chamado)

        self.assertEqual(historico.itens_snapshot[0]["equipamento"], "Micro")

    def test_quando_gerar_timeline_entao_usa_nome_original(self) -> None:
        HistoricoAtivoTimeline.objects.filter(chamado_id=self.chamado.pk).delete()

        gerar_historico_execucao(self.chamado)

        evento = HistoricoAtivoTimeline.objects.get(chamado_id=self.chamado.pk)
        self.assertEqual(evento.equipamento_nome, "Micro")
