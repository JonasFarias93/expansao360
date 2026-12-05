# web/cadastro/tests/test_views_loja_segmentacao.py
"""ADR-074 — Segmentação da loja no cadastro, na edição e na listagem."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cadastro.forms import LojaForm
from cadastro.models import Loja
from iam.models import Capability, UserCapability


def grant_cap(user, code: str) -> None:
    cap, _ = Capability.objects.get_or_create(code=code)
    UserCapability.objects.get_or_create(user=user, capability=cap)


class TestLojaFormSegmentacao(TestCase):
    def test_quando_montar_form_entao_campo_segmentacao_com_ajuda(self) -> None:
        campo = LojaForm().fields["segmentacao"]

        self.assertEqual(campo.label, "Segmentação da loja")
        self.assertEqual(campo.help_text, "Selecione a situação atual da loja.")
        self.assertNotIn("perfil_rede", LojaForm().fields)

    def test_quando_novo_cadastro_entao_vem_padrao(self) -> None:
        self.assertEqual(LojaForm()["segmentacao"].value(), "PADRAO")


class LojaViewsBase(TestCase):
    def setUp(self) -> None:
        user = get_user_model().objects.create_user(username="editor", password="x")
        grant_cap(user, "cadastro.visualizar")
        grant_cap(user, "cadastro.editar")
        self.client.force_login(user)

    def _dados(self, **override) -> dict:
        dados = {"codigo": "6", "nome": "LOJA TESTE", "hist": "6"}
        dados.update(override)
        return dados


class TestLojaCadastroSegmentacao(LojaViewsBase):
    def test_quando_cadastrar_sem_alterar_entao_salva_padrao(self) -> None:
        self.client.post(
            reverse("registry:loja_create"), self._dados(segmentacao="PADRAO")
        )

        self.assertEqual(Loja.objects.get(codigo="6").segmentacao, "PADRAO")

    def test_quando_cadastrar_segmentada_entao_salva_segmentado(self) -> None:
        self.client.post(
            reverse("registry:loja_create"), self._dados(segmentacao="SEGMENTADO")
        )

        self.assertEqual(Loja.objects.get(codigo="6").segmentacao, "SEGMENTADO")


class TestLojaEdicaoSegmentacao(LojaViewsBase):
    def setUp(self) -> None:
        super().setUp()
        self.loja = Loja.objects.create(codigo="6", nome="LOJA TESTE", hist="6")
        self.url = reverse("registry:loja_update", args=[self.loja.pk])

    def test_quando_abrir_edicao_entao_mostra_opcao_salva(self) -> None:
        Loja.objects.filter(pk=self.loja.pk).update(segmentacao="NAO_SEGMENTADO")

        resp = self.client.get(self.url)

        self.assertContains(resp, 'name="segmentacao"')
        self.assertContains(
            resp,
            '<option value="NAO_SEGMENTADO" selected>Não segmentada</option>',
            html=True,
        )

    def test_quando_marcar_nao_segmentada_entao_salva(self) -> None:
        self.client.post(self.url, self._dados(segmentacao="NAO_SEGMENTADO"))

        self.loja.refresh_from_db()
        self.assertEqual(self.loja.segmentacao, "NAO_SEGMENTADO")


class TestLojaListagemSegmentacao(LojaViewsBase):
    def test_quando_listar_entao_exibe_segmentacao(self) -> None:
        Loja.objects.create(codigo="7", nome="LOJA SEG", segmentacao="SEGMENTADO")

        resp = self.client.get(reverse("registry:loja_list"))

        self.assertContains(resp, "Segmentação")
        self.assertContains(resp, "Segmentada")
