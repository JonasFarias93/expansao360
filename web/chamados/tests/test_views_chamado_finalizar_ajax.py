from __future__ import annotations

from django.urls import reverse
from django.utils import timezone
from cadastro.models import Equipamento
from execucao.models import Chamado, ExecutionSession, InstalacaoItem
from execucao.services.execution_session import create_active_session
from chamados.tests._base import WebAuthBaseTestCase, grant_cap
from iam.models import UserCapability


class TestChamadoFinalizarAjaxView(WebAuthBaseTestCase):
    def _url(self, chamado_id: int) -> str:
        return reverse("execucao:chamado_finalizar", kwargs={"chamado_id": chamado_id})

    def _mk_chamado(
        self,
        *,
        tipo: str = Chamado.Tipo.ENVIO,
        status: str = Chamado.Status.AGUARDANDO_COLETA,
        contabilidade_numero: str = "123",
        nf_saida_numero: str = "999",
        coleta_confirmada_em=None,
    ) -> Chamado:
        chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            tipo=tipo,
            status=status,
            contabilidade_numero=contabilidade_numero,
            nf_saida_numero=nf_saida_numero,
            coleta_confirmada_em=coleta_confirmada_em,
        )
        # finalização exige ≥ 1 item (ADR-078): um item contável já conferido
        eq, _ = Equipamento.objects.get_or_create(
            codigo="CABO", defaults={"nome": "Cabo", "categoria": self.categoria, "tem_ativo": False}
        )
        InstalacaoItem.objects.create(
            chamado=chamado, equipamento=eq, tipo="Rede", quantidade=1, tem_ativo=False,
            confirmado=True,
            status_retorno=InstalacaoItem.StatusRetorno.NAO_RETORNADO if tipo == Chamado.Tipo.RETORNO else None,
            motivo_nao_retorno="n/a" if tipo == Chamado.Tipo.RETORNO else "",
        )
        return chamado

    def _grant_finalizar(self) -> None:
        # compat (há variações antigas/novas no projeto)
        grant_cap(self.user, "execucao.chamado_finalizar")
        grant_cap(self.user, "execucao.chamado.finalizar")

    def _revoke_finalizar_caps(self) -> None:
        UserCapability.objects.filter(
            user=self.user,
            capability__code__in=[
                "execucao.chamado.finalizar",
                "execucao.chamado_finalizar",
            ],
        ).delete()

    def test_quando_finalizar_sem_sessao_ativa_entao_retorna_403(self) -> None:
        chamado = self._mk_chamado(coleta_confirmada_em=timezone.now())
        self._grant_finalizar()

        resp = self.client.post(
            self._url(chamado.id),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 403)

        chamado.refresh_from_db()
        self.assertNotEqual(chamado.status, Chamado.Status.FINALIZADO)

    def test_quando_finalizar_sem_permissao_entao_retorna_403(self) -> None:
        chamado = self._mk_chamado(coleta_confirmada_em=timezone.now())
        create_active_session(chamado=chamado, user=self.user)

        self._revoke_finalizar_caps()

        resp = self.client.post(
            self._url(chamado.id),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 403)

        chamado.refresh_from_db()
        self.assertNotEqual(chamado.status, Chamado.Status.FINALIZADO)

    def test_quando_finalizar_sem_coleta_confirmada_entao_retorna_400_com_pendencias(
        self,
    ) -> None:
        chamado = self._mk_chamado(coleta_confirmada_em=None)
        create_active_session(chamado=chamado, user=self.user)
        self._grant_finalizar()

        resp = self.client.post(
            self._url(chamado.id),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 400)

        data = resp.json()
        self.assertEqual(data.get("ok"), False)
        self.assertIn("pendencias", data)

        pend = data["pendencias"]
        self.assertTrue(
            any(p["code"] == "COLETA_NAO_CONFIRMADA" for p in pend.get("coleta", []))
        )

        chamado.refresh_from_db()
        self.assertNotEqual(chamado.status, Chamado.Status.FINALIZADO)

    def test_quando_finalizar_com_pendencias_fiscais_entao_retorna_400_listando_codigos(
        self,
    ) -> None:
        chamado = self._mk_chamado(
            coleta_confirmada_em=timezone.now(),
            contabilidade_numero="",
            nf_saida_numero="",
        )
        create_active_session(chamado=chamado, user=self.user)
        self._grant_finalizar()

        resp = self.client.post(
            self._url(chamado.id),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 400)

        data = resp.json()
        pend = data["pendencias"]

        codes = {p["code"] for p in pend.get("fiscais", [])}
        self.assertIn("FISCAL_FALTA_CONTABIL", codes)
        self.assertIn("FISCAL_FALTA_NF_SAIDA", codes)

        chamado.refresh_from_db()
        self.assertNotEqual(chamado.status, Chamado.Status.FINALIZADO)

    def test_quando_finalizar_com_nf_saida_invalida_entao_retorna_400_listando_codigo(
        self,
    ) -> None:
        chamado = self._mk_chamado(
            coleta_confirmada_em=timezone.now(),
            contabilidade_numero="123",
            nf_saida_numero="12A",
        )
        create_active_session(chamado=chamado, user=self.user)
        self._grant_finalizar()

        resp = self.client.post(
            self._url(chamado.id),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 400)

        data = resp.json()
        pend = data["pendencias"]

        codes = {p["code"] for p in pend.get("fiscais", [])}
        self.assertIn("FISCAL_NF_SAIDA_INVALIDA", codes)

        chamado.refresh_from_db()
        self.assertNotEqual(chamado.status, Chamado.Status.FINALIZADO)

    def test_quando_finalizar_com_tudo_ok_entao_muda_status_para_finalizado_e_encerra_sessao(
        self,
    ) -> None:
        chamado = self._mk_chamado(
            coleta_confirmada_em=timezone.now(),
            contabilidade_numero="123",
            nf_saida_numero="999",
        )
        sessao = create_active_session(chamado=chamado, user=self.user)
        self._grant_finalizar()

        resp = self.client.post(
            self._url(chamado.id),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 200)

        data = resp.json()
        self.assertEqual(data.get("ok"), True)

        chamado.refresh_from_db()
        self.assertEqual(chamado.status, Chamado.Status.FINALIZADO)

        sessao.refresh_from_db()
        self.assertIsNotNone(sessao.ended_at)
        self.assertEqual(sessao.ended_reason, ExecutionSession.EndReason.FINALIZADO)

    def test_quando_finalizar_com_tudo_ok_entao_registra_finalizado_em(self) -> None:
        # B2: a finalização grava a data junto com o status (mesmo save)
        chamado = self._mk_chamado(coleta_confirmada_em=timezone.now())
        create_active_session(chamado=chamado, user=self.user)
        self._grant_finalizar()

        antes = timezone.now()
        resp = self.client.post(
            self._url(chamado.id),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 200)

        chamado.refresh_from_db()
        self.assertEqual(chamado.status, Chamado.Status.FINALIZADO)
        self.assertIsNotNone(chamado.finalizado_em)
        self.assertGreaterEqual(chamado.finalizado_em, antes)

    def test_quando_finalizar_entao_historico_recebe_a_data_de_finalizacao(self) -> None:
        from historico.models import HistoricoExecucao

        chamado = self._mk_chamado(coleta_confirmada_em=timezone.now())
        create_active_session(chamado=chamado, user=self.user)
        self._grant_finalizar()

        self.client.post(self._url(chamado.id), HTTP_X_REQUESTED_WITH="XMLHttpRequest")

        chamado.refresh_from_db()
        hist = HistoricoExecucao.objects.get(chamado_id=chamado.id)
        self.assertIsNotNone(hist.finalizado_em)
        self.assertEqual(hist.finalizado_em, chamado.finalizado_em)
