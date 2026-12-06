# web/historico/tests/test_views_perfil_loja.py
"""Fase 3 — página do perfil histórico da loja (RF-09)."""

from __future__ import annotations

from chamados.models import Chamado
from chamados.tests._base import grant_cap
from django.urls import reverse

from historico.tests.test_services_perfil_loja import RETORNADO, F, PerfilLojaBase


class PerfilLojaViewBase(PerfilLojaBase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "historico.visualizar")
        self.client.force_login(self.user)
        self.url = reverse("historico:loja", args=[self.loja.codigo])


class TestPerfilLojaView(PerfilLojaViewBase):
    def test_quando_loja_inexistente_entao_404(self) -> None:
        resp = self.client.get(reverse("historico:loja", args=["NAO-EXISTE"]))
        self.assertEqual(resp.status_code, 404)

    def test_mostra_identificacao_indicadores_e_secoes(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        self.chamado(tipo=Chamado.Tipo.RETORNO, ativos=("A1",), origem=envio)

        resp = self.client.get(self.url)

        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "historico/loja.html")
        html = resp.content.decode()
        self.assertIn("L1 — Loja 1", html)
        self.assertIn("Recife/PE", html)
        for secao in (
            "identificacao",
            "indicadores",
            "projetos",
            "equipamentos",
            "chamados",
            "linha-do-tempo",
        ):
            self.assertIn(f'data-secao="{secao}"', html)
        self.assertIn('data-indicador="total_chamados">2<', html)
        self.assertIn('data-indicador="na_loja">1<', html)
        self.assertIn('data-indicador="em_transito">1<', html)
        self.assertIn(envio.protocolo, html)
        self.assertIn("Projeto 1", html)

    def test_loja_so_com_chamado_em_andamento_aparece(self) -> None:
        aberto = self.chamado()

        html = self.client.get(self.url).content.decode()

        self.assertIn(aberto.protocolo, html)
        self.assertIn("Nenhum chamado finalizado", html)

    def test_filtro_por_tipo_de_evento(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        self.chamado(
            tipo=Chamado.Tipo.RETORNO,
            status=F,
            dias_atras=2,
            ativos=("A1",),
            status_retorno=RETORNADO,
            origem=envio,
        )

        resp = self.client.get(self.url, {"evento": "RETORNO_FINALIZADO"})

        eventos = list(resp.context["eventos_pagina"])
        self.assertEqual([e.tipo_codigo for e in eventos], ["RETORNO_FINALIZADO"])

    def test_linha_do_tempo_paginada(self) -> None:
        for i in range(20):  # 2 eventos por chamado finalizado = 40 eventos
            self.chamado(status=F, dias_atras=i + 1)

        primeira = self.client.get(self.url)
        segunda = self.client.get(self.url, {"pagina": 2})

        self.assertEqual(len(primeira.context["eventos_pagina"]), 30)
        self.assertEqual(len(segunda.context["eventos_pagina"]), 10)
        self.assertGreaterEqual(
            primeira.context["eventos_pagina"][-1].ocorrido_em,
            segunda.context["eventos_pagina"][0].ocorrido_em,
        )


class TestBuscaLevaAoPerfilDaLoja(PerfilLojaViewBase):
    def test_busca_por_codigo_lista_loja_mesmo_sem_historico(self) -> None:
        resp = self.client.get(
            reverse("historico:busca"), {"loja": "L1"}
        )  # parâmetro legado

        self.assertEqual(resp.status_code, 200)
        grupo = resp.context["busca"].grupos[0]
        self.assertEqual((grupo.tipo, grupo.resultados[0].url), ("loja", self.url))
        self.assertContains(resp, self.url)

    def test_busca_por_nome_lista_loja(self) -> None:
        resp = self.client.get(
            reverse("historico:busca"), {"q": "Loja 2", "tipo": "loja"}
        )

        titulos = [r.titulo for r in resp.context["busca"].grupos[0].resultados]
        self.assertEqual(titulos, ["L2 — Loja 2"])
