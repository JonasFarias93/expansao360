"""ADR-076 — o histórico leva o MAC como projeção (não é cadastro de MAC)."""

from __future__ import annotations

import pytest
from django.utils import timezone

from cadastro.models import Equipamento
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import ChamadoBaseTestCase
from historico.models import HistoricoAtivoTimeline
from historico.services.projecao import gerar_historico_execucao

PENDENTE = pytest.mark.xfail(strict=True, reason="ADR-076 ainda não aplicado")


class TestProjecaoMac(ChamadoBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        eq = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        self.chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            status=Chamado.Status.FINALIZADO,
            finalizado_em=timezone.now(),
        )
        self.item = InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=eq,
            tipo="PDV",
            quantidade=1,
            tem_ativo=True,
            deve_configurar=True,
            chave_item_rede="PDV",
            ativo="ATV-1",
            numero_serie="SN-1",
        )
        InstalacaoItem.objects.filter(pk=self.item.pk).update(
            mac="AA:BB:CC:DD:EE:FF"
        ) if hasattr(InstalacaoItem, "mac") else None

    @PENDENTE
    def test_quando_gerar_historico_entao_item_leva_o_mac(self) -> None:
        h = gerar_historico_execucao(self.chamado)

        self.assertEqual(h.itens_snapshot[0]["mac"], "AA:BB:CC:DD:EE:FF")

    @PENDENTE
    def test_quando_gerar_timeline_entao_ativo_leva_o_mac(self) -> None:
        gerar_historico_execucao(self.chamado)

        evento = HistoricoAtivoTimeline.objects.get(
            ativo="ATV-1", chamado_id=self.chamado.pk
        )
        self.assertEqual(evento.mac, "AA:BB:CC:DD:EE:FF")
