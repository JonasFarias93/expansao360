# web/execucao/tests/test_command_preencher_finalizacao_legada.py
"""ADR-078 — preenche finalização de Chamados finalizados pela tela antes da correção."""

from __future__ import annotations

from datetime import timedelta
from io import StringIO

from chamados.models import Chamado
from chamados.tests._base import WebAuthBaseTestCase
from django.core.management import call_command
from django.utils import timezone
from historico.models import HistoricoExecucao

from execucao.models import ExecutionSession


class TestPreencherFinalizacaoLegada(WebAuthBaseTestCase):
    def legado(self, *, com_sessao: bool) -> Chamado:
        c = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.FINALIZADO,  # como a view antiga deixava: sem data
        )
        if com_sessao:
            self.fim = timezone.now() - timedelta(days=3)
            ExecutionSession.objects.create(
                chamado=c,
                usuario=self.user,
                started_at=self.fim - timedelta(hours=1),
                ended_at=self.fim,
                ended_reason="FINALIZE",
            )
        return c

    def test_sem_aplicar_nao_grava(self) -> None:
        c = self.legado(com_sessao=True)
        out = StringIO()

        call_command("preencher_finalizacao_legada", stdout=out)

        c.refresh_from_db()
        self.assertIsNone(c.finalizado_em)
        self.assertIn("1 a preencher, 0 sem registro", out.getvalue())

    def test_aplicar_usa_a_sessao_de_finalizacao_e_atualiza_projecao(self) -> None:
        self.projeto.nome = "Nome antigo"
        self.projeto.save()
        c = self.legado(com_sessao=True)
        self.projeto.nome = "Nome novo"
        self.projeto.save()

        call_command("preencher_finalizacao_legada", "--aplicar", stdout=StringIO())

        c.refresh_from_db()
        self.assertEqual((c.finalizado_em, c.finalizado_por), (self.fim, self.user))
        h = HistoricoExecucao.objects.get(chamado_id=c.pk)
        self.assertEqual((h.finalizado_em, h.finalizado_por), (self.fim, self.user))
        self.assertEqual(
            h.projeto_nome, "Nome antigo"
        )  # contexto do encerramento preservado

    def test_sem_sessao_de_finalizacao_fica_como_esta(self) -> None:
        c = self.legado(com_sessao=False)

        call_command("preencher_finalizacao_legada", "--aplicar", stdout=StringIO())

        c.refresh_from_db()
        self.assertIsNone(c.finalizado_em)
