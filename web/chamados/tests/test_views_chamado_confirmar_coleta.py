"""Fase 2.4 (D1): confirmar a coleta é ação própria, só em AGUARDANDO_COLETA; não finaliza."""

from __future__ import annotations

from django.urls import reverse

from chamados.models import Chamado
from chamados.tests._base import WebAuthBaseTestCase, grant_cap


class TestConfirmarColeta(WebAuthBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "execucao.chamado.confirmar_coleta")

    def _chamado(self, status: str, **extra) -> Chamado:
        return Chamado.objects.create(
            loja=self.loja, projeto=self.projeto, subprojeto=self.sub, kit=self.kit,
            status=status, **extra,
        )

    def _confirmar(self, chamado: Chamado):
        return self.client.post(reverse("execucao:chamado_confirmar_coleta", args=[chamado.id]))

    def test_em_aguardando_coleta_com_dec_sem_nf_confirma(self) -> None:
        chamado = self._chamado(Chamado.Status.AGUARDANDO_COLETA, contabilidade_numero="C")

        self._confirmar(chamado)

        chamado.refresh_from_db()
        self.assertIsNotNone(chamado.coleta_confirmada_em)
        self.assertEqual(chamado.coleta_confirmada_por, self.user)
        # D1: continua aguardando a finalização (duas ações)
        self.assertEqual(chamado.status, Chamado.Status.AGUARDANDO_COLETA)

    def test_antes_de_aguardando_coleta_nao_confirma_mesmo_com_nf(self) -> None:
        chamado = self._chamado(Chamado.Status.AGUARDANDO_NF, contabilidade_numero="C", nf_saida_numero="1")

        self._confirmar(chamado)

        chamado.refresh_from_db()
        self.assertIsNone(chamado.coleta_confirmada_em)
