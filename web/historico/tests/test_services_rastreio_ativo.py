# web/historico/tests/test_services_rastreio_ativo.py
"""V2 — Rastreabilidade por ativo (RF-11)."""

from __future__ import annotations

from chamados.models import Chamado, EvidenciaChamado, InstalacaoItem
from chamados.tests._base import grant_cap
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from historico.services.perfil_loja import montar_perfil_loja
from historico.services.rastreio_ativo import buscar_ativos, montar_rastreio_ativo
from historico.tests.test_services_perfil_loja import (
    NAO_RETORNADO,
    RETORNADO,
    F,
    PerfilLojaBase,
)

R = Chamado.Tipo.RETORNO


class RastreioBase(PerfilLojaBase):
    def retorno(
        self, envio, *, dias_atras, status=F, desfecho=RETORNADO, ativos=("A1",)
    ):
        return self.chamado(
            tipo=R,
            status=status,
            dias_atras=dias_atras,
            ativos=ativos,
            status_retorno=desfecho if status == F else None,
            origem=envio,
        )


class TestRastreioIdentificacaoELocalizacao(RastreioBase):
    def test_ativo_inexistente_retorna_none(self) -> None:
        self.assertIsNone(montar_rastreio_ativo("NAO-EXISTE"))
        self.assertIsNone(montar_rastreio_ativo("   "))

    def test_envio_finalizado_coloca_na_loja(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))

        r = montar_rastreio_ativo("A1")

        self.assertEqual(r.codigo, "A1")
        self.assertEqual(r.equipamento, "Micro")
        self.assertEqual(r.numeros_serie, ["SN-A1"])
        self.assertFalse(r.localizacao.na_matriz)
        self.assertEqual(r.localizacao.loja_codigo, "L1")
        self.assertEqual(r.localizacao.protocolo, envio.protocolo)

    def test_codigo_e_normalizado_como_no_dominio(self) -> None:
        self.chamado(status=F, dias_atras=10, ativos=(" a1 ",))

        r = montar_rastreio_ativo("A1")

        self.assertIsNotNone(r)
        self.assertEqual(r.localizacao.loja_codigo, "L1")

    def test_sem_movimentacao_efetiva_fica_na_matriz(self) -> None:
        self.chamado(ativos=("A1",))  # ENVIO em andamento

        r = montar_rastreio_ativo("A1")

        self.assertTrue(r.localizacao.na_matriz)
        self.assertTrue(r.localizacao.sem_movimentacao)
        self.assertEqual(len(r.em_transito), 1)

    def test_retornado_volta_para_matriz(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        ret = self.retorno(envio, dias_atras=3)

        r = montar_rastreio_ativo("A1")

        self.assertTrue(r.localizacao.na_matriz)
        self.assertFalse(r.localizacao.sem_movimentacao)
        self.assertEqual(r.localizacao.protocolo, ret.protocolo)

    def test_nao_retornado_permanece_na_loja(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        self.retorno(envio, dias_atras=3, desfecho=NAO_RETORNADO)

        r = montar_rastreio_ativo("A1")

        self.assertEqual(r.localizacao.loja_codigo, "L1")
        self.assertTrue(r.ciclos[0].aberto)

    def test_retorno_em_andamento_nao_muda_localizacao(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        self.retorno(envio, dias_atras=0, status=Chamado.Status.AGUARDANDO_COLETA)

        r = montar_rastreio_ativo("A1")

        self.assertEqual(r.localizacao.loja_codigo, "L1")
        self.assertEqual([p.tipo for p in r.em_transito], [R])

    def test_cancelado_nao_movimenta(self) -> None:
        self.chamado(status=Chamado.Status.CANCELADO, ativos=("A1",))

        r = montar_rastreio_ativo("A1")

        self.assertTrue(r.localizacao.sem_movimentacao)
        self.assertEqual(r.em_transito, [])
        self.assertIn("Cancelado", r.participacoes[0].desfecho)


class TestRastreioCiclosELojas(RastreioBase):
    def test_ciclos_completos_em_varias_lojas(self) -> None:
        e1 = self.chamado(status=F, dias_atras=30, ativos=("A1",))
        self.retorno(e1, dias_atras=20)
        e2 = self.chamado(loja=self.outra, status=F, dias_atras=10, ativos=("A1",))

        r = montar_rastreio_ativo("A1")

        self.assertEqual(
            [c.loja_codigo for c in r.ciclos], ["L2", "L1"]
        )  # recente primeiro
        self.assertTrue(r.ciclos[0].aberto)
        self.assertIsNotNone(r.ciclos[1].retorno)
        self.assertEqual(r.localizacao.loja_codigo, "L2")
        self.assertEqual(r.localizacao.protocolo, e2.protocolo)
        passagens = {p.loja_codigo: p for p in r.lojas}
        self.assertTrue(passagens["L2"].ainda_esta)
        self.assertFalse(passagens["L1"].ainda_esta)
        self.assertEqual(r.alertas, [])

    def test_envio_sem_retorno_anterior_gera_alerta(self) -> None:
        self.chamado(status=F, dias_atras=30, ativos=("A1",))
        self.chamado(loja=self.outra, status=F, dias_atras=10, ativos=("A1",))

        r = montar_rastreio_ativo("A1")

        self.assertTrue(r.ciclos[1].encerrado_sem_retorno)
        self.assertEqual(len(r.alertas), 1)
        self.assertIn("sem retorno registrado", r.alertas[0])

    def test_dois_chamados_em_andamento_gera_alerta(self) -> None:
        self.chamado(ativos=("A1",))
        self.chamado(loja=self.outra, ativos=("A1",))

        r = montar_rastreio_ativo("A1")

        self.assertTrue(any("mais de um Chamado em andamento" in a for a in r.alertas))

    def test_numero_de_serie_divergente_gera_alerta(self) -> None:
        c = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        InstalacaoItem.objects.filter(chamado=c).update(numero_serie="OUTRO")
        self.chamado(ativos=("A1",))

        r = montar_rastreio_ativo("A1")

        self.assertEqual(set(r.numeros_serie), {"SN-A1", "OUTRO"})
        self.assertTrue(any("número de série" in a for a in r.alertas))


class TestRastreioDocumentosEBusca(RastreioBase):
    def test_documentos_do_chamado_aparecem_na_participacao(self) -> None:
        c = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        EvidenciaChamado.objects.create(
            chamado=c,
            tipo=EvidenciaChamado.Tipo.NF_SAIDA,
            arquivo=SimpleUploadedFile(
                "nf.pdf", b"%PDF-1.4", content_type="application/pdf"
            ),
        )

        p = montar_rastreio_ativo("A1").participacoes[0]

        self.assertEqual([d.tipo_label for d in p.documentos], ["NF Saída"])
        self.assertTrue(p.documentos[0].url)

    def test_busca_por_codigo_e_por_serie_um_resultado_por_ativo(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1", "B2"))
        self.retorno(envio, dias_atras=3)

        por_codigo = buscar_ativos("a1")
        por_serie = buscar_ativos("sn-b2")

        self.assertEqual([a.codigo for a in por_codigo], ["A1"])
        self.assertEqual([a.codigo for a in por_serie], ["B2"])
        self.assertEqual(buscar_ativos("  "), [])

    def test_consultas_nao_crescem_com_participacoes(self) -> None:
        e = self.chamado(status=F, dias_atras=40, ativos=("A1",))
        self.retorno(e, dias_atras=35)
        with CaptureQueriesContext(connection) as poucos:
            montar_rastreio_ativo("A1")

        for i in range(4):
            e = self.chamado(status=F, dias_atras=30 - i * 5, ativos=("A1",))
            self.retorno(e, dias_atras=28 - i * 5)
        with CaptureQueriesContext(connection) as muitos:
            montar_rastreio_ativo("A1")

        self.assertEqual(len(poucos.captured_queries), len(muitos.captured_queries))

    def test_perfil_da_loja_e_rastreio_concordam_na_localizacao(self) -> None:
        e1 = self.chamado(status=F, dias_atras=30, ativos=(" a1",))
        self.retorno(e1, dias_atras=20, ativos=("A1",))
        self.chamado(loja=self.outra, status=F, dias_atras=10, ativos=("A1 ",))

        self.assertEqual(montar_perfil_loja(self.loja).equipamentos.na_loja, [])
        self.assertEqual(
            [m.ativo for m in montar_perfil_loja(self.outra).equipamentos.na_loja],
            ["A1"],
        )
        self.assertEqual(montar_rastreio_ativo("a1").localizacao.loja_codigo, "L2")


class TestRastreioView(RastreioBase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "historico.visualizar")
        self.client.force_login(self.user)

    def test_ativo_inexistente_404(self) -> None:
        resp = self.client.get(reverse("historico:ativo_timeline", args=["NAO-EXISTE"]))
        self.assertEqual(resp.status_code, 404)

    def test_pagina_mostra_localizacao_ciclos_e_chamados(self) -> None:
        e1 = self.chamado(status=F, dias_atras=30, ativos=("A1",))
        self.retorno(e1, dias_atras=20)
        self.chamado(loja=self.outra, status=F, dias_atras=10, ativos=("A1",))

        resp = self.client.get(reverse("historico:ativo_timeline", args=["a1"]))

        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertIn('data-localizacao="L2"', html)
        for secao in ("identificacao", "localizacao", "ciclos", "lojas", "chamados"):
            self.assertIn(f'data-secao="{secao}"', html)
        self.assertIn(e1.protocolo, html)

    def test_busca_por_serie_leva_ao_rastreio(self) -> None:
        self.chamado(status=F, dias_atras=10, ativos=("A1",))

        resp = self.client.get(reverse("historico:busca"), {"ativo": "SN-A1"})

        self.assertContains(resp, reverse("historico:ativo_timeline", args=["A1"]))
