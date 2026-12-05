"""
Lista de subprojetos: mostra o nome do projeto (não o código), não mostra o código do
subprojeto e tem botão Editar (só para quem tem cadastro.editar, como em equipamentos).
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cadastro.models import Projeto, Subprojeto
from iam.models import Capability, UserCapability


def grant_cap(user, code: str) -> None:
    cap, _ = Capability.objects.get_or_create(code=code)
    UserCapability.objects.get_or_create(user=user, capability=cap)


class SubprojetoBase(TestCase):
    def setUp(self) -> None:
        self.user = get_user_model().objects.create_user(username="u", password="x")
        grant_cap(self.user, "cadastro.visualizar")
        self.client.force_login(self.user)
        self.projeto = Projeto.objects.create(nome="Expansão Sul")
        self.outro_projeto = Projeto.objects.create(nome="Reforma Norte")
        self.sub = Subprojeto.objects.create(projeto=self.projeto, nome="Fase 1")
        self.url_lista = reverse("registry:subprojeto_list")
        self.url_editar = reverse("registry:subprojeto_update", args=[self.sub.pk])


class TestListaSubprojetos(SubprojetoBase):
    def test_quando_listar_entao_mostra_nome_do_projeto_e_nao_o_codigo(self) -> None:
        resp = self.client.get(self.url_lista)

        self.assertContains(resp, "Expansão Sul")
        self.assertNotContains(resp, self.projeto.codigo)

    def test_quando_listar_entao_nao_mostra_codigo_do_subprojeto(self) -> None:
        resp = self.client.get(self.url_lista)

        self.assertContains(resp, "Fase 1")
        self.assertNotContains(resp, self.sub.codigo)
        self.assertNotContains(resp, ">Código<")

    def test_quando_sem_permissao_de_editar_entao_nao_mostra_botao(self) -> None:
        resp = self.client.get(self.url_lista)

        self.assertNotContains(resp, self.url_editar)

    def test_quando_com_permissao_de_editar_entao_mostra_botao_editar(self) -> None:
        grant_cap(self.user, "cadastro.editar")

        resp = self.client.get(self.url_lista)

        self.assertContains(resp, f'href="{self.url_editar}"')
        self.assertContains(resp, "Editar")


class TestEditarSubprojeto(SubprojetoBase):
    def test_quando_abrir_edicao_entao_titulo_e_editar(self) -> None:
        grant_cap(self.user, "cadastro.editar")

        resp = self.client.get(self.url_editar)

        self.assertContains(resp, "Editar subprojeto")
        self.assertNotContains(resp, "Novo subprojeto")

    def test_quando_salvar_edicao_entao_altera_projeto_e_nome(self) -> None:
        grant_cap(self.user, "cadastro.editar")

        resp = self.client.post(
            self.url_editar, {"projeto": self.outro_projeto.pk, "nome": "Fase 2"}
        )

        self.assertRedirects(resp, self.url_lista, fetch_redirect_response=False)
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.projeto, self.outro_projeto)
        self.assertEqual(self.sub.nome, "Fase 2")

    def test_quando_sem_permissao_de_editar_entao_bloqueia_edicao(self) -> None:
        resp = self.client.post(
            self.url_editar, {"projeto": self.outro_projeto.pk, "nome": "Fase 2"}
        )

        self.assertEqual(resp.status_code, 403)


class TestFormSubprojetoRotulos(SubprojetoBase):
    def test_quando_montar_form_entao_projeto_aparece_so_pelo_nome(self) -> None:
        from cadastro.forms import SubprojetoForm

        opcoes = [str(r) for v, r in SubprojetoForm().fields["projeto"].choices if v]

        self.assertEqual(opcoes, ["Expansão Sul", "Reforma Norte"])

    def test_quando_dois_projetos_com_mesmo_nome_entao_codigo_desempata(self) -> None:
        from cadastro.forms import SubprojetoForm

        repetido = Projeto.objects.create(nome="Expansão Sul")

        opcoes = [str(r) for v, r in SubprojetoForm().fields["projeto"].choices if v]

        self.assertIn(f"Expansão Sul ({self.projeto.codigo})", opcoes)
        self.assertIn(f"Expansão Sul ({repetido.codigo})", opcoes)
        self.assertIn("Reforma Norte", opcoes)

    def test_quando_montar_form_entao_campo_nome_se_chama_nome_subprojeto(self) -> None:
        from cadastro.forms import SubprojetoForm

        self.assertEqual(SubprojetoForm().fields["nome"].label, "Nome subprojeto")

    def test_quando_abrir_edicao_entao_nao_mostra_codigo_do_projeto(self) -> None:
        grant_cap(self.user, "cadastro.editar")

        resp = self.client.get(self.url_editar)

        self.assertContains(resp, ">Expansão Sul</option>")
        self.assertNotContains(resp, self.projeto.codigo)
        self.assertContains(resp, "Nome subprojeto")
