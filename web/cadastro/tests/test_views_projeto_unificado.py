"""
ADR-073 — Projeto com data e máquinas esperadas; subprojetos editados dentro do projeto.
"""

from __future__ import annotations

import datetime

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cadastro.forms import ProjetoForm
from cadastro.models import Projeto, Subprojeto
from iam.models import Capability, UserCapability

PENDENTE = pytest.mark.xfail(strict=True, reason="ADR-073 ainda não aplicado")
PREFIXO = "subprojetos"


def grant_cap(user, code: str) -> None:
    cap, _ = Capability.objects.get_or_create(code=code)
    UserCapability.objects.get_or_create(user=user, capability=cap)


def dados_formset(subs: list[dict], iniciais: int) -> dict:
    dados = {
        f"{PREFIXO}-TOTAL_FORMS": str(len(subs)),
        f"{PREFIXO}-INITIAL_FORMS": str(iniciais),
        f"{PREFIXO}-MIN_NUM_FORMS": "0",
        f"{PREFIXO}-MAX_NUM_FORMS": "1000",
    }
    for i, sub in enumerate(subs):
        for campo, valor in sub.items():
            dados[f"{PREFIXO}-{i}-{campo}"] = valor
    return dados


class ProjetoBase(TestCase):
    def setUp(self) -> None:
        self.user = get_user_model().objects.create_user(username="u", password="x")
        grant_cap(self.user, "cadastro.visualizar")
        grant_cap(self.user, "cadastro.editar")
        self.client.force_login(self.user)
        self.projeto = (
            Projeto.objects.create(
                nome="Rollout 300 Lojas",
                data=datetime.date(2027, 1, 15),
                maquinas_esperadas=300,
            )
            if hasattr(Projeto, "maquinas_esperadas")
            else Projeto.objects.create(nome="Rollout 300 Lojas")
        )
        self.sub_a = Subprojeto.objects.create(projeto=self.projeto, nome="Fase 1")
        self.sub_b = Subprojeto.objects.create(projeto=self.projeto, nome="Fase 2")
        self.url_lista = reverse("registry:projeto_list")
        self.url_editar = reverse("registry:projeto_update", args=[self.projeto.pk])
        self.url_novo = reverse("registry:projeto_create")

    def _post_editar(self, subs: list[dict], **projeto):
        dados = {
            "nome": "Rollout 300 Lojas",
            "data": "2027-01-15",
            "maquinas_esperadas": "300",
            "cor_slug": "SLATE",
        }
        dados.update(projeto)
        dados.update(dados_formset(subs, iniciais=2))
        return self.client.post(self.url_editar, dados)

    def _subs_atuais(self) -> list[dict]:
        return [
            {"id": str(self.sub_a.pk), "nome": "Fase 1"},
            {"id": str(self.sub_b.pk), "nome": "Fase 2"},
        ]


class TestModelProjeto(TestCase):
    @PENDENTE
    def test_quando_criar_sem_planejamento_entao_campos_ficam_vazios(self) -> None:
        projeto = Projeto.objects.create(nome="Sem plano")

        self.assertIsNone(projeto.data)
        self.assertIsNone(projeto.maquinas_esperadas)

    @PENDENTE
    def test_quando_montar_form_entao_tem_nome_data_maquinas_e_cor(self) -> None:
        form = ProjetoForm()

        self.assertEqual(
            list(form.fields), ["nome", "data", "maquinas_esperadas", "cor_slug"]
        )
        self.assertEqual(
            form.fields["maquinas_esperadas"].label, "Quantidade de máquinas esperadas"
        )
        self.assertFalse(form.fields["data"].required)
        self.assertFalse(form.fields["maquinas_esperadas"].required)


class TestListaProjetos(ProjetoBase):
    @PENDENTE
    def test_quando_listar_entao_mostra_codigo_nome_data_e_maquinas(self) -> None:
        resp = self.client.get(self.url_lista)

        for texto in ("Código", "Nome", "Data", "Máquinas esperadas"):
            self.assertContains(resp, texto)
        self.assertContains(resp, self.projeto.codigo)
        self.assertContains(resp, "15/01/2027")
        self.assertContains(resp, ">300<")

    @PENDENTE
    def test_quando_com_permissao_entao_mostra_editar(self) -> None:
        resp = self.client.get(self.url_lista)

        self.assertContains(resp, f'href="{self.url_editar}"')

    def test_quando_sem_permissao_entao_nao_mostra_editar(self) -> None:
        UserCapability.objects.filter(
            user=self.user, capability__code="cadastro.editar"
        ).delete()

        resp = self.client.get(self.url_lista)

        self.assertNotContains(resp, f'href="{self.url_editar}"')


