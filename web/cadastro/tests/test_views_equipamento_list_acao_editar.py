# web/cadastro/tests/test_views_equipamento_list_acao_editar.py
"""
Ação Editar na listagem de Equipamentos (RF-01).

Bloco C: T10 / T10b.
O botão aparece somente para quem tem `cadastro.editar`; o backend continua
retornando 403 para os demais (ver test_views_equipamento_update.py).
"""
from __future__ import annotations

import pytest
from cadastro.models import Categoria, Equipamento
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from iam.models import Capability, UserCapability

PENDENTE = pytest.mark.xfail(
    strict=True,
    reason="Pendente — Etapa 04 (A02) da edição de Equipamentos",
)


def grant_cap(user, code: str) -> None:
    cap, _ = Capability.objects.get_or_create(code=code)
    UserCapability.objects.get_or_create(user=user, capability=cap)


class EquipamentoListBase(TestCase):
    def setUp(self) -> None:
        categoria = Categoria.objects.create(nome="Impressoras")
        self.equipamentos = [
            Equipamento.objects.create(nome="Impressora", categoria=categoria),
            Equipamento.objects.create(nome="Leitor", categoria=categoria),
        ]
        self.url = reverse("registry:equipamento_list")

    def _login(self, *caps: str) -> None:
        user = get_user_model().objects.create_user(username="u", password="x")
        for cap in caps:
            grant_cap(user, cap)
        self.client.force_login(user)

    def _url_edicao(self, equipamento: Equipamento) -> str:
        return reverse("registry:equipamento_update", args=[equipamento.pk])


class TestListagemAcaoEditar(EquipamentoListBase):
    @PENDENTE
    def test_quando_usuario_com_cadastro_editar_entao_exibe_editar_por_equipamento(
        self,
    ) -> None:
        self._login("cadastro.visualizar", "cadastro.editar")

        resp = self.client.get(self.url)

        self.assertEqual(resp.status_code, 200)
        for equipamento in self.equipamentos:
            self.assertContains(resp, f'href="{self._url_edicao(equipamento)}"')

    def test_quando_usuario_so_visualiza_entao_nao_exibe_editar(self) -> None:
        self._login("cadastro.visualizar")

        resp = self.client.get(self.url)

        self.assertEqual(resp.status_code, 200)
        for equipamento in self.equipamentos:
            self.assertNotContains(resp, self._url_edicao(equipamento))
