"""
ADR-073 — subprojeto usado por Chamado não pode ser removido pela tela do projeto.

Fica em `chamados/tests/` porque o cenário depende de `chamados/`; `cadastro/` não conhece `chamados/`.
"""

from __future__ import annotations

import pytest
from django.urls import reverse

from cadastro.models import Subprojeto
from chamados.models import Chamado
from chamados.tests._base import WebAuthBaseTestCase, grant_cap

PENDENTE = pytest.mark.xfail(strict=True, reason="ADR-073 ainda não aplicado")


class TestSubprojetoEmUso(WebAuthBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "cadastro.visualizar")
        grant_cap(self.user, "cadastro.editar")
        self.livre = Subprojeto.objects.create(projeto=self.projeto, nome="Livre")
        Chamado.objects.create(
            loja=self.loja, projeto=self.projeto, subprojeto=self.sub
        )

    @PENDENTE
    def test_quando_subprojeto_tem_chamado_entao_possui_vinculos(self) -> None:
        self.assertTrue(self.sub.possui_vinculos())
        self.assertFalse(self.livre.possui_vinculos())

    @PENDENTE
    def test_quando_remover_subprojeto_em_uso_entao_bloqueia_com_mensagem(self) -> None:
        url = reverse("registry:projeto_update", args=[self.projeto.pk])
        dados = {
            "nome": self.projeto.nome,
            "cor_slug": "SLATE",
            "subprojetos-TOTAL_FORMS": "2",
            "subprojetos-INITIAL_FORMS": "2",
            "subprojetos-MIN_NUM_FORMS": "0",
            "subprojetos-MAX_NUM_FORMS": "1000",
            "subprojetos-0-id": str(self.sub.pk),
            "subprojetos-0-nome": self.sub.nome,
            "subprojetos-0-DELETE": "on",
            "subprojetos-1-id": str(self.livre.pk),
            "subprojetos-1-nome": "Livre",
        }

        resp = self.client.post(url, dados)

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(Subprojeto.objects.filter(pk=self.sub.pk).exists())
        self.assertContains(resp, "em uso")
