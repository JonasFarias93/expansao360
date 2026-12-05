"""
Página inicial do Cadastro: título "Cadastro" (sem "Registry") e caixinhas do mesmo tamanho.

O layout em si é visual; aqui fica o contrato do template:
- todas as caixinhas usam a mesma classe de card e ocupam a altura da linha;
- o grid usa linhas de altura igual (`auto-rows-fr`).
"""

from __future__ import annotations

import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from iam.models import Capability, UserCapability


class TestCadastroHomeLayout(TestCase):
    def setUp(self) -> None:
        user = get_user_model().objects.create_user(username="editor", password="x")
        cap, _ = Capability.objects.get_or_create(code="cadastro.visualizar")
        UserCapability.objects.get_or_create(user=user, capability=cap)
        self.client.force_login(user)
        self.resp = self.client.get(reverse("registry:home"))
        self.html = self.resp.content.decode()

    def test_quando_abrir_entao_titulo_e_so_cadastro(self) -> None:
        self.assertNotContains(self.resp, "Registry")
        self.assertContains(self.resp, ">Cadastro</div>")

    def test_quando_abrir_entao_grid_tem_linhas_de_altura_igual(self) -> None:
        self.assertRegex(self.html, r'class="[^"]*\bgrid\b[^"]*\bauto-rows-fr\b')

    def test_quando_abrir_entao_todas_as_caixinhas_ocupam_a_altura_da_linha(
        self,
    ) -> None:
        links = re.findall(
            r'<a href="[^"]+" class="([^"]*)">\s*<div class="([^"]*)"', self.html
        )

        self.assertEqual(len(links), 4)
        for classe_link, classe_card in links:
            self.assertIn("h-full", classe_link.split())
            self.assertIn("h-full", classe_card.split())

    def test_quando_abrir_entao_lista_os_quatro_cadastros(self) -> None:
        for nome in ("Lojas", "Equipamentos", "Projetos", "Kits"):
            self.assertContains(self.resp, nome)
