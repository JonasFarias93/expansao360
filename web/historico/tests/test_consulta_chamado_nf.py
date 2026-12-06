# web/historico/tests/test_consulta_chamado_nf.py
"""V3 — Consulta por Chamado e por NF (Plano Fase 5)."""

from __future__ import annotations

from datetime import timedelta

from chamados.models import Chamado, EvidenciaChamado
from chamados.tests._base import grant_cap
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from execucao.models import ExecutionSession

from historico.services.consulta_chamado import (
    buscar_nf,
    chamado_da_nf,
    montar_consulta_chamado,
    normalizar_nf,
)
from historico.tests.test_services_perfil_loja import RETORNADO, F, PerfilLojaBase

S = Chamado.Status


def pdf(nome="doc.pdf"):
    return SimpleUploadedFile(nome, b"%PDF-1.4", content_type="application/pdf")


class ConsultaBase(PerfilLojaBase):
    def com_fluxo_completo(self) -> Chamado:
        """ENVIO que passa por todas as etapas com a trilha do ADR-078."""
        c = self.chamado(status=S.EM_ABERTURA, ativos=("A1",))
        c.contabilidade_numero = "CONT-77"
        c.definir_status(S.ABERTO, usuario=self.user, origem="teste")
        c.save()
        c.definir_status(S.AGUARDANDO_NF, usuario=self.user, origem="teste")
        c.save(update_fields=["status"])
        c.nf_saida_numero = "88120"
        c.definir_status(S.AGUARDANDO_COLETA, usuario=self.user, origem="teste")
        c.save(update_fields=["nf_saida_numero", "status"])
        ExecutionSession.objects.create(
            chamado=c,
            usuario=self.user,
            started_at=self.agora - timedelta(hours=3),
            ended_at=self.agora - timedelta(hours=2),
            ended_reason="FINALIZE",
        )
        EvidenciaChamado.objects.create(
            chamado=c,
            tipo=EvidenciaChamado.Tipo.NF_SAIDA,
            arquivo=pdf(),
            criado_por=self.user,
        )
        c.registrar_finalizacao(self.user)
        return c


