"""ADR-078 (1.1): evento de status é só inserção."""

from __future__ import annotations

from django.core.exceptions import ValidationError

from chamados.models import Chamado, ChamadoEventoStatus
from chamados.tests._base import ChamadoBaseTestCase


class TestChamadoEventoStatus(ChamadoBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.chamado = Chamado.objects.create(
            loja=self.loja, projeto=self.projeto, subprojeto=self.sub, kit=self.kit
        )

    def _evento(self) -> ChamadoEventoStatus:
        return ChamadoEventoStatus.objects.create(
            chamado=self.chamado,
            de_status=Chamado.Status.EM_ABERTURA,
            para_status=Chamado.Status.ABERTO,
        )

    def test_cria_evento_com_data(self) -> None:
        ev = self._evento()
        self.assertIsNotNone(ev.criado_em)
        self.assertEqual(list(self.chamado.eventos_status.all()), [ev])

    def test_nao_altera_evento(self) -> None:
        ev = self._evento()
        ev.para_status = Chamado.Status.CANCELADO
        with self.assertRaises(ValidationError):
            ev.save()

    def test_nao_apaga_evento(self) -> None:
        ev = self._evento()
        with self.assertRaises(ValidationError):
            ev.delete()
        self.assertTrue(ChamadoEventoStatus.objects.filter(pk=ev.pk).exists())

    def test_admin_e_somente_leitura(self) -> None:
        from django.contrib import admin

        model_admin = admin.site._registry[ChamadoEventoStatus]
        self.assertFalse(model_admin.has_add_permission(None))
        self.assertFalse(model_admin.has_change_permission(None))
        self.assertFalse(model_admin.has_delete_permission(None))
