# web/historico/tests/test_lista_chamados_unificada.py
"""
Unificação: a antiga página "Histórico de Chamados" (execucao:historico) passou a ser a
página "Chamados" da Central de Histórico. Uma única área Histórico, uma navegação.
"""

from __future__ import annotations

from datetime import timedelta

from chamados.models import Chamado
from chamados.tests._base import grant_cap
from django.urls import reverse

from historico.services.lista_chamados import FiltrosChamados, listar_chamados
from historico.tests.test_services_perfil_loja import F, PerfilLojaBase

ABAS = ("visao-geral", "chamados", "lojas", "ativos", "notas-fiscais", "auditoria")


class ListaBase(PerfilLojaBase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "historico.visualizar")
        self.client.force_login(self.user)
        self.url = reverse("historico:chamados")


class TestListaDeChamados(ListaBase):
    def test_filtro_por_loja_mantem_o_comportamento_do_filtro_java(self) -> None:
        self.loja.codigo = "02"
        self.loja.save()
        loja_12 = self.loja.__class__.objects.create(codigo="12", nome="Loja 12")
        c1 = self.chamado()
        c2 = self.chamado(loja=loja_12)

        for parametro in ("loja", "java"):  # "java" era o nome na página antiga
            with self.subTest(parametro=parametro):
                html = self.client.get(self.url, {parametro: "02"}).content.decode()
                self.assertIn(c1.protocolo, html)
                self.assertNotIn(c2.protocolo, html)

    def test_busca_por_texto_cobre_os_campos_da_pagina_antiga(self) -> None:
        c = self.chamado(ativos=("ATV-77",))
        Chamado.objects.filter(pk=c.pk).update(
            nf_saida_numero="4455", contabilidade_numero="CT-9"
        )
        self.chamado(ativos=("OUTRO",))

        for termo in (
            c.protocolo,
            "4455",
            "ct-9",
            "Loja 1",
            "Projeto 1",
            "atv-77",
            "SN-ATV-77",
        ):
            with self.subTest(termo=termo):
                ids = list(
                    listar_chamados(FiltrosChamados(q=termo)).values_list(
                        "pk", flat=True
                    )
                )
                self.assertIn(c.pk, ids)
        self.assertEqual(listar_chamados(FiltrosChamados(q="atv-77")).count(), 1)

    def test_filtros_de_status_tipo_e_periodo(self) -> None:
        fin = self.chamado(status=F, dias_atras=40)
        aberto = self.chamado()
        Chamado.objects.filter(pk=fin.pk).update(
            criado_em=self.agora - timedelta(days=40)
        )

        def ids(**kw) -> set[int]:
            return set(
                listar_chamados(FiltrosChamados(**kw)).values_list("pk", flat=True)
            )

        self.assertEqual(ids(status="FINALIZADO"), {fin.pk})
        self.assertEqual(ids(tipo="RETORNO"), set())
        self.assertEqual(ids(de=(self.agora - timedelta(days=5)).date()), {aberto.pk})

    def test_filtros_invalidos_sao_ignorados(self) -> None:
        f = FiltrosChamados.da_query({"status": "xpto", "tipo": "x", "de": "ontem"})
        self.assertEqual((f.status, f.tipo, f.de), ("", "", None))

    def test_pagina_paginada_e_com_links_para_a_central(self) -> None:
        for _ in range(55):
            self.chamado()

        resp = self.client.get(self.url)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context["pagina"]), 50)
        c = resp.context["pagina"][0]
        self.assertContains(resp, reverse("historico:execucao_detalhe", args=[c.pk]))
        self.assertContains(resp, reverse("historico:loja", args=["L1"]))


class TestUmaUnicaAreaHistorico(ListaBase):
    def test_endereco_antigo_redireciona_para_a_central_mantendo_filtros(self) -> None:
        resp = self.client.get("/execucao/historico/", {"java": "02", "q": "x"})

        self.assertEqual(resp.status_code, 301)
        self.assertEqual(resp["Location"], f"{self.url}?java=02&q=x")

    def test_todas_as_paginas_tem_a_mesma_navegacao(self) -> None:
        c = self.chamado(status=F, dias_atras=3, ativos=("A1",))
        Chamado.objects.filter(pk=c.pk).update(nf_saida_numero="9001")
        paginas = [
            reverse("historico:busca"),
            self.url,
            reverse("historico:execucao_detalhe", args=[c.pk]),
            reverse("historico:loja", args=["L1"]),
            reverse("historico:ativo_timeline", args=["A1"]),
            reverse("historico:nf", args=["9001"]),
            reverse("historico:auditoria"),
        ]
        for url in paginas:
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                self.assertEqual(html.count('data-secao="nav-central"'), 1)
                for aba in ABAS:
                    self.assertIn(f'data-aba="{aba}"', html)

    def test_aba_ativa_acompanha_a_pagina(self) -> None:
        c = self.chamado(ativos=("A1",))
        casos = {
            reverse("historico:busca"): "visao-geral",
            self.url: "chamados",
            reverse("historico:execucao_detalhe", args=[c.pk]): "chamados",
            reverse("historico:loja", args=["L1"]): "lojas",
            reverse("historico:ativo_timeline", args=["A1"]): "ativos",
            reverse("historico:auditoria"): "auditoria",
            reverse("historico:busca") + "?tipo=nf": "notas-fiscais",
        }
        for url, aba in casos.items():
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                trecho = html.split(f'data-aba="{aba}"', 1)[1][:200]
                self.assertIn("border-slate-900", trecho)

    def test_barra_lateral_tem_uma_unica_entrada_de_historico(self) -> None:
        html = self.client.get(self.url).content.decode()
        barra = html.split("<aside", 1)[1].split("</aside>", 1)[0]

        self.assertEqual(barra.count('<span class="text-sm">Histórico</span>'), 1)
        self.assertNotIn("/execucao/historico/", barra)
        self.assertNotIn("Histórico de Chamados", html)
        self.assertNotIn("Histórico &amp; Auditoria", html)