class TestTelaEditarProjeto(ProjetoBase):
    @PENDENTE
    def test_quando_abrir_entao_tem_card_de_dados_e_card_de_subprojetos(self) -> None:
        resp = self.client.get(self.url_editar)

        self.assertContains(resp, "Dados do projeto")
        self.assertContains(resp, "Subprojetos")
        self.assertContains(resp, 'id="btn-add-subprojeto"')
        self.assertContains(resp, f'name="{PREFIXO}-0-nome"')
        self.assertContains(resp, f'name="{PREFIXO}-__prefix__-nome"')
        self.assertNotContains(resp, f'name="{PREFIXO}-0-projeto"')
        self.assertNotContains(resp, self.sub_a.codigo)

    @PENDENTE
    def test_quando_salvar_entao_grava_projeto_e_subprojetos_juntos(self) -> None:
        subs = self._subs_atuais()
        subs[0]["nome"] = "Fase 1 — Sul"
        subs.append({"nome": "Fase 3"})

        resp = self._post_editar(
            subs, nome="Rollout 350 Lojas", maquinas_esperadas="350", data="2027-02-01"
        )

        self.assertRedirects(resp, self.url_lista, fetch_redirect_response=False)
        self.projeto.refresh_from_db()
        self.assertEqual(self.projeto.nome, "Rollout 350 Lojas")
        self.assertEqual(self.projeto.maquinas_esperadas, 350)
        self.assertEqual(self.projeto.data, datetime.date(2027, 2, 1))
        nomes = sorted(self.projeto.subprojetos.values_list("nome", flat=True))
        self.assertEqual(nomes, ["Fase 1 — Sul", "Fase 2", "Fase 3"])

    @PENDENTE
    def test_quando_marcar_remover_subprojeto_sem_uso_entao_apaga(self) -> None:
        subs = self._subs_atuais()
        subs[1]["DELETE"] = "on"

        self._post_editar(subs)

        self.assertFalse(Subprojeto.objects.filter(pk=self.sub_b.pk).exists())

    @PENDENTE
    def test_quando_maquinas_negativa_entao_recusa(self) -> None:
        resp = self._post_editar(self._subs_atuais(), maquinas_esperadas="-1")

        self.assertEqual(resp.status_code, 200)
        self.assertIn("maquinas_esperadas", resp.context["form"].errors)


class TestNovoProjeto(ProjetoBase):
    @PENDENTE
    def test_quando_criar_com_subprojetos_entao_grava_tudo(self) -> None:
        dados = {
            "nome": "Adição 2027",
            "data": "2027-03-01",
            "maquinas_esperadas": "40",
            "cor_slug": "BLUE",
        }
        dados.update(
            dados_formset([{"nome": "Lote A"}, {"nome": "Lote B"}], iniciais=0)
        )

        resp = self.client.post(self.url_novo, dados)

        self.assertRedirects(resp, self.url_lista, fetch_redirect_response=False)
        novo = Projeto.objects.get(nome="Adição 2027")
        self.assertEqual(novo.maquinas_esperadas, 40)
        self.assertEqual(
            sorted(novo.subprojetos.values_list("nome", flat=True)),
            ["Lote A", "Lote B"],
        )

    @PENDENTE
    def test_quando_abrir_novo_entao_mesma_tela_com_card_de_subprojetos(self) -> None:
        resp = self.client.get(self.url_novo)

        self.assertContains(resp, "Novo projeto")
        self.assertContains(resp, 'id="btn-add-subprojeto"')


class TestRotasAntigasDeSubprojeto(ProjetoBase):
    @PENDENTE
    def test_quando_abrir_lista_de_subprojetos_entao_vai_para_projetos(self) -> None:
        resp = self.client.get(reverse("registry:subprojeto_list"))

        self.assertRedirects(resp, self.url_lista, fetch_redirect_response=False)

    @PENDENTE
    def test_quando_editar_subprojeto_entao_vai_para_o_projeto_pai(self) -> None:
        resp = self.client.get(
            reverse("registry:subprojeto_update", args=[self.sub_a.pk])
        )

        self.assertRedirects(resp, self.url_editar, fetch_redirect_response=False)

    @PENDENTE
    def test_quando_novo_subprojeto_entao_vai_para_projetos(self) -> None:
        resp = self.client.get(reverse("registry:subprojeto_create"))

        self.assertRedirects(resp, self.url_lista, fetch_redirect_response=False)

    @PENDENTE
    def test_quando_abrir_menu_entao_nao_tem_item_subprojetos(self) -> None:
        resp = self.client.get(self.url_lista)

        self.assertNotContains(resp, ">Subprojetos</span>")
        self.assertContains(resp, ">Projetos</span>")
