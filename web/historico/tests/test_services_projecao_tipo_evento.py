# web/historico/tests/test_services_projecao_tipo_evento.py
"""H-08 — tipo do evento na timeline do ativo (RF-11)."""

from __future__ import annotations

from io import StringIO

from chamados.models import Chamado
from django.core.management import call_command

from historico.models import HistoricoAtivoTimeline
from historico.tests.test_services_perfil_loja import (
    NAO_RETORNADO,
    RETORNADO,
    F,
    PerfilLojaBase,
)

Tipo = HistoricoAtivoTimeline.TipoEvento


class TestTipoEventoTimeline(PerfilLojaBase):
    def tipo(self, chamado: Chamado, ativo: str = "A1") -> str:
        return HistoricoAtivoTimeline.objects.get(
            chamado_id=chamado.pk, ativo=ativo
        ).tipo_evento

    def setUp(self) -> None:
        super().setUp()
        self.envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))

    def test_envio_finalizado_instalado(self) -> None:
        self.assertEqual(self.tipo(self.envio), Tipo.INSTALADO)

    def test_envio_cancelado_cancelado(self) -> None:
        c = self.chamado(status=Chamado.Status.CANCELADO, ativos=("A2",))
        self.assertEqual(self.tipo(c, "A2"), Tipo.CANCELADO)

    def test_retorno_cancelado_e_cancelado_nao_retornado(self) -> None:
        c = self.chamado(
            tipo=Chamado.Tipo.RETORNO,
            status=Chamado.Status.CANCELADO,
            ativos=("A1",),
            origem=self.envio,
        )
        self.assertEqual(self.tipo(c), Tipo.CANCELADO)

    def test_retorno_finalizado_item_retornado(self) -> None:
        c = self.chamado(
            tipo=Chamado.Tipo.RETORNO,
            status=F,
            ativos=("A1",),
            status_retorno=RETORNADO,
            origem=self.envio,
        )
        self.assertEqual(self.tipo(c), Tipo.RETORNADO)

    def test_retorno_finalizado_item_nao_retornado(self) -> None:
        c = self.chamado(
            tipo=Chamado.Tipo.RETORNO,
            status=F,
            ativos=("A1",),
            status_retorno=NAO_RETORNADO,
            origem=self.envio,
        )
        self.assertEqual(self.tipo(c), Tipo.NAO_RETORNADO)


class TestCorrigirTimelineAtivos(PerfilLojaBase):
    def setUp(self) -> None:
        super().setUp()
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        self.retorno = self.chamado(
            tipo=Chamado.Tipo.RETORNO,
            status=Chamado.Status.CANCELADO,
            ativos=("A1",),
            origem=envio,
        )
        # simula o registro gravado antes da correção
        HistoricoAtivoTimeline.objects.filter(chamado_id=self.retorno.pk).update(
            tipo_evento=Tipo.RETORNADO
        )

    def evento(self) -> HistoricoAtivoTimeline:
        return HistoricoAtivoTimeline.objects.get(chamado_id=self.retorno.pk)

    def test_sem_aplicar_so_relata(self) -> None:
        out = StringIO()
        call_command("corrigir_timeline_ativos", stdout=out)

        self.assertIn("1 evento(s) a corrigir", out.getvalue())
        self.assertEqual(self.evento().tipo_evento, Tipo.RETORNADO)

    def test_aplicar_corrige_e_e_idempotente(self) -> None:
        call_command("corrigir_timeline_ativos", "--aplicar", stdout=StringIO())
        self.assertEqual(self.evento().tipo_evento, Tipo.CANCELADO)

        out = StringIO()
        call_command("corrigir_timeline_ativos", "--aplicar", stdout=out)
        self.assertIn("0 evento(s) corrigido(s)", out.getvalue())


class TestCorrigirDataDoEvento(PerfilLojaBase):
    def test_data_do_evento_passa_a_ser_a_finalizacao(self) -> None:
        c = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        evento = HistoricoAtivoTimeline.objects.get(chamado_id=c.pk)
        HistoricoAtivoTimeline.objects.filter(pk=evento.pk).update(
            ocorrido_em=c.criado_em
        )

        call_command("corrigir_timeline_ativos", "--aplicar", stdout=StringIO())

        evento.refresh_from_db()
        self.assertEqual(evento.ocorrido_em, c.finalizado_em)
