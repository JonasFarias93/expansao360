# web/cadastro/tests/test_models_tipo_equipamento_chave_item_rede.py
"""ADR-070 — TipoEquipamento aponta o item de rede por chave (texto no banco; no form, dropdown das regras — ADR-072)."""

from __future__ import annotations

from pathlib import Path

import pytest
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from cadastro.forms import TipoEquipamentoForm
from cadastro.models import Categoria, TipoEquipamento

EXEMPLO = str(
    Path(__file__).resolve().parents[2]
    / "redes"
    / "regras"
    / "regras-rede.example.json"
)


@override_settings(REDES_REGRAS_ARQUIVO=EXEMPLO)
class TestTipoEquipamentoChaveItemRede(TestCase):
    def setUp(self) -> None:
        self.categoria = Categoria.objects.create(nome="Categoria Teste")

    def test_quando_criado_sem_chave_entao_fica_vazia(self) -> None:
        tipo = TipoEquipamento.objects.create(categoria=self.categoria, nome="Tipo A")

        self.assertEqual(tipo.chave_item_rede, "")

    def test_quando_salvar_chave_entao_normaliza_maiusculas_e_espacos(self) -> None:
        tipo = TipoEquipamento.objects.create(
            categoria=self.categoria, nome="Tipo A", chave_item_rede="  item  "
        )

        tipo.refresh_from_db()
        self.assertEqual(tipo.chave_item_rede, "ITEM")

    def test_quando_chave_com_caracteres_invalidos_entao_recusa(self) -> None:
        for invalida in ("IT EM", "ITEM!", "ÍTEM"):
            tipo = TipoEquipamento(
                categoria=self.categoria, nome="Tipo A", chave_item_rede=invalida
            )
            with pytest.raises(ValidationError) as erro:
                tipo.full_clean()
            self.assertIn("chave_item_rede", erro.value.message_dict)

    def test_quando_montar_form_entao_tem_campo_opcional_de_chave(self) -> None:
        form = TipoEquipamentoForm()

        self.assertIn("chave_item_rede", form.fields)
        self.assertFalse(form.fields["chave_item_rede"].required)
        self.assertEqual(form.fields["chave_item_rede"].label, "Item de rede (chave)")

    def test_quando_form_recebe_chave_da_lista_entao_persiste(self) -> None:
        form = TipoEquipamentoForm(
            data={"nome": "Tipo B", "disponivel": "on", "chave_item_rede": "EST"}
        )
        form.instance.categoria = self.categoria

        self.assertTrue(form.is_valid(), form.errors)
        tipo = form.save()
        self.assertEqual(tipo.chave_item_rede, "EST")


@override_settings(REDES_REGRAS_ARQUIVO=EXEMPLO)
class TestCategoriaUpdateChaveItemRede(TestCase):
    """ADR-070 — a chave do item de rede é editada junto com os tipos, na tela da categoria."""

    def setUp(self) -> None:
        from django.contrib.auth import get_user_model

        from iam.models import Capability, UserCapability

        user = get_user_model().objects.create_user(username="editor", password="x")
        for code in ("cadastro.visualizar", "cadastro.editar"):
            cap, _ = Capability.objects.get_or_create(code=code)
            UserCapability.objects.get_or_create(user=user, capability=cap)
        self.client.force_login(user)
        self.categoria = Categoria.objects.create(nome="Categoria Teste")
        self.tipo = TipoEquipamento.objects.create(
            categoria=self.categoria, nome="Tipo A"
        )

    def _url(self) -> str:
        from django.urls import reverse

        return reverse("registry:categoria_update", args=[self.categoria.pk])

    def test_quando_abrir_categoria_entao_exibe_campo_de_chave_dos_tipos(self) -> None:
        resp = self.client.get(self._url())

        self.assertContains(resp, "Item de rede (chave)")
        self.assertContains(resp, "chave_item_rede")

    def test_quando_salvar_tipo_com_chave_entao_persiste(self) -> None:
        prefixo = self.client.get(self._url()).context["formset"].prefix
        dados = {
            "nome": "Categoria Teste",
            f"{prefixo}-TOTAL_FORMS": "1",
            f"{prefixo}-INITIAL_FORMS": "1",
            f"{prefixo}-MIN_NUM_FORMS": "0",
            f"{prefixo}-MAX_NUM_FORMS": "1000",
            f"{prefixo}-0-id": str(self.tipo.pk),
            f"{prefixo}-0-nome": "Tipo A",
            f"{prefixo}-0-chave_item_rede": "SRV",
            f"{prefixo}-0-disponivel": "on",
        }

        self.client.post(self._url(), dados)

        self.tipo.refresh_from_db()
        self.assertEqual(self.tipo.chave_item_rede, "SRV")
