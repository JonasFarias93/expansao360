"""
ADR-072 — a chave do item de rede do tipo é escolhida num dropdown com as chaves do arquivo de regras.
Usa só as regras fictícias de `redes/regras/regras-rede.example.json`.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from django import forms
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from cadastro.forms import TipoEquipamentoForm
from cadastro.models import Categoria, TipoEquipamento
from iam.models import Capability, UserCapability

EXEMPLO = str(
    Path(__file__).resolve().parents[2]
    / "redes"
    / "regras"
    / "regras-rede.example.json"
)
PENDENTE = pytest.mark.xfail(strict=True, reason="ADR-072: campo ainda é texto livre")


def _opcoes(form) -> list[tuple[str, str]]:
    return [(str(v), str(r)) for v, r in form.fields["chave_item_rede"].choices]


@override_settings(REDES_REGRAS_ARQUIVO=EXEMPLO)
class TestDropdownChave(TestCase):
    def setUp(self) -> None:
        self.categoria = Categoria.objects.create(nome="Categoria Teste")

    @PENDENTE
    def test_quando_montar_form_entao_campo_e_dropdown_com_vazio_primeiro(self) -> None:
        form = TipoEquipamentoForm()

        self.assertIsInstance(form.fields["chave_item_rede"].widget, forms.Select)
        self.assertEqual(_opcoes(form)[0], ("", "— sem item de rede —"))
        self.assertFalse(form.fields["chave_item_rede"].required)
        self.assertEqual(form.fields["chave_item_rede"].label, "Item de rede (chave)")

    @PENDENTE
    def test_quando_montar_form_entao_opcoes_vem_do_arquivo_de_regras(self) -> None:
        form = TipoEquipamentoForm()

        self.assertEqual(
            _opcoes(form)[1:],
            [
                ("EST", "EST — Estação Exemplo"),
                ("PEND", "PEND — Item Pendente"),
                ("PERIF", "PERIF — Periférico Exemplo"),
                ("SRV", "SRV — Servidor Exemplo / Servidor Exemplo 2"),
            ],
        )

    def test_quando_escolher_chave_da_lista_entao_salva(self) -> None:
        form = TipoEquipamentoForm(
            data={"nome": "Estação", "disponivel": "on", "chave_item_rede": "EST"}
        )
        form.instance.categoria = self.categoria

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().chave_item_rede, "EST")

    @PENDENTE
    def test_quando_chave_fora_da_lista_entao_recusa(self) -> None:
        form = TipoEquipamentoForm(
            data={"nome": "Estação", "disponivel": "on", "chave_item_rede": "ESTACAO"}
        )
        form.instance.categoria = self.categoria

        self.assertFalse(form.is_valid())
        self.assertIn("chave_item_rede", form.errors)

    @PENDENTE
    def test_quando_tipo_tem_chave_que_saiu_das_regras_entao_mantem_como_opcao_marcada(
        self,
    ) -> None:
        tipo = TipoEquipamento.objects.create(
            categoria=self.categoria, nome="Antigo", chave_item_rede="VELHA"
        )

        form = TipoEquipamentoForm(instance=tipo)

        self.assertIn(("VELHA", "VELHA (não está nas regras)"), _opcoes(form))
        dados = {"nome": "Antigo", "disponivel": "on", "chave_item_rede": "VELHA"}
        self.assertTrue(TipoEquipamentoForm(data=dados, instance=tipo).is_valid())

    def test_quando_escolher_sem_item_de_rede_entao_salva_vazio(self) -> None:
        tipo = TipoEquipamento.objects.create(
            categoria=self.categoria, nome="Cabo", chave_item_rede="EST"
        )

        form = TipoEquipamentoForm(
            data={"nome": "Cabo", "disponivel": "on", "chave_item_rede": ""},
            instance=tipo,
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().chave_item_rede, "")


@override_settings(REDES_REGRAS_ARQUIVO="")
class TestDropdownSemArquivoDeRegras(TestCase):
    @PENDENTE
    def test_quando_sem_arquivo_entao_so_vazio_e_valor_atual_e_avisa(self) -> None:
        categoria = Categoria.objects.create(nome="Categoria Teste")
        tipo = TipoEquipamento.objects.create(
            categoria=categoria, nome="PDV", chave_item_rede="PDV"
        )

        form = TipoEquipamentoForm(instance=tipo)

        self.assertEqual(
            _opcoes(form),
            [("", "— sem item de rede —"), ("PDV", "PDV (não está nas regras)")],
        )
        self.assertIn("REDES_REGRAS_ARQUIVO", form.aviso_regras)


@override_settings(REDES_REGRAS_ARQUIVO=EXEMPLO)
class TestTelaCategoriaDropdown(TestCase):
    def setUp(self) -> None:
        user = get_user_model().objects.create_user(username="editor", password="x")
        for code in ("cadastro.visualizar", "cadastro.editar"):
            cap, _ = Capability.objects.get_or_create(code=code)
            UserCapability.objects.get_or_create(user=user, capability=cap)
        self.client.force_login(user)
        self.categoria = Categoria.objects.create(nome="Categoria Teste")
        TipoEquipamento.objects.create(
            categoria=self.categoria, nome="Estação", chave_item_rede="EST"
        )
        self.url = reverse("registry:categoria_update", args=[self.categoria.pk])

    @PENDENTE
    def test_quando_abrir_tela_entao_linhas_e_linha_nova_tem_dropdown(self) -> None:
        resp = self.client.get(self.url)
        prefixo = resp.context["formset"].prefix

        self.assertContains(resp, f'<select name="{prefixo}-0-chave_item_rede"')
        self.assertContains(
            resp, f'<select name="{prefixo}-__prefix__-chave_item_rede"'
        )
        self.assertContains(resp, "EST — Estação Exemplo")

    @PENDENTE
    @override_settings(REDES_REGRAS_ARQUIVO="")
    def test_quando_sem_arquivo_de_regras_entao_tela_avisa(self) -> None:
        resp = self.client.get(self.url)

        self.assertContains(resp, "REDES_REGRAS_ARQUIVO")
