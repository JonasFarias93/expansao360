"""B3: evidências são imutáveis em Chamado FINALIZADO ou CANCELADO (anexar e remover)."""

from __future__ import annotations

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from chamados.models import Chamado, EvidenciaChamado
from chamados.tests._base import WebAuthBaseTestCase


def _pdf() -> SimpleUploadedFile:
    return SimpleUploadedFile("nf.pdf", b"%PDF-1.4 dummy", content_type="application/pdf")


class TestEvidenciaImutavel(WebAuthBaseTestCase):
    def _chamado(self, status: str, **extra) -> Chamado:
        return Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=status,
            **extra,
        )

    def _evidencia(self, chamado: Chamado) -> EvidenciaChamado:
        return EvidenciaChamado.objects.create(
            chamado=chamado, tipo=EvidenciaChamado.Tipo.NF_SAIDA, arquivo=_pdf()
        )

    def _remover(self, chamado: Chamado, ev: EvidenciaChamado):
        return self.client.post(
            reverse("execucao:evidencia_remover", args=[chamado.id, ev.id])
        )

    def _anexar(self, chamado: Chamado):
        return self.client.post(
            reverse("execucao:chamado_adicionar_evidencia", args=[chamado.id]),
            data={"tipo": EvidenciaChamado.Tipo.NF_SAIDA, "arquivo": _pdf()},
        )

    def test_quando_finalizado_sem_data_entao_nao_remove_evidencia(self) -> None:
        # a trava olha o status, não finalizado_em (dados antigos ficaram sem data)
        chamado = self._chamado(Chamado.Status.FINALIZADO, finalizado_em=None)
        ev = self._evidencia(chamado)

        self._remover(chamado, ev)

        self.assertTrue(EvidenciaChamado.objects.filter(pk=ev.pk).exists())

    def test_quando_cancelado_entao_nao_remove_evidencia(self) -> None:
        chamado = self._chamado(Chamado.Status.CANCELADO)
        ev = self._evidencia(chamado)

        self._remover(chamado, ev)

        self.assertTrue(EvidenciaChamado.objects.filter(pk=ev.pk).exists())

    def test_quando_finalizado_entao_nao_anexa_evidencia(self) -> None:
        chamado = self._chamado(Chamado.Status.FINALIZADO, finalizado_em=timezone.now())

        resp = self._anexar(chamado)

        self.assertEqual(resp.status_code, 302)
        self.assertEqual(chamado.evidencias.count(), 0)

    def test_quando_cancelado_entao_nao_anexa_evidencia(self) -> None:
        chamado = self._chamado(Chamado.Status.CANCELADO)

        self._anexar(chamado)

        self.assertEqual(chamado.evidencias.count(), 0)

    def test_quando_em_andamento_entao_anexa_e_remove(self) -> None:
        chamado = self._chamado(Chamado.Status.AGUARDANDO_NF)

        self._anexar(chamado)
        self.assertEqual(chamado.evidencias.count(), 1)

        self._remover(chamado, chamado.evidencias.get())
        self.assertEqual(chamado.evidencias.count(), 0)
