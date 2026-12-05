"""
Botão "Finalizar chamado" na tela de execução: o servidor decide se ele fica ativo.

Antes, `pode_finalizar` era sempre False e o script de bloqueio reabilitava o botão quando havia
sessão — o servidor nunca decidia. Agora: ativo com permissão + sessão + chamado em aberto;
as pendências continuam sendo checadas no clique (validar_finalizacao).
"""

from __future__ import annotations

from chamados.models import Chamado
from chamados.tests._base import WebAuthBaseTestCase, grant_cap
from django.urls import reverse
from iam.models import UserCapability

from execucao.services.execution_session import create_active_session


class BotaoFinalizarBase(WebAuthBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "execucao.chamado.visualizar")
        self.chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.AGUARDANDO_COLETA,
            contabilidade_numero="123",
            nf_saida_numero="999",
        )

    def _tela(self):
        return self.client.get(
            reverse("execucao:chamado_detalhe", args=[self.chamado.id])
        )

    def _botao(self, resp) -> str:
        html = resp.content.decode()
        ini = html.index('id="btn-finalizar-chamado"')
        return html[ini : html.index(">", ini)]


class TestBotaoFinalizar(BotaoFinalizarBase):
    def test_quando_tem_permissao_e_sessao_entao_botao_ativo(self) -> None:
        grant_cap(self.user, "execucao.chamado_finalizar")
        create_active_session(chamado=self.chamado, user=self.user)

        resp = self._tela()

        self.assertTrue(resp.context["pode_finalizar"])
        self.assertNotIn("disabled", self._botao(resp))

    def test_quando_servidor_desabilita_entao_marca_para_o_bloqueio_nao_reabilitar(
        self,
    ) -> None:
        UserCapability.objects.filter(
            user=self.user,
            capability__code__in=[
                "execucao.chamado_finalizar",
                "execucao.chamado.finalizar",
            ],
        ).delete()
        create_active_session(chamado=self.chamado, user=self.user)

        resp = self._tela()

        self.assertFalse(resp.context["pode_finalizar"])
        self.assertIn("data-servidor-desabilitado", self._botao(resp))

    def test_quando_sem_sessao_entao_botao_desabilitado(self) -> None:
        grant_cap(self.user, "execucao.chamado_finalizar")

        resp = self._tela()

        self.assertFalse(resp.context["pode_finalizar"])
        # sem sessão o bloco de ações nem aparece
        self.assertNotContains(resp, 'id="btn-finalizar-chamado"')

    def test_quando_finalizado_entao_pode_finalizar_falso(self) -> None:
        grant_cap(self.user, "execucao.chamado_finalizar")
        Chamado.objects.filter(pk=self.chamado.pk).update(
            status=Chamado.Status.FINALIZADO
        )

        resp = self._tela()

        self.assertFalse(resp.context["pode_finalizar"])
