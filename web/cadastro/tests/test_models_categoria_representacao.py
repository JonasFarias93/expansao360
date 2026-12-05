"""
Categoria é exibida pelo nome (selects de equipamento, admin, textos).

Bug: o `__str__` foi removido em 0fb9f9d, e os selects passaram a mostrar "Categoria object (N)".
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cadastro.forms import EquipamentoForm
from cadastro.models import Categoria, Equipamento
from iam.models import Capability, UserCapability


class TestCategoriaStr(TestCase):
    def test_quando_converter_para_texto_entao_mostra_o_nome(self) -> None:
        categoria = Categoria.objects.create(nome="Impressoras")

        self.assertEqual(str(categoria), "Impressoras")

    def test_quando_montar_form_de_equipamento_entao_opcao_mostra_o_nome(self) -> None:
        categoria = Categoria.objects.create(nome="Impressoras")

        opcoes = [
            str(rotulo)
            for valor, rotulo in EquipamentoForm().fields["categoria"].choices
            if valor
        ]

        self.assertIn("Impressoras", opcoes)
        self.assertNotIn(f"Categoria object ({categoria.pk})", opcoes)


class TestTelaEditarEquipamentoCategoria(TestCase):
    def test_quando_abrir_edicao_entao_select_mostra_nome_da_categoria(self) -> None:
        user = get_user_model().objects.create_user(username="editor", password="x")
        for code in ("cadastro.visualizar", "cadastro.editar"):
            cap, _ = Capability.objects.get_or_create(code=code)
            UserCapability.objects.get_or_create(user=user, capability=cap)
        self.client.force_login(user)
        categoria = Categoria.objects.create(nome="Micro")
        equipamento = Equipamento.objects.create(nome="Micro", categoria=categoria)

        resp = self.client.get(
            reverse("registry:equipamento_update", args=[equipamento.pk])
        )

        self.assertContains(resp, ">Micro</option>")
        self.assertNotContains(resp, "Categoria object")
