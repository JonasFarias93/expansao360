"""Fase 2.5 (RF-06): a tela mostra as pendências que o gate da próxima etapa devolve."""

from __future__ import annotations

from django.urls import reverse

from chamados.models import Chamado
from chamados.tests._base import WebAuthBaseTestCase, grant_cap


class TestTelaMostraPendenciasDoGate(WebAuthBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "execucao.chamado.visualizar")

    def _tela(self, chamado: Chamado):
        return self.client.get(reverse("execucao:chamado_detalhe", args=[chamado.id]))

    def test_aguardando_nf_lista_pendencias_do_gate_3(self) -> None:
        chamado = Chamado.objects.create(
            loja=self.loja, projeto=self.projeto, subprojeto=self.sub, kit=self.kit,
            status=Chamado.Status.AGUARDANDO_NF, contabilidade_numero="CTB",
        )

        resp = self._tela(chamado)

        self.assertEqual(resp.context["proxima_etapa"], Chamado.Status.AGUARDANDO_COLETA)
        codigos = [p.code for p in resp.context["pendencias_proxima_etapa"]]
        self.assertEqual(codigos, ["EVIDENCIA_OBRIGATORIA"])
        self.assertContains(resp, 'id="pendencias-proxima-etapa"')
        self.assertContains(resp, "Declaração de Conteúdo (DEC)")

    def test_encerrado_nao_tem_proxima_etapa(self) -> None:
        chamado = Chamado.objects.create(
            loja=self.loja, projeto=self.projeto, subprojeto=self.sub, kit=self.kit,
            status=Chamado.Status.CANCELADO,
        )

        resp = self._tela(chamado)

        self.assertIsNone(resp.context["proxima_etapa"])
        self.assertNotContains(resp, 'id="pendencias-proxima-etapa"')
