# web/historico/tests/test_views_permissoes.py
"""
H-01 / H-02 — Permissão e somente leitura das páginas do Histórico.

RF-10: o Histórico exige `historico.visualizar`; sem ela → HTTP 403.
RF-09: nenhuma página do Histórico aceita escrita.
"""

from __future__ import annotations

from cadastro.models import Categoria, Equipamento, Loja
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import grant_cap
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from historico.models import HistoricoExecucao


class HistoricoPermissoesBase(TestCase):
    def setUp(self) -> None:
        self.loja = Loja.objects.create(codigo="L1", nome="Loja 1")
        HistoricoExecucao.objects.create(
            chamado_id=999,
            protocolo="CHA-TESTE",
            tipo="ENVIO",
            status_final="FINALIZADO",
            loja_codigo="L1",
            loja_nome="Loja 1",
            projeto_codigo="P1",
            projeto_nome="Projeto 1",
            subprojeto_codigo="S1",
            subprojeto_nome="Sub 1",
            kit_nome="Kit",
            criado_em=timezone.now(),
            finalizado_em=timezone.now(),
        )
        cat = Categoria.objects.create(nome="Infra")
        eq = Equipamento.objects.create(nome="Micro", categoria=cat, tem_ativo=True)
        chamado = Chamado.objects.create(
            loja=self.loja,
            tipo=Chamado.Tipo.ENVIO,
            is_avulso=True,
            nf_saida_numero="123456",
        )
        InstalacaoItem.objects.create(
            chamado=chamado,
            equipamento=eq,
            tipo="PDV",
            quantidade=1,
            tem_ativo=True,
            ativo="ATV-1",
        )
        self.urls = [
            reverse("historico:busca"),
            reverse("historico:loja", args=["L1"]),
            reverse("historico:ativo_timeline", args=["ATV-1"]),
            reverse("historico:execucao_detalhe", args=[chamado.pk]),
            reverse("historico:nf", args=["123456"]),
            reverse("historico:auditoria"),
        ]
        self.user = get_user_model().objects.create_user(
            username="leitor", password="x"
        )


class TestHistoricoExigeCapability(HistoricoPermissoesBase):
    def test_quando_anonimo_entao_redireciona_para_login(self) -> None:
        for url in self.urls:
            with self.subTest(url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 302)
                self.assertIn("login", resp["Location"])

    def test_quando_sem_capability_entao_403(self) -> None:
        self.client.force_login(self.user)
        for url in self.urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_quando_so_tem_capability_de_execucao_entao_403(self) -> None:
        grant_cap(self.user, "execucao.chamado.visualizar")
        self.client.force_login(self.user)
        for url in self.urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_quando_tem_historico_visualizar_entao_200(self) -> None:
        grant_cap(self.user, "historico.visualizar")
        self.client.force_login(self.user)
        for url in self.urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)


class TestHistoricoSomenteLeitura(HistoricoPermissoesBase):
    def test_quando_post_entao_405_e_nada_muda(self) -> None:
        grant_cap(self.user, "historico.visualizar")
        self.client.force_login(self.user)
        antes = list(HistoricoExecucao.objects.values())

        for url in self.urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url, {"x": "1"}).status_code, 405)

        self.assertEqual(list(HistoricoExecucao.objects.values()), antes)
