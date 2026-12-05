# web/cadastro/tests/test_views_loja_perfil_rede.py
"""ADR-069 — perfil de rede editável à mão no cadastro de lojas."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from iam.models import Capability, UserCapability

from cadastro.forms import LojaForm
from cadastro.models import Loja


def grant_cap(user, code: str) -> None:
    cap, _ = Capability.objects.get_or_create(code=code)
    UserCapability.objects.get_or_create(user=user, capability=cap)


class TestLojaFormPerfilRede(TestCase):
    def test_quando_montar_form_entao_tem_campo_perfil_de_rede(self) -> None:
        form = LojaForm()

        self.assertIn("perfil_rede", form.fields)
        self.assertEqual(form.fields["perfil_rede"].label, "Perfil de rede")
        self.assertFalse(form.fields["perfil_rede"].required)


class TestLojaUpdatePerfilRede(TestCase):
    def setUp(self) -> None:
        user = get_user_model().objects.create_user(username="editor", password="x")
        grant_cap(user, "cadastro.visualizar")
        grant_cap(user, "cadastro.editar")
        self.client.force_login(user)
        self.loja = Loja.objects.create(codigo="6", nome="LOJA TESTE", hist="6")
        self.url = reverse("registry:loja_update", args=[self.loja.pk])

    def _dados(self, **override) -> dict:
        dados = {"codigo": "6", "nome": "LOJA TESTE", "hist": "6", "perfil_rede": ""}
        dados.update(override)
        return dados

    def test_quando_abrir_edicao_entao_exibe_campo_perfil(self) -> None:
        resp = self.client.get(self.url)

        self.assertContains(resp, 'name="perfil_rede"')
        self.assertContains(resp, "Segmentada")

    def test_quando_marcar_segmentada_entao_persiste(self) -> None:
        self.client.post(self.url, self._dados(perfil_rede="SEGMENTADO"))

        self.loja.refresh_from_db()
        self.assertEqual(self.loja.perfil_rede, "SEGMENTADO")

    def test_quando_voltar_para_nao_definido_entao_persiste_vazio(self) -> None:
        Loja.objects.filter(pk=self.loja.pk).update(perfil_rede="LEGACY_FLAT")

        self.client.post(self.url, self._dados(perfil_rede=""))

        self.loja.refresh_from_db()
        self.assertEqual(self.loja.perfil_rede, "")
