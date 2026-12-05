"""
Tela "Editar categoria": botão "+ Adicionar tipo".

Bug: a tela carregava o JS do Kit (tipos_formset.js), sem handler para #btn-add-tipo.
O comportamento do clique é coberto no Jest (categorias_formset.test.js); aqui ficam
o contrato do template com o JS e o POST de uma linha nova.
"""

from __future__ import annotations

from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from cadastro.models import Categoria, TipoEquipamento
from iam.models import Capability, UserCapability


def grant_cap(user, code: str) -> None:
    cap, _ = Capability.objects.get_or_create(code=code)
    UserCapability.objects.get_or_create(user=user, capability=cap)


EXEMPLO = str(
    Path(__file__).resolve().parents[2]
    / "redes"
    / "regras"
    / "regras-rede.example.json"
)


@override_settings(REDES_REGRAS_ARQUIVO=EXEMPLO)
class TestCategoriaUpdateAdicionarTipo(TestCase):
    def setUp(self) -> None:
        user = get_user_model().objects.create_user(username="editor", password="x")
        grant_cap(user, "cadastro.visualizar")
        grant_cap(user, "cadastro.editar")
        self.client.force_login(user)
        self.categoria = Categoria.objects.create(nome="Micro")
        self.tipo = TipoEquipamento.objects.create(categoria=self.categoria, nome="PDV")
        self.url = reverse("registry:categoria_update", args=[self.categoria.pk])

    def test_quando_abrir_tela_entao_carrega_js_da_categoria(self) -> None:
        resp = self.client.get(self.url)

        self.assertContains(resp, "cadastro/js/categorias_formset.js")
        self.assertNotContains(resp, "cadastro/js/tipos_formset.js")

    def test_quando_abrir_tela_entao_botao_informa_prefixo_do_formset(self) -> None:
        resp = self.client.get(self.url)
        prefixo = resp.context["formset"].prefix

        self.assertContains(resp, f'data-formset-prefix="{prefixo}"')
        self.assertContains(resp, f'name="{prefixo}-TOTAL_FORMS"')
        self.assertContains(resp, f'name="{prefixo}-__prefix__-nome"')

    def test_quando_postar_linha_nova_entao_cria_o_tipo_com_chave(self) -> None:
        prefixo = self.client.get(self.url).context["formset"].prefix
        dados = {
            "nome": "Micro",
            f"{prefixo}-TOTAL_FORMS": "2",
            f"{prefixo}-INITIAL_FORMS": "1",
            f"{prefixo}-MIN_NUM_FORMS": "0",
            f"{prefixo}-MAX_NUM_FORMS": "1000",
            f"{prefixo}-0-id": str(self.tipo.pk),
            f"{prefixo}-0-nome": "PDV",
            f"{prefixo}-0-disponivel": "on",
            f"{prefixo}-1-nome": "Gerência",
            f"{prefixo}-1-chave_item_rede": "EST",
            f"{prefixo}-1-disponivel": "on",
        }

        resp = self.client.post(self.url, dados)

        self.assertEqual(
            resp.status_code,
            302,
            getattr(resp, "context", None) and resp.context["formset"].errors,
        )
        novo = TipoEquipamento.objects.get(categoria=self.categoria, nome="Gerência")
        self.assertEqual(novo.chave_item_rede, "EST")
