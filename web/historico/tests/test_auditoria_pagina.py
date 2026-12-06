# web/historico/tests/test_auditoria_pagina.py
"""V4 — página de Auditoria na Central de Histórico (ADR-079)."""

from __future__ import annotations

from datetime import date

from chamados.models import Chamado
from chamados.tests._base import grant_cap
from django.urls import reverse
from iam.models import AuditoriaAcao

from historico.services.auditoria import FiltrosAuditoria, consultar_auditoria
from historico.tests.test_services_perfil_loja import PerfilLojaBase

R = AuditoriaAcao.Resultado


class AuditoriaPaginaBase(PerfilLojaBase):
    def setUp(self) -> None:
        super().setUp()
        self.client.force_login(self.user)
        self.c = self.chamado()
        # gera trilha real: um negado (sem capability) e um permitido
        self.client.post(
            reverse("execucao:chamado_cancelar", args=[self.c.pk]), {"motivo": "x"}
        )
        grant_cap(self.user, "execucao.chamado.cancelar")
        self.client.post(
            reverse("execucao:chamado_cancelar", args=[self.c.pk]), {"motivo": "x"}
        )
        grant_cap(self.user, "historico.visualizar")


class TestConsultaAuditoria(AuditoriaPaginaBase):
    def test_trilha_real_do_cancelamento(self) -> None:
        registros = list(
            consultar_auditoria(FiltrosAuditoria(registro_id=str(self.c.pk)))
        )

        self.assertEqual([r.resultado for r in registros], [R.PERMITIDO, R.NEGADO])
        self.assertTrue(
            all(r.capability == "execucao.chamado.cancelar" for r in registros)
        )
        self.c.refresh_from_db()
        self.assertEqual(self.c.status, Chamado.Status.CANCELADO)

    def test_filtros(self) -> None:
        def total(**kw) -> int:
            return consultar_auditoria(FiltrosAuditoria(**kw)).count()

        self.assertEqual(total(resultado=R.NEGADO), 1)
        self.assertEqual(total(usuario="TEC"), 2)
        self.assertEqual(total(usuario="ninguem"), 0)
        self.assertEqual(total(acao="cancelar"), 2)
        self.assertEqual(total(entidade="chamados.Chamado"), 2)
        self.assertEqual(total(de=date(2000, 1, 1), ate=date(2000, 1, 2)), 0)

    def test_filtros_invalidos_sao_ignorados(self) -> None:
        f = FiltrosAuditoria.da_query({"resultado": "xpto", "de": "ontem"})
        self.assertEqual((f.resultado, f.de), ("", None))


class TestPaginasAuditoria(AuditoriaPaginaBase):
    def test_pagina_lista_e_filtra(self) -> None:
        resp = self.client.get(reverse("historico:auditoria"), {"resultado": "NEGADO"})

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["pagina"].paginator.count, 1)
        self.assertContains(resp, 'data-resultado="NEGADO"')

    def test_pagina_do_chamado_mostra_a_auditoria_dele(self) -> None:
        resp = self.client.get(reverse("historico:execucao_detalhe", args=[self.c.pk]))

        self.assertContains(resp, 'data-secao="auditoria"')
        self.assertEqual(len(resp.context["auditoria"]), 2)

    def test_consultar_o_historico_nao_gera_auditoria(self) -> None:
        antes = AuditoriaAcao.objects.count()

        self.client.get(reverse("historico:auditoria"))
        self.client.get(reverse("historico:execucao_detalhe", args=[self.c.pk]))

        self.assertEqual(AuditoriaAcao.objects.count(), antes)