class TestConsultaChamado(ConsultaBase):
    def test_inexistente(self) -> None:
        self.assertIsNone(montar_consulta_chamado(999999))

    def test_consulta_completa(self) -> None:
        c = self.com_fluxo_completo()

        q = montar_consulta_chamado(c.pk)

        self.assertTrue(q.imutavel)
        self.assertEqual(q.projeto_nome, "Projeto 1")
        self.assertEqual([i.ativo for i in q.itens], ["A1"])
        self.assertEqual(q.tecnicos, ["Ana Lima"])
        self.assertEqual(q.sessoes[0].motivo_fim, "Finalização")
        self.assertEqual(q.fiscal.situacao, "NF")
        self.assertEqual(
            (q.fiscal.nf_numero, q.fiscal.contabil_numero), ("88120", "CONT-77")
        )
        self.assertIsNotNone(q.fiscal.nf_informada_em)
        self.assertIsNotNone(q.fiscal.contabil_informado_em)
        self.assertEqual(q.evidencias[0].criado_por, "Ana Lima")
        self.assertEqual(
            [t.para_label for t in q.transicoes],
            [
                "Em abertura",
                "Aberto",
                "Aguardando NF",
                "Aguardando coleta",
                "Finalizado",
            ],
        )
        datas = [e.ocorrido_em for e in q.eventos]
        self.assertEqual(datas, sorted(datas, reverse=True))

    def test_projeto_do_encerramento_preservado(self) -> None:
        c = self.com_fluxo_completo()
        self.projeto.nome = "Renomeado"
        self.projeto.save()

        self.assertEqual(montar_consulta_chamado(c.pk).projeto_nome, "Projeto 1")

    def test_vinculo_envio_retorno_nos_dois_sentidos(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        ret = self.chamado(
            tipo=Chamado.Tipo.RETORNO,
            status=F,
            dias_atras=2,
            ativos=("A1",),
            status_retorno=RETORNADO,
            origem=envio,
        )

        q_envio = montar_consulta_chamado(envio.pk)
        q_ret = montar_consulta_chamado(ret.pk)

        self.assertEqual([r.protocolo for r in q_envio.retornos], [ret.protocolo])
        self.assertEqual(q_ret.origem.protocolo, envio.protocolo)
        self.assertEqual(q_ret.itens[0].desfecho_retorno, "Retornado")

    def test_declaracao_de_conteudo_sem_nf(self) -> None:
        c = self.chamado()
        EvidenciaChamado.objects.create(
            chamado=c, tipo=EvidenciaChamado.Tipo.CARTA_CONTEUDO, arquivo=pdf()
        )

        fiscal = montar_consulta_chamado(c.pk).fiscal

        self.assertEqual(fiscal.situacao, "DEC")

    def test_sem_documento_fiscal_pendente(self) -> None:
        self.assertEqual(
            montar_consulta_chamado(self.chamado().pk).fiscal.situacao, "PENDENTE"
        )

    def test_chamado_anterior_a_trilha_sem_transicoes(self) -> None:
        c = self.chamado(status=F, dias_atras=5)
        c.status_logs.all()._raw_delete(c.status_logs.all().db)  # simula legado

        q = montar_consulta_chamado(c.pk)

        self.assertEqual(q.transicoes, [])
        self.assertIsNone(q.fiscal.nf_informada_em)

    def test_consultas_nao_crescem_com_itens_e_sessoes(self) -> None:
        c = self.chamado(ativos=("A1",))
        with CaptureQueriesContext(connection) as poucos:
            montar_consulta_chamado(c.pk)

        c2 = self.chamado(ativos=tuple(f"B{i}" for i in range(8)))
        for i in range(4):
            ExecutionSession.objects.create(
                chamado=c2,
                usuario=self.user,
                started_at=self.agora - timedelta(hours=i + 2),
                ended_at=self.agora - timedelta(hours=i + 1),
            )
            EvidenciaChamado.objects.create(
                chamado=c2,
                tipo=EvidenciaChamado.Tipo.OUTRO,
                arquivo=pdf(),
                criado_por=self.user,
            )
        with CaptureQueriesContext(connection) as muitos:
            montar_consulta_chamado(c2.pk)

        self.assertEqual(len(poucos.captured_queries), len(muitos.captured_queries))


class TestConsultaNF(ConsultaBase):
    def test_normalizacao_igual_ao_dominio(self) -> None:
        self.assertEqual(normalizar_nf(" 881 20 "), "88120")
        self.assertEqual(normalizar_nf("NF-1"), "")

    def test_nf_leva_ao_chamado(self) -> None:
        c = self.com_fluxo_completo()

        self.assertEqual(chamado_da_nf("88 120"), c)
        self.assertIsNone(chamado_da_nf("1"))

    def test_busca_por_nf_e_por_contabil(self) -> None:
        c = self.com_fluxo_completo()

        self.assertEqual([r.chamado_id for r in buscar_nf("8812")], [c.pk])
        self.assertEqual([r.chamado_id for r in buscar_nf("cont-77")], [c.pk])
        self.assertEqual(buscar_nf(" "), [])


class TestConsultaViews(ConsultaBase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "historico.visualizar")
        self.client.force_login(self.user)

    def test_pagina_do_chamado(self) -> None:
        c = self.com_fluxo_completo()

        resp = self.client.get(reverse("historico:execucao_detalhe", args=[c.pk]))

        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        for secao in (
            "identificacao",
            "fiscal",
            "evidencias",
            "itens",
            "sessoes",
            "status",
            "eventos",
        ):
            self.assertIn(f'data-secao="{secao}"', html)
        self.assertIn('data-situacao-fiscal="NF"', html)
        self.assertIn("registro imutável", html)
        self.assertIn(reverse("historico:nf", args=["88120"]), html)

    def test_chamado_em_andamento_tambem_e_consultavel(self) -> None:
        c = self.chamado()

        resp = self.client.get(reverse("historico:execucao_detalhe", args=[c.pk]))

        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'data-status="EM_ABERTURA"')

    def test_chamado_inexistente_404(self) -> None:
        resp = self.client.get(reverse("historico:execucao_detalhe", args=[999999]))
        self.assertEqual(resp.status_code, 404)

    def test_pagina_da_nf_navega_para_chamado_e_loja(self) -> None:
        c = self.com_fluxo_completo()

        resp = self.client.get(reverse("historico:nf", args=["88120"]))

        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, reverse("historico:execucao_detalhe", args=[c.pk]))
        self.assertContains(resp, reverse("historico:loja", args=["L1"]))

    def test_nf_inexistente_404(self) -> None:
        self.assertEqual(
            self.client.get(reverse("historico:nf", args=["1"])).status_code, 404
        )

    def test_busca_por_nf(self) -> None:
        self.com_fluxo_completo()

        resp = self.client.get(reverse("historico:busca"), {"nf": "88120"})

        self.assertContains(resp, reverse("historico:nf", args=["88120"]))
