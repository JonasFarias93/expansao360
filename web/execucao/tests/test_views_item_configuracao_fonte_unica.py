"""
ADR-077 — Tela de execução: marcar configurado atualiza o status (progresso e fila passam a contar)
e "Desfazer" volta o item para pendente, com motivo, sessão ativa e a capability de editar.
"""

from __future__ import annotations

from cadastro.models import Equipamento
from chamados.models import (
    Chamado,
    InstalacaoItem,
    ItemConfiguracaoLog,
    StatusConfiguracao,
)
from chamados.tests._base import WebAuthBaseTestCase, grant_cap
from django.contrib.auth import get_user_model
from django.urls import reverse

from execucao.services.execution_session import create_active_session


class ConfiguracaoTelaBase(WebAuthBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "execucao.chamado.visualizar")
        micro = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        self.chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.EM_EXECUCAO,
        )
        self.item = InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=micro,
            tipo="PDV",
            quantidade=1,
            tem_ativo=True,
            deve_configurar=True,
            ip="10.0.0.10",
        )

    def _marcar(self):
        return self.client.post(
            reverse("execucao:item_configurar", args=[self.item.id])
        )

    def _desfazer(self, motivo: str = "IP trocado em campo"):
        return self.client.post(
            reverse("execucao:item_desfazer_configuracao", args=[self.item.id]),
            {"motivo": motivo},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )


class TestMarcarAtualizaProgresso(ConfiguracaoTelaBase):
    def test_quando_marca_entao_progresso_da_tela_conta_o_item(self) -> None:
        create_active_session(chamado=self.chamado, user=self.user)
        self.assertEqual(self._marcar().status_code, 200)

        resp = self.client.get(
            reverse("execucao:chamado_detalhe", args=[self.chamado.id])
        )

        self.assertEqual(
            (resp.context["config_done"], resp.context["config_total"]), (1, 1)
        )

    def test_quando_marca_entao_finalizacao_continua_vendo_o_item_configurado(
        self,
    ) -> None:
        # guarda: a finalização lê configurado_em e não pode regredir
        create_active_session(chamado=self.chamado, user=self.user)
        self._marcar()

        self.item.refresh_from_db()
        self.assertIsNotNone(self.item.configurado_em)


class TestDesfazerNaTela(ConfiguracaoTelaBase):
    def test_quando_item_configurado_entao_tela_mostra_desfazer(self) -> None:
        create_active_session(chamado=self.chamado, user=self.user)
        self._marcar()

        resp = self.client.get(
            reverse("execucao:chamado_detalhe", args=[self.chamado.id])
        )

        # botão único: no estado Configurado ele é o "Desfazer" (motivo no card)
        self.assertContains(resp, 'data-configurado="1"')
        self.assertContains(resp, 'aria-pressed="true"')
        self.assertContains(resp, f'data-desfazer-form="{self.item.id}"')

    def test_quando_desfaz_com_motivo_entao_item_volta_a_pendente(self) -> None:
        create_active_session(chamado=self.chamado, user=self.user)
        self._marcar()

        resp = self._desfazer()

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["ok"], True)
        self.item.refresh_from_db()
        self.assertEqual(self.item.status_configuracao, StatusConfiguracao.AGUARDANDO)
        self.assertIsNone(self.item.configurado_em)
        self.assertEqual(
            ItemConfiguracaoLog.objects.filter(item=self.item).latest("id").motivo,
            "IP trocado em campo",
        )

    def test_quando_desfaz_sem_motivo_entao_400_e_nada_muda(self) -> None:
        create_active_session(chamado=self.chamado, user=self.user)
        self._marcar()

        resp = self._desfazer(motivo="  ")

        self.assertEqual(resp.status_code, 400)
        self.assertIn("motivo", resp.json()["erro"].lower())
        self.item.refresh_from_db()
        self.assertTrue(self.item.configurado)

    def test_quando_sem_sessao_entao_403(self) -> None:
        create_active_session(chamado=self.chamado, user=self.user)
        self._marcar()
        from execucao.models import ExecutionSession

        ExecutionSession.objects.filter(chamado=self.chamado).delete()

        self.assertEqual(self._desfazer().status_code, 403)
        self.item.refresh_from_db()
        self.assertTrue(self.item.configurado)

    def test_quando_sem_permissao_entao_403(self) -> None:
        create_active_session(chamado=self.chamado, user=self.user)
        self._marcar()
        outro = get_user_model().objects.create_user(username="semcap", password="x")
        self.client.force_login(outro)

        self.assertEqual(self._desfazer().status_code, 403)


class TestAbrirParaContinuar(ConfiguracaoTelaBase):
    def test_quando_tela_tem_sessao_entao_abrir_para_continuar_escapa_do_bloqueio(
        self,
    ) -> None:
        # Sem data-skip-readonly, o bloqueio sem sessão desabilitava o botão de retomar.
        create_active_session(chamado=self.chamado, user=self.user)

        resp = self.client.get(
            reverse("execucao:chamado_detalhe", args=[self.chamado.id])
        )

        self.assertContains(resp, 'id="abrir-para-continuar"')
        html = resp.content.decode()
        trecho = html[
            html.index('id="abrir-para-continuar"') - 120 : html.index(
                'id="abrir-para-continuar"'
            )
            + 120
        ]
        self.assertIn("data-skip-readonly", trecho)
