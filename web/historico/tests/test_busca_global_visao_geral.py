# web/historico/tests/test_busca_global_visao_geral.py
"""V5 — busca global e visão geral da Central de Histórico."""

from __future__ import annotations

from chamados.models import Chamado
from chamados.tests._base import grant_cap
from django.urls import reverse

from historico.services.busca_global import TipoBusca, buscar
from historico.services.visao_geral import (
    MAX_RECENTES,
    encerramentos_recentes,
    indicadores,
)
from historico.tests.test_services_perfil_loja import RETORNADO, F, PerfilLojaBase


class BuscaBase(PerfilLojaBase):
    def setUp(self) -> None:
        super().setUp()
        self.envio = self.chamado(status=F, dias_atras=10, ativos=("ATV-9",))
        Chamado.objects.filter(pk=self.envio.pk).update(nf_saida_numero="5501")
        self.envio.refresh_from_db()


class TestBuscaGlobal(BuscaBase):
    def tipos(self, resultado) -> list[str]:
        return [g.tipo for g in resultado.grupos]

    def test_termo_vazio_nao_busca(self) -> None:
        self.assertEqual(buscar("  ").grupos, [])

    def test_tudo_agrupa_por_categoria(self) -> None:
        r = buscar("5501")
        self.assertEqual(self.tipos(r), [TipoBusca.NF])
        r = buscar("L1")
        self.assertIn(TipoBusca.LOJA, self.tipos(r))

    def test_ativo_que_casa_por_codigo_e_serie_aparece_uma_vez(self) -> None:
        r = buscar("ATV-9")  # código ATV-9 e série SN-ATV-9
        self.assertEqual(self.tipos(r), [TipoBusca.ATIVO])
        self.assertEqual(r.total, 1)

    def test_cada_tipo_encontra_o_seu(self) -> None:
        casos = {
            TipoBusca.LOJA: ("Loja 1", reverse("historico:loja", args=["L1"])),
            TipoBusca.CHAMADO: (
                self.envio.protocolo,
                reverse("historico:execucao_detalhe", args=[self.envio.pk]),
            ),
            TipoBusca.ATIVO: (
                "atv-9",
                reverse("historico:ativo_timeline", args=["ATV-9"]),
            ),
            TipoBusca.SERIE: (
                "SN-ATV-9",
                reverse("historico:ativo_timeline", args=["ATV-9"]),
            ),
            TipoBusca.NF: ("5501", reverse("historico:nf", args=["5501"])),
        }
        for tipo, (termo, url) in casos.items():
            with self.subTest(tipo=tipo):
                r = buscar(termo, tipo)
                self.assertEqual(self.tipos(r), [tipo])
                self.assertEqual(r.grupos[0].resultados[0].url, url)

    def test_tipo_restringe_a_busca(self) -> None:
        r = buscar("ATV-9", TipoBusca.NF)
        self.assertEqual(r.grupos, [])

    def test_ativo_e_serie_sao_buscas_distintas(self) -> None:
        self.assertEqual(buscar("SN-", TipoBusca.ATIVO).grupos, [])
        self.assertEqual(len(buscar("SN-", TipoBusca.SERIE).grupos), 1)

    def test_correspondencia_exata_marcada(self) -> None:
        r = buscar(self.envio.protocolo, TipoBusca.CHAMADO)
        self.assertTrue(r.grupos[0].resultados[0].exato)
        r = buscar("550", TipoBusca.NF)
        self.assertFalse(r.grupos[0].resultados[0].exato)

    def test_tipo_invalido_vira_tudo(self) -> None:
        self.assertEqual(buscar("L1", "xpto").tipo, TipoBusca.TUDO)


class TestVisaoGeral(BuscaBase):
    def test_indicadores(self) -> None:
        self.chamado(ativos=("ATV-9 ", "atv-10"))  # em andamento; ATV-9 é o mesmo ativo
        ret = self.chamado(
            tipo=Chamado.Tipo.RETORNO,
            status=Chamado.Status.CANCELADO,
            origem=self.envio,
            ativos=("ATV-9",),
            status_retorno=RETORNADO,
        )

        ind = indicadores()

        self.assertEqual((ind.chamados, ind.finalizados, ind.em_andamento), (3, 1, 1))
        self.assertEqual(ind.lojas_atendidas, 1)
        self.assertEqual(ind.ativos_rastreados, 2)
        self.assertEqual(ind.notas_fiscais, 1)
        self.assertEqual(encerramentos_recentes()[0], ret)  # o mais recente primeiro


class TestCentralView(BuscaBase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "historico.visualizar")
        self.client.force_login(self.user)
        self.url = reverse("historico:busca")

    def test_sem_termo_mostra_visao_geral(self) -> None:
        resp = self.client.get(self.url)

        for secao in ("busca", "indicadores", "acesso-rapido", "encerramentos"):
            self.assertContains(resp, f'data-secao="{secao}"')
        self.assertIsNone(resp.context["busca"])

    def test_com_termo_mostra_resultados_agrupados(self) -> None:
        resp = self.client.get(self.url, {"q": "5501"})

        self.assertContains(resp, 'data-grupo="nf"')
        self.assertNotContains(resp, 'data-secao="indicadores"')

    def test_pesquisas_recentes_ficam_na_sessao_sem_repetir(self) -> None:
        for termo in ["a", "b", "a"] + [f"t{i}" for i in range(MAX_RECENTES)]:
            self.client.get(self.url, {"q": termo})

        recentes = self.client.get(self.url).context["recentes"]

        self.assertEqual(len(recentes), MAX_RECENTES)
        self.assertEqual(recentes[0]["termo"], f"t{MAX_RECENTES - 1}")
        self.assertEqual(len({r["termo"] for r in recentes}), MAX_RECENTES)

    def test_parametros_legados_continuam_funcionando(self) -> None:
        resp = self.client.get(self.url, {"nf": "5501"})

        self.assertEqual(resp.context["tipo"], "nf")
        self.assertContains(resp, reverse("historico:nf", args=["5501"]))
