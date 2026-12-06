# web/chamados/tests/test_status_log_adr078.py
"""
ADR-078 — Trilha operacional do Chamado.

- ChamadoStatusLog: uma linha por transição de status, somente inserção
- Chamado.finalizado_por / finalizado_em gravados na finalização
- EvidenciaChamado.criado_por gravado no upload
"""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from execucao.services.execution_session import create_active_session

from chamados.models import Chamado, ChamadoStatusLog, EvidenciaChamado
from chamados.services.cancelamento import cancelar_chamado
from chamados.tests._base import WebAuthBaseTestCase, grant_cap

S = Chamado.Status


class Adr078Base(WebAuthBaseTestCase):
    def mk(self, status=S.EM_EXECUCAO, **extra) -> Chamado:
        return Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=status,
            **extra,
        )

    def logs(self, chamado: Chamado) -> list[tuple[str, str]]:
        return list(
            ChamadoStatusLog.objects.filter(chamado=chamado)
            .order_by("ocorrido_em", "id")
            .values_list("de_status", "para_status")
        )


class TestChamadoStatusLogModel(Adr078Base):
    def test_criacao_registra_status_inicial(self) -> None:
        c = self.mk(status=S.EM_ABERTURA)
        self.assertEqual(self.logs(c), [("", S.EM_ABERTURA)])

    def test_definir_status_registra_usuario_e_origem(self) -> None:
        c = self.mk(status=S.EM_ABERTURA)
        c.definir_status(S.ABERTO, usuario=self.user, origem="teste")
        c.save(update_fields=["status"])

        log = ChamadoStatusLog.objects.filter(chamado=c).last()
        self.assertEqual((log.de_status, log.para_status), (S.EM_ABERTURA, S.ABERTO))
        self.assertEqual((log.usuario, log.origem), (self.user, "teste"))

    def test_uma_linha_por_transicao_e_nada_sem_mudanca(self) -> None:
        c = self.mk(status=S.ABERTO)
        c.save()  # sem mudança
        c.definir_status(S.EM_EXECUCAO, usuario=self.user)
        c.save(update_fields=["status"])
        c.save(update_fields=["status"])  # salvar de novo não duplica

        self.assertEqual(self.logs(c), [("", S.ABERTO), (S.ABERTO, S.EM_EXECUCAO)])

    def test_status_alterado_sem_gravar_status_nao_registra(self) -> None:
        c = self.mk(status=S.ABERTO)
        c.status = S.EM_EXECUCAO
        c.contabilidade_numero = "C-1"
        c.save(update_fields=["contabilidade_numero"])

        self.assertEqual(self.logs(c), [("", S.ABERTO)])

    def test_instancia_carregada_do_banco_registra_status_anterior(self) -> None:
        c = self.mk(status=S.ABERTO)
        recarregado = Chamado.objects.get(pk=c.pk)
        recarregado.definir_status(S.EM_EXECUCAO)
        recarregado.save(update_fields=["status"])

        self.assertEqual(self.logs(c)[-1], (S.ABERTO, S.EM_EXECUCAO))

    def test_autor_nao_vaza_para_a_proxima_transicao(self) -> None:
        c = self.mk(status=S.ABERTO)
        c.definir_status(S.EM_EXECUCAO, usuario=self.user, origem="a")
        c.save(update_fields=["status"])
        c.status = S.AGUARDANDO_NF
        c.save(update_fields=["status"])

        ultimo = ChamadoStatusLog.objects.filter(chamado=c).last()
        self.assertIsNone(ultimo.usuario)
        self.assertEqual(ultimo.origem, "")

    def test_log_e_imutavel(self) -> None:
        c = self.mk()
        log = ChamadoStatusLog.objects.get(chamado=c)

        log.origem = "alterado"
        with self.assertRaises(ValidationError):
            log.save()
        with self.assertRaises(ValidationError):
            log.delete()

    def test_finalizar_do_model_grava_responsavel(self) -> None:
        c = self.mk(status=S.AGUARDANDO_COLETA)
        c.registrar_finalizacao(self.user, origem="teste")

        c.refresh_from_db()
        self.assertEqual(c.status, S.FINALIZADO)
        self.assertEqual(c.finalizado_por, self.user)
        self.assertIsNotNone(c.finalizado_em)
        self.assertEqual(self.logs(c)[-1], (S.AGUARDANDO_COLETA, S.FINALIZADO))

    def test_cancelamento_registra_quem_cancelou(self) -> None:
        c = self.mk(status=S.ABERTO)
        cancelar_chamado(c, self.user, "Loja fechada")

        log = ChamadoStatusLog.objects.filter(chamado=c).last()
        self.assertEqual((log.para_status, log.usuario), (S.CANCELADO, self.user))


class TestFinalizacaoPelaTela(Adr078Base):
    def test_finalizar_grava_data_responsavel_e_transicao(self) -> None:
        grant_cap(self.user, "execucao.chamado_finalizar")
        grant_cap(self.user, "execucao.chamado.finalizar")
        c = self.mk(
            status=S.AGUARDANDO_COLETA,
            contabilidade_numero="123",
            nf_saida_numero="999",
            coleta_confirmada_em=timezone.now(),
        )
        create_active_session(chamado=c, user=self.user)

        resp = self.client.post(
            reverse("execucao:chamado_finalizar", kwargs={"chamado_id": c.id}),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(resp.status_code, 200)
        c.refresh_from_db()
        self.assertEqual(c.status, S.FINALIZADO)
        self.assertIsNotNone(c.finalizado_em)  # antes do ADR-078 ficava NULL
        self.assertEqual(c.finalizado_por, self.user)
        log = ChamadoStatusLog.objects.filter(chamado=c).last()
        self.assertEqual(
            (log.para_status, log.usuario, log.origem),
            (S.FINALIZADO, self.user, "finalizar"),
        )

    def test_projecao_do_historico_recebe_quem_finalizou(self) -> None:
        from historico.models import HistoricoExecucao

        c = self.mk(status=S.AGUARDANDO_COLETA)
        c.registrar_finalizacao(self.user)

        self.assertEqual(
            HistoricoExecucao.objects.get(chamado_id=c.pk).finalizado_por, self.user
        )


class TestEvidenciaCriadoPor(Adr078Base):
    def test_upload_grava_quem_anexou(self) -> None:
        c = self.mk()
        resp = self.client.post(
            reverse(
                "execucao:chamado_adicionar_evidencia", kwargs={"chamado_id": c.id}
            ),
            {
                "tipo": EvidenciaChamado.Tipo.NF_SAIDA,
                "arquivo": SimpleUploadedFile(
                    "nf.pdf", b"%PDF-1.4", content_type="application/pdf"
                ),
            },
        )

        self.assertEqual(resp.status_code, 302)
        self.assertEqual(EvidenciaChamado.objects.get(chamado=c).criado_por, self.user)
